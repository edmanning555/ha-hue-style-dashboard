"""Read-only Hue Bridge CLIP v2 metadata enrichment for Hue-Style Lighting Dashboard."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession

_LOGGER = logging.getLogger(__name__)

_DAY_ABBR = {
    "monday": "Mo",
    "tuesday": "Tu",
    "wednesday": "We",
    "thursday": "Th",
    "friday": "Fr",
    "saturday": "Sa",
    "sunday": "Su",
}
_WEEKDAYS = {"monday", "tuesday", "wednesday", "thursday", "friday"}
_WEEKENDS = {"saturday", "sunday"}


@dataclass
class HueBridgeMetadata:
    """Enriched metadata fetched directly from local Hue Bridge(s) via CLIP v2."""

    room_archetypes: dict[str, str] = field(default_factory=dict)
    zone_archetypes: dict[str, str] = field(default_factory=dict)
    light_archetypes: dict[str, str] = field(default_factory=dict)
    scene_palettes: dict[str, str] = field(default_factory=dict)
    scene_auto_dynamic: dict[str, bool] = field(default_factory=dict)
    scene_speeds: dict[str, float] = field(default_factory=dict)
    automation_meta: dict[str, dict[str, Any]] = field(default_factory=dict)
    switch_room_map: dict[str, str] = field(default_factory=dict)
    unreachable_lights: set[str] = field(default_factory=set)
    entertainment_areas: list[dict[str, Any]] = field(default_factory=list)


def _xy_to_rgb(x: float, y: float) -> tuple[int, int, int]:
    """Convert CIE 1931 xy chromaticity to vivid sRGB for scene swatches."""
    if y <= 0:
        return (255, 180, 90)
    z = 1.0 - x - y
    y_val = 1.0
    x_val = (y_val / y) * x
    z_val = (y_val / y) * z
    r = x_val * 1.656492 - y_val * 0.354851 - z_val * 0.255038
    g = -x_val * 0.707196 + y_val * 1.655397 + z_val * 0.036152
    b = x_val * 0.051713 - y_val * 0.121364 + z_val * 1.011530
    r, g, b = max(0.0, r), max(0.0, g), max(0.0, b)
    max_c = max(r, g, b)
    if max_c > 0:
        r, g, b = r / max_c, g / max_c, b / max_c

    def _gamma(u: float) -> int:
        v = 12.92 * u if u <= 0.0031308 else (1.055 * (u ** (1.0 / 2.4)) - 0.055)
        return max(0, min(255, round(v * 255)))

    return (_gamma(r), _gamma(g), _gamma(b))


def _mirek_to_rgb(mirek: float) -> tuple[int, int, int]:
    """Convert Hue mirek colour temperature to luminous sRGB matching Hue-style scene discs."""
    m = max(153.0, min(500.0, float(mirek)))
    # Key stops ordered by mirek (cool -> neutral -> warm) calibrated for bright swatch discs
    stops = [
        (153.0, (118, 212, 236)),  # Energise (~6500K sky cyan)
        (224.0, (158, 232, 250)),  # Concentrate (~4460K icy blue)
        (289.0, (255, 245, 212)),  # High Light / Shower (~3460K soft cream)
        (346.0, (255, 224, 128)),  # Read (~2890K warm butter yellow)
        (447.0, (255, 192, 36)),   # Relax (~2240K sunny golden amber)
        (500.0, (255, 120, 12)),   # Rest / Low Light (~2000K vivid orange)
    ]
    lo, hi = stops[0], stops[-1]
    for i in range(len(stops) - 1):
        if stops[i][0] <= m <= stops[i + 1][0]:
            lo, hi = stops[i], stops[i + 1]
            break
    t = 0.0 if hi[0] == lo[0] else (m - lo[0]) / (hi[0] - lo[0])
    return (
        round(lo[1][0] + (hi[1][0] - lo[1][0]) * t),
        round(lo[1][1] + (hi[1][1] - lo[1][1]) * t),
        round(lo[1][2] + (hi[1][2] - lo[1][2]) * t),
    )


def _scene_colors_to_gradient(
    colors: list[tuple[int, int, int]],
    is_ultra_dim_warm: bool = False,
) -> str | None:
    """Turn 1..N extracted Hue scene RGB colours into a luminous flat/soft-lit CSS swatch disc."""
    deduped: list[tuple[int, int, int]] = []
    for c in colors:
        if not any(
            ((c[0] - e[0]) ** 2 + (c[1] - e[1]) ** 2 + (c[2] - e[2]) ** 2) ** 0.5 < 24
            for e in deduped
        ):
            deduped.append(c)
        if len(deduped) >= 4:
            break
    if not deduped:
        return None
    if len(deduped) == 1:
        r, g, b = deduped[0]
        if is_ultra_dim_warm:
            # Ultra-dim warm scenes (e.g. Nightlight at ~2% brightness) get a deep red-orange glow
            return "linear-gradient(135deg, #d83b0a 0%, #8e1c04 100%)"
        # Clean luminous disc with a subtle natural highlight (no heavy dark 3D sphere shading)
        hi = (
            min(255, round(r + (255 - r) * 0.14)),
            min(255, round(g + (255 - g) * 0.14)),
            min(255, round(b + (255 - b) * 0.14)),
        )
        lo = (
            max(0, round(r * 0.90)),
            max(0, round(g * 0.88)),
            max(0, round(b * 0.88)),
        )
        return f"linear-gradient(145deg, rgb({hi[0]},{hi[1]},{hi[2]}) 0%, rgb({lo[0]},{lo[1]},{lo[2]}) 100%)"
    if len(deduped) == 2:
        c1, c2 = deduped[0], deduped[1]
        return f"linear-gradient(135deg in oklab, rgb({c1[0]},{c1[1]},{c1[2]}) 0%, rgb({c2[0]},{c2[1]},{c2[2]}) 100%)"
    stops = ", ".join(
        f"rgb({c[0]},{c[1]},{c[2]}) {round(i * 100 / (len(deduped) - 1))}%"
        for i, c in enumerate(deduped)
    )
    return f"linear-gradient(135deg in oklab, {stops})"


def _format_days(days: list[str] | None) -> str:
    if not days:
        return ""
    lower = [d.lower() for d in days]
    day_set = set(lower)
    if len(day_set) == 7:
        return "Every day"
    if day_set == _WEEKDAYS:
        return "Weekdays"
    if day_set == _WEEKENDS:
        return "Weekends"
    return ", ".join(_DAY_ABBR.get(d, d[:2].title()) for d in lower)


def _extract_seconds(val: Any) -> int | None:
    """Extract duration in seconds from either a CLIP v2 dict ({'seconds': N}) or a number."""
    if isinstance(val, dict):
        if "seconds" in val:
            return int(val["seconds"])
        if "minutes" in val:
            return int(val["minutes"]) * 60
        return None
    if isinstance(val, (int, float)):
        return int(val)
    return None


def _format_time_point(tp: dict[str, Any] | None) -> str:
    """Format a CLIP v2 time_point dict into a Hue-app-style string."""
    if not tp:
        return ""
    tp_type = tp.get("type")
    if tp_type == "time":
        t = tp.get("time") or {}
        if "hour" in t and "minute" in t:
            return f"{int(t['hour']):02d}:{int(t['minute']):02d}"
    elif tp_type in ("sunset", "sunrise"):
        offset = (tp.get("offset") or {}).get("minutes")
        if offset is not None and int(offset) != 0:
            mins = abs(int(offset))
            rel = "before" if int(offset) < 0 else "after"
            return f"{mins} min {rel} {tp_type}"
        return tp_type.title()
    return ""


def _parse_behavior_automation(
    item: dict[str, Any],
    room_uuid_to_entity: dict[str, str],
) -> dict[str, Any]:
    """Extract display title, 1–2 line subtitle, icon, and room entity from a CLIP v2 behavior_instance."""
    raw_name = (item.get("metadata") or {}).get("name") or "Hue Routine"
    cfg = item.get("configuration") or {}

    # Target room
    room_eid: str | None = None
    for where in cfg.get("where") or []:
        grp = where.get("group") or {}
        if grp.get("rid") in room_uuid_to_entity:
            room_eid = room_uuid_to_entity[grp["rid"]]
            break

    title = raw_name
    sub_lines: list[str] = []
    icon: str | None = None

    # 1. Go to sleep (fade_out_duration)
    if (fade_out := _extract_seconds(cfg.get("fade_out_duration"))):
        mins = max(1, round(fade_out / 60))
        if f"{mins} min" not in title.lower():
            title = f"{mins} min • {title}"
        end_state = cfg.get("end_state")
        if end_state == "nightlight":
            sub_lines.append("Fade to nightlight")
        elif end_state == "turn_off":
            sub_lines.append("Fade to off")
        icon = "mdi:sleep"

    # 2. Wake up (fade_in_duration + when)
    elif _extract_seconds(cfg.get("fade_in_duration")):
        when = cfg.get("when") or {}
        t_str = _format_time_point(when.get("time_point"))
        if t_str and t_str not in title:
            title = f"{t_str} • {title}"
        days_str = _format_days(when.get("recurrence_days"))
        if days_str:
            sub_lines.append(days_str)
        icon = "mdi:weather-sunset-up"

    # 3. Custom time / sunset / sunrise routines (when_extended)
    elif "when_extended" in cfg:
        wx = cfg.get("when_extended") or {}
        start_str = _format_time_point((wx.get("start_at") or {}).get("time_point"))
        end_str = _format_time_point((wx.get("end_at") or {}).get("time_point"))
        days_str = _format_days(wx.get("recurrence_days"))
        if start_str and end_str:
            sub_lines.append(f"{start_str}–{end_str}")
        elif start_str:
            sub_lines.append(start_str)
        if days_str:
            sub_lines.append(days_str)
        start_type = ((wx.get("start_at") or {}).get("time_point") or {}).get("type")
        if start_type == "sunset":
            icon = "mdi:weather-sunset"
        elif start_type == "sunrise":
            icon = "mdi:weather-sunrise"
        else:
            icon = "mdi:clock-outline"

    # 4. Timers (duration)
    elif (dur := _extract_seconds(cfg.get("duration"))):
        mm, ss = divmod(dur, 60)
        hhmm = f"{mm:02d}:{ss:02d}"
        if hhmm not in title:
            title = f"{hhmm} • {title}"
        sub_lines.append("Timer")
        icon = "mdi:bell-ring-outline"

    # 5. Mimic presence / Away simulation
    elif "mode" in cfg:
        mode = str(cfg.get("mode") or "").replace("_", " ").title()
        sub_lines.append(mode or "Away simulation")
        icon = "mdi:home-account"

    # 6. Generic when fallback
    elif "when" in cfg:
        when = cfg.get("when") or {}
        t_str = _format_time_point(when.get("time_point"))
        if t_str and t_str not in title:
            title = f"{t_str} • {title}"
        days_str = _format_days(when.get("recurrence_days"))
        if days_str:
            sub_lines.append(days_str)
        icon = "mdi:clock-outline"

    subtitle = "\n".join(sub_lines) if sub_lines else "Hue Bridge routine"
    return {
        "title": title,
        "subtitle": subtitle,
        "icon": icon,
        "room": room_eid,
    }


async def async_discover_hue_bridge_host(hass: HomeAssistant, timeout_s: float = 1.5) -> str | None:
    """Discover a local Hue Bridge IPv4 address via zeroconf (_hue._tcp.local.)."""
    try:
        from homeassistant.components import zeroconf
        from zeroconf import ServiceStateChange
        from zeroconf.asyncio import AsyncServiceBrowser, AsyncServiceInfo
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Zeroconf unavailable for Hue Bridge discovery: %s", err)
        return None

    found: asyncio.Future[str] = hass.loop.create_future()

    async def _resolve_service(zc_inst: Any, service_type: str, name: str) -> None:
        if found.done():
            return
        info = AsyncServiceInfo(service_type, name)
        if await info.async_request(zc_inst, 1500):
            addrs = info.parsed_scoped_addresses()
            ipv4 = next((a for a in addrs if "." in a), None)
            if ipv4 and not found.done():
                found.set_result(ipv4)

    def _on_state_change(zeroconf_inst: Any, service_type: str, name: str, state_change: Any) -> None:
        if state_change is ServiceStateChange.Added and not found.done():
            hass.async_create_task(_resolve_service(zeroconf_inst, service_type, name))

    try:
        aiozc = await zeroconf.async_get_async_instance(hass)
        browser = AsyncServiceBrowser(aiozc.zeroconf, ["_hue._tcp.local."], handlers=[_on_state_change])
        try:
            return await asyncio.wait_for(found, timeout=timeout_s)
        except TimeoutError:
            return None
        finally:
            await browser.async_cancel()
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Hue Bridge mDNS discovery skipped: %s", err)
        return None


async def async_pair_hue_bridge(hass: HomeAssistant, host: str) -> tuple[str | None, str | None]:
    """Pair with a local Hue Bridge using its physical link button and return (api_key, error_key)."""
    clean_host = host.strip().removeprefix("https://").removeprefix("http://").rstrip("/")
    if not clean_host:
        return None, "invalid_bridge_host"
    session = async_get_clientsession(hass, verify_ssl=False)
    url = f"https://{clean_host}/api"
    try:
        async with session.post(
            url,
            json={"devicetype": "hue_style_dashboard#homeassistant"},
            timeout=8,
        ) as resp:
            if resp.status >= 400:
                return None, "cannot_connect_bridge"
            body = await resp.json()
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Hue Bridge pairing error for %s: %s", clean_host, err)
        return None, "cannot_connect_bridge"

    if isinstance(body, list) and body:
        item = body[0]
        if isinstance(item, dict):
            if "success" in item and isinstance(item["success"], dict):
                username = item["success"].get("username")
                if username:
                    return str(username), None
            if "error" in item and isinstance(item["error"], dict):
                if item["error"].get("type") == 101:
                    return None, "link_button_not_pressed"
                return None, "bridge_pairing_failed"
    return None, "bridge_pairing_failed"


async def _fetch_json(session: Any, url: str, api_key: str) -> list[dict[str, Any]]:
    try:
        async with session.get(url, headers={"hue-application-key": api_key}, timeout=5) as resp:
            if resp.status >= 300:
                return []
            body = await resp.json()
            return list(body.get("data") or [])
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Hue CLIP v2 GET %s skipped: %s", url, err)
        return []


async def async_fetch_hue_bridge_metadata(
    hass: HomeAssistant,
    bridge_host: str | None = None,
    bridge_api_key: str | None = None,
) -> HueBridgeMetadata:
    """Fetch read-only CLIP v2 metadata using this integration's own paired Bridge key."""
    meta = HueBridgeMetadata()
    host = (bridge_host or "").strip().removeprefix("https://").removeprefix("http://").rstrip("/")
    api_key = (bridge_api_key or "").strip()
    if not host or not api_key:
        return meta

    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)

    # Index Hue entity unique_ids -> HA entity_id (no credentials read from hue integration).
    ent_map: dict[tuple[str, str], str] = {}
    for entry in ent_reg.entities.values():
        if entry.platform == "hue" and entry.unique_id:
            ent_map[(entry.domain, entry.unique_id)] = entry.entity_id

    if not ent_map:
        return meta

    # Index Hue device UUID -> HA device display name (for switch_room_map)
    hue_dev_uuid_to_name: dict[str, str] = {}
    for item in dev_reg.devices:
        device = dev_reg.devices[item] if isinstance(item, str) else item
        dev_name = device.name_by_user or device.name
        if not dev_name:
            continue
        for domain, ident in device.identifiers:
            if domain == "hue":
                hue_dev_uuid_to_name[ident] = dev_name

    session = async_get_clientsession(hass, verify_ssl=False)

    for _single in (True,):
        base = f"https://{host}/clip/v2/resource"
        (
            rooms_data,
            zones_data,
            lights_data,
            scenes_data,
            smart_scenes_data,
            behaviors_data,
            zigbee_data,
            entertainment_data,
        ) = await asyncio.gather(
            _fetch_json(session, f"{base}/room", api_key),
            _fetch_json(session, f"{base}/zone", api_key),
            _fetch_json(session, f"{base}/light", api_key),
            _fetch_json(session, f"{base}/scene", api_key),
            _fetch_json(session, f"{base}/smart_scene", api_key),
            _fetch_json(session, f"{base}/behavior_instance", api_key),
            _fetch_json(session, f"{base}/zigbee_connectivity", api_key),
            _fetch_json(session, f"{base}/entertainment_configuration", api_key),
        )

        # 1. Room & Zone archetypes + UUID -> HA light entity
        room_uuid_to_entity: dict[str, str] = {}
        for r in rooms_data:
            room_uuid = r.get("id")
            archetype = (r.get("metadata") or {}).get("archetype")
            grouped_rid = next(
                (s.get("rid") for s in (r.get("services") or []) if s.get("rtype") == "grouped_light"),
                None,
            )
            if not grouped_rid:
                continue
            room_eid = ent_map.get(("light", grouped_rid))
            if not room_eid:
                continue
            if room_uuid:
                room_uuid_to_entity[room_uuid] = room_eid
            if archetype:
                meta.room_archetypes[room_eid] = archetype

        for z in zones_data:
            zone_uuid = z.get("id")
            archetype = (z.get("metadata") or {}).get("archetype")
            grouped_rid = next(
                (s.get("rid") for s in (z.get("services") or []) if s.get("rtype") == "grouped_light"),
                None,
            )
            if not grouped_rid:
                continue
            zone_eid = ent_map.get(("light", grouped_rid))
            if not zone_eid:
                continue
            if zone_uuid:
                room_uuid_to_entity[zone_uuid] = zone_eid
            if archetype:
                meta.zone_archetypes[zone_eid] = archetype

        # 2. Light fixture archetypes + device -> light mapping for zigbee_connectivity
        unreachable_dev_ids: set[str] = {
            (z.get("owner") or {}).get("rid")
            for z in zigbee_data
            if z.get("status") not in ("connected", None) and (z.get("owner") or {}).get("rid")
        }
        for lt in lights_data:
            lt_id = lt.get("id")
            archetype = (lt.get("metadata") or {}).get("archetype")
            owner_rid = (lt.get("owner") or {}).get("rid")
            lt_eid = ent_map.get(("light", lt_id)) if lt_id else None
            if lt_eid and archetype:
                meta.light_archetypes[lt_eid] = archetype
            if lt_eid and owner_rid in unreachable_dev_ids:
                meta.unreachable_lights.add(lt_eid)

        # 3. Scene palettes, auto_dynamic, and speed (indexed by scene UUID too for smart_scene lookup)
        scene_uuid_to_colors: dict[str, list[tuple[int, int, int]]] = {}
        for sc in scenes_data:
            sc_id = sc.get("id")
            sc_eid = ent_map.get(("scene", sc_id)) if sc_id else None
            sc_name = ((sc.get("metadata") or {}).get("name") or "").strip().lower()
            colors: list[tuple[int, int, int]] = []
            pal = sc.get("palette") or {}
            # Prefer real XY colour palette if present (for colourful Gallery/custom scenes)
            xy_colors: list[tuple[int, int, int]] = []
            for col in pal.get("color") or []:
                xy = (col.get("color") or {}).get("xy")
                if xy and "x" in xy and "y" in xy:
                    xy_colors.append(_xy_to_rgb(float(xy["x"]), float(xy["y"])))
            # Also gather ALL colour temperatures across both palette AND actions (so multi-CT scenes like Ambience keep every stop)
            action_xys: list[tuple[int, int, int]] = []
            action_mireks: list[float] = []
            action_brs: list[float] = []
            for act in sc.get("actions") or []:
                a = act.get("action") or {}
                br = (a.get("dimming") or {}).get("brightness")
                if isinstance(br, (int, float)):
                    action_brs.append(float(br))
                xy = (a.get("color") or {}).get("xy")
                if xy and "x" in xy and "y" in xy:
                    action_xys.append(_xy_to_rgb(float(xy["x"]), float(xy["y"])))
                mirek = (a.get("color_temperature") or {}).get("mirek")
                if mirek:
                    action_mireks.append(float(mirek))

            pal_mireks = [
                float(ct["color_temperature"]["mirek"])
                for ct in (pal.get("color_temperature") or [])
                if (ct.get("color_temperature") or {}).get("mirek")
            ]

            all_mireks = sorted({round(m) for m in [*pal_mireks, *action_mireks]}, reverse=True)
            is_ct_only = len(action_xys) == 0 and len(all_mireks) > 0
            if is_ct_only:
                colors = [_mirek_to_rgb(m) for m in all_mireks]
            elif xy_colors:
                colors = xy_colors
            elif action_xys:
                colors = action_xys
            elif all_mireks:
                colors = [_mirek_to_rgb(m) for m in all_mireks]

            avg_br = (sum(action_brs) / len(action_brs)) if action_brs else None
            is_ultra_dim_warm = (
                is_ct_only
                and all_mireks[0] >= 480
                and avg_br is not None
                and avg_br <= 10.0
                and sc_name != "low light"
            )

            if sc_id and colors:
                scene_uuid_to_colors[sc_id] = colors
            if not sc_eid:
                continue
            if sc.get("auto_dynamic") is True:
                meta.scene_auto_dynamic[sc_eid] = True
            if isinstance(sc.get("speed"), (int, float)):
                meta.scene_speeds[sc_eid] = float(sc["speed"])
            grad = _scene_colors_to_gradient(colors, is_ultra_dim_warm=is_ultra_dim_warm)
            if grad:
                meta.scene_palettes[sc_eid] = grad

        # 3b. Smart Scenes (e.g. Natural light) — derive palette from active or daily timeslot scenes
        for ssc in smart_scenes_data:
            ssc_id = ssc.get("id")
            ssc_eid = ent_map.get(("scene", ssc_id)) if ssc_id else None
            if not ssc_eid:
                continue
            slot_colors: list[tuple[int, int, int]] = []
            active_idx = (ssc.get("active_timeslot") or {}).get("timeslot_id")
            week_slots = ssc.get("week_timeslots") or []
            if week_slots:
                slots = week_slots[0].get("timeslots") or []
                if isinstance(active_idx, int) and 0 <= active_idx < len(slots):
                    target_rid = (slots[active_idx].get("target") or {}).get("rid")
                    if target_rid in scene_uuid_to_colors:
                        slot_colors.extend(scene_uuid_to_colors[target_rid])
                if not slot_colors:
                    for slot in slots:
                        target_rid = (slot.get("target") or {}).get("rid")
                        if target_rid in scene_uuid_to_colors:
                            slot_colors.append(scene_uuid_to_colors[target_rid][0])
            grad = _scene_colors_to_gradient(slot_colors)
            if grad:
                meta.scene_palettes[ssc_eid] = grad

        # 6. Entertainment / Sync Areas
        for ent_cfg in entertainment_data:
            meta.entertainment_areas.append(
                {
                    "id": ent_cfg.get("id"),
                    "name": (ent_cfg.get("metadata") or {}).get("name") or "Hue Sync",
                    "status": ent_cfg.get("status") or "inactive",
                    "type": ent_cfg.get("configuration_type") or "screen",
                }
            )

        # 4 & 5. Automations + Switch -> Room mapping from behavior_instance
        for bh in behaviors_data:
            bh_id = bh.get("id")
            cfg = bh.get("configuration") or {}

            # Automation routine entity (switch.automation_*)
            sw_eid = ent_map.get(("switch", bh_id)) if bh_id else None
            if sw_eid:
                meta.automation_meta[sw_eid] = _parse_behavior_automation(bh, room_uuid_to_entity)

            # Switch / dimmer / button -> target room mapping (supports device & source, button1..4 & buttons dict)
            dev_ref = cfg.get("device") or cfg.get("source") or {}
            if dev_ref.get("rtype") == "device" and dev_ref.get("rid") in hue_dev_uuid_to_name:
                dev_name = hue_dev_uuid_to_name[dev_ref["rid"]]
                if dev_name not in meta.switch_room_map:
                    candidate_wheres: list[dict[str, Any]] = list(cfg.get("where") or [])
                    for bkey in ("button1", "button2", "button3", "button4", "rotary"):
                        bval = cfg.get(bkey)
                        if isinstance(bval, dict):
                            candidate_wheres.extend(bval.get("where") or [])
                    if isinstance(cfg.get("buttons"), dict):
                        for bval in cfg["buttons"].values():
                            if isinstance(bval, dict):
                                candidate_wheres.extend(bval.get("where") or [])
                    for where in candidate_wheres:
                        grp = where.get("group") or {}
                        if grp.get("rid") in room_uuid_to_entity:
                            meta.switch_room_map[dev_name] = room_uuid_to_entity[grp["rid"]]
                            break

    return meta
