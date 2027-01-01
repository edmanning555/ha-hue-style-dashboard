"""Diagnostic sensor platform for Hue-Style Lighting Dashboard."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_TITLE, DEFAULT_TITLE, DOMAIN, SIGNAL_DASHBOARD_SYNCED


def _build_device_info(entry: ConfigEntry) -> DeviceInfo:
    title = entry.options.get(CONF_TITLE) or entry.data.get(CONF_TITLE) or DEFAULT_TITLE
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=f"{title} Dashboard",
        manufacturer="Hue-Style Lighting Dashboard",
        model="Auto-Synced Lovelace Dashboard",
        entry_type=DeviceEntryType.SERVICE,
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up diagnostic status sensors for the dashboard."""
    async_add_entities(
        [
            HueStyleLastSyncSensor(entry),
            HueStyleCountSensor(entry, "rooms", "Discovered rooms", "mdi:floor-plan"),
            HueStyleCountSensor(entry, "lights", "Discovered lights", "mdi:lightbulb-group"),
        ]
    )


class _HueStyleBaseSensor(SensorEntity):
    """Base diagnostic sensor refreshed on dashboard sync events."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._attr_device_info = _build_device_info(entry)

    def _last_sync_record(self) -> dict[str, Any]:
        return (
            self.hass.data.get(DOMAIN, {})
            .get("_last_sync", {})
            .get(self._entry.entry_id, {})
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                f"{SIGNAL_DASHBOARD_SYNCED}_{self._entry.entry_id}",
                self._handle_synced,
            )
        )

    @callback
    def _handle_synced(self) -> None:
        self.async_write_ha_state()


class HueStyleLastSyncSensor(_HueStyleBaseSensor):
    """Timestamp of the most recent dashboard sync with full discovery counts."""

    _attr_name = "Last synced"
    _attr_icon = "mdi:clock-check-outline"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, entry: ConfigEntry) -> None:
        super().__init__(entry)
        self._attr_unique_id = f"{entry.entry_id}_last_synced"

    @property
    def native_value(self) -> datetime | None:
        ts = self._last_sync_record().get("timestamp")
        return ts if isinstance(ts, datetime) else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        summary = self._last_sync_record().get("summary")
        if not isinstance(summary, dict):
            return {}
        return {
            "url_path": summary.get("url_path"),
            "rooms": summary.get("rooms", 0),
            "custom_rooms": summary.get("custom_rooms", 0),
            "zones": summary.get("zones", 0),
            "lights": summary.get("lights", 0),
            "scenes": summary.get("scenes", 0),
            "switches": summary.get("switches", 0),
            "sensors": summary.get("sensors", 0),
            "automations": summary.get("automations", 0),
            "sync_areas": summary.get("sync_areas", 0),
        }


class HueStyleCountSensor(_HueStyleBaseSensor):
    """Diagnostic counter sensor for rooms or lights."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        entry: ConfigEntry,
        summary_key: str,
        name: str,
        icon: str,
    ) -> None:
        super().__init__(entry)
        self._summary_key = summary_key
        self._attr_name = name
        self._attr_icon = icon
        self._attr_unique_id = f"{entry.entry_id}_{summary_key}_count"

    @property
    def native_value(self) -> int | None:
        summary = self._last_sync_record().get("summary")
        if not isinstance(summary, dict):
            return None
        if self._summary_key == "rooms":
            return int(summary.get("rooms", 0)) + int(summary.get("custom_rooms", 0))
        val = summary.get(self._summary_key)
        return int(val) if val is not None else None
