"""Config and Options flow for Hue-Style Lighting Dashboard."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_AUTO_SYNC,
    CONF_BODY_FONT,
    CONF_HIDE_HEADER,
    CONF_ICON,
    CONF_OVERRIDES_PATH,
    CONF_ROOM_TOP_SPACER_PX,
    CONF_SHOW_ZONES,
    CONF_STATUS_BAR_MIN_PX,
    CONF_TITLE,
    CONF_URL_PATH,
    CONF_WORDMARK_FONT,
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

URL_PATH_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


def _build_schema(defaults: dict[str, Any], include_url_path: bool = True) -> vol.Schema:
    fields: dict[Any, Any] = {}
    if include_url_path:
        fields[vol.Required(CONF_URL_PATH, default=defaults.get(CONF_URL_PATH, DEFAULT_URL_PATH))] = selector.TextSelector()
    fields[vol.Required(CONF_TITLE, default=defaults.get(CONF_TITLE, DEFAULT_TITLE))] = selector.TextSelector()
    fields[vol.Required(CONF_ICON, default=defaults.get(CONF_ICON, DEFAULT_ICON))] = selector.IconSelector()
    fields[vol.Required(CONF_HIDE_HEADER, default=defaults.get(CONF_HIDE_HEADER, DEFAULT_HIDE_HEADER))] = selector.BooleanSelector()
    fields[vol.Required(CONF_AUTO_SYNC, default=defaults.get(CONF_AUTO_SYNC, DEFAULT_AUTO_SYNC))] = selector.BooleanSelector()
    fields[vol.Required(CONF_SHOW_ZONES, default=defaults.get(CONF_SHOW_ZONES, DEFAULT_SHOW_ZONES))] = selector.BooleanSelector()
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

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            url_path = user_input[CONF_URL_PATH].strip().lower()
            if not URL_PATH_RE.match(url_path):
                errors[CONF_URL_PATH] = "invalid_url_path"
            else:
                await self.async_set_unique_id(url_path)
                self._abort_if_unique_id_configured()
                data = {
                    **user_input,
                    CONF_URL_PATH: url_path,
                    CONF_STATUS_BAR_MIN_PX: int(user_input[CONF_STATUS_BAR_MIN_PX]),
                    CONF_ROOM_TOP_SPACER_PX: int(user_input[CONF_ROOM_TOP_SPACER_PX]),
                    CONF_OVERRIDES_PATH: user_input.get(CONF_OVERRIDES_PATH, "").strip(),
                }
                return self.async_create_entry(title=data[CONF_TITLE], data=data)

        return self.async_show_form(
            step_id="user",
            data_schema=_build_schema(user_input or {}, include_url_path=True),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return HueStyleOptionsFlow()


class HueStyleOptionsFlow(OptionsFlow):
    """Handle options flow for Hue-Style Lighting Dashboard."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            options = {
                **user_input,
                CONF_STATUS_BAR_MIN_PX: int(user_input[CONF_STATUS_BAR_MIN_PX]),
                CONF_ROOM_TOP_SPACER_PX: int(user_input[CONF_ROOM_TOP_SPACER_PX]),
                CONF_OVERRIDES_PATH: user_input.get(CONF_OVERRIDES_PATH, "").strip(),
            }
            return self.async_create_entry(title="", data=options)

        current = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(
            step_id="init",
            data_schema=_build_schema(current, include_url_path=False),
        )
