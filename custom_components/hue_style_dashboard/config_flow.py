"""Config and Options flow for Hue-Style Lighting Dashboard."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_AUTO_INCLUDE_AREA_LIGHTS,
    CONF_AUTO_INCLUDE_AREA_SENSORS,
    CONF_AUTO_SYNC,
    CONF_BODY_FONT,
    CONF_BRIDGE_API_KEY,
    CONF_BRIDGE_HOST,
    CONF_CUSTOM_ROOMS,
    CONF_ENTITY_CUSTOMIZATIONS,
    CONF_EXCLUDED_ENTITIES,
    CONF_HIDE_HEADER,
    CONF_HOME_EXTRA_ENTITIES,
    CONF_ICON,
    CONF_OVERRIDES_PATH,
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
    DEFAULT_AUTO_SYNC,
    DEFAULT_BODY_FONT,
    DEFAULT_HIDE_HEADER,
    DEFAULT_ICON,
    DEFAULT_OVERRIDES_PATH,
    DEFAULT_ROOM_TOP_SPACER_PX,
    DEFAULT_SHOW_ZONES,
    DEFAULT_STATUS_BAR_MIN_PX,
    DEFAULT_TITLE,
    DEFAULT_URL_PATH,
    DEFAULT_WORDMARK_FONT,
    DOMAIN,
)
from .hue_bridge import async_discover_hue_bridge_host, async_pair_hue_bridge
from .palettes import slugify

URL_PATH_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
EXTRA_DOMAINS = ["light", "switch", "input_boolean", "fan"]
SENSOR_DOMAINS = ["binary_sensor", "sensor"]
CUSTOMIZABLE_ENTITY_DOMAINS = ["light", "switch", "input_boolean", "fan", "binary_sensor", "sensor"]
EXCLUSION_DOMAINS = ["light", "binary_sensor", "sensor"]
NEW_CUSTOM_ROOM_SENTINEL = "__new__"


def _opt_field(key: str, suggested: Any = None) -> vol.Optional:
    if suggested is not None and suggested != "":
        return vol.Optional(key, description={"suggested_value": suggested})
    return vol.Optional(key)


def _build_schema(defaults: dict[str, Any], include_url_path: bool = True) -> vol.Schema:
    fields: dict[Any, Any] = {}
    if include_url_path:
        fields[vol.Required(CONF_URL_PATH, default=defaults.get(CONF_URL_PATH, DEFAULT_URL_PATH))] = selector.TextSelector()
    fields[vol.Required(CONF_TITLE, default=defaults.get(CONF_TITLE, DEFAULT_TITLE))] = selector.TextSelector()
    fields[vol.Required(CONF_ICON, default=defaults.get(CONF_ICON, DEFAULT_ICON))] = selector.IconSelector()
    fields[vol.Required(CONF_HIDE_HEADER, default=defaults.get(CONF_HIDE_HEADER, DEFAULT_HIDE_HEADER))] = selector.BooleanSelector()
    fields[vol.Required(CONF_AUTO_SYNC, default=defaults.get(CONF_AUTO_SYNC, DEFAULT_AUTO_SYNC))] = selector.BooleanSelector()
    fields[vol.Required(CONF_SHOW_ZONES, default=defaults.get(CONF_SHOW_ZONES, DEFAULT_SHOW_ZONES))] = selector.BooleanSelector()
    fields[
        vol.Required(
            CONF_AUTO_INCLUDE_AREA_LIGHTS,
            default=defaults.get(CONF_AUTO_INCLUDE_AREA_LIGHTS, DEFAULT_AUTO_INCLUDE_AREA_LIGHTS),
        )
    ] = selector.BooleanSelector()
    fields[
        vol.Required(
            CONF_AUTO_INCLUDE_AREA_SENSORS,
            default=defaults.get(CONF_AUTO_INCLUDE_AREA_SENSORS, DEFAULT_AUTO_INCLUDE_AREA_SENSORS),
        )
    ] = selector.BooleanSelector()
    fields[vol.Required(CONF_STATUS_BAR_MIN_PX, default=defaults.get(CONF_STATUS_BAR_MIN_PX, DEFAULT_STATUS_BAR_MIN_PX))] = selector.NumberSelector(
        selector.NumberSelectorConfig(min=0, max=80, step=2, unit_of_measurement="px", mode=selector.NumberSelectorMode.BOX)
    )
    fields[vol.Required(CONF_ROOM_TOP_SPACER_PX, default=defaults.get(CONF_ROOM_TOP_SPACER_PX, DEFAULT_ROOM_TOP_SPACER_PX))] = selector.NumberSelector(
        selector.NumberSelectorConfig(min=40, max=180, step=2, unit_of_measurement="px", mode=selector.NumberSelectorMode.BOX)
    )
    fields[vol.Optional(CONF_OVERRIDES_PATH, default=defaults.get(CONF_OVERRIDES_PATH, DEFAULT_OVERRIDES_PATH))] = selector.TextSelector()
    fields[vol.Optional(CONF_WORDMARK_FONT, default=defaults.get(CONF_WORDMARK_FONT, DEFAULT_WORDMARK_FONT))] = selector.TextSelector()
    fields[vol.Optional(CONF_BODY_FONT, default=defaults.get(CONF_BODY_FONT, DEFAULT_BODY_FONT))] = selector.TextSelector()
    return vol.Schema(fields)


class HueStyleConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Hue-Style Lighting Dashboard."""

    VERSION = 1

    def __init__(self) -> None:
        self._pending_data: dict[str, Any] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            url_path = user_input[CONF_URL_PATH].strip().lower()
            if not URL_PATH_RE.match(url_path):
                errors[CONF_URL_PATH] = "invalid_url_path"
            else:
                await self.async_set_unique_id(url_path)
                self._abort_if_unique_id_configured()
                self._pending_data = {
                    **user_input,
                    CONF_URL_PATH: url_path,
                    CONF_STATUS_BAR_MIN_PX: int(user_input[CONF_STATUS_BAR_MIN_PX]),
                    CONF_ROOM_TOP_SPACER_PX: int(user_input[CONF_ROOM_TOP_SPACER_PX]),
                    CONF_OVERRIDES_PATH: user_input.get(CONF_OVERRIDES_PATH, "").strip(),
                }
                return await self.async_step_hue_bridge()

        return self.async_show_form(
            step_id="user",
            data_schema=_build_schema(user_input or {}, include_url_path=True),
            errors=errors,
        )

    async def async_step_hue_bridge(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Optional Step 2: pair with a local Hue Bridge using its physical link button."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = (user_input.get(CONF_BRIDGE_HOST) or "").strip()
            if user_input.get("skip_pairing") or not host:
                return self.async_create_entry(title=self._pending_data[CONF_TITLE], data=self._pending_data)
            api_key, err = await async_pair_hue_bridge(self.hass, host)
            if err or not api_key:
                errors["base"] = err or "bridge_pairing_failed"
            else:
                clean_host = host.removeprefix("https://").removeprefix("http://").rstrip("/")
                data = {
                    **self._pending_data,
                    CONF_BRIDGE_HOST: clean_host,
                    CONF_BRIDGE_API_KEY: api_key,
                }
                return self.async_create_entry(title=data[CONF_TITLE], data=data)

        discovered = await async_discover_hue_bridge_host(self.hass)
        default_host = (user_input or {}).get(CONF_BRIDGE_HOST) or discovered or ""
        return self.async_show_form(
            step_id="hue_bridge",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_BRIDGE_HOST, default=default_host): selector.TextSelector(),
                    vol.Optional("skip_pairing", default=False): selector.BooleanSelector(),
                }
            ),
            errors=errors,
            description_placeholders={
                "discovered": discovered or "none found automatically — enter IP manually or skip"
            },
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return HueStyleOptionsFlow()


