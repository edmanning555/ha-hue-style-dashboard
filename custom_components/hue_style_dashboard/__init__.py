"""Hue-Style Lighting Dashboard integration for Home Assistant."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import voluptuous as vol
import yaml

from homeassistant.components import frontend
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
from homeassistant.helpers.event import async_call_later

from .const import (
    CONF_AUTO_SYNC,
    CONF_ICON as ENTRY_CONF_ICON,
    CONF_OVERRIDES_PATH,
    CONF_TITLE as ENTRY_CONF_TITLE,
    CONF_URL_PATH as ENTRY_CONF_URL_PATH,
    DEFAULT_AUTO_SYNC,
    DEFAULT_ICON,
    DEFAULT_TITLE,
    DEFAULT_URL_PATH,
    DOMAIN,
    HUE_ICONS_RESOURCE_KEY,
    REQUIRED_RESOURCES,
    SERVICE_SYNC_DASHBOARD,
    SERVICE_TOGGLE_ALL,
    SERVICE_TOGGLE_ROOM,
    SLIDER_JS_URL,
    SLIDER_JS_VERSION,
    SYNC_DEBOUNCE_SECONDS,
)
from .dashboard import HueDashboardBuilder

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


async def _async_check_frontend_resources(hass: HomeAssistant) -> tuple[list[str], bool]:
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
        label for key, label in REQUIRED_RESOURCES.items()
        if key.lower() not in urls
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
        if domain in ("light", "switch"):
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

    _missing, has_hue_icons = await _async_check_frontend_resources(hass)

    builder = HueDashboardBuilder(hass, options, overrides, use_hue_icons=has_hue_icons)
    config, summary = builder.build()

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


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def _async_register_frontend_module(hass: HomeAssistant) -> None:
    """Serve and register the built-in live brightness slider JS module once."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get("_frontend_registered"):
        return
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

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a Hue-Style Lighting Dashboard config entry."""
    entries_data = hass.data.get(DOMAIN, {})
    cleanup = entries_data.pop(entry.entry_id, None)
    if cleanup is not None:
        cleanup()

    if not any(k != "_frontend_registered" for k in entries_data):
        for service in (SERVICE_SYNC_DASHBOARD, SERVICE_TOGGLE_ROOM, SERVICE_TOGGLE_ALL):
            if hass.services.has_service(DOMAIN, service):
                hass.services.async_remove(DOMAIN, service)

    return True
