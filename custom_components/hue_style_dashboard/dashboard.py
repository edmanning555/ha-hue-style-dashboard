"""Native Home Assistant discovery and Lovelace dashboard builder for Hue-Style Lighting Dashboard."""

from __future__ import annotations

from collections import defaultdict
import html
import json
import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
)

from .const import (
    CONF_AUTO_INCLUDE_AREA_LIGHTS,
    CONF_AUTO_INCLUDE_AREA_SENSORS,
    CONF_BODY_FONT,
    CONF_CUSTOM_ROOMS,
    CONF_ENTITY_CUSTOMIZATIONS,
    CONF_EXCLUDED_ENTITIES,
    CONF_HIDE_HEADER,
    CONF_HOME_EXTRA_ENTITIES,
    CONF_ROOM_CUSTOMIZATIONS,
    CONF_ROOM_EXTRA_SENSORS,
    CONF_ROOM_EXTRAS,
    CONF_ROOM_TOP_SPACER_PX,
    CONF_SHOW_ZONES,
    CONF_STATUS_BAR_MIN_PX,
    CONF_TITLE,
    CONF_URL_PATH,
    CONF_WORDMARK_FONT,
    DEFAULT_AUTO_INCLUDE_AREA_LIGHTS,
    DEFAULT_AUTO_INCLUDE_AREA_SENSORS,
    DEFAULT_BODY_FONT,
    DEFAULT_HIDE_HEADER,
    DEFAULT_ROOM_TOP_SPACER_PX,
    DEFAULT_SHOW_ZONES,
    DEFAULT_STATUS_BAR_MIN_PX,
    DEFAULT_TITLE,
    DEFAULT_URL_PATH,
    DEFAULT_WORDMARK_FONT,
    DOMAIN,
    SERVICE_TOGGLE_ALL,
    SERVICE_TOGGLE_ROOM,
)
from .hue_bridge import HueBridgeMetadata
from .palettes import (
    DEFAULT_SCENE_STYLE,
    HUE_BORDER_JS,
    HUE_COLOR_HELPERS_JS,
    HUE_FADE_CARD_MOD,
    HUE_GRADIENT_JS,
    HUE_ON_OPACITY_JS,
    HUE_SHADOW_JS,
    HUE_SCENE_ICONS,
    LIGHT_FG_JS,
    LIGHT_SUB_FG_JS,
    SCENE_STYLES,
    guess_automation_icon,
    guess_light_icon,
    guess_room_icon,
    guess_switch_icon,
    icon_for_light_archetype,
    icon_for_room_archetype,
    make_hue_gradient_js,
    make_room_fg_js,
    make_room_on_js,
    slugify,
)