class HueStyleOptionsFlow(OptionsFlow):
    """Handle options flow for Hue-Style Lighting Dashboard."""

    def __init__(self) -> None:
        self._selected_room: str | None = None
        self._selected_entity: str | None = None
        self._selected_custom_slug: str | None = None

    def _discover_room_options(self, include_zones: bool = False) -> list[selector.SelectOptionDict]:
        """Return selectable Hue rooms, custom rooms, and optionally zones."""
        opts: list[selector.SelectOptionDict] = []
        hue_rooms = [
            s
            for s in self.hass.states.async_all("light")
            if s.attributes.get("is_hue_group") and s.attributes.get("hue_type") == "room"
        ]
        hue_rooms.sort(key=lambda s: str(s.attributes.get("friendly_name", s.entity_id)).lower())
        room_customs = self.config_entry.options.get(CONF_ROOM_CUSTOMIZATIONS) or {}
        for s in hue_rooms:
            base = str(s.attributes.get("friendly_name", s.entity_id))
            ov = room_customs.get(s.entity_id) or {}
            suffix = " (Hidden)" if ov.get("hidden") else ""
            opts.append(selector.SelectOptionDict(value=s.entity_id, label=f"{ov.get('name') or base}{suffix}"))

        custom_rooms = self.config_entry.options.get(CONF_CUSTOM_ROOMS) or {}
        for slug, cfg in sorted(custom_rooms.items()):
            rid = f"custom_room.{slugify(slug)}"
            base = str((cfg or {}).get("name") or slug)
            ov = room_customs.get(rid) or {}
            suffix = " (Custom, Hidden)" if ov.get("hidden") else " (Custom)"
            opts.append(selector.SelectOptionDict(value=rid, label=f"{ov.get('name') or base}{suffix}"))

        if include_zones:
            hue_zones = [
                s
                for s in self.hass.states.async_all("light")
                if s.attributes.get("is_hue_group") and s.attributes.get("hue_type") == "zone"
            ]
            hue_zones.sort(key=lambda s: str(s.attributes.get("friendly_name", s.entity_id)).lower())
            for s in hue_zones:
                base = str(s.attributes.get("friendly_name", s.entity_id))
                ov = room_customs.get(s.entity_id) or {}
                suffix = " (Zone, Hidden)" if ov.get("hidden") else " (Zone)"
                opts.append(selector.SelectOptionDict(value=s.entity_id, label=f"{ov.get('name') or base}{suffix}"))

        return opts

    def _room_display_name(self, room_id: str) -> str:
        if room_id.startswith("custom_room."):
            slug = room_id.removeprefix("custom_room.")
            cfg = (self.config_entry.options.get(CONF_CUSTOM_ROOMS) or {}).get(slug) or {}
            return str(cfg.get("name") or slug)
        st = self.hass.states.get(room_id)
        return str(st.attributes.get("friendly_name", room_id)) if st else room_id

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show options menu."""
        return self.async_show_menu(
            step_id="init",
            menu_options=[
                "general",
                "hue_bridge",
                "room_extras",
                "room_customize",
                "entity_customize",
                "custom_rooms",
                "exclusions",
                "home_toggle",
            ],
        )

    async def async_step_general(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Configure dashboard appearance, sync, and automatic area discovery."""
        if user_input is not None:
            options = {
                **self.config_entry.options,
                **user_input,
                CONF_STATUS_BAR_MIN_PX: int(user_input[CONF_STATUS_BAR_MIN_PX]),
                CONF_ROOM_TOP_SPACER_PX: int(user_input[CONF_ROOM_TOP_SPACER_PX]),
                CONF_OVERRIDES_PATH: user_input.get(CONF_OVERRIDES_PATH, "").strip(),
            }
            return self.async_create_entry(title="", data=options)

        current = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(
            step_id="general",
            data_schema=_build_schema(current, include_url_path=False),
        )

    async def async_step_hue_bridge(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Optionally pair with a local Hue Bridge using its physical link button."""
        errors: dict[str, str] = {}
        merged = {**self.config_entry.data, **self.config_entry.options}
        current_host = (merged.get(CONF_BRIDGE_HOST) or "").strip()
        is_paired = bool(current_host and (merged.get(CONF_BRIDGE_API_KEY) or "").strip())

        if user_input is not None:
            if is_paired and user_input.get("unpair"):
                options = {
                    **self.config_entry.options,
                    CONF_BRIDGE_HOST: "",
                    CONF_BRIDGE_API_KEY: "",
                }
                return self.async_create_entry(title="", data=options)

            host = (user_input.get(CONF_BRIDGE_HOST) or "").strip()
            if not host:
                errors[CONF_BRIDGE_HOST] = "invalid_bridge_host"
            else:
                api_key, err = await async_pair_hue_bridge(self.hass, host)
                if err or not api_key:
                    errors["base"] = err or "bridge_pairing_failed"
                else:
                    clean_host = host.removeprefix("https://").removeprefix("http://").rstrip("/")
                    options = {
                        **self.config_entry.options,
                        CONF_BRIDGE_HOST: clean_host,
                        CONF_BRIDGE_API_KEY: api_key,
                    }
                    return self.async_create_entry(title="", data=options)

        suggested_host = current_host
        if not suggested_host and user_input is None:
            suggested_host = await async_discover_hue_bridge_host(self.hass) or ""

        fields: dict[Any, Any] = {
            vol.Optional(
                CONF_BRIDGE_HOST,
                default=(user_input or {}).get(CONF_BRIDGE_HOST, suggested_host),
            ): selector.TextSelector(),
        }
        if is_paired:
            fields[vol.Optional("unpair", default=False)] = selector.BooleanSelector()

        return self.async_show_form(
            step_id="hue_bridge",
            data_schema=vol.Schema(fields),
            errors=errors,
            description_placeholders={
                "status": f"Paired with {current_host}" if is_paired else "Not paired (using Home Assistant defaults)"
            },
        )

    async def async_step_room_extras(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Select which room to add/edit extra lights, toggles, or sensors for."""
        room_opts = self._discover_room_options(include_zones=False)
        if not room_opts:
            return self.async_abort(reason="no_hue_rooms")

        if user_input is not None:
            self._selected_room = user_input["room_entity"]
            return await self.async_step_room_extras_edit()

        return self.async_show_form(
            step_id="room_extras",
            data_schema=vol.Schema(
                {
                    vol.Required("room_entity", default=room_opts[0]["value"]): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=room_opts,
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
        )

    async def async_step_room_extras_edit(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Multi-select extra lights/toggles and extra sensors for the chosen room."""
        room_id = self._selected_room
        if not room_id:
            return await self.async_step_room_extras()

        room_name = self._room_display_name(room_id)
        room_extras = {
            k: list(v)
            for k, v in (self.config_entry.options.get(CONF_ROOM_EXTRAS) or {}).items()
            if isinstance(v, (list, tuple))
        }
        room_sensors = {
            k: list(v)
            for k, v in (self.config_entry.options.get(CONF_ROOM_EXTRA_SENSORS) or {}).items()
            if isinstance(v, (list, tuple))
        }

        if user_input is not None:
            picked_entities = list(dict.fromkeys(user_input.get("entities") or []))
            if picked_entities:
                room_extras[room_id] = picked_entities
            else:
                room_extras.pop(room_id, None)

            picked_sensors = list(dict.fromkeys(user_input.get("sensors") or []))
            if picked_sensors:
                room_sensors[room_id] = picked_sensors
            else:
                room_sensors.pop(room_id, None)

            options = {
                **self.config_entry.options,
                CONF_ROOM_EXTRAS: room_extras,
                CONF_ROOM_EXTRA_SENSORS: room_sensors,
            }
            return self.async_create_entry(title="", data=options)

        return self.async_show_form(
            step_id="room_extras_edit",
            description_placeholders={"room_name": room_name},
            data_schema=vol.Schema(
                {
                    vol.Optional("entities", default=room_extras.get(room_id, [])): selector.EntitySelector(
                        selector.EntitySelectorConfig(domain=EXTRA_DOMAINS, multiple=True)
                    ),
                    vol.Optional("sensors", default=room_sensors.get(room_id, [])): selector.EntitySelector(
                        selector.EntitySelectorConfig(domain=SENSOR_DOMAINS, multiple=True)
                    ),
                }
            ),
        )

    async def async_step_room_customize(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Select a room or zone to rename, re-icon, reorder, or hide."""
        room_opts = self._discover_room_options(include_zones=True)
        if not room_opts:
            return self.async_abort(reason="no_hue_rooms")

        if user_input is not None:
            self._selected_room = user_input["room_entity"]
            return await self.async_step_room_customize_edit()

        return self.async_show_form(
            step_id="room_customize",
            data_schema=vol.Schema(
                {
                    vol.Required("room_entity", default=room_opts[0]["value"]): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=room_opts,
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
        )

    async def async_step_room_customize_edit(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Edit display name, icon, sort order, or visibility for the chosen room."""
        room_id = self._selected_room
        if not room_id:
            return await self.async_step_room_customize()

        room_name = self._room_display_name(room_id)
        all_ov = {
            k: dict(v)
            for k, v in (self.config_entry.options.get(CONF_ROOM_CUSTOMIZATIONS) or {}).items()
            if isinstance(v, dict)
        }
        cur = all_ov.get(room_id, {})

        if user_input is not None:
            if user_input.get("reset"):
                all_ov.pop(room_id, None)
            else:
                new_ov: dict[str, Any] = {}
                if (nm := (user_input.get("name") or "").strip()):
                    new_ov["name"] = nm
                if (ico := (user_input.get("icon") or "").strip()):
                    new_ov["icon"] = ico
                if user_input.get("order") is not None:
                    new_ov["order"] = int(user_input["order"])
                if user_input.get("hidden"):
                    new_ov["hidden"] = True
                if new_ov:
                    all_ov[room_id] = new_ov
                else:
                    all_ov.pop(room_id, None)

            options = {
                **self.config_entry.options,
                CONF_ROOM_CUSTOMIZATIONS: all_ov,
            }
            return self.async_create_entry(title="", data=options)

        return self.async_show_form(
            step_id="room_customize_edit",
            description_placeholders={"room_name": room_name},
            data_schema=vol.Schema(
                {
                    _opt_field("name", cur.get("name")): selector.TextSelector(),
                    _opt_field("icon", cur.get("icon")): selector.IconSelector(),
                    _opt_field("order", cur.get("order")): selector.NumberSelector(
                        selector.NumberSelectorConfig(min=1, max=999, step=1, mode=selector.NumberSelectorMode.BOX)
                    ),
                    vol.Optional("hidden", default=bool(cur.get("hidden", False))): selector.BooleanSelector(),
                    vol.Optional("reset", default=False): selector.BooleanSelector(),
                }
            ),
        )

    async def async_step_entity_customize(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Select any light, plug, toggle, or sensor to rename or change its icon."""
        if user_input is not None:
            self._selected_entity = user_input["entity_id"]
            return await self.async_step_entity_customize_edit()

        return self.async_show_form(
            step_id="entity_customize",
            data_schema=vol.Schema(
                {
                    vol.Required("entity_id"): selector.EntitySelector(
                        selector.EntitySelectorConfig(domain=CUSTOMIZABLE_ENTITY_DOMAINS)
                    )
                }
            ),
        )

    async def async_step_entity_customize_edit(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Edit custom display name and icon for the chosen entity."""
        entity_id = self._selected_entity
        if not entity_id:
            return await self.async_step_entity_customize()

        st = self.hass.states.get(entity_id)
        entity_name = str(st.attributes.get("friendly_name", entity_id)) if st else entity_id
        all_ov = {
            k: dict(v)
            for k, v in (self.config_entry.options.get(CONF_ENTITY_CUSTOMIZATIONS) or {}).items()
            if isinstance(v, dict)
        }
        cur = all_ov.get(entity_id, {})

        if user_input is not None:
            if user_input.get("reset"):
                all_ov.pop(entity_id, None)
            else:
                new_ov: dict[str, Any] = {}
                if (nm := (user_input.get("name") or "").strip()):
                    new_ov["name"] = nm
                if (ico := (user_input.get("icon") or "").strip()):
                    new_ov["icon"] = ico
                if new_ov:
                    all_ov[entity_id] = new_ov
                else:
                    all_ov.pop(entity_id, None)

            options = {
                **self.config_entry.options,
                CONF_ENTITY_CUSTOMIZATIONS: all_ov,
            }
            return self.async_create_entry(title="", data=options)

        return self.async_show_form(
            step_id="entity_customize_edit",
            description_placeholders={"entity_name": f"{entity_name} ({entity_id})"},
            data_schema=vol.Schema(
                {
                    _opt_field("name", cur.get("name")): selector.TextSelector(),
                    _opt_field("icon", cur.get("icon")): selector.IconSelector(),
                    vol.Optional("reset", default=False): selector.BooleanSelector(),
                }
            ),
        )

    async def async_step_custom_rooms(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Create a new custom (non-Hue) room or pick an existing one to edit/delete."""
        existing = self.config_entry.options.get(CONF_CUSTOM_ROOMS) or {}
        if not existing:
            self._selected_custom_slug = NEW_CUSTOM_ROOM_SENTINEL
            return await self.async_step_custom_room_edit()

        if user_input is not None:
            self._selected_custom_slug = user_input["custom_room"]
            return await self.async_step_custom_room_edit()

        opts = [selector.SelectOptionDict(value=NEW_CUSTOM_ROOM_SENTINEL, label="Create new custom room")]
        for slug, cfg in sorted(existing.items()):
            label = str((cfg or {}).get("name") or slug)
            opts.append(selector.SelectOptionDict(value=slug, label=f"Edit: {label}"))

        return self.async_show_form(
            step_id="custom_rooms",
            data_schema=vol.Schema(
                {
                    vol.Required("custom_room", default=NEW_CUSTOM_ROOM_SENTINEL): selector.SelectSelector(
                        selector.SelectSelectorConfig(options=opts, mode=selector.SelectSelectorMode.DROPDOWN)
                    )
                }
            ),
        )

    async def async_step_custom_room_edit(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Create, update, or delete a custom (non-Hue) room."""
        is_new = not self._selected_custom_slug or self._selected_custom_slug == NEW_CUSTOM_ROOM_SENTINEL
        all_custom = {
            k: dict(v)
            for k, v in (self.config_entry.options.get(CONF_CUSTOM_ROOMS) or {}).items()
            if isinstance(v, dict)
        }
        cur = {} if is_new else all_custom.get(self._selected_custom_slug or "", {})
        errors: dict[str, str] = {}

        if user_input is not None:
            if not is_new and user_input.get("delete_room"):
                slug_to_del = self._selected_custom_slug or ""
                all_custom.pop(slug_to_del, None)
                options = {
                    **self.config_entry.options,
                    CONF_CUSTOM_ROOMS: all_custom,
                }
                return self.async_create_entry(title="", data=options)

            name = (user_input.get("name") or "").strip()
            entities = list(dict.fromkeys(user_input.get("entities") or []))
            area_id = (user_input.get("area_id") or "").strip() or None
            if not name:
                errors["name"] = "invalid_room_name"
            elif not entities and not area_id:
                errors["entities"] = "room_needs_entities_or_area"
            else:
                slug = slugify(name) if is_new else (self._selected_custom_slug or slugify(name))
                if is_new and slug in all_custom:
                    idx = 2
                    while f"{slug}-{idx}" in all_custom:
                        idx += 1
                    slug = f"{slug}-{idx}"
                all_custom[slug] = {
                    "name": name,
                    "icon": (user_input.get("icon") or "").strip(),
                    "area_id": area_id or "",
                    "entities": entities,
                    "include_in_home_toggle": bool(user_input.get("include_in_home_toggle", True)),
                }
                options = {
                    **self.config_entry.options,
                    CONF_CUSTOM_ROOMS: all_custom,
                }
                return self.async_create_entry(title="", data=options)

        fields: dict[Any, Any] = {
            vol.Required("name", default=(user_input or cur).get("name", "")): selector.TextSelector(),
            _opt_field("icon", (user_input or cur).get("icon")): selector.IconSelector(),
            _opt_field("area_id", (user_input or cur).get("area_id")): selector.AreaSelector(),
            vol.Optional("entities", default=(user_input or cur).get("entities", [])): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=EXTRA_DOMAINS, multiple=True)
            ),
            vol.Optional(
                "include_in_home_toggle",
                default=bool((user_input or cur).get("include_in_home_toggle", True)),
            ): selector.BooleanSelector(),
        }
        if not is_new:
            fields[vol.Optional("delete_room", default=False)] = selector.BooleanSelector()

        return self.async_show_form(
            step_id="custom_room_edit",
            data_schema=vol.Schema(fields),
            errors=errors,
        )

    async def async_step_exclusions(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Select entities to exclude from automatic area light & sensor discovery."""
        if user_input is not None:
            options = {
                **self.config_entry.options,
                CONF_EXCLUDED_ENTITIES: list(dict.fromkeys(user_input.get(CONF_EXCLUDED_ENTITIES) or [])),
            }
            return self.async_create_entry(title="", data=options)

        current = list(self.config_entry.options.get(CONF_EXCLUDED_ENTITIES) or [])
        return self.async_show_form(
            step_id="exclusions",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_EXCLUDED_ENTITIES, default=current): selector.EntitySelector(
                        selector.EntitySelectorConfig(domain=EXCLUSION_DOMAINS, multiple=True)
                    )
                }
            ),
        )

    async def async_step_home_toggle(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Multi-select extra entities controlled by the Home header toggle."""
        if user_input is not None:
            options = {
                **self.config_entry.options,
                CONF_HOME_EXTRA_ENTITIES: list(dict.fromkeys(user_input.get(CONF_HOME_EXTRA_ENTITIES) or [])),
            }
            return self.async_create_entry(title="", data=options)

        current = list(self.config_entry.options.get(CONF_HOME_EXTRA_ENTITIES) or [])
        return self.async_show_form(
            step_id="home_toggle",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_HOME_EXTRA_ENTITIES, default=current): selector.EntitySelector(
                        selector.EntitySelectorConfig(domain=EXTRA_DOMAINS, multiple=True)
                    )
                }
            ),
        )
