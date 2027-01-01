"""Constants for the Hue-Style Lighting Dashboard integration."""

from homeassistant.const import Platform

DOMAIN = "hue_style_dashboard"
PLATFORMS: list[Platform] = [Platform.BUTTON, Platform.SENSOR]
SIGNAL_DASHBOARD_SYNCED = f"{DOMAIN}_synced"

CONF_URL_PATH = "url_path"
CONF_TITLE = "title"
CONF_ICON = "icon"
CONF_HIDE_HEADER = "hide_header"
CONF_AUTO_SYNC = "auto_sync"
CONF_STATUS_BAR_MIN_PX = "status_bar_min_px"
CONF_ROOM_TOP_SPACER_PX = "room_top_spacer_px"
CONF_WORDMARK_FONT = "wordmark_font"
CONF_BODY_FONT = "body_font"
CONF_OVERRIDES_PATH = "overrides_path"
CONF_SHOW_ZONES = "show_zones"
CONF_AUTO_INCLUDE_AREA_LIGHTS = "auto_include_area_lights"
CONF_AUTO_INCLUDE_AREA_SENSORS = "auto_include_area_sensors"
CONF_ROOM_EXTRAS = "room_extras"
CONF_ROOM_EXTRA_SENSORS = "room_extra_sensors"
CONF_HOME_EXTRA_ENTITIES = "home_extra_entities"
CONF_EXCLUDED_ENTITIES = "excluded_entities"
CONF_ROOM_CUSTOMIZATIONS = "room_customizations"
CONF_ENTITY_CUSTOMIZATIONS = "entity_customizations"
CONF_CUSTOM_ROOMS = "custom_rooms"
CONF_BRIDGE_HOST = "bridge_host"
CONF_BRIDGE_API_KEY = "bridge_api_key"

DEFAULT_URL_PATH = "hue-style"
DEFAULT_TITLE = "Lighting"
DEFAULT_ICON = "mdi:lightbulb-group"
DEFAULT_HIDE_HEADER = True
DEFAULT_AUTO_SYNC = True
DEFAULT_SHOW_ZONES = False
DEFAULT_AUTO_INCLUDE_AREA_LIGHTS = True
DEFAULT_AUTO_INCLUDE_AREA_SENSORS = True
DEFAULT_STATUS_BAR_MIN_PX = 44
DEFAULT_ROOM_TOP_SPACER_PX = 96
DEFAULT_WORDMARK_FONT = "'Archivo', 'Inter', sans-serif"
DEFAULT_BODY_FONT = "'Inter', Roboto, sans-serif"
DEFAULT_OVERRIDES_PATH = ""

SYNC_DEBOUNCE_SECONDS = 15

SERVICE_SYNC_DASHBOARD = "sync_dashboard"
SERVICE_TOGGLE_ROOM = "toggle_room"
SERVICE_TOGGLE_ALL = "toggle_all"
SERVICE_SET_SCENE_SPEED = "set_scene_speed"

# Built-in live-updating brightness slider & reusable room card JS module.
SLIDER_JS_URL = "/hue_style_dashboard/hue-style-slider.js"
SLIDER_JS_VERSION = "1.6.1"

# External HACS / Lovelace cards required for layout and controls (never bundled).
REQUIRED_RESOURCES = {
    "button-card": "button-card (v7+)",
    "card-mod": "lovelace-card-mod (v4+)",
    "kiosk-mode": "kiosk-mode (v16+)",
}

# Optional external icon pack; falls back to built-in MDI icons when not installed.
HUE_ICONS_RESOURCE_KEY = "hass-hue-icons"
