"""Hue-Style Lighting Dashboard integration for Home Assistant."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
import time
from typing import Any

import voluptuous as vol
import yaml

from homeassistant.components import frontend, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.lovelace.const import (
    CONF_ALLOW_SINGLE_WORD,
    CONF_ICON,
    CONF_REQUIRE_ADMIN,
    CONF_SHOW_IN_SIDEBAR,
    CONF_TITLE,
    CONF_URL_PATH,
    LOVELACE_DATA,
)
from homeassistant.components.lovelace.dashboard import (
    DashboardsCollection,
    LovelaceStorage,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import (
    CALLBACK_TYPE,
    CoreState,
    Event,
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.helpers import (
    area_registry as ar,
    config_validation as cv,
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from .const import (
    CONF_AUTO_SYNC,
    CONF_HIDE_HEADER,
    CONF_ICON as ENTRY_CONF_ICON,
    CONF_OVERRIDES_PATH,
    CONF_TITLE as ENTRY_CONF_TITLE,
    CONF_URL_PATH as ENTRY_CONF_URL_PATH,
    DEFAULT_AUTO_SYNC,
    DEFAULT_HIDE_HEADER,
    DEFAULT_ICON,
    DEFAULT_TITLE,
    DEFAULT_URL_PATH,
    DOMAIN,
    HUE_ICONS_RESOURCE_KEY,
    PLATFORMS,
    REQUIRED_RESOURCES,
    SERVICE_SET_SCENE_SPEED,
    SERVICE_SYNC_DASHBOARD,
    SERVICE_TOGGLE_ALL,
    SERVICE_TOGGLE_ROOM,
    SIGNAL_DASHBOARD_SYNCED,
    SLIDER_JS_URL,
    SLIDER_JS_VERSION,
    SYNC_DEBOUNCE_SECONDS,
)
from .dashboard import HueDashboardBuilder
from .hue_bridge import async_fetch_hue_bridge_metadata, resolve_hue_v2_resource

_LOGGER = logging.getLogger(__name__)

ISSUE_MISSING_RESOURCES = "missing_frontend_resources"

SYNC_SERVICE_SCHEMA = vol.Schema(
    {
        vol.Optional(ENTRY_CONF_URL_PATH): cv.string,
    }
)

TOGGLE_ROOM_SCHEMA = vol.Schema(
    {
        vol.Required("room_entity"): cv.entity_id,
        vol.Optional("extra_entities", default=[]): cv.entity_ids,
    }
)

TOGGLE_ALL_SCHEMA = vol.Schema(
    {
        vol.Required("entities"): cv.entity_ids,
    }
)

SET_SCENE_SPEED_SCHEMA = vol.Schema(
    {
        vol.Required("scene_entity"): cv.entity_id,
        vol.Required("speed"): vol.All(vol.Coerce(float), vol.Range(min=0.0, max=1.0)),
    }
)


def _load_overrides_file(path_str: str) -> dict[str, Any]:
    """Load optional YAML/JSON overrides from disk (runs in executor)."""
    if not path_str:
        return {}
    path = Path(path_str)
    if not path.is_file():
        _LOGGER.warning("Hue-Style Dashboard overrides file not found: %s", path)
        return {}
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        return json.loads(text) or {}
    return yaml.safe_load(text) or {}


async def _async_check_frontend_resources(
    hass: HomeAssistant,
    require_kiosk_mode: bool = True,
) -> tuple[list[str], bool]:
    """Verify required external Lovelace cards and detect optional hass-hue-icons."""
    lovelace_data = hass.data.get(LOVELACE_DATA)
    if lovelace_data is None or getattr(lovelace_data, "resources", None) is None:
        return [], False

    try:
        items = lovelace_data.resources.async_items()
    except Exception:  # noqa: BLE001
        return [], False

    urls = " ".join(str(item.get("url", "")).lower() for item in items)
    missing = [
        label
        for key, label in REQUIRED_RESOURCES.items()
        if (require_kiosk_mode or key != "kiosk-mode") and key.lower() not in urls
    ]
    has_hue_icons = HUE_ICONS_RESOURCE_KEY in urls
    if missing:
        ir.async_create_issue(
            hass,
            DOMAIN,
            ISSUE_MISSING_RESOURCES,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_MISSING_RESOURCES,
            translation_placeholders={"missing": ", ".join(missing)},
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, ISSUE_MISSING_RESOURCES)
    return missing, has_hue_icons


async def _async_toggle_entities(hass: HomeAssistant, entities: list[str]) -> None:
    """Turn all entities off if any is on, otherwise turn all on."""
    unique = list(dict.fromkeys(entities))
    any_on = any(
        (state := hass.states.get(eid)) is not None and state.state == "on"
        for eid in unique
    )
    service = "turn_off" if any_on else "turn_on"

    by_domain: dict[str, list[str]] = {}
    for eid in unique:
        domain = eid.split(".", 1)[0]
        if domain in ("light", "switch", "input_boolean", "fan"):
            by_domain.setdefault(domain, []).append(eid)

    for domain, domain_entities in by_domain.items():
        await hass.services.async_call(
            domain,
            service,
            {"entity_id": domain_entities},
            blocking=True,
        )


async def async_sync_entry(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    """Discover Hue entities and save the generated Lovelace dashboard."""
    options = {**entry.data, **entry.options}
    url_path: str = options.get(ENTRY_CONF_URL_PATH, DEFAULT_URL_PATH)
    title: str = options.get(ENTRY_CONF_TITLE, DEFAULT_TITLE)
    icon: str = options.get(ENTRY_CONF_ICON, DEFAULT_ICON)
    overrides_path: str = options.get(CONF_OVERRIDES_PATH, "")

    overrides = await hass.async_add_executor_job(_load_overrides_file, overrides_path) if overrides_path else {}

    lovelace_data = hass.data.get(LOVELACE_DATA)
    if lovelace_data is None:
        raise RuntimeError("Lovelace integration is not loaded")

    hide_header: bool = bool(options.get(CONF_HIDE_HEADER, DEFAULT_HIDE_HEADER))
    _missing, has_hue_icons = await _async_check_frontend_resources(hass, require_kiosk_mode=hide_header)
    bridge_meta = await async_fetch_hue_bridge_metadata(hass)

    builder = HueDashboardBuilder(
        hass,
        options,
        overrides,
        use_hue_icons=has_hue_icons,
        bridge_meta=bridge_meta,
    )
    config, summary = builder.build()
    domain_data = hass.data.setdefault(DOMAIN, {})
    entry_cards: dict[str, dict[str, dict[str, Any]]] = domain_data.setdefault("_entry_room_cards", {})
    entry_cards[entry.entry_id] = builder.room_cards
    merged_cards: dict[str, dict[str, Any]] = {}
    for cards_map in entry_cards.values():
        merged_cards.update(cards_map)
    domain_data["_room_cards"] = merged_cards

    entry_dirs: dict[str, list[dict[str, str]]] = domain_data.setdefault("_entry_room_dirs", {})
    entry_dirs[entry.entry_id] = builder.room_directory
    merged_dir: list[dict[str, str]] = []
    seen_dir_ids: set[str] = set()
    for dir_list in entry_dirs.values():
        for item in dir_list:
            if item["entity"] not in seen_dir_ids:
                seen_dir_ids.add(item["entity"])
                merged_dir.append(item)
    domain_data["_room_directory"] = merged_dir
    domain_data["_room_cards_ver"] = int(domain_data.get("_room_cards_ver", 0)) + 1
    summary["hue_enriched"] = {
        "room_archetypes": len(bridge_meta.room_archetypes),
        "zone_archetypes": len(bridge_meta.zone_archetypes),
        "light_archetypes": len(bridge_meta.light_archetypes),
        "scene_palettes": len(bridge_meta.scene_palettes),
        "scene_auto_dynamic": len(bridge_meta.scene_auto_dynamic),
        "scene_speeds": len(bridge_meta.scene_speeds),
        "automations": len(bridge_meta.automation_meta),
        "switch_rooms": len(bridge_meta.switch_room_map),
        "unreachable_lights": len(bridge_meta.unreachable_lights),
        "entertainment_areas": len(bridge_meta.entertainment_areas),
    }

    if url_path not in lovelace_data.dashboards:
        dashboards_collection = DashboardsCollection(hass)
        await dashboards_collection.async_load()
        existing_item = next(
            (
                item
                for item in dashboards_collection.async_items()
                if item.get(CONF_URL_PATH) == url_path
            ),
            None,
        )
        if existing_item is None:
            existing_item = await dashboards_collection.async_create_item(
                {
                    CONF_ALLOW_SINGLE_WORD: True,
                    CONF_ICON: icon,
                    CONF_TITLE: title,
                    CONF_URL_PATH: url_path,
                    CONF_SHOW_IN_SIDEBAR: True,
                    CONF_REQUIRE_ADMIN: False,
                }
            )
            _LOGGER.info("Created Lovelace dashboard /%s (%s)", url_path, title)
        lovelace_data.dashboards[url_path] = LovelaceStorage(hass, existing_item)

    frontend.async_register_built_in_panel(
        hass,
        "lovelace",
        frontend_url_path=url_path,
        require_admin=False,
        config={"mode": "storage"},
        sidebar_title=title,
        sidebar_icon=icon,
        update=True,
    )

    dashboard = lovelace_data.dashboards.get(url_path)
    if dashboard is None:
        raise RuntimeError(f"Lovelace dashboard '{url_path}' not found after creation")

    await dashboard.async_save(config)
    domain_data.setdefault("_last_sync", {})[entry.entry_id] = {
        "timestamp": dt_util.utcnow(),
        "summary": summary,
    }
    async_dispatcher_send(hass, f"{SIGNAL_DASHBOARD_SYNCED}_{entry.entry_id}")
    _LOGGER.info(
        "Synced Hue-Style Lighting Dashboard /%s: %s rooms, %s lights, %s scenes, %s switches, %s automations",
        url_path,
        summary["rooms"],
        summary["lights"],
        summary["scenes"],
        summary["switches"],
        summary["automations"],
    )
    return summary


def _register_services(hass: HomeAssistant) -> None:
    """Register hue_style_dashboard domain services if not already registered."""
    if not hass.services.has_service(DOMAIN, SERVICE_SYNC_DASHBOARD):

        async def handle_sync_dashboard(call: ServiceCall) -> ServiceResponse:
            target_url = call.data.get(ENTRY_CONF_URL_PATH)
            entries = hass.config_entries.async_entries(DOMAIN)
            results: list[dict[str, Any]] = []
            for entry in entries:
                entry_url = entry.data.get(ENTRY_CONF_URL_PATH, DEFAULT_URL_PATH)
                if target_url and entry_url != target_url:
                    continue
                results.append(await async_sync_entry(hass, entry))
            if len(results) == 1:
                return results[0]
            return {"dashboards": results}

        hass.services.async_register(
            DOMAIN,
            SERVICE_SYNC_DASHBOARD,
            handle_sync_dashboard,
            schema=SYNC_SERVICE_SCHEMA,
            supports_response=SupportsResponse.OPTIONAL,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_TOGGLE_ROOM):

        async def handle_toggle_room(call: ServiceCall) -> None:
            room_entity: str = call.data["room_entity"]
            extra_entities: list[str] = list(call.data.get("extra_entities") or [])
            await _async_toggle_entities(hass, [room_entity, *extra_entities])

        hass.services.async_register(
            DOMAIN,
            SERVICE_TOGGLE_ROOM,
            handle_toggle_room,
            schema=TOGGLE_ROOM_SCHEMA,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_TOGGLE_ALL):

        async def handle_toggle_all(call: ServiceCall) -> None:
            entities: list[str] = list(call.data["entities"])
            await _async_toggle_entities(hass, entities)

        hass.services.async_register(
            DOMAIN,
            SERVICE_TOGGLE_ALL,
            handle_toggle_all,
            schema=TOGGLE_ALL_SCHEMA,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_SET_SCENE_SPEED):

        async def handle_set_scene_speed(call: ServiceCall) -> None:
            scene_entity: str = call.data["scene_entity"]
            speed: float = float(call.data["speed"])
            target = resolve_hue_v2_resource(hass, scene_entity, resource_type="scene")
            if target is None:
                _LOGGER.warning("Cannot set scene speed: %s is not a Hue v2 scene", scene_entity)
                return
            host, api_key, _rtype, scene_uuid = target
            session = async_get_clientsession(hass, verify_ssl=False)
            url = f"https://{host}/clip/v2/resource/scene/{scene_uuid}"
            try:
                async with session.put(
                    url,
                    json={"speed": round(speed, 2)},
                    headers={"hue-application-key": api_key},
                    timeout=5,
                ) as resp:
                    if resp.status >= 300:
                        _LOGGER.warning("Hue CLIP v2 set_scene_speed failed (%s) for %s", resp.status, scene_entity)
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("Hue CLIP v2 set_scene_speed error for %s: %s", scene_entity, err)

        hass.services.async_register(
            DOMAIN,
            SERVICE_SET_SCENE_SPEED,
            handle_set_scene_speed,
            schema=SET_SCENE_SPEED_SCHEMA,
        )


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def _async_send_brightness_fast(
    hass: HomeAssistant,
    entity_id: str,
    brightness_pct: int,
    transition_ms: int,
    is_final: bool,
) -> None:
    """Send brightness directly to Hue Bridge CLIP v2, falling back to light.turn_on."""
    target = resolve_hue_v2_resource(hass, entity_id)
    if target is not None:
        host, api_key, resource_type, resource_id = target
        state = hass.states.get(entity_id)
        already_on = bool(state and state.state == "on")
        payload: dict[str, Any] = {
            "dimming": {"brightness": max(1.0, min(100.0, float(brightness_pct)))},
            "dynamics": {"duration": max(0, int(transition_ms))},
        }
        if not already_on or is_final:
            payload["on"] = {"on": True}
        url = f"https://{host}/clip/v2/resource/{resource_type}/{resource_id}"
        session = async_get_clientsession(hass, verify_ssl=False)
        try:
            async with session.put(
                url,
                json=payload,
                headers={"hue-application-key": api_key},
                timeout=3,
            ) as resp:
                if resp.status < 300:
                    return
                _LOGGER.debug("Hue CLIP v2 PUT %s returned %s", resource_id, resp.status)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Hue CLIP v2 direct PUT failed (%s); falling back to light.turn_on", err)

    await hass.services.async_call(
        "light",
        "turn_on",
        {
            "entity_id": entity_id,
            "brightness_pct": brightness_pct,
            "transition": round(transition_ms / 1000.0, 2),
        },
        blocking=False,
    )


async def _async_brightness_worker(hass: HomeAssistant, entity_id: str) -> None:
    """Single-slot latest-value-wins worker so rapid drags never build a Bridge queue."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    pending: dict[str, tuple[int, int, bool]] = domain_data.setdefault("_brightness_pending", {})
    workers: dict[str, asyncio.Task[None]] = domain_data.setdefault("_brightness_workers", {})
    try:
        while entity_id in pending:
            pct, transition_ms, is_final = pending.pop(entity_id)
            t0 = time.monotonic()
            await _async_send_brightness_fast(hass, entity_id, pct, transition_ms, is_final)
            if entity_id in pending:
                # Match Hue Bridge Zigbee grouped_light drain rate (~5/sec) so the Bridge ring buffer never replays wobbles.
                elapsed = time.monotonic() - t0
                if elapsed < 0.20:
                    await asyncio.sleep(0.20 - elapsed)
    finally:
        workers.pop(entity_id, None)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/set_brightness",
        vol.Required("entity_id"): cv.entity_id,
        vol.Required("brightness_pct"): vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
        vol.Optional("transition_ms", default=120): vol.All(vol.Coerce(int), vol.Range(min=0, max=5000)),
        vol.Optional("final", default=False): cv.boolean,
    }
)
@callback
def ws_set_brightness(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Queue latest brightness for an entity and acknowledge immediately."""
    entity_id: str = msg["entity_id"]
    domain_data = hass.data.setdefault(DOMAIN, {})
    pending: dict[str, tuple[int, int, bool]] = domain_data.setdefault("_brightness_pending", {})
    workers: dict[str, asyncio.Task[None]] = domain_data.setdefault("_brightness_workers", {})

    pending[entity_id] = (msg["brightness_pct"], msg["transition_ms"], msg["final"])
    if entity_id not in workers:
        workers[entity_id] = hass.async_create_task(_async_brightness_worker(hass, entity_id))

    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_room_card",
        vol.Required("entity_id"): cv.string,
    }
)
@callback
def ws_get_room_card(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return the generated Hue-style room card config for a room, zone, or custom room."""
    entity_id: str = msg["entity_id"]
    domain_data = hass.data.get(DOMAIN, {})
    room_cards: dict[str, dict[str, Any]] = domain_data.get("_room_cards", {})
    version = int(domain_data.get("_room_cards_ver", 0))
    card = room_cards.get(entity_id)
    if card is None:
        connection.send_result(
            msg["id"],
            {"card": None, "available": sorted(room_cards.keys()), "version": version},
        )
        return
    connection.send_result(
        msg["id"],
        {"card": card, "version": version},
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/list_rooms",
    }
)
@callback
def ws_list_rooms(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return discovered Hue rooms, zones, and custom rooms for the visual card editor."""
    domain_data = hass.data.get(DOMAIN, {})
    connection.send_result(
        msg["id"],
        {
            "rooms": domain_data.get("_room_directory", []),
            "version": int(domain_data.get("_room_cards_ver", 0)),
        },
    )


async def _async_register_frontend_module(hass: HomeAssistant) -> None:
    """Serve and register the built-in live brightness slider JS module and WS API once."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get("_frontend_registered"):
        return
    websocket_api.async_register_command(hass, ws_set_brightness)
    websocket_api.async_register_command(hass, ws_get_room_card)
    websocket_api.async_register_command(hass, ws_list_rooms)
    js_path = Path(__file__).parent / "frontend" / "hue-style-slider.js"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(SLIDER_JS_URL, str(js_path), cache_headers=False)]
    )
    frontend.add_extra_js_url(hass, f"{SLIDER_JS_URL}?v={SLIDER_JS_VERSION}")
    domain_data["_frontend_registered"] = True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Hue-Style Lighting Dashboard from a config entry."""
    await _async_register_frontend_module(hass)
    _register_services(hass)

    options = {**entry.data, **entry.options}
    auto_sync: bool = bool(options.get(CONF_AUTO_SYNC, DEFAULT_AUTO_SYNC))

    unsubs: list[CALLBACK_TYPE] = []
    debounce_cancel: CALLBACK_TYPE | None = None

    @callback
    def _schedule_sync(_event: Event | None = None) -> None:
        nonlocal debounce_cancel
        if debounce_cancel is not None:
            debounce_cancel()
            debounce_cancel = None

        @callback
        def _run_sync(_now: Any) -> None:
            nonlocal debounce_cancel
            debounce_cancel = None
            hass.async_create_task(_safe_sync())

        debounce_cancel = async_call_later(hass, SYNC_DEBOUNCE_SECONDS, _run_sync)

    async def _safe_sync() -> None:
        try:
            await async_sync_entry(hass, entry)
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Failed to sync Hue-Style Lighting Dashboard")

    if auto_sync:
        unsubs.append(hass.bus.async_listen(dr.EVENT_DEVICE_REGISTRY_UPDATED, _schedule_sync))
        unsubs.append(hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, _schedule_sync))
        unsubs.append(hass.bus.async_listen(ar.EVENT_AREA_REGISTRY_UPDATED, _schedule_sync))

    unsubs.append(entry.add_update_listener(_async_options_updated))

    def _cleanup() -> None:
        nonlocal debounce_cancel
        if debounce_cancel is not None:
            debounce_cancel()
            debounce_cancel = None
        for unsub in unsubs:
            unsub()
        unsubs.clear()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = _cleanup

    if hass.state is CoreState.running:
        await _safe_sync()
    else:

        @callback
        def _on_started(_event: Event) -> None:
            hass.async_create_task(_safe_sync())

        unsubs.append(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _on_started))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a Hue-Style Lighting Dashboard config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    entries_data = hass.data.get(DOMAIN, {})
    cleanup = entries_data.pop(entry.entry_id, None)
    if cleanup is not None:
        cleanup()

    entries_data.get("_entry_room_cards", {}).pop(entry.entry_id, None)
    entries_data.get("_entry_room_dirs", {}).pop(entry.entry_id, None)
    entries_data.get("_last_sync", {}).pop(entry.entry_id, None)

    if not any(not k.startswith("_") for k in entries_data):
        workers: dict[str, asyncio.Task[None]] = entries_data.pop("_brightness_workers", {})
        for task in workers.values():
            task.cancel()
        entries_data.pop("_brightness_pending", None)
        entries_data.pop("_room_cards", None)
        entries_data.pop("_room_directory", None)
        entries_data.pop("_room_cards_ver", None)
        entries_data.pop("_entry_room_cards", None)
        entries_data.pop("_entry_room_dirs", None)
        entries_data.pop("_last_sync", None)
        for service in (
            SERVICE_SYNC_DASHBOARD,
            SERVICE_TOGGLE_ROOM,
            SERVICE_TOGGLE_ALL,
            SERVICE_SET_SCENE_SPEED,
        ):
            if hass.services.has_service(DOMAIN, service):
                hass.services.async_remove(DOMAIN, service)

    return unload_ok