class HueDashboardBuilder:
    """Discovers Hue entities from Home Assistant and builds the Lovelace config."""

    def __init__(
        self,
        hass: HomeAssistant,
        options: dict[str, Any],
        overrides: dict[str, Any] | None = None,
        use_hue_icons: bool = True,
        bridge_meta: HueBridgeMetadata | None = None,
    ) -> None:
        self.hass = hass
        self.use_hue_icons = use_hue_icons
        self.bridge_meta: HueBridgeMetadata = bridge_meta or HueBridgeMetadata()
        self.scene_palettes: dict[str, str] = self.bridge_meta.scene_palettes
        cfg = overrides or {}
        dash_cfg = cfg.get("dashboard") or {}

        self.url_path: str = options.get(CONF_URL_PATH) or dash_cfg.get("url_path") or DEFAULT_URL_PATH
        self.room_cards: dict[str, dict[str, Any]] = {}
        self.room_directory: list[dict[str, str]] = []
        self._room_extra_toggle_map: dict[str, list[str]] = {}
        self.title: str = options.get(CONF_TITLE) or dash_cfg.get("title") or DEFAULT_TITLE
        self.hide_header: bool = bool(options.get(CONF_HIDE_HEADER, dash_cfg.get("hide_header", DEFAULT_HIDE_HEADER)))
        self.show_zones: bool = bool(options.get(CONF_SHOW_ZONES, dash_cfg.get("show_zones", DEFAULT_SHOW_ZONES)))
        self.auto_include_area_lights: bool = bool(
            options.get(
                CONF_AUTO_INCLUDE_AREA_LIGHTS,
                dash_cfg.get("auto_include_area_lights", DEFAULT_AUTO_INCLUDE_AREA_LIGHTS),
            )
        )
        self.auto_include_area_sensors: bool = bool(
            options.get(
                CONF_AUTO_INCLUDE_AREA_SENSORS,
                dash_cfg.get("auto_include_area_sensors", DEFAULT_AUTO_INCLUDE_AREA_SENSORS),
            )
        )
        self.ui_room_extras: dict[str, list[str]] = {
            k: list(v)
            for k, v in (options.get(CONF_ROOM_EXTRAS) or {}).items()
            if isinstance(v, (list, tuple))
        }
        self.ui_room_extra_sensors: dict[str, list[str]] = {
            k: list(v)
            for k, v in (options.get(CONF_ROOM_EXTRA_SENSORS) or {}).items()
            if isinstance(v, (list, tuple))
        }
        self.ui_home_extra_entities: list[str] = list(options.get(CONF_HOME_EXTRA_ENTITIES) or [])
        self.excluded_entities: set[str] = set(options.get(CONF_EXCLUDED_ENTITIES) or [])
        self.room_customizations: dict[str, dict[str, Any]] = {
            k: dict(v)
            for k, v in (options.get(CONF_ROOM_CUSTOMIZATIONS) or {}).items()
            if isinstance(v, dict)
        }
        self.entity_customizations: dict[str, dict[str, Any]] = {
            k: dict(v)
            for k, v in (options.get(CONF_ENTITY_CUSTOMIZATIONS) or {}).items()
            if isinstance(v, dict)
        }
        self.custom_rooms: dict[str, dict[str, Any]] = {
            k: dict(v)
            for k, v in (options.get(CONF_CUSTOM_ROOMS) or {}).items()
            if isinstance(v, dict)
        }
        self.status_bar_min_px: int = int(options.get(CONF_STATUS_BAR_MIN_PX, dash_cfg.get("status_bar_min_px", DEFAULT_STATUS_BAR_MIN_PX)))
        self.room_top_spacer_px: int = int(options.get(CONF_ROOM_TOP_SPACER_PX, dash_cfg.get("room_top_spacer_px", DEFAULT_ROOM_TOP_SPACER_PX)))
        self.wordmark_font: str = options.get(CONF_WORDMARK_FONT) or dash_cfg.get("wordmark_font") or DEFAULT_WORDMARK_FONT
        self.body_font: str = options.get(CONF_BODY_FONT) or dash_cfg.get("body_font") or DEFAULT_BODY_FONT

        self.room_order: list[str] = list(cfg.get("room_order") or [])
        self.room_overrides: dict[str, dict[str, Any]] = dict(cfg.get("room_overrides") or {})
        self.light_overrides: dict[str, tuple[str | None, str | None]] = {
            eid: (v.get("name"), v.get("icon")) if isinstance(v, dict) else tuple(v)
            for eid, v in (cfg.get("light_overrides") or {}).items()
        }
        self.extra_room_lights: dict[str, list[tuple[str, str, str]]] = {
            room_eid: [
                (item["entity"], item["name"], item.get("icon", "mdi:lightbulb-outline"))
                if isinstance(item, dict)
                else tuple(item)
                for item in items
            ]
            for room_eid, items in (cfg.get("extra_room_lights") or {}).items()
        }
        self.switch_room_overrides: dict[str, str] = dict(cfg.get("switch_room_overrides") or {})
        self.switch_tab_order: list[str] = list(cfg.get("switch_tab_order") or [])
        self.automation_overrides: dict[str, tuple[str, str, str, str | None, int]] = {
            eid: (
                v["title"],
                v.get("subtitle", "Hue Bridge routine"),
                v.get("icon", "mdi:clock-outline"),
                v.get("room"),
                int(v.get("order", 999)),
            )
            if isinstance(v, dict)
            else tuple(v)
            for eid, v in (cfg.get("automation_overrides") or {}).items()
        }
        self.toggle_overrides: dict[str, tuple[list[str], str | None]] = {
            room_eid: (list(v.get("extra_entities") or []), v.get("script"))
            if isinstance(v, dict)
            else tuple(v)
            for room_eid, v in (cfg.get("toggle_overrides") or {}).items()
        }
        home_toggle = cfg.get("home_toggle") or {}
        self.home_extra_toggle_entities: list[str] = list(
            dict.fromkeys([*list(home_toggle.get("extra_entities") or []), *self.ui_home_extra_entities])
        )
        self.home_toggle_script: str | None = home_toggle.get("script")

    def _default_extra_icon(self, entity_id: str, label: str, state: Any) -> str:
        """Choose a sensible default icon for non-Hue lights, plugs, or toggles."""
        attr_icon = state.attributes.get("icon") if state is not None else None
        if attr_icon:
            return str(attr_icon)
        domain = entity_id.split(".", 1)[0]
        lower_lbl = label.lower()
        if "fairy" in lower_lbl:
            return "mdi:string-lights"
        if domain == "light":
            return guess_light_icon(label, self.use_hue_icons)
        if domain == "fan":
            return "mdi:fan"
        if domain == "input_boolean":
            return "mdi:toggle-switch-outline"
        return "hue:plug" if self.use_hue_icons else "mdi:power-socket-eu"

    def _entity_override(self, entity_id: str) -> tuple[str | None, str | None]:
        """Return (name, icon) override merging UI customizations over YAML overrides."""
        yaml_lbl, yaml_ico = self.light_overrides.get(entity_id, (None, None))
        ui_ov = self.entity_customizations.get(entity_id) or {}
        ui_lbl = (ui_ov.get("name") or "").strip() or None
        ui_ico = (ui_ov.get("icon") or "").strip() or None
        return ui_lbl or yaml_lbl, ui_ico or yaml_ico

    def _default_sensor_icon(self, entity_id: str, state: Any) -> str:
        """Choose a sensible default icon for a sensor or binary_sensor tile."""
        if state is not None:
            if state.attributes.get("icon"):
                return str(state.attributes["icon"])
            dc = state.attributes.get("device_class")
            if dc in ("motion", "occupancy"):
                return "mdi:motion-sensor"
            if dc == "window":
                return "mdi:window-open-variant"
            if dc in ("door", "opening"):
                return "mdi:door-open"
            if dc == "temperature":
                return "mdi:thermometer"
            if dc == "humidity":
                return "mdi:water-percent"
            if dc == "illuminance":
                return "mdi:brightness-6"
        return "mdi:eye-outline" if entity_id.startswith("binary_sensor.") else "mdi:gauge"

    def _room_toggle_action(
        self,
        room_entity: str,
        *,
        is_custom: bool = False,
        member_ids: list[str] | None = None,
    ) -> tuple[list[str] | None, dict[str, Any]]:
        """Build extra-entity watch list and tap_action for a room toggle."""
        if is_custom:
            members = list(dict.fromkeys(member_ids or [room_entity]))
            extras = [m for m in members if m != room_entity]
            if extras:
                return extras, {
                    "action": "call-service",
                    "service": f"{DOMAIN}.{SERVICE_TOGGLE_ROOM}",
                    "service_data": {"room_entity": room_entity, "extra_entities": extras},
                }
            return None, {"action": "toggle"}
        extra_from_lights = [e for e, _, _ in self.extra_room_lights.get(room_entity, [])]
        extra_resolved = self._room_extra_toggle_map.get(room_entity, [])
        ov_extra, ov_script = self.toggle_overrides.get(room_entity, ([], None))
        extra_on = list(dict.fromkeys([*extra_from_lights, *extra_resolved, *ov_extra]))
        if ov_script:
            return extra_on or None, {"action": "call-service", "service": ov_script}
        if extra_on:
            return extra_on, {
                "action": "call-service",
                "service": f"{DOMAIN}.{SERVICE_TOGGLE_ROOM}",
                "service_data": {"room_entity": room_entity, "extra_entities": extra_on},
            }
        return None, {"action": "toggle"}

    def _make_pill_toggle(
        self,
        entity_id: str,
        on_color: str = "rgba(0,0,0,0.28)",
        off_color: str = "rgba(255,255,255,0.20)",
        size: str = "normal",
        extra_on_entities: list[str] | None = None,
        state_entities: list[str] | None = None,
        tap_action: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        w = "50px" if size == "normal" else "44px"
        h = "28px" if size == "normal" else "24px"
        knob = "22px" if size == "normal" else "18px"
        offset = "24px" if size == "normal" else "22px"
        if state_entities:
            check_entities = list(dict.fromkeys([*state_entities, *(extra_on_entities or [])]))
        else:
            check_entities = [entity_id] + (extra_on_entities or [])
        check_json = json.dumps(check_entities)
        card: dict[str, Any] = {
            "type": "custom:button-card",
            "entity": entity_id,
            "show_icon": False,
            "show_name": False,
            "show_state": False,
            "tap_action": tap_action or {"action": "toggle"},
            "custom_fields": {
                "pill": f"""[[[
                  const on = {check_json}.some(e => states[e] && states[e].state === 'on');
                  const bg = on ? '{on_color}' : '{off_color}';
                  const left = on ? '{offset}' : '3px';
                  return `<div style="position:relative;width:{w};height:{h};border-radius:999px;background:${{bg}};transition:background 0.28s cubic-bezier(0.4, 0, 0.2, 1);">
                    <div style="position:absolute;top:3px;left:${{left}};width:{knob};height:{knob};border-radius:50%;background:#ffffff;box-shadow:0 1px 4px rgba(0,0,0,0.35);transition:left 0.28s cubic-bezier(0.4, 0, 0.2, 1);"></div>
                  </div>`;
                ]]]"""
            },
            "styles": {
                "card": [
                    {"background": "transparent"}, {"border": "none"}, {"box-shadow": "none"},
                    {"padding": "0px"}, {"width": w}, {"height": h},
                ],
                "grid": [{"grid-template-areas": '"pill"'}],
                "custom_fields": {"pill": [{"display": "flex"}, {"align-items": "center"}]},
            },
        }
        if extra_on_entities or state_entities:
            card["triggers_update"] = list(dict.fromkeys([entity_id, *check_entities]))
        return card

    def _make_draggable_slider(self, entity_id: str, members: list[str] | None = None) -> dict[str, Any]:
        cfg: dict[str, Any] = {
            "type": "custom:hue-style-brightness-slider",
            "entity": entity_id,
            "throttle_ms": 150,
            "transition": 0.1,
        }
        if members:
            cfg["members"] = members
        return cfg

    def _make_room_card(self, room: dict[str, Any]) -> dict[str, Any]:
        member_ids = [e for e, _, _ in room["lights"]]
        light_members = [e for e in member_ids if e.startswith("light.")]
        is_custom = bool(room.get("is_custom"))
        show_slider = (not is_custom) or bool(light_members)
        extra_on, tap_action = self._room_toggle_action(
            room["entity"], is_custom=is_custom, member_ids=member_ids
        )
        toggle_card = self._make_pill_toggle(
            room["entity"],
            on_color="rgba(0,0,0,0.28)",
            off_color="rgba(255,255,255,0.20)",
            size="normal",
            extra_on_entities=extra_on,
            state_entities=(member_ids if is_custom else (light_members or None)),
            tap_action=tap_action,
        )
        custom_fields: dict[str, Any] = {"toggle": {"card": toggle_card}}
        if show_slider:
            slider_target = light_members[0] if is_custom and light_members else room["entity"]
            custom_fields["slider"] = {"card": self._make_draggable_slider(slider_target, members=light_members)}
        grid_styles = (
            [
                {"grid-template-areas": '"i n toggle" "slider slider slider"'},
                {"grid-template-columns": "38px 1fr 54px"},
                {"grid-template-rows": "38px 24px"},
                {"align-items": "center"},
                {"row-gap": "10px"},
            ]
            if show_slider
            else [
                {"grid-template-areas": '"i n toggle"'},
                {"grid-template-columns": "38px 1fr 54px"},
                {"grid-template-rows": "38px"},
                {"align-items": "center"},
                {"row-gap": "0px"},
            ]
        )
        cf_styles: dict[str, Any] = {"toggle": [{"justify-self": "end"}, {"align-self": "center"}]}
        if show_slider:
            cf_styles["slider"] = [{"width": "100%"}, {"overflow": "visible"}]
        return {
            "type": "custom:button-card",
            "entity": room["entity"],
            "triggers_update": list(dict.fromkeys([room["entity"], *member_ids])),
            "name": room["name"],
            "icon": room["icon"],
            "show_state": False,
            "tap_action": {"action": "navigate", "navigation_path": f"/{self.url_path}/{room['slug']}"},
            "hold_action": tap_action,
            "custom_fields": custom_fields,
            "styles": {
                "card": [
                    {"background": "linear-gradient(180deg, #3c3a37 0%, #343230 100%)"},
                    {"--hue-bg": make_hue_gradient_js(member_ids)},
                    {"--hue-on": make_room_on_js(member_ids)},
                    {"background-repeat": "no-repeat"},
                    {"background-clip": "border-box"},
                    {"border": HUE_BORDER_JS},
                    {"box-shadow": HUE_SHADOW_JS},
                    {"border-radius": "10px"},
                    {"padding": "16px 14px 10px 14px" if show_slider else "16px 14px"},
                    {"margin-bottom": "3px"},
                    {"overflow": "hidden"},
                ],
                "grid": grid_styles,
                "icon": [{"color": make_room_fg_js(member_ids)}, {"transition": "color 0.35s ease"}, {"width": "26px"}, {"height": "26px"}],
                "name": [
                    {"color": make_room_fg_js(member_ids)}, {"transition": "color 0.35s ease"}, {"font-family": self.body_font},
                    {"font-size": "15px"}, {"font-weight": "500"}, {"justify-self": "start"},
                    {"padding-left": "4px"}, {"letter-spacing": "-0.1px"},
                ],
                "custom_fields": cf_styles,
            },
            "card_mod": {"style": HUE_FADE_CARD_MOD},
        }

    def _make_section_label(self, text: str) -> dict[str, Any]:
        return {
            "type": "custom:button-card",
            "name": text.upper(),
            "show_icon": False,
            "tap_action": {"action": "none"},
            "styles": {
                "card": [{"background": "transparent"}, {"border": "none"}, {"box-shadow": "none"}, {"padding": "10px 4px 4px 4px"}],
                "name": [
                    {"color": "rgba(255,255,255,0.52)"}, {"font-family": self.body_font},
                    {"font-size": "10px"}, {"font-weight": "600"}, {"letter-spacing": "1.2px"}, {"justify-self": "start"},
                ],
            },
        }

    def _make_scene_tile(
        self,
        scene_entity: str,
        scene_label: str,
        select_entity: str,
        room_entity: str,
        is_dynamic: bool = False,
        member_entities: list[str] | None = None,
    ) -> dict[str, Any]:
        key = scene_label.strip().lower()
        fallback_circle_bg, active_bg, fallback_icon = SCENE_STYLES.get(key, DEFAULT_SCENE_STYLE)
        is_core_hue_scene = key in HUE_SCENE_ICONS
        icon = HUE_SCENE_ICONS[key] if (self.use_hue_icons and is_core_hue_scene) else fallback_icon
        # Prefer calibrated official-style swatch colours for the 9 core functional scenes;
        # keep live Hue Bridge CLIP v2 palettes for all gallery/custom scenes.
        circle_bg = fallback_circle_bg if is_core_hue_scene else self.scene_palettes.get(scene_entity, fallback_circle_bg)
        label_js = json.dumps(scene_label)
        scene_entity_js = json.dumps(scene_entity)
        room_entity_js = json.dumps(room_entity)
        active_bg_css = active_bg if "gradient" in active_bg else f"linear-gradient(180deg, {active_bg} 0%, #312316 100%)"
        active_bg_css_js = json.dumps(active_bg_css)
        icon_attr = html.escape(icon, quote=True)
        circle_bg_attr = html.escape(circle_bg, quote=True)
        is_solid_dot = icon == "mdi:circle"
        member_ids = member_entities or []
        triggers = [select_entity, scene_entity, room_entity] + member_ids
        dyn_flag = "true" if is_dynamic else "false"
        auto_dyn_flag = "true" if self.bridge_meta.scene_auto_dynamic.get(scene_entity) else "false"
        room_members_json = json.dumps(member_ids)
        active_card_bg_js = f"""[[[
          if (!entity || entity.state !== {label_js}) {{
            return '#2c2d30';
          }}
          const roomEnt = states[{room_entity_js}];
          if (!roomEnt || roomEnt.state !== 'on') {{
            return {active_bg_css_js};
          }}
          {HUE_COLOR_HELPERS_JS}
          const memberIds = {room_members_json};
          const onMembers = memberIds
            .map((id) => states[id])
            .filter((s) => s && s.state === 'on' && (s.attributes.rgb_color || s.attributes.color_temp_kelvin != null));
          const avgBr = roomEnt.attributes.brightness != null ? roomEnt.attributes.brightness / 255 : 0.85;
          if (onMembers.length >= 2) {{
            const cols = onMembers.map((s) => isCTEntity(s) ? kelvinRGB(s.attributes.color_temp_kelvin) : satRich(s.attributes.rgb_color || [255, 161, 40], avgBr)).reverse();
            let maxD = 0;
            for (let i = 0; i < cols.length; i++) {{
              for (let j = i + 1; j < cols.length; j++) {{
                maxD = Math.max(maxD, dist(cols[i], cols[j]));
              }}
            }}
            if (maxD > 35) {{
              const stops = buildVividStops(cols);
              return `${{hueShadeOverlay(avgBr)}}, linear-gradient(90deg in oklab, ${{stops}})`;
            }}
          }}
          if (isCTEntity(roomEnt)) {{
            return hueVerticalGradient(kelvinRGB(roomEnt.attributes.color_temp_kelvin), avgBr);
          }}
          const rgb = roomEnt.attributes.rgb_color;
          if (rgb) {{
            return hueVerticalGradient(satRich(rgb, avgBr), avgBr);
          }}
          return {active_bg_css_js};
        ]]]"""
        return {
            "type": "custom:button-card",
            "entity": select_entity,
            "triggers_update": triggers,
            "name": scene_label,
            "show_icon": False,
            "show_state": False,
            "hold_action": {"action": "more-info", "entity": scene_entity},
            "tap_action": {
                "action": "call-service",
                "service": "hue.activate_scene",
                "target": {"entity_id": scene_entity},
                "data": {
                    "dynamic": f"""[[[
                      const isActive = entity && entity.state === {label_js};
                      const canDyn = {dyn_flag} || (states[{scene_entity_js}] && states[{scene_entity_js}].attributes.is_dynamic === true);
                      const autoDyn = {auto_dyn_flag};
                      const isPlaying = {room_members_json}.some(id => states[id] && states[id].attributes.dynamics === 'dynamic_palette');
                      if (!isActive) return (autoDyn && canDyn);
                      return (canDyn && !isPlaying);
                    ]]]"""
                },
            },
            "custom_fields": {
                "swatch": f"""[[[
                  const isActive = entity && entity.state === {label_js};
                  const canDyn = {dyn_flag} || (states[{scene_entity_js}] && states[{scene_entity_js}].attributes.is_dynamic === true);
                  const isPlaying = {room_members_json}.some(id => states[id] && states[id].attributes.dynamics === 'dynamic_palette');
                  if (isActive && canDyn) {{
                    const discBg = isPlaying ? 'rgba(255,255,255,0.30)' : 'rgba(255,255,255,0.24)';
                    const svg = isPlaying
                      ? `<svg viewBox="0 0 24 24" width="21" height="21" style="display:block;"><rect x="5" y="5" width="14" height="14" rx="3.2" fill="#ffffff"/></svg>`
                      : `<svg viewBox="0 0 24 24" width="26" height="26" style="display:block;transform:translateX(1.5px);"><path fill="#ffffff" d="M8.5 5.14c-1.08-.65-2.5.12-2.5 1.38v10.96c0 1.26 1.42 2.03 2.5 1.38l9.14-5.48c1.05-.63 1.05-2.13 0-2.76L8.5 5.14z"/></svg>`;
                    return `<div style="width:50px;height:50px;border-radius:50%;background:${{discBg}};box-shadow:0 2px 6px rgba(0,0,0,0.28);display:flex;align-items:center;justify-content:center;">${{svg}}</div>`;
                  }}
                  const inner = {'""' if is_solid_dot else f'`<ha-icon icon="{icon_attr}" style="--mdc-icon-size:28px;color:#ffffff;"></ha-icon>`'};
                  return `<div style="width:50px;height:50px;border-radius:50%;background:{circle_bg_attr};box-shadow:0 2px 6px rgba(0,0,0,0.28);display:flex;align-items:center;justify-content:center;">${{inner}}</div>`;
                ]]]"""
            },
            "styles": {
                "card": [
                    {"background": active_card_bg_js},
                    {"background-repeat": "no-repeat"},
                    {"border": "none"},
                    {"box-shadow": f"""[[[ return entity && entity.state === {label_js} ? 'inset 0 1px 0 rgba(255,255,255,0.14), 0 4px 12px rgba(0,0,0,0.34)' : 'none'; ]]]"""},
                    {"border-radius": "12px"}, {"padding": "14px 6px 12px 6px"}, {"height": "108px"}, {"width": "100%"}, {"box-sizing": "border-box"},
                ],
                "grid": [{"grid-template-areas": '"swatch" "n"'}, {"grid-template-rows": "1fr 22px"}, {"justify-items": "center"}, {"align-items": "center"}, {"row-gap": "8px"}],
                "custom_fields": {
                    "swatch": [{"overflow": "visible"}, {"display": "flex"}, {"align-items": "center"}, {"justify-content": "center"}],
                },
                "name": [
                    {"color": "#ffffff"}, {"font-family": self.body_font}, {"font-size": "12.5px"}, {"font-weight": "500"},
                    {"white-space": "nowrap"}, {"overflow": "hidden"}, {"text-overflow": "ellipsis"}, {"max-width": "100%"}, {"text-align": "center"},
                ],
            },
            "card_mod": {"style": ":host { display: block !important; width: 100% !important; max-width: none !important; height: 108px !important; } ha-card { width: 100% !important; max-width: none !important; height: 108px !important; box-sizing: border-box !important; }"},
        }

    def _make_light_tile(self, entity_id: str, label: str, icon: str) -> dict[str, Any]:
        return {
            "type": "custom:button-card",
            "entity": entity_id,
            "name": label,
            "icon": icon,
            "show_state": False,
            "tap_action": {"action": "more-info"},
            "hold_action": {"action": "toggle"},
            "custom_fields": {
                "pct": "[[[ if (!entity) return ''; if (entity.state === 'unavailable') return 'Unreachable'; if (entity.state === 'on' && entity.attributes.dynamics === 'dynamic_palette') return 'Dynamics'; return ''; ]]]",
                "toggle_bar": {
                    "card": {
                        "type": "custom:button-card",
                        "entity": entity_id,
                        "show_icon": False, "show_name": False, "show_state": False,
                        "tap_action": {"action": "toggle"},
                        "custom_fields": {
                            "pill": """[[[
                              const on = entity && entity.state === 'on';
                              const bg = on ? 'rgba(0,0,0,0.22)' : 'rgba(255,255,255,0.18)';
                              const left = on ? '25px' : '3px';
                              return `<div style="position:relative;width:52px;height:28px;border-radius:999px;background:${bg};transition:background 0.28s cubic-bezier(0.4, 0, 0.2, 1);">
                                <div style="position:absolute;top:3px;left:${left};width:22px;height:22px;border-radius:50%;background:#ffffff;box-shadow:0 1px 4px rgba(0,0,0,0.32);transition:left 0.28s cubic-bezier(0.4, 0, 0.2, 1);"></div>
                              </div>`;
                            ]]]"""
                        },
                        "styles": {
                            "card": [
                                {"background": "rgba(0,0,0,0.04)"}, {"border": "none"}, {"border-top": "1px solid rgba(255,255,255,0.12)"},
                                {"box-shadow": "none"}, {"border-radius": "0 0 12px 12px"}, {"padding": "0px"},
                                {"width": "100%"}, {"height": "46px"}, {"display": "flex"}, {"align-items": "center"}, {"justify-content": "center"},
                            ],
                            "grid": [{"grid-template-areas": '"pill"'}],
                            "custom_fields": {"pill": [{"display": "flex"}, {"align-items": "center"}, {"justify-content": "center"}]},
                        },
                        "card_mod": {"style": ":host { display: block !important; width: 100% !important; max-width: none !important; } ha-card { width: 100% !important; max-width: none !important; }"},
                    }
                },
            },
            "styles": {
                "card": [
                    {"background": "linear-gradient(180deg, #3c3a37 0%, #343230 100%)"},
                    {"--hue-bg": HUE_GRADIENT_JS},
                    {"--hue-on": HUE_ON_OPACITY_JS},
                    {"background-repeat": "no-repeat"}, {"background-clip": "border-box"},
                    {"border": "none"}, {"box-shadow": HUE_SHADOW_JS}, {"border-radius": "12px"},
                    {"padding": "16px 0px 0px 0px"}, {"height": "154px"}, {"width": "100%"}, {"box-sizing": "border-box"}, {"overflow": "hidden"},
                ],
                "grid": [{"grid-template-areas": '"i" "n" "pct" "spacer" "toggle_bar"'}, {"grid-template-rows": "34px auto auto 1fr 46px"}, {"justify-items": "center"}, {"align-items": "start"}, {"row-gap": "2px"}],
                "icon": [{"color": "[[[ if (entity && entity.state === 'unavailable') return 'rgba(255,255,255,0.38)'; " + LIGHT_FG_JS[3:] }, {"transition": "color 0.35s ease"}, {"width": "28px"}, {"height": "28px"}],
                "name": [{"color": LIGHT_FG_JS}, {"transition": "color 0.35s ease"}, {"font-family": self.body_font}, {"font-size": "12px"}, {"font-weight": "500"}, {"white-space": "normal"}, {"line-height": "1.2"}, {"text-align": "center"}, {"padding": "2px 6px 0 6px"}],
                "custom_fields": {
                    "pct": [{"color": LIGHT_SUB_FG_JS}, {"transition": "color 0.35s ease"}, {"font-family": self.body_font}, {"font-size": "10.5px"}, {"font-weight": "500"}, {"line-height": "1.1"}, {"text-align": "center"}],
                    "toggle_bar": [{"width": "100%"}, {"align-self": "end"}],
                },
            },
            "card_mod": {"style": ":host { display: block !important; width: 100% !important; max-width: none !important; height: 154px !important; } ha-card { width: 100% !important; max-width: none !important; height: 154px !important; box-sizing: border-box !important; }" + HUE_FADE_CARD_MOD},
        }

    def _make_control_card(
        self,
        event_entities: list[str] | str,
        label: str,
        battery_entity: str | None,
        icon: str,
    ) -> dict[str, Any]:
        if isinstance(event_entities, str):
            event_entities = [event_entities]
        events_json = json.dumps(event_entities)
        triggers = list(event_entities) + ([battery_entity] if battery_entity else [])
        return {
            "type": "custom:button-card",
            "entity": battery_entity or event_entities[0],
            "triggers_update": triggers,
            "name": label,
            "icon": icon,
            "show_state": False,
            "tap_action": {"action": "more-info"},
            "custom_fields": {
                "meta": f"""[[[
                  const evs = {events_json};
                  let latestMs = 0;
                  for (const id of evs) {{
                    const s = states[id];
                    if (s && s.state && s.state !== 'unknown' && s.state !== 'unavailable') {{
                      const t = Date.parse(s.state);
                      if (!isNaN(t) && t > latestMs) latestMs = t;
                    }}
                  }}
                  let ts = '';
                  if (latestMs > 0) {{
                    const d = new Date(latestMs);
                    const months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
                    const hh = String(d.getHours()).padStart(2, '0');
                    const mm = String(d.getMinutes()).padStart(2, '0');
                    ts = `${{d.getDate()}} ${{months[d.getMonth()]}}, ${{hh}}:${{mm}}`;
                  }}
                  return `<span style="color:rgba(255,255,255,0.56);font-size:11.5px;font-weight:400;">${{ts}}</span>`;
                ]]]""",
                "bat": """[[[
                  const bat = entity ? parseInt(entity.state) : NaN;
                  if (isNaN(bat)) return '';
                  const color = bat <= 15 ? '#ff6b6b' : bat <= 30 ? '#f5b942' : 'rgba(255,255,255,0.52)';
                  const icon = bat <= 15 ? 'mdi:battery-alert' : bat <= 40 ? 'mdi:battery-low' : bat <= 75 ? 'mdi:battery-medium' : 'mdi:battery-high';
                  return `<span style="display:inline-flex;align-items:center;gap:2px;color:${color};font-size:11px;font-weight:500;">
                    <ha-icon icon="${icon}" style="--mdc-icon-size:14px;color:${color};"></ha-icon>${bat}%
                  </span>`;
                ]]]""",
            },
            "styles": {
                "card": [
                    {"background": "linear-gradient(180deg, #353537 0%, #2d2d2f 100%)"}, {"background-repeat": "no-repeat"},
                    {"border": "none"}, {"box-shadow": "inset 0 1px 0 rgba(255,255,255,0.06), 0 2px 6px rgba(0,0,0,0.30)"},
                    {"border-radius": "14px"}, {"padding": "16px 14px 14px 14px"}, {"height": "110px"}, {"width": "100%"}, {"box-sizing": "border-box"},
                ],
                "grid": [{"grid-template-areas": '"i i" "n n" "meta bat"'}, {"grid-template-columns": "1fr auto"}, {"grid-template-rows": "1fr auto auto"}, {"justify-items": "start"}, {"align-items": "start"}, {"row-gap": "2px"}, {"column-gap": "6px"}],
                "img_cell": [{"justify-content": "flex-start"}, {"align-items": "flex-start"}, {"width": "100%"}],
                "icon": [{"color": "#ffffff"}, {"width": "32px"}, {"height": "32px"}, {"justify-self": "start"}, {"align-self": "start"}],
                "name": [
                    {"color": "#ffffff"}, {"font-family": self.body_font}, {"font-size": "13px"}, {"font-weight": "600"},
                    {"justify-self": "start"}, {"text-align": "left"}, {"white-space": "nowrap"}, {"overflow": "hidden"}, {"text-overflow": "ellipsis"}, {"max-width": "100%"},
                ],
                "custom_fields": {
                    "meta": [{"justify-self": "start"}, {"align-self": "center"}],
                    "bat": [{"justify-self": "end"}, {"align-self": "center"}],
                },
            },
            "card_mod": {"style": ":host { display: block !important; flex: 1 1 0 !important; width: 100% !important; min-width: 0 !important; max-width: none !important; height: 110px !important; } ha-card { width: 100% !important; max-width: none !important; height: 110px !important; box-sizing: border-box !important; }"},
        }

    def _make_sensor_card(
        self,
        primary_entity: str,
        label: str,
        battery_entity: str | None,
        temp_entity: str | None,
        lux_entity: str | None,
        icon: str,
        humidity_entity: str | None = None,
    ) -> dict[str, Any]:
        triggers = list(
            dict.fromkeys(e for e in (primary_entity, battery_entity, temp_entity, humidity_entity, lux_entity) if e)
        )
        temp_js = f"states[{json.dumps(temp_entity)}]" if temp_entity and temp_entity != primary_entity else "null"
        hum_js = f"states[{json.dumps(humidity_entity)}]" if humidity_entity and humidity_entity != primary_entity else "null"
        lux_js = f"states[{json.dumps(lux_entity)}]" if lux_entity and lux_entity != primary_entity else "null"
        bat_js = f"states[{json.dumps(battery_entity)}]" if battery_entity else "null"
        return {
            "type": "custom:button-card",
            "entity": primary_entity,
            "triggers_update": triggers,
            "name": label,
            "icon": icon,
            "show_state": False,
            "tap_action": {"action": "more-info"},
            "custom_fields": {
                "meta": f"""[[[
                  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
                  const parts = [];
                  const valid = (s) => s && s.state && s.state !== 'unknown' && s.state !== 'unavailable';
                  if (entity) {{
                    const dc = entity.attributes.device_class;
                    if (entity.entity_id.startsWith('binary_sensor.')) {{
                      if (dc === 'motion' || dc === 'occupancy') parts.push(entity.state === 'on' ? 'Motion' : 'Clear');
                      else if (dc === 'door' || dc === 'window' || dc === 'opening') parts.push(entity.state === 'on' ? 'Open' : 'Closed');
                      else parts.push(entity.state === 'on' ? 'Active' : 'Clear');
                    }} else if (valid(entity)) {{
                      const num = parseFloat(entity.state);
                      const unit = entity.attributes.unit_of_measurement || '';
                      if (dc === 'temperature' && !isNaN(num)) parts.push(`${{num.toFixed(1)}}${{unit || '°'}}`);
                      else if (dc === 'humidity' && !isNaN(num)) parts.push(`${{Math.round(num)}}${{unit || '%'}}`);
                      else if (dc === 'illuminance' && !isNaN(num)) parts.push(`${{Math.round(num)}} ${{unit || 'lx'}}`);
                      else parts.push(unit ? `${{entity.state}} ${{unit}}` : String(entity.state));
                    }}
                  }}
                  const t = {temp_js};
                  if (valid(t) && parts.length < 2) {{
                    parts.push(`${{parseFloat(t.state).toFixed(1)}}°`);
                  }}
                  const h = {hum_js};
                  if (valid(h) && parts.length < 2) {{
                    parts.push(`${{Math.round(parseFloat(h.state))}}%`);
                  }}
                  const lx = {lux_js};
                  if (valid(lx) && parts.length < 2) {{
                    parts.push(`${{Math.round(parseFloat(lx.state))}} lx`);
                  }}
                  return `<span style="color:rgba(255,255,255,0.58);font-size:11.5px;font-weight:400;">${{esc(parts.join(' · '))}}</span>`;
                ]]]""",
                "bat": f"""[[[
                  const bEnt = {bat_js};
                  const bat = bEnt ? parseInt(bEnt.state) : NaN;
                  if (isNaN(bat)) return '';
                  const color = bat <= 15 ? '#ff6b6b' : bat <= 30 ? '#f5b942' : 'rgba(255,255,255,0.52)';
                  const bIcon = bat <= 15 ? 'mdi:battery-alert' : bat <= 40 ? 'mdi:battery-low' : bat <= 75 ? 'mdi:battery-medium' : 'mdi:battery-high';
                  return `<span style="display:inline-flex;align-items:center;gap:2px;color:${{color}};font-size:11px;font-weight:500;">
                    <ha-icon icon="${{bIcon}}" style="--mdc-icon-size:14px;color:${{color}};"></ha-icon>${{bat}}%
                  </span>`;
                ]]]""",
            },
            "styles": {
                "card": [
                    {"background": "linear-gradient(180deg, #353537 0%, #2d2d2f 100%)"}, {"background-repeat": "no-repeat"},
                    {"border": "none"}, {"box-shadow": "inset 0 1px 0 rgba(255,255,255,0.06), 0 2px 6px rgba(0,0,0,0.30)"},
                    {"border-radius": "14px"}, {"padding": "16px 14px 14px 14px"}, {"height": "110px"}, {"width": "100%"}, {"box-sizing": "border-box"},
                ],
                "grid": [{"grid-template-areas": '"i i" "n n" "meta bat"'}, {"grid-template-columns": "1fr auto"}, {"grid-template-rows": "1fr auto auto"}, {"justify-items": "start"}, {"align-items": "start"}, {"row-gap": "2px"}, {"column-gap": "6px"}],
                "img_cell": [{"justify-content": "flex-start"}, {"align-items": "flex-start"}, {"width": "100%"}],
                "icon": [{"color": "[[[ return entity && entity.state === 'on' ? '#5cc2ec' : '#ffffff'; ]]]"}, {"width": "30px"}, {"height": "30px"}, {"justify-self": "start"}, {"align-self": "start"}],
                "name": [
                    {"color": "#ffffff"}, {"font-family": self.body_font}, {"font-size": "13px"}, {"font-weight": "600"},
                    {"justify-self": "start"}, {"text-align": "left"}, {"white-space": "nowrap"}, {"overflow": "hidden"}, {"text-overflow": "ellipsis"}, {"max-width": "100%"},
                ],
                "custom_fields": {
                    "meta": [{"justify-self": "start"}, {"align-self": "center"}],
                    "bat": [{"justify-self": "end"}, {"align-self": "center"}],
                },
            },
            "card_mod": {"style": ":host { display: block !important; flex: 1 1 0 !important; width: 100% !important; min-width: 0 !important; max-width: none !important; height: 110px !important; } ha-card { width: 100% !important; max-width: none !important; height: 110px !important; box-sizing: border-box !important; }"},
        }

    def _make_sync_banner(self, sync_entities: list[str]) -> dict[str, Any]:
        """Compact Hue Sync active indicator (hidden automatically when no sync is streaming)."""
        sync_json = json.dumps(sync_entities)
        return {
            "type": "custom:button-card",
            "entity": sync_entities[0],
            "triggers_update": sync_entities,
            "show_icon": False,
            "show_name": False,
            "show_state": False,
            "tap_action": {"action": "more-info"},
            "custom_fields": {
                "banner": f"""[[[
                  const active = {sync_json}
                    .map(id => states[id])
                    .find(s => s && ['streaming', 'active', 'on'].includes(String(s.state).toLowerCase()));
                  if (!active) return '';
                  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
                  const label = (active.attributes.friendly_name || 'Hue Sync').replace('Hue Bridge Entertainment area ', '');
                  return `<div style="display:flex;align-items:center;gap:10px;padding:10px 14px;border-radius:12px;background:linear-gradient(90deg, rgba(67,233,123,0.22) 0%, rgba(56,182,255,0.22) 50%, rgba(166,77,255,0.22) 100%);border:1px solid rgba(255,255,255,0.12);">
                    <ha-icon icon="mdi:television-ambient-light" style="--mdc-icon-size:20px;color:#ffffff;"></ha-icon>
                    <span style="color:#ffffff;font-size:13px;font-weight:600;">Sync active · ${{esc(label)}}</span>
                  </div>`;
                ]]]"""
            },
            "styles": {
                "card": [
                    {"background": "transparent"}, {"border": "none"}, {"box-shadow": "none"},
                    {"padding": f"""[[[ const on = {sync_json}.some(id => states[id] && ['streaming','active','on'].includes(String(states[id].state).toLowerCase())); return on ? '4px 0 6px 0' : '0px'; ]]]"""},
                    {"display": f"""[[[ const on = {sync_json}.some(id => states[id] && ['streaming','active','on'].includes(String(states[id].state).toLowerCase())); return on ? 'block' : 'none'; ]]]"""},
                ],
                "grid": [{"grid-template-areas": '"banner"'}],
            },
        }

    def _make_automation_card(self, switch_entity: str, title: str, subtitle: str, icon: str) -> dict[str, Any]:
        safe_subtitle = "<br>".join(
            html.escape(line) for line in re.split(r"<br\s*/?>|\r?\n", str(subtitle))
        )
        return {
            "type": "custom:button-card",
            "entity": switch_entity,
            "name": title,
            "icon": icon,
            "show_state": False,
            "tap_action": {"action": "toggle"},
            "custom_fields": {
                "sub": f'<span style="color:rgba(255,255,255,0.58);font-size:12px;line-height:1.3;">{safe_subtitle}</span>',
                "toggle": {"card": self._make_pill_toggle(switch_entity, on_color="#1a73e8", off_color="rgba(255,255,255,0.20)", size="normal")},
            },
            "styles": {
                "card": [
                    {"background": "linear-gradient(180deg, #3c3a37 0%, #33312e 100%)"}, {"background-repeat": "no-repeat"},
                    {"border": "none"}, {"box-shadow": "inset 0 1px 0 rgba(255,255,255,0.06), 0 2px 6px rgba(0,0,0,0.30)"},
                    {"border-radius": "12px"}, {"padding": "18px 16px"}, {"min-height": "84px"}, {"margin-bottom": "4px"},
                ],
                "grid": [{"grid-template-areas": '"i n toggle" "i sub toggle"'}, {"grid-template-columns": "46px 1fr 56px"}, {"align-items": "center"}, {"row-gap": "3px"}],
                "icon": [{"color": "#ffffff"}, {"width": "26px"}, {"height": "26px"}, {"justify-self": "start"}],
                "name": [{"color": "#ffffff"}, {"font-family": self.body_font}, {"font-size": "14px"}, {"font-weight": "600"}, {"justify-self": "start"}, {"text-align": "left"}],
                "custom_fields": {"sub": [{"justify-self": "start"}, {"text-align": "left"}], "toggle": [{"justify-self": "end"}]},
            },
        }

    def _make_room_header(self, room: dict[str, Any]) -> dict[str, Any]:
        member_ids = [e for e, _, _ in room["lights"]]
        light_members = [e for e in member_ids if e.startswith("light.")]
        is_custom = bool(room.get("is_custom"))
        show_slider = (not is_custom) or bool(light_members)
        extra_on, tap_action = self._room_toggle_action(
            room["entity"], is_custom=is_custom, member_ids=member_ids
        )
        header_fg_js = make_room_fg_js(member_ids)
        header_btn_bg_js = make_room_fg_js(
            member_ids,
            dark="rgba(0,0,0,0.08)",
            light="rgba(0,0,0,0.22)",
            off="rgba(255,255,255,0.08)",
        )
        toggle_card = self._make_pill_toggle(
            room["entity"],
            on_color="rgba(0,0,0,0.24)",
            off_color="rgba(255,255,255,0.20)",
            size="normal",
            extra_on_entities=extra_on,
            state_entities=(member_ids if is_custom else (light_members or None)),
            tap_action=tap_action,
        )
        header_cf: dict[str, Any] = {
            "back": {
                "card": {
                    "type": "custom:button-card",
                    "entity": room["entity"],
                    "triggers_update": list(dict.fromkeys([room["entity"], *member_ids])),
                    "icon": "mdi:arrow-left",
                    "show_name": False,
                    "tap_action": {"action": "navigate", "navigation_path": f"/{self.url_path}/home"},
                    "styles": {
                        "card": [{"background": header_btn_bg_js}, {"transition": "background 0.35s ease"}, {"border-radius": "50%"}, {"width": "38px"}, {"height": "38px"}, {"border": "none"}, {"box-shadow": "none"}],
                        "icon": [{"color": header_fg_js}, {"transition": "color 0.35s ease"}, {"width": "20px"}],
                    },
                }
            },
            "more": {
                "card": {
                    "type": "custom:button-card",
                    "entity": room["entity"],
                    "triggers_update": list(dict.fromkeys([room["entity"], *member_ids])),
                    "icon": "mdi:dots-horizontal",
                    "show_name": False,
                    "tap_action": {"action": "more-info"},
                    "styles": {
                        "card": [{"background": header_btn_bg_js}, {"transition": "background 0.35s ease"}, {"border-radius": "50%"}, {"width": "38px"}, {"height": "38px"}, {"border": "none"}, {"box-shadow": "none"}],
                        "icon": [{"color": header_fg_js}, {"transition": "color 0.35s ease"}, {"width": "20px"}],
                    },
                }
            },
            "toggle": {"card": toggle_card},
        }
        if show_slider:
            slider_target = light_members[0] if is_custom and light_members else room["entity"]
            header_cf["slider"] = {"card": self._make_draggable_slider(slider_target, members=light_members)}
        header_grid = (
            [{"grid-template-areas": '"back n more toggle" "slider slider slider slider"'}, {"grid-template-columns": "48px 1fr 44px 56px"}, {"grid-template-rows": "38px 26px"}, {"align-items": "center"}, {"row-gap": "8px"}]
            if show_slider
            else [{"grid-template-areas": '"back n more toggle"'}, {"grid-template-columns": "48px 1fr 44px 56px"}, {"grid-template-rows": "38px"}, {"align-items": "center"}, {"row-gap": "0px"}]
        )
        header_cf_styles: dict[str, Any] = {
            "back": [{"justify-self": "start"}],
            "more": [{"justify-self": "end"}],
            "toggle": [{"justify-self": "end"}],
        }
        if show_slider:
            header_cf_styles["slider"] = [{"width": "100%"}, {"overflow": "visible"}]
        return {
            "type": "custom:button-card",
            "entity": room["entity"],
            "triggers_update": list(dict.fromkeys([room["entity"], *member_ids])),
            "name": room["name"],
            "show_icon": False,
            "show_state": False,
            "tap_action": {"action": "more-info"},
            "custom_fields": header_cf,
            "styles": {
                "card": [
                    {"background": "linear-gradient(180deg, #3c3a37 0%, #343230 100%)"},
                    {"--hue-bg": make_hue_gradient_js(member_ids)},
                    {"--hue-on": make_room_on_js(member_ids)},
                    {"background-repeat": "no-repeat"}, {"background-clip": "border-box"},
                    {"border": "none"}, {"box-shadow": "0 6px 18px rgba(0,0,0,0.42)"}, {"border-radius": "0 0 16px 16px"},
                    {"padding": f"calc(max(var(--safe-area-inset-top, 0px), env(safe-area-inset-top, 0px), {self.status_bar_min_px}px) + 12px) 16px 14px 16px"},
                    {"margin": "0px"}, {"width": "100%"}, {"max-width": "none"}, {"box-sizing": "border-box"}, {"overflow": "hidden"},
                ],
                "grid": header_grid,
                "name": [{"color": header_fg_js}, {"transition": "color 0.35s ease"}, {"font-family": self.body_font}, {"font-size": "17px"}, {"font-weight": "600"}, {"justify-self": "start"}, {"padding-left": "6px"}],
                "custom_fields": header_cf_styles,
            },
            "card_mod": {"style": f":host {{ position: fixed !important; top: 0 !important; left: 0 !important; right: 0 !important; height: auto !important; z-index: 40 !important; display: block !important; width: 100% !important; max-width: none !important; margin: 0 !important; }} ha-card {{ width: 100% !important; max-width: none !important; margin: 0 !important; border-radius: 0 0 16px 16px !important; padding-top: calc(max(var(--safe-area-inset-top, 0px), env(safe-area-inset-top, 0px), {self.status_bar_min_px}px) + 12px) !important; }}" + HUE_FADE_CARD_MOD},
        }

    def _make_ambient_bg(self, member_entities: list[str] | None = None, ambient: bool = False) -> dict[str, Any]:
        cfg: dict[str, Any] = {
            "type": "custom:hue-style-ambient-bg",
            "ambient": ambient,
        }
        if member_entities:
            cfg["entities"] = member_entities
        return cfg

    def _make_top_spacer(self, height_px: str) -> dict[str, Any]:
        return {"type": "custom:button-card", "tap_action": {"action": "none"}, "styles": {"card": [{"background": "transparent"}, {"border": "none"}, {"box-shadow": "none"}, {"padding": "0px"}, {"height": height_px}]}}

    def _make_bottom_spacer(self) -> dict[str, Any]:
        return {"type": "custom:button-card", "tap_action": {"action": "none"}, "styles": {"card": [{"background": "transparent"}, {"border": "none"}, {"box-shadow": "none"}, {"height": "68px"}]}}

    def _make_menu_button(self) -> dict[str, Any]:
        return {
            "type": "custom:button-card", "icon": "mdi:menu", "show_name": False,
            "tap_action": {"action": "javascript", "javascript": "[[[ document.querySelector('home-assistant').shadowRoot.querySelector('home-assistant-main').dispatchEvent(new CustomEvent('hass-toggle-menu', { bubbles: true, composed: true })); ]]]"},
            "styles": {"card": [{"background": "transparent"}, {"border": "none"}, {"box-shadow": "none"}, {"padding": "0px"}, {"width": "40px"}, {"height": "40px"}], "icon": [{"color": "rgba(255,255,255,0.88)"}, {"width": "24px"}, {"height": "24px"}]},
            "card_mod": {"style": ":host { flex: 0 0 40px !important; width: 40px !important; max-width: 40px !important; }"},
        }

    def _make_tab_header(
        self,
        title: str,
        all_room_entities: list[str] | None = None,
        show_all_toggle: bool = False,
    ) -> dict[str, Any]:
        row: list[dict[str, Any]] = [
            self._make_menu_button(),
            {
                "type": "custom:button-card", "name": title, "show_icon": False, "tap_action": {"action": "none"},
                "styles": {
                    "card": [{"background": "transparent"}, {"border": "none"}, {"box-shadow": "none"}, {"padding": "0 0 0 4px"}, {"height": "40px"}],
                    "name": [{"color": "#ffffff"}, {"font-family": self.wordmark_font}, {"font-stretch": "125%"}, {"font-variation-settings": "'wdth' 125"}, {"font-size": "27px"}, {"font-weight": "600"}, {"justify-self": "start"}, {"letter-spacing": "-0.2px"}],
                },
                "card_mod": {"style": ":host { flex: 1 1 auto !important; width: 100% !important; max-width: none !important; }"},
            },
        ]
        if show_all_toggle and all_room_entities:
            extra_from_rooms = [
                *[e for items in self.extra_room_lights.values() for e, _, _ in items],
                *[e for items in self._room_extra_toggle_map.values() for e in items],
            ]
            all_ents = list(dict.fromkeys([*all_room_entities, *extra_from_rooms, *self.home_extra_toggle_entities]))
            all_json = json.dumps(all_ents)
            if self.home_toggle_script:
                tap_action: dict[str, Any] = {"action": "call-service", "service": self.home_toggle_script}
            else:
                tap_action = {
                    "action": "call-service",
                    "service": f"{DOMAIN}.{SERVICE_TOGGLE_ALL}",
                    "service_data": {"entities": all_ents},
                }
            row.append({
                "type": "custom:button-card",
                "entity": all_room_entities[0],
                "triggers_update": all_ents,
                "show_icon": False, "show_name": False, "show_state": False,
                "tap_action": tap_action,
                "custom_fields": {
                    "pill": f"""[[[
                      const anyOn = {all_json}.some(e => states[e] && states[e].state === 'on');
                      const bg = anyOn ? '#1a73e8' : 'rgba(255,255,255,0.22)';
                      const left = anyOn ? '24px' : '3px';
                      return `<div style="position:relative;width:52px;height:30px;border-radius:999px;background:${{bg}};transition:background 0.2s ease;">
                        <div style="position:absolute;top:3px;left:${{left}};width:24px;height:24px;border-radius:50%;background:#ffffff;box-shadow:0 1px 4px rgba(0,0,0,0.35);transition:left 0.2s ease;"></div>
                      </div>`;
                    ]]]"""
                },
                "styles": {"card": [{"background": "transparent"}, {"border": "none"}, {"box-shadow": "none"}, {"padding": "0px"}, {"width": "52px"}, {"height": "40px"}], "grid": [{"grid-template-areas": '"pill"'}], "custom_fields": {"pill": [{"display": "flex"}, {"align-items": "center"}]}},
                "card_mod": {"style": ":host { flex: 0 0 56px !important; width: 56px !important; max-width: 56px !important; display: flex !important; justify-content: flex-end !important; }"},
            })
        return {"type": "horizontal-stack", "cards": row, "card_mod": {"style": "#root { align-items: center !important; padding: 4px 2px 2px 0 !important; gap: 0px !important; }"}}

    def _make_bottom_nav(self, active_tab: str = "home") -> dict[str, Any]:
        tabs = [
            ("home", "HOME", "mdi:home", f"/{self.url_path}/home"),
            ("automations", "AUTOMATIONS", "mdi:lightning-bolt", f"/{self.url_path}/automations"),
            ("switches", "SWITCHES", "mdi:remote", f"/{self.url_path}/switches"),
        ]
        nav_cards = []
        for key, label, icon, path in tabs:
            fg = "#ffffff" if key == active_tab else "rgba(255,255,255,0.48)"
            nav_cards.append({
                "type": "custom:button-card", "name": label, "icon": icon, "show_state": False,
                "tap_action": {"action": "navigate", "navigation_path": path},
                "styles": {
                    "card": [{"background": "transparent"}, {"border": "none"}, {"box-shadow": "none"}, {"padding": "8px 0 6px 0"}, {"width": "100%"}],
                    "grid": [{"grid-template-areas": '"i" "n"'}, {"grid-template-rows": "24px 14px"}, {"justify-items": "center"}, {"row-gap": "2px"}],
                    "icon": [{"color": fg}, {"width": "22px"}, {"height": "22px"}],
                    "name": [{"color": fg}, {"font-family": self.body_font}, {"font-size": "9.5px"}, {"font-weight": "600"}, {"letter-spacing": "0.6px"}],
                },
                "card_mod": {"style": ":host { flex: 1 !important; width: 100% !important; max-width: none !important; }"},
            })
        return {
            "type": "horizontal-stack", "cards": nav_cards,
            "card_mod": {"style": ":host { position: fixed !important; top: auto !important; height: auto !important; left: 0 !important; right: 0 !important; bottom: 0 !important; z-index: 40 !important; background: rgba(20, 20, 20, 0.96) !important; backdrop-filter: blur(12px) !important; border-top: 1px solid rgba(255, 255, 255, 0.08) !important; padding: 2px 8px env(safe-area-inset-bottom, 4px) 8px !important; margin: 0 !important; }"},
        }

    def _make_room_view(
        self,
        room: dict[str, Any],
        scenes_by_group: dict[str, list[tuple[str, str, bool]]],
    ) -> dict[str, Any]:
        member_ids = [e for e, _, _ in room["lights"]]
        cards: list[dict[str, Any]] = [
            self._make_ambient_bg(ambient=False),
            self._make_room_header(room),
            self._make_top_spacer(f"{self.room_top_spacer_px}px"),
        ]

        room_scenes = scenes_by_group.get(room["scene_group"], [])
        if room_scenes:
            cards.append(self._make_section_label("My Scenes"))
            priority = [
                "rest", "read", "settle", "amber bloom", "bedtime", "concentrate",
                "high light", "soho", "energise", "nightlight", "lily", "relax",
                "rio", "super dark", "bright", "natural light", "dimmed",
            ]
            ordered = sorted(
                room_scenes,
                key=lambda item: (0, priority.index(item[1].strip().lower()))
                if item[1].strip().lower() in priority
                else (1, item[1].strip().lower()),
            )
            scene_cards = [
                self._make_scene_tile(ent, lbl, room["select"], room["entity"], is_dyn, member_ids)
                for ent, lbl, is_dyn in ordered
            ]
            cards.append({
                "type": "grid", "square": False, "columns": 4, "cards": scene_cards,
                "card_mod": {"style": {".": "#root { display: grid !important; grid-auto-flow: column !important; grid-template-rows: 108px 108px !important; grid-auto-columns: 100px !important; grid-template-columns: none !important; gap: 10px !important; overflow-x: auto !important; overflow-y: hidden !important; scrollbar-width: none !important; padding-bottom: 2px !important; -webkit-overflow-scrolling: touch !important; } #root > * { width: 100% !important; max-width: none !important; min-width: 0 !important; justify-self: stretch !important; align-self: stretch !important; } #root button-card { width: 100% !important; max-width: none !important; display: block !important; } #root::-webkit-scrollbar { display: none !important; }"}},
            })

        if room["lights"]:
            cards.append(self._make_section_label("Lights"))
            light_cards = [self._make_light_tile(ent, lbl, ico) for ent, lbl, ico in room["lights"]]
            cards.append({
                "type": "grid", "square": False, "columns": 4, "cards": light_cards,
                "card_mod": {"style": {".": "#root { display: grid !important; grid-auto-flow: column !important; grid-template-rows: 154px !important; grid-auto-columns: 90px !important; grid-template-columns: none !important; gap: 8px !important; overflow-x: auto !important; overflow-y: hidden !important; scrollbar-width: none !important; -webkit-overflow-scrolling: touch !important; } #root > * { width: 100% !important; max-width: none !important; min-width: 0 !important; justify-self: stretch !important; align-self: stretch !important; } #root button-card { width: 100% !important; max-width: none !important; display: block !important; } #root::-webkit-scrollbar { display: none !important; }"}},
            })

        if room["controls"] or room.get("sensors"):
            cards.append(self._make_section_label("Controls"))
            ctrl_cards = [self._make_control_card(evs, lbl, bat, ico) for evs, lbl, bat, ico in room["controls"]]
            ctrl_cards.extend(
                self._make_sensor_card(pe, lbl, bat, tmp, lux, ico, humidity_entity=hum)
                for pe, lbl, bat, tmp, hum, lux, ico in room.get("sensors", [])
            )
            cards.append({
                "type": "grid", "square": False, "columns": 3, "cards": ctrl_cards,
                "card_mod": {"style": {".": "#root { display: grid !important; grid-auto-flow: column !important; grid-template-rows: 110px !important; grid-auto-columns: 184px !important; grid-template-columns: none !important; gap: 8px !important; overflow-x: auto !important; overflow-y: hidden !important; scrollbar-width: none !important; } #root > * { width: 100% !important; max-width: none !important; min-width: 0 !important; justify-self: stretch !important; align-self: stretch !important; } #root button-card { width: 100% !important; max-width: none !important; display: block !important; } #root::-webkit-scrollbar { display: none !important; }"}},
            })

        if room["automations"]:
            cards.append(self._make_section_label("Automations"))
            for ent, title, sub, ico in room["automations"]:
                cards.append(self._make_automation_card(ent, title, sub, ico))

        return {
            "title": room["name"],
            "path": room["slug"],
            "icon": room["icon"],
            "subview": True,
            "background": "#141416",
            "cards": [{"type": "vertical-stack", "cards": cards}],
        }

    def discover(self) -> tuple[
        list[dict[str, Any]],
        list[dict[str, Any]],
        dict[str, list[tuple[str, str, bool]]],
        list[tuple[list[str], str, str | None, str]],
        list[tuple[str, str, str | None, str | None, str | None, str | None, str]],
        list[tuple[int, str, str, str, str, str | None]],
        list[str],
    ]:
        """Discover Hue rooms, custom rooms, lights, scenes, switches, sensors, and automations natively from HA."""
        states = self.hass.states.async_all()
        state_map = {s.entity_id: s for s in states}

        dev_reg = dr.async_get(self.hass)
        ent_reg = er.async_get(self.hass)
        area_reg = ar.async_get(self.hass)

        areas = {a.id: a.name for a in area_reg.async_list_areas()}
        ents_by_dev: dict[str, list[str]] = defaultdict(list)
        ent_entries_by_id: dict[str, er.RegistryEntry] = {}
        dev_area_by_id: dict[str, str | None] = {}
        dev_by_id: dict[str, Any] = {}
        for item in dev_reg.devices:
            dev_obj = dev_reg.devices[item] if isinstance(item, str) else item
            dev_area_by_id[dev_obj.id] = dev_obj.area_id
            dev_by_id[dev_obj.id] = dev_obj
        area_lights_by_area: dict[str, list[str]] = defaultdict(list)
        area_sensors_by_area: dict[str, list[str]] = defaultdict(list)
        sensor_dcs = {"motion", "occupancy", "door", "window", "opening", "temperature", "humidity", "illuminance"}
        for entry in ent_reg.entities.values():
            ent_entries_by_id[entry.entity_id] = entry
            if entry.disabled:
                continue
            if entry.device_id:
                ents_by_dev[entry.device_id].append(entry.entity_id)
            if entry.entity_id in self.excluded_entities:
                continue
            if (
                entry.entity_id.startswith("light.")
                and entry.entity_id in state_map
                and entry.platform not in ("hue", "group")
                and not entry.hidden_by
                and entry.entity_category is None
                and not state_map[entry.entity_id].attributes.get("is_hue_group")
                and not isinstance(state_map[entry.entity_id].attributes.get("entity_id"), list)
            ):
                eff_area = entry.area_id or (dev_area_by_id.get(entry.device_id) if entry.device_id else None)
                if eff_area:
                    area_lights_by_area[eff_area].append(entry.entity_id)
            elif (
                (entry.entity_id.startswith("binary_sensor.") or entry.entity_id.startswith("sensor."))
                and entry.entity_id in state_map
                and entry.platform != "hue"
                and not entry.hidden_by
                and entry.entity_category is None
                and state_map[entry.entity_id].attributes.get("device_class") in sensor_dcs
            ):
                eff_area = entry.area_id or (dev_area_by_id.get(entry.device_id) if entry.device_id else None)
                if eff_area:
                    area_sensors_by_area[eff_area].append(entry.entity_id)
        self._room_extra_toggle_map = {}

        # 1. Discover Hue scenes grouped by room name
        scenes_by_group: dict[str, list[tuple[str, str, bool]]] = defaultdict(list)
        for s in sorted(states, key=lambda x: x.entity_id):
            if s.entity_id.startswith("scene."):
                grp = s.attributes.get("group_name")
                if grp:
                    name = s.attributes.get("friendly_name", "")
                    short = name.replace(grp + " ", "", 1) if name.startswith(grp + " ") else name
                    scenes_by_group[grp].append((s.entity_id, short, bool(s.attributes.get("is_dynamic"))))

        # 2. Discover scene select entities by room name
        select_by_group: dict[str, str] = {}
        for s in states:
            if s.entity_id.startswith("select.") and s.entity_id.endswith("_scene"):
                fn = s.attributes.get("friendly_name", "")
                grp = fn.replace(" Scene", "").strip()
                select_by_group[grp.lower()] = s.entity_id

        # 3. Discover Hue rooms (hue_type == 'room')
        raw_rooms = [
            s for s in states
            if s.entity_id.startswith("light.")
            and s.attributes.get("is_hue_group")
            and s.attributes.get("hue_type") == "room"
        ]
        raw_rooms.sort(
            key=lambda s: (0, self.room_order.index(s.entity_id))
            if s.entity_id in self.room_order
            else (1, s.attributes.get("friendly_name", ""))
        )

        rooms: list[dict[str, Any]] = []
        room_by_area: dict[str, dict[str, Any]] = {}
        room_by_entity: dict[str, dict[str, Any]] = {}
        override_keys = list(self.light_overrides.keys())

        for rs in raw_rooms:
            eid = rs.entity_id
            ui_room_ov = self.room_customizations.get(eid) or {}
            if ui_room_ov.get("hidden"):
                continue
            a = rs.attributes
            orig_name = a.get("friendly_name", eid)
            ov = self.room_overrides.get(eid, {})
            name = (ui_room_ov.get("name") or "").strip() or ov.get("name") or orig_name
            slug = ov.get("slug", slugify(orig_name))
            arch_icon = icon_for_room_archetype(self.bridge_meta.room_archetypes.get(eid), self.use_hue_icons)
            icon = (ui_room_ov.get("icon") or "").strip() or ov.get("icon") or arch_icon or guess_room_icon(name, self.use_hue_icons)
            select_eid = select_by_group.get(orig_name.lower()) or f"select.{slug}_scene"

            member_eids = [m for m in (a.get("entity_id") or []) if m in state_map]
            if not member_eids:
                names = set(a.get("lights") or [])
                member_eids = [
                    s.entity_id for s in states
                    if s.entity_id.startswith("light.")
                    and not s.attributes.get("is_hue_group")
                    and s.attributes.get("friendly_name") in names
                ]
            member_eids.sort(
                key=lambda m: (0, override_keys.index(m))
                if m in self.light_overrides
                else (1, state_map[m].attributes.get("friendly_name", m))
            )

            lights: list[tuple[str, str, str]] = []
            seen_member_ids: set[str] = set()
            for m in member_eids:
                default_lbl = state_map[m].attributes.get("friendly_name", m)
                ov_lbl, ov_ico = self._entity_override(m)
                lbl = ov_lbl or default_lbl
                ico = (
                    ov_ico
                    or icon_for_light_archetype(self.bridge_meta.light_archetypes.get(m), self.use_hue_icons)
                    or guess_light_icon(lbl, self.use_hue_icons)
                )
                lights.append((m, lbl, ico))
                seen_member_ids.add(m)

            matching_area_ids: list[str] = []
            rs_entry = ent_entries_by_id.get(eid)
            if rs_entry:
                rs_area = rs_entry.area_id or (dev_area_by_id.get(rs_entry.device_id) if rs_entry.device_id else None)
                if rs_area:
                    matching_area_ids.append(rs_area)
            for aid, aname in areas.items():
                if (aname.lower() in (orig_name.lower(), name.lower()) or aid == eid.replace("light.", "")) and aid not in matching_area_ids:
                    matching_area_ids.append(aid)

            extra_toggle_ids: list[str] = []
            if self.auto_include_area_lights:
                for aid in matching_area_ids:
                    for al_id in sorted(area_lights_by_area.get(aid, [])):
                        if al_id in seen_member_ids:
                            continue
                        st = state_map[al_id]
                        ov_lbl, ov_ico = self._entity_override(al_id)
                        lbl = ov_lbl or st.attributes.get("friendly_name", al_id)
                        ico = ov_ico or self._default_extra_icon(al_id, lbl, st)
                        lights.append((al_id, lbl, ico))
                        seen_member_ids.add(al_id)
                        extra_toggle_ids.append(al_id)

            for extra in self.extra_room_lights.get(eid, []):
                if extra[0] in state_map and extra[0] not in seen_member_ids:
                    ov_lbl, ov_ico = self._entity_override(extra[0])
                    lights.append((extra[0], ov_lbl or extra[1], ov_ico or extra[2]))
                    seen_member_ids.add(extra[0])
                    extra_toggle_ids.append(extra[0])

            for ui_extra_id in self.ui_room_extras.get(eid, []):
                if ui_extra_id in state_map and ui_extra_id not in seen_member_ids:
                    st = state_map[ui_extra_id]
                    ov_lbl, ov_ico = self._entity_override(ui_extra_id)
                    lbl = ov_lbl or st.attributes.get("friendly_name", ui_extra_id)
                    ico = ov_ico or self._default_extra_icon(ui_extra_id, lbl, st)
                    lights.append((ui_extra_id, lbl, ico))
                    seen_member_ids.add(ui_extra_id)
                    extra_toggle_ids.append(ui_extra_id)

            if extra_toggle_ids:
                self._room_extra_toggle_map[eid] = extra_toggle_ids

            room = {
                "room_id": eid,
                "slug": slug,
                "name": name,
                "entity": eid,
                "select": select_eid,
                "icon": icon,
                "lights": lights,
                "controls": [],
                "sensors": [],
                "automations": [],
                "scene_group": orig_name,
                "area_ids": matching_area_ids,
                "is_custom": False,
                "include_in_home_toggle": True,
                "custom_order": ui_room_ov.get("order"),
            }
            rooms.append(room)
            room_by_entity[eid] = room
            for aid in matching_area_ids:
                room_by_area.setdefault(aid, room)

        # 3a. Build user-defined non-Hue custom rooms
        used_room_slugs = {r["slug"] for r in rooms}
        for raw_slug, cfg in sorted(self.custom_rooms.items()):
            slug = slugify(raw_slug)
            room_id = f"custom_room.{slug}"
            ui_room_ov = self.room_customizations.get(room_id) or {}
            if ui_room_ov.get("hidden"):
                continue
            base_name = str(cfg.get("name") or raw_slug.replace("-", " ").title()).strip()
            name = (ui_room_ov.get("name") or "").strip() or base_name
            area_id = (cfg.get("area_id") or "").strip() or None
            icon = (
                (ui_room_ov.get("icon") or "").strip()
                or (cfg.get("icon") or "").strip()
                or guess_room_icon(name, self.use_hue_icons)
            )
            explicit_eids = [e for e in (cfg.get("entities") or []) if e in state_map]
            ui_extras = [e for e in self.ui_room_extras.get(room_id, []) if e in state_map]
            area_auto: list[str] = []
            if area_id and self.auto_include_area_lights:
                area_auto = sorted(area_lights_by_area.get(area_id, []))
            member_ids = list(dict.fromkeys([*explicit_eids, *area_auto, *ui_extras]))
            if not member_ids:
                continue
            lights_list: list[tuple[str, str, str]] = []
            for m in member_ids:
                st = state_map[m]
                ov_lbl, ov_ico = self._entity_override(m)
                lbl = ov_lbl or st.attributes.get("friendly_name", m)
                ico = ov_ico or self._default_extra_icon(m, lbl, st)
                lights_list.append((m, lbl, ico))
            view_slug = slug if slug not in used_room_slugs else f"custom-{slug}"
            used_room_slugs.add(view_slug)
            primary_ent = next((m for m in member_ids if m.startswith("light.")), member_ids[0])
            c_room = {
                "room_id": room_id,
                "slug": view_slug,
                "name": name,
                "entity": primary_ent,
                "select": "",
                "icon": icon,
                "lights": lights_list,
                "controls": [],
                "sensors": [],
                "automations": [],
                "scene_group": "",
                "area_ids": [area_id] if area_id else [],
                "is_custom": True,
                "include_in_home_toggle": bool(cfg.get("include_in_home_toggle", True)),
                "custom_order": ui_room_ov.get("order"),
            }
            rooms.append(c_room)
            room_by_entity[room_id] = c_room
            if area_id:
                room_by_area.setdefault(area_id, c_room)

        # Apply unified room sorting: UI custom order -> YAML room_order -> alphabetical
        def _room_sort_key(r: dict[str, Any]) -> tuple[int, int, str]:
            c_ord = r.get("custom_order")
            if c_ord is not None:
                return (0, int(c_ord), r["name"].lower())
            if r["room_id"] in self.room_order:
                return (1, self.room_order.index(r["room_id"]), r["name"].lower())
            return (2, 0 if not r.get("is_custom") else 1, r["name"].lower())

        rooms.sort(key=_room_sort_key)

        # 3b. Discover Hue Zones (hue_type == 'zone') when enabled
        zones: list[dict[str, Any]] = []
        if self.show_zones:
            raw_zones = [
                s for s in states
                if s.entity_id.startswith("light.")
                and s.attributes.get("is_hue_group")
                and s.attributes.get("hue_type") == "zone"
            ]
            raw_zones.sort(key=lambda s: s.attributes.get("friendly_name", s.entity_id))
            used_slugs = {r["slug"] for r in rooms}
            for zs in raw_zones:
                eid = zs.entity_id
                a = zs.attributes
                name = a.get("friendly_name", eid)
                ov = self.room_overrides.get(eid, {})
                base_slug = ov.get("slug", slugify(name))
                slug = base_slug if base_slug not in used_slugs else f"zone-{base_slug}"
                used_slugs.add(slug)
                arch_icon = icon_for_room_archetype(self.bridge_meta.zone_archetypes.get(eid), self.use_hue_icons)
                icon = ov.get("icon") or arch_icon or guess_room_icon(name, self.use_hue_icons)
                select_eid = select_by_group.get(name.lower()) or f"select.{slug}_scene"
                member_eids = [m for m in (a.get("entity_id") or []) if m in state_map]
                if not member_eids:
                    names = set(a.get("lights") or [])
                    member_eids = [
                        s.entity_id for s in states
                        if s.entity_id.startswith("light.")
                        and not s.attributes.get("is_hue_group")
                        and s.attributes.get("friendly_name") in names
                    ]
                z_lights: list[tuple[str, str, str]] = []
                for m in member_eids:
                    default_lbl = state_map[m].attributes.get("friendly_name", m)
                    ov_lbl, ov_ico = self._entity_override(m)
                    lbl = ov_lbl or default_lbl
                    ico = (
                        ov_ico
                        or icon_for_light_archetype(self.bridge_meta.light_archetypes.get(m), self.use_hue_icons)
                        or guess_light_icon(lbl, self.use_hue_icons)
                    )
                    z_lights.append((m, lbl, ico))
                ui_z_ov = self.room_customizations.get(eid) or {}
                if ui_z_ov.get("hidden"):
                    continue
                z_name = (ui_z_ov.get("name") or "").strip() or name
                z_icon = (ui_z_ov.get("icon") or "").strip() or icon
                zone = {
                    "room_id": eid,
                    "slug": slug,
                    "name": z_name,
                    "entity": eid,
                    "select": select_eid,
                    "icon": z_icon,
                    "lights": z_lights,
                    "controls": [],
                    "sensors": [],
                    "automations": [],
                    "scene_group": name,
                    "is_custom": False,
                }
                zones.append(zone)
                room_by_entity[eid] = zone

        # 4. Discover ALL Hue switches, tap dials, smart buttons, and Hue motion/contact sensors
        all_switches: list[tuple[list[str], str, str | None, str]] = []
        all_sensors: list[tuple[str, str, str | None, str | None, str | None, str | None, str]] = []
        seen_sensor_primaries: set[str] = set()
        for item in dev_reg.devices:
            device = dev_reg.devices[item] if isinstance(item, str) else item
            model = (device.model or "").lower()
            dev_name = device.name_by_user or device.name or "Hue Accessory"
            dev_ents = ents_by_dev.get(device.id, [])
            bat = next((e for e in dev_ents if e.startswith("sensor.") and "battery" in e and e in state_map), None)

            if any(k in model for k in ("dimmer", "dial", "button", "tap")):
                evs = sorted(e for e in dev_ents if e.startswith("event.") and e in state_map)
                if not evs:
                    continue
                ico = guess_switch_icon(device.model, self.use_hue_icons)
                ctrl_tuple = (evs, dev_name, bat, ico)
                all_switches.append(ctrl_tuple)

                target_room_eid = self.switch_room_overrides.get(dev_name)
                if target_room_eid and target_room_eid in room_by_entity:
                    room_by_entity[target_room_eid]["controls"].append(ctrl_tuple)
                elif device.area_id and device.area_id in room_by_area:
                    room_by_area[device.area_id]["controls"].append(ctrl_tuple)
                elif (bridge_room := self.bridge_meta.switch_room_map.get(dev_name)) and bridge_room in room_by_entity:
                    room_by_entity[bridge_room]["controls"].append(ctrl_tuple)
                continue

            # Hue Motion / Contact sensors
            is_hue_dev = any(dom == "hue" for dom, _ in device.identifiers)
            if is_hue_dev:
                motion_ent = next(
                    (
                        e for e in dev_ents
                        if e.startswith("binary_sensor.")
                        and e in state_map
                        and state_map[e].attributes.get("device_class") in ("motion", "occupancy")
                    ),
                    None,
                )
                contact_ent = next(
                    (
                        e for e in dev_ents
                        if e.startswith("binary_sensor.")
                        and e in state_map
                        and state_map[e].attributes.get("device_class") in ("door", "window", "opening")
                    ),
                    None,
                )
                primary = motion_ent or contact_ent
                if primary:
                    temp_ent = next(
                        (
                            e for e in dev_ents
                            if e.startswith("sensor.")
                            and e in state_map
                            and state_map[e].attributes.get("device_class") == "temperature"
                        ),
                        None,
                    )
                    lux_ent = next(
                        (
                            e for e in dev_ents
                            if e.startswith("sensor.")
                            and e in state_map
                            and state_map[e].attributes.get("device_class") == "illuminance"
                        ),
                        None,
                    )
                    s_ico = "mdi:motion-sensor" if motion_ent else "mdi:door-open"
                    ov_lbl, ov_ico = self._entity_override(primary)
                    sensor_tuple = (primary, ov_lbl or dev_name, bat, temp_ent, None, lux_ent, ov_ico or s_ico)
                    all_sensors.append(sensor_tuple)
                    seen_sensor_primaries.add(primary)
                    if device.area_id and device.area_id in room_by_area:
                        room_by_area[device.area_id]["sensors"].append(sensor_tuple)

        # 4b. Auto-gather non-Hue area sensors (motion, contact, temperature, humidity, illuminance)
        #     grouped per device, plus UI-selected per-room extra sensors.
        if self.auto_include_area_sensors:
            for room in rooms:
                room_seen_devs: set[str] = set()
                room_seen_ents: set[str] = {s[0] for s in room["sensors"]}
                for aid in room.get("area_ids") or []:
                    area_s_eids = sorted(area_sensors_by_area.get(aid, []))
                    by_dev: dict[str, list[str]] = defaultdict(list)
                    standalone: list[str] = []
                    for s_eid in area_s_eids:
                        e_entry = ent_entries_by_id.get(s_eid)
                        if e_entry and e_entry.device_id:
                            by_dev[e_entry.device_id].append(s_eid)
                        else:
                            standalone.append(s_eid)
                    for dev_id, d_eids in by_dev.items():
                        if dev_id in room_seen_devs:
                            continue
                        room_seen_devs.add(dev_id)
                        motion = next(
                            (e for e in d_eids if e.startswith("binary_sensor.") and state_map[e].attributes.get("device_class") in ("motion", "occupancy")),
                            None,
                        )
                        contact = next(
                            (e for e in d_eids if e.startswith("binary_sensor.") and state_map[e].attributes.get("device_class") in ("door", "window", "opening")),
                            None,
                        )
                        temp = next((e for e in d_eids if e.startswith("sensor.") and state_map[e].attributes.get("device_class") == "temperature"), None)
                        hum = next((e for e in d_eids if e.startswith("sensor.") and state_map[e].attributes.get("device_class") == "humidity"), None)
                        lux = next((e for e in d_eids if e.startswith("sensor.") and state_map[e].attributes.get("device_class") == "illuminance"), None)
                        primary = motion or contact or temp or hum or lux
                        if not primary or primary in room_seen_ents:
                            continue
                        dev_obj = dev_by_id.get(dev_id)
                        dev_ents = ents_by_dev.get(dev_id, [])
                        bat = next((e for e in dev_ents if e.startswith("sensor.") and "battery" in e and e in state_map), None)
                        default_lbl = (
                            (dev_obj.name_by_user or dev_obj.name)
                            if dev_obj is not None
                            else state_map[primary].attributes.get("friendly_name", primary)
                        )
                        ov_lbl, ov_ico = self._entity_override(primary)
                        s_ico = ov_ico or self._default_sensor_icon(primary, state_map[primary])
                        s_tuple = (primary, ov_lbl or default_lbl, bat, temp, hum, lux, s_ico)
                        room["sensors"].append(s_tuple)
                        room_seen_ents.add(primary)
                        if primary not in seen_sensor_primaries:
                            all_sensors.append(s_tuple)
                            seen_sensor_primaries.add(primary)
                    for s_eid in standalone:
                        if s_eid in room_seen_ents:
                            continue
                        st = state_map[s_eid]
                        ov_lbl, ov_ico = self._entity_override(s_eid)
                        lbl = ov_lbl or st.attributes.get("friendly_name", s_eid)
                        s_ico = ov_ico or self._default_sensor_icon(s_eid, st)
                        s_tuple = (s_eid, lbl, None, None, None, None, s_ico)
                        room["sensors"].append(s_tuple)
                        room_seen_ents.add(s_eid)
                        if s_eid not in seen_sensor_primaries:
                            all_sensors.append(s_tuple)
                            seen_sensor_primaries.add(s_eid)

        for room in rooms:
            extra_s_ids = self.ui_room_extra_sensors.get(room["room_id"], [])
            if not extra_s_ids:
                continue
            room_seen_ents = {s[0] for s in room["sensors"]}
            for s_eid in extra_s_ids:
                if s_eid not in state_map or s_eid in room_seen_ents:
                    continue
                st = state_map[s_eid]
                e_entry = ent_entries_by_id.get(s_eid)
                dev_ents = ents_by_dev.get(e_entry.device_id, []) if e_entry and e_entry.device_id else []
                bat = next((e for e in dev_ents if e.startswith("sensor.") and "battery" in e and e in state_map), None)
                ov_lbl, ov_ico = self._entity_override(s_eid)
                lbl = ov_lbl or st.attributes.get("friendly_name", s_eid)
                s_ico = ov_ico or self._default_sensor_icon(s_eid, st)
                s_tuple = (s_eid, lbl, bat, None, None, None, s_ico)
                room["sensors"].append(s_tuple)
                room_seen_ents.add(s_eid)
                if s_eid not in seen_sensor_primaries:
                    all_sensors.append(s_tuple)
                    seen_sensor_primaries.add(s_eid)

        all_switches.sort(
            key=lambda c: (0, self.switch_tab_order.index(c[1]))
            if c[1] in self.switch_tab_order
            else (1, c[1])
        )

        # 5. Discover ALL Hue Bridge automations (switch.automation_*)
        all_automations: list[tuple[int, str, str, str, str, str | None]] = []
        for s in sorted(states, key=lambda x: x.entity_id):
            eid = s.entity_id
            if not eid.startswith("switch.automation_"):
                continue
            if eid in self.automation_overrides:
                title, sub, ico, room_eid, order = self.automation_overrides[eid]
            elif (bm := self.bridge_meta.automation_meta.get(eid)):
                title = bm["title"]
                sub = bm["subtitle"]
                ico = bm["icon"] or guess_automation_icon(title)
                room_eid = bm["room"] or next(
                    (r["entity"] for r in rooms if r["name"].lower().split("'")[0] in title.lower()),
                    None,
                )
                order = 999
            else:
                raw_name = s.attributes.get("friendly_name", eid).replace("Hue Bridge Automation:", "").strip()
                title, sub, ico, order = raw_name, "Hue Bridge routine", guess_automation_icon(raw_name), 999
                room_eid = next(
                    (r["entity"] for r in rooms if r["name"].lower().split("'")[0] in raw_name.lower()),
                    None,
                )
            all_automations.append((order, eid, title, sub, ico, room_eid))

        all_automations.sort(key=lambda x: (x[0], x[2]))
        for _, eid, title, sub, ico, room_eid in all_automations:
            if room_eid and room_eid in room_by_entity:
                room_by_entity[room_eid]["automations"].append((eid, title, sub, ico))

        # 6. Discover Hue Entertainment / Sync area entities
        sync_entities = sorted(
            s.entity_id for s in states
            if "entertainment_area" in s.entity_id
        )

        return rooms, zones, scenes_by_group, all_switches, all_sensors, all_automations, sync_entities

    def build(self) -> tuple[dict[str, Any], dict[str, Any]]:
        """Build the complete Lovelace dashboard config and return (config, summary)."""
        rooms, zones, scenes_by_group, all_switches, all_sensors, all_automations, sync_entities = self.discover()
        all_room_entities: list[str] = []
        for r in rooms:
            if r.get("is_custom"):
                if r.get("include_in_home_toggle", True):
                    all_room_entities.extend(e for e, _, _ in r["lights"])
            else:
                all_room_entities.append(r["entity"])
        all_room_entities = list(dict.fromkeys(all_room_entities))

        all_member_ids = list(dict.fromkeys([
            *(e for r in rooms for e, _, _ in r["lights"]),
            *(e for z in zones for e, _, _ in z["lights"]),
        ]))
        home_cards: list[dict[str, Any]] = [
            self._make_ambient_bg(member_entities=all_member_ids, ambient=True),
            self._make_tab_header("Home", all_room_entities=all_room_entities, show_all_toggle=True),
        ]
        if sync_entities:
            home_cards.append(self._make_sync_banner(sync_entities))
        self.room_cards = {}
        self.room_directory = []
        home_cards.append(self._make_section_label("Rooms"))
        for room in rooms:
            room_card = self._make_room_card(room)
            rid = room["room_id"]
            self.room_cards[rid] = room_card
            self.room_directory.append(
                {
                    "entity": rid,
                    "name": room["name"],
                    "kind": "custom" if room.get("is_custom") else "room",
                    "slug": room["slug"],
                }
            )
            home_cards.append(room_card)
        if zones:
            home_cards.append(self._make_section_label("Zones"))
            for zone in zones:
                zone_card = self._make_room_card(zone)
                zid = zone["room_id"]
                self.room_cards[zid] = zone_card
                self.room_directory.append(
                    {
                        "entity": zid,
                        "name": f"{zone['name']} (Zone)",
                        "kind": "zone",
                        "slug": zone["slug"],
                    }
                )
                home_cards.append(zone_card)
        home_cards.extend([self._make_bottom_spacer(), self._make_bottom_nav("home")])
        home_view = {
            "title": "Home",
            "path": "home",
            "icon": "mdi:home",
            "background": "#141416",
            "cards": [{"type": "vertical-stack", "cards": home_cards}],
        }

        auto_cards: list[dict[str, Any]] = [
            self._make_ambient_bg(ambient=False),
            self._make_tab_header("Automations"),
            self._make_section_label("Hue Bridge Routines"),
        ]
        for _, eid, title, sub, ico, _ in all_automations:
            auto_cards.append(self._make_automation_card(eid, title, sub, ico))
        auto_cards.extend([self._make_bottom_spacer(), self._make_bottom_nav("automations")])
        automations_view = {
            "title": "Automations",
            "path": "automations",
            "icon": "mdi:lightning-bolt",
            "background": "#141416",
            "cards": [{"type": "vertical-stack", "cards": auto_cards}],
        }

        sw_cards = [self._make_control_card(evs, lbl, bat, ico) for evs, lbl, bat, ico in all_switches]
        switches_stack: list[dict[str, Any]] = [
            self._make_ambient_bg(ambient=False),
            self._make_tab_header("Switches"),
            self._make_section_label("Hue Dimmer Switches & Buttons"),
            {
                "type": "grid", "square": False, "columns": 2, "cards": sw_cards,
                "card_mod": {"style": "#root > * { width: 100% !important; min-width: 0 !important; justify-self: stretch !important; } #root button-card { width: 100% !important; max-width: none !important; display: block !important; }"},
            },
        ]
        if all_sensors:
            sensor_cards = [
                self._make_sensor_card(pe, lbl, bat, tmp, lux, ico, humidity_entity=hum)
                for pe, lbl, bat, tmp, hum, lux, ico in all_sensors
            ]
            switches_stack.append(self._make_section_label("Sensors"))
            switches_stack.append({
                "type": "grid", "square": False, "columns": 2, "cards": sensor_cards,
                "card_mod": {"style": "#root > * { width: 100% !important; min-width: 0 !important; justify-self: stretch !important; } #root button-card { width: 100% !important; max-width: none !important; display: block !important; }"},
            })
        switches_stack.extend([self._make_bottom_spacer(), self._make_bottom_nav("switches")])
        switches_view = {
            "title": "Switches",
            "path": "switches",
            "icon": "mdi:remote",
            "background": "#141416",
            "cards": [{"type": "vertical-stack", "cards": switches_stack}],
        }

        views = (
            [home_view]
            + [self._make_room_view(r, scenes_by_group) for r in rooms]
            + [self._make_room_view(z, scenes_by_group) for z in zones]
            + [automations_view, switches_view]
        )
        config: dict[str, Any] = {"title": self.title, "views": views}
        if self.hide_header:
            config["kiosk_mode"] = {"hide_header": True}

        summary = {
            "url_path": self.url_path,
            "views": [v["path"] for v in views],
            "rooms": sum(1 for r in rooms if not r.get("is_custom")),
            "custom_rooms": sum(1 for r in rooms if r.get("is_custom")),
            "zones": len(zones),
            "lights": sum(len(r["lights"]) for r in rooms),
            "scenes": sum(len(v) for v in scenes_by_group.values()),
            "switches": len(all_switches),
            "sensors": len(all_sensors),
            "automations": len(all_automations),
            "sync_areas": len(sync_entities),
        }
        return config, summary
