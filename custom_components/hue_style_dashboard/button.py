"""Button platform for Hue-Style Lighting Dashboard."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import async_sync_entry
from .const import CONF_TITLE, DEFAULT_TITLE, DOMAIN


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Sync Dashboard button entity."""
    async_add_entities([HueStyleSyncButton(entry)])


class HueStyleSyncButton(ButtonEntity):
    """Button entity to manually trigger a dashboard sync from Devices & Services."""

    _attr_has_entity_name = True
    _attr_name = "Sync dashboard"
    _attr_icon = "mdi:refresh"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        title = entry.options.get(CONF_TITLE) or entry.data.get(CONF_TITLE) or DEFAULT_TITLE
        self._attr_unique_id = f"{entry.entry_id}_sync_dashboard"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=f"{title} Dashboard",
            manufacturer="Hue-Style Lighting Dashboard",
            model="Auto-Synced Lovelace Dashboard",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_press(self) -> None:
        """Re-sync the dashboard immediately."""
        await async_sync_entry(self.hass, self._entry)
