"""Native Home Assistant discovery and Lovelace dashboard builder for Hue-Style Lighting Dashboard."""

from __future__ import annotations

from collections import defaultdict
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
    CONF_BODY_FONT,
    CONF_HIDE_HEADER,
    CONF_ROOM_TOP_SPACER_PX,
    CONF_SHOW_ZONES,
    CONF_STATUS_BAR_MIN_PX,
    CONF_TITLE,
    CONF_URL_PATH,
    CONF_WORDMARK_FONT,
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

ROOM_ARCHETYPE_ICONS: dict[str, tuple[str, str]] = {
    "living_room": ("hue:room-living", "mdi:sofa"),
    "lounge": ("hue:room-living", "mdi:sofa"),
    "kitchen": ("hue:room-kitchen", "mdi:pot-steam"),
    "dining": ("hue:room-dining", "mdi:silverware-fork-knife"),
    "bedroom": ("hue:room-bedroom", "mdi:bed"),
    "guest_room": ("hue:room-bedroom", "mdi:bed"),
    "kids_bedroom": ("mdi:teddy-bear", "mdi:teddy-bear"),
    "nursery": ("mdi:teddy-bear", "mdi:teddy-bear"),
    "bathroom": ("hue:room-bathroom", "mdi:shower"),
    "toilet": ("hue:room-bathroom", "mdi:toilet"),
    "office": ("hue:room-office", "mdi:desk"),
    "computer": ("hue:room-office", "mdi:desk"),
    "hallway": ("hue:room-hallway", "mdi:door-open"),
    "staircase": ("hue:room-staircase", "mdi:stairs"),
    "garage": ("hue:room-garage", "mdi:garage"),
    "garden": ("mdi:forest", "mdi:forest"),
    "terrace": ("mdi:forest", "mdi:forest"),
    "balcony": ("mdi:forest", "mdi:balcony"),
    "porch": ("hue:room-frontdoor", "mdi:door"),
    "front_door": ("hue:room-frontdoor", "mdi:door"),
    "gym": ("hue:room-gym", "mdi:dumbbell"),
    "recreation": ("hue:room-recreation", "mdi:gamepad-variant"),
    "tv": ("hue:room-tv", "mdi:television"),
    "music": ("hue:room-music", "mdi:music"),
    "laundry_room": ("hue:room-laundry", "mdi:washing-machine"),
    "storage": ("hue:room-storage", "mdi:archive"),
    "closet": ("hue:room-closet", "mdi:wardrobe"),
    "attic": ("hue:room-attic", "mdi:home-roof"),
}

LIGHT_ARCHETYPE_ICONS: dict[str, tuple[str, str]] = {
    "hue_iris": ("hue:iris", "mdi:lamp"),
    "hue_bloom": ("hue:bloom", "mdi:lamp"),
    "hue_lily": ("hue:lily", "mdi:spotlight-beam"),
    "hue_play": ("hue:play-bar", "mdi:led-strip"),
    "hue_go": ("hue:go", "mdi:lamp"),
    "hue_lightstrip": ("hue:lightstrip", "mdi:led-strip-variant"),
    "hue_lightstrip_tv": ("hue:lightstrip", "mdi:led-strip-variant"),
    "hue_lightstrip_pc": ("hue:lightstrip", "mdi:led-strip-variant"),
    "hue_signe": ("hue:floor-shade", "mdi:floor-lamp"),
    "hue_tube": ("hue:lightstrip", "mdi:lightbulb-fluorescent-tube"),
    "ceiling_round": ("hue:ceiling-round", "mdi:ceiling-light"),
    "ceiling_square": ("hue:ceiling-square", "mdi:ceiling-light"),
    "ceiling_horizontal": ("hue:ceiling-round", "mdi:ceiling-light"),
    "ceiling_tube": ("hue:ceiling-round", "mdi:ceiling-light"),
    "rec_ceiling": ("hue:recessed-ceiling", "mdi:ceiling-light"),
    "spot_bulb": ("hue:bulb-spot", "mdi:spotlight"),
    "flood_bulb": ("hue:bulb-flood", "mdi:spotlight-beam"),
    "pendant_round": ("hue:pendant-round", "mdi:ceiling-light-outline"),
    "pendant_long": ("hue:pendant-long", "mdi:ceiling-light-outline"),
    "table_shade": ("hue:desk-lamp", "mdi:lamp"),
    "table_wash": ("hue:desk-lamp", "mdi:lamp"),
    "floor_shade": ("hue:floor-shade", "mdi:floor-lamp"),
    "floor_lantern": ("hue:floor-lantern", "mdi:floor-lamp"),
    "wall_lantern": ("hue:wall-lantern", "mdi:wall-sconce"),
    "wall_shade": ("hue:wall-shade", "mdi:wall-sconce"),
    "candle_bulb": ("hue:bulb-candle", "mdi:candle"),
    "classic_bulb": ("hue:bulb-classic", "mdi:lightbulb"),
    "sultan_bulb": ("hue:bulb-classic", "mdi:lightbulb"),
    "vintage_bulb": ("hue:bulb-filament", "mdi:lightbulb-outline"),
    "plug": ("hue:plug", "mdi:power-socket-eu"),
}


def icon_for_room_archetype(archetype: str | None, use_hue_icons: bool) -> str | None:
    if not archetype or archetype not in ROOM_ARCHETYPE_ICONS:
        return None
    hue_ico, mdi_ico = ROOM_ARCHETYPE_ICONS[archetype]
    return hue_ico if use_hue_icons else mdi_ico


def icon_for_light_archetype(archetype: str | None, use_hue_icons: bool) -> str | None:
    if not archetype or archetype not in LIGHT_ARCHETYPE_ICONS:
        return None
    hue_ico, mdi_ico = LIGHT_ARCHETYPE_ICONS[archetype]
    return hue_ico if use_hue_icons else mdi_ico


def slugify(text: str) -> str:
    """Convert a room name into a URL-safe Lovelace view slug."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "room"


def guess_room_icon(name: str, use_hue_icons: bool = True) -> str:
    """Pick a room icon from a room's display name (falls back to MDI if hass-hue-icons is not installed)."""
    n = name.lower()
    if any(k in n for k in ("kid", "nursery", "child")):
        return "mdi:teddy-bear"
    if "bed" in n:
        return "hue:room-bedroom" if use_hue_icons else "mdi:bed"
    if "bath" in n or "shower" in n or "toilet" in n:
        return "hue:room-bathroom" if use_hue_icons else "mdi:shower"
    if "kitchen" in n:
        return "hue:room-kitchen" if use_hue_icons else "mdi:pot-steam"
    if any(k in n for k in ("lounge", "living", "sofa")):
        return "hue:room-living" if use_hue_icons else "mdi:sofa"
    if "dining" in n:
        return "hue:room-dining" if use_hue_icons else "mdi:silverware-fork-knife"
    if any(k in n for k in ("office", "study", "desk")):
        return "hue:room-office" if use_hue_icons else "mdi:desk"
    if any(k in n for k in ("conservatory", "garden", "patio", "outdoor")):
        return "mdi:forest"
    if "hall" in n:
        return "hue:room-hallway" if use_hue_icons else "mdi:door-open"
    if "garage" in n:
        return "hue:room-garage" if use_hue_icons else "mdi:garage"
    return "hue:room-other" if use_hue_icons else "mdi:home-lightbulb"


def guess_light_icon(name: str, use_hue_icons: bool = True) -> str:
    """Pick a fixture icon from a light's display name (falls back to MDI if hass-hue-icons is not installed)."""
    n = name.lower()
    if "fairy" in n:
        return "mdi:string-lights"
    if not use_hue_icons:
        if "strip" in n:
            return "mdi:led-strip-variant"
        if any(k in n for k in ("desk", "bedside", "table")):
            return "mdi:lamp"
        if any(k in n for k in ("ceiling", "panel", "tento", "spot")):
            return "mdi:ceiling-light"
        return "mdi:lightbulb"
    if "iris" in n:
        return "hue:iris"
    if "bloom" in n:
        return "hue:bloom"
    if "lily" in n or "mood" in n:
        return "hue:lily"
    if "play" in n:
        return "hue:play-bar"
    if "go" in n:
        return "hue:go"
    if "strip" in n:
        return "hue:lightstrip"
    if any(k in n for k in ("desk", "bedside", "table")):
        return "hue:desk-lamp"
    if any(k in n for k in ("ceiling", "panel", "tento", "spot")):
        return "hue:ceiling-round"
    return "hue:bulb-classic"


def guess_switch_icon(model: str | None, use_hue_icons: bool = True) -> str:
    """Pick a switch/accessory icon from the device model string."""
    m = (model or "").lower()
    if not use_hue_icons:
        if "dial" in m:
            return "mdi:dialpad"
        if "button" in m:
            return "mdi:gesture-tap-button"
        return "mdi:remote"
    if "dial" in m:
        return "hue:tap-dial"
    if "button" in m:
        return "hue:button"
    return "hue:dimmer-switch"


def guess_automation_icon(name: str) -> str:
    """Pick an icon for a Hue Bridge automation routine."""
    n = name.lower()
    if "wake" in n:
        return "mdi:weather-sunset-up"
    if "sleep" in n or "bedtime" in n:
        return "mdi:sleep"
    if "sunset" in n or "evening" in n:
        return "mdi:weather-sunset"
    if "night" in n:
        return "mdi:weather-night"
    if "timer" in n:
        return "mdi:bell-ring-outline"
    if "mimic" in n or "away" in n:
        return "mdi:home-account"
    return "mdi:clock-outline"


SCENE_STYLES: dict[str, tuple[str, str, str]] = {
    "energise": ("radial-gradient(circle at 30% 30%, #d4f4ff, #5cc2ec)", "#1f5a75", "mdi:white-balance-sunny"),
    "concentrate": ("radial-gradient(circle at 30% 30%, #eef9ff, #9dd4ea)", "#306173", "mdi:target"),
    "read": ("radial-gradient(circle at 30% 30%, #fff6d6, #f5cd79)", "#7a612c", "mdi:book-open-variant"),
    "relax": ("radial-gradient(circle at 30% 30%, #ffe08a, #f3a127)", "#7a4d0e", "mdi:yin-yang"),
    "rest": ("radial-gradient(circle at 30% 30%, #ff9a2e, #c94c02)", "#a14600", "mdi:sleep"),
    "nightlight": ("radial-gradient(circle at 30% 30%, #ff6a2b, #8b1e0a)", "#661908", "mdi:weather-night"),
    "super dark": ("radial-gradient(circle at 30% 30%, #ff1e1e, #7a0000)", "#590000", "mdi:moon-waning-crescent"),
    "bright": ("radial-gradient(circle at 30% 30%, #ffffff, #ffe8a3)", "#7c6b35", "mdi:brightness-7"),
    "dimmed": ("radial-gradient(circle at 30% 30%, #d9a05b, #7a4b1e)", "#4a2d12", "mdi:brightness-5"),
    "natural light": ("radial-gradient(circle at 30% 30%, #fff5e0, #ffd485)", "#7d6029", "mdi:sun-clock"),
    "lily": ("radial-gradient(circle at 30% 30%, #ff9ec4, #f2b45e)", "#7a3b52", "mdi:flower"),
    "rio": ("radial-gradient(circle at 30% 30%, #ff4f81, #3b1332)", "#6b1b42", "mdi:shimmer"),
    "savanna sunset": ("radial-gradient(circle at 30% 30%, #ff7e5f, #9a244f)", "#7a253a", "mdi:weather-sunset"),
    "tropical twilight": ("radial-gradient(circle at 30% 30%, #f093fb, #4b6cb7)", "#48356b", "mdi:weather-sunset-down"),
    "arctic aurora": ("radial-gradient(circle at 30% 30%, #43e97b, #38b6ff)", "#165947", "mdi:aurora"),
    "soho": ("linear-gradient(135deg, #43e97b 0%, #38b6ff 28%, #a64dff 62%, #ff2e88 100%)", "linear-gradient(135deg, #3fd0c9 0%, #8f2eff 52%, #e61c72 100%)", "mdi:city-variant"),
    "amber bloom": ("radial-gradient(circle at 30% 30%, #ffb347, #b84a14)", "linear-gradient(135deg, #ff9933 0%, #b84a14 100%)", "mdi:flower-outline"),
    "dreamy dusk": ("radial-gradient(circle at 30% 30%, #ff6b8b, #b35a38)", "linear-gradient(180deg, #ff6b7a 0%, #c9684b 52%, #7a4224 100%)", "mdi:star-four-points"),
    "arise": ("radial-gradient(circle at 30% 30%, #ffd280, #5da9e9)", "#5f4c28", "mdi:weather-sunrise"),
    "blossom": ("radial-gradient(circle at 30% 30%, #ffb7c5, #d46a8c)", "#6e3448", "mdi:flower-tulip"),
    "baby's breath": ("radial-gradient(circle at 30% 30%, #f3f7ff, #ffd6e0)", "#5c5966", "mdi:dots-grid"),
    "blue lagoon": ("radial-gradient(circle at 30% 30%, #00d2ff, #005b96)", "linear-gradient(135deg, #00b4db 0%, #005b96 100%)", "mdi:waves"),
    "forest adventure": ("radial-gradient(circle at 30% 30%, #6dd47e, #1d5c32)", "#1e4d2d", "mdi:pine-tree"),
    "glitz and glam": ("radial-gradient(circle at 30% 30%, #ffd700, #9b4dca)", "#693770", "mdi:diamond-stone"),
    "glowing grins": ("radial-gradient(circle at 30% 30%, #ff9933, #660066)", "#663311", "mdi:emoticon-happy-outline"),
    "golden hours": ("radial-gradient(circle at 30% 30%, #ffe066, #cc6600)", "#784208", "mdi:weather-sunny-alert"),
    "nature's colours": ("radial-gradient(circle at 30% 30%, #a8e063, #56ab2f)", "#355c22", "mdi:leaf"),
    "night-time": ("radial-gradient(circle at 30% 30%, #4b6cb7, #182848)", "#1f3052", "mdi:weather-night"),
    "pensive": ("radial-gradient(circle at 30% 30%, #89f7fe, #66a6ff)", "#2c4c70", "mdi:cloud-outline"),
    "precious": ("radial-gradient(circle at 30% 30%, #e0c3fc, #8ec5fc)", "#4b4a70", "mdi:star-four-points"),
    "promise": ("radial-gradient(circle at 30% 30%, #fbc2eb, #a6c1ee)", "#5a4d70", "mdi:heart-outline"),
    "sunflare": ("radial-gradient(circle at 30% 30%, #fceabb, #f8b500)", "#785708", "mdi:white-balance-sunny"),
    "suzuka": ("radial-gradient(circle at 30% 30%, #ff512f, #dd2476)", "#701d3b", "mdi:flag-checkered"),
    "lake mist": ("radial-gradient(circle at 30% 30%, #cfd9df, #77a1d3)", "#3f586e", "mdi:waves"),
    "painted sky": ("radial-gradient(circle at 30% 30%, #fad0c4, #84fab0)", "#48615c", "mdi:palette"),
    "sunset": ("radial-gradient(circle at 30% 30%, #ff9966, #ff5e62)", "#7a2c24", "mdi:weather-sunset"),
    "bedtime": ("radial-gradient(circle at 30% 30%, #ff6a1a, #ff6a1a)", "#6e320c", "mdi:circle"),
    "settle": ("radial-gradient(circle at 30% 30%, #ff5a00, #ff5a00)", "#7a2e00", "mdi:circle"),
    "singapore": ("radial-gradient(circle at 30% 30%, #ff6b6b, #2e8b57)", "linear-gradient(135deg, #2e8b57 0%, #5f27cd 100%)", "mdi:city"),
    "tyrell": ("radial-gradient(circle at 30% 30%, #ffa94d, #2b5876)", "linear-gradient(135deg, #2b5876 0%, #c86428 100%)", "mdi:lightbulb-on-outline"),
    "high light": ("radial-gradient(circle at 30% 30%, #fffbe6, #f5ecd0)", "#786e52", "mdi:circle"),
    "low light": ("radial-gradient(circle at 30% 30%, #ffaa66, #663311)", "#4a2710", "mdi:brightness-4"),
    "ambience": ("radial-gradient(circle at 30% 30%, #ffe6aa, #c9883a)", "#664821", "mdi:candle"),
    "shower": ("radial-gradient(circle at 30% 30%, #a8edea, #5c9ce6)", "#2c5a70", "mdi:shower"),
    "shine": ("radial-gradient(circle at 30% 30%, #fff0a5, #f5b942)", "#70531c", "mdi:star"),
    "sleepy": ("radial-gradient(circle at 30% 30%, #c79081, #5e3b30)", "#4a2d24", "mdi:sleep"),
    "storybook": ("radial-gradient(circle at 30% 30%, #fbc8d4, #9795f0)", "#514a70", "mdi:book-open-page-variant"),
    "unwind": ("radial-gradient(circle at 30% 30%, #e6b980, #6f4c3e)", "#4a3328", "mdi:tea"),
}

DEFAULT_SCENE_STYLE = ("radial-gradient(circle at 30% 30%, #ffe29f, #d97706)", "#6e430c", "mdi:palette-outline")

_HUE_COLOR_HELPERS_JS = """
  const kelvinStops = [
    [2000, [212, 160, 74],  [118, 86, 40],  [62, 46, 22]],
    [2512, [232, 199, 118], [146, 126, 72], [84, 72, 42]],
    [2890, [236, 223, 178], [156, 146, 112], [94, 88, 68]],
    [4000, [242, 238, 226], [164, 160, 150], [94, 92, 86]],
    [6500, [212, 238, 255], [124, 158, 182], [64, 84, 98]],
  ];
  const lerp = (a, b, t) => Math.round(a + (b - a) * t);
  const kelvinTriple = (k) => {
    const c = Math.max(2000, Math.min(6500, k || 2700));
    let lo = kelvinStops[0], hi = kelvinStops[kelvinStops.length - 1];
    for (let i = 0; i < kelvinStops.length - 1; i++) {
      if (c >= kelvinStops[i][0] && c <= kelvinStops[i + 1][0]) {
        lo = kelvinStops[i]; hi = kelvinStops[i + 1]; break;
      }
    }
    const t = hi[0] === lo[0] ? 0 : (c - lo[0]) / (hi[0] - lo[0]);
    const mix = (a, b) => [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];
    return [mix(lo[1], hi[1]), mix(lo[2], hi[2]), mix(lo[3], hi[3])];
  };
  const isCTEntity = (ent) => {
    const m = ent.attributes.color_mode;
    const ct = ent.attributes.color_temp_kelvin;
    return m === 'color_temp' || (ct != null && m !== 'xy' && m !== 'rgb' && m !== 'hs');
  };
  const rawRGB = (ent) => {
    if (isCTEntity(ent)) return kelvinTriple(ent.attributes.color_temp_kelvin)[0];
    return ent.attributes.rgb_color || [255, 161, 40];
  };
  const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
  const rgbCss = (c) => `rgb(${c[0]},${c[1]},${c[2]})`;
"""


def make_hue_gradient_js(member_entities: list[str] | None = None) -> str:
    """Return button-card JS template for dynamic room/light gradients."""
    members_json = json.dumps(member_entities or [])
    return f"""[[[
  if (!entity || entity.state !== 'on') {{
    return 'linear-gradient(180deg, #3c3a37 0%, #343230 100%)';
  }}
  {_HUE_COLOR_HELPERS_JS}
  const memberIds = {members_json};
  const onMembers = memberIds
    .map((id) => states[id])
    .filter((s) => s && s.state === 'on' && (s.attributes.rgb_color || s.attributes.color_temp_kelvin != null));

  let avgBr = entity.attributes.brightness != null ? entity.attributes.brightness / 255 : 0.85;
  if (onMembers.length > 0) {{
    const sumBr = onMembers.reduce((acc, s) => acc + (s.attributes.brightness != null ? s.attributes.brightness / 255 : 0.85), 0);
    avgBr = sumBr / onMembers.length;
  }}
  const brCurve = Math.pow(Math.max(0, Math.min(1, avgBr)), 0.65);
  const scale = 0.86 + 0.14 * brCurve;
  const sc = (c, mult = 1) => [
    Math.min(255, Math.round(c[0] * scale * mult)),
    Math.min(255, Math.round(c[1] * scale * mult)),
    Math.min(255, Math.round(c[2] * scale * mult)),
  ];

  if (onMembers.length >= 2) {{
    const cols = onMembers.map(rawRGB).reverse();
    let maxD = 0;
    for (let i = 0; i < cols.length; i++) {{
      for (let j = i + 1; j < cols.length; j++) {{
        maxD = Math.max(maxD, dist(cols[i], cols[j]));
      }}
    }}
    if (maxD > 35) {{
      const stops = cols.map((c, idx) => {{
        const pct = Math.round((idx / (cols.length - 1)) * 100);
        return `${{rgbCss(c)}} ${{pct}}%`;
      }}).join(', ');
      const topDark = (0.10 * (1 - brCurve)).toFixed(2);
      const midDark = (0.08 + 0.14 * (1 - brCurve)).toFixed(2);
      const botDark = (0.34 + 0.16 * (1 - brCurve)).toFixed(2);
      return `linear-gradient(180deg, rgba(0,0,0,${{topDark}}) 0%, rgba(0,0,0,${{midDark}}) 52%, rgba(0,0,0,${{botDark}}) 100%), linear-gradient(90deg, ${{stops}})`;
    }}
  }}

  if (isCTEntity(entity)) {{
    const [top, mid, bot] = kelvinTriple(entity.attributes.color_temp_kelvin);
    return `linear-gradient(180deg, ${{rgbCss(sc(top))}} 0%, ${{rgbCss(sc(mid))}} 52%, ${{rgbCss(sc(bot))}} 100%)`;
  }}

  const rgb = entity.attributes.rgb_color || (entity.entity_id.startsWith('switch.') ? [216, 213, 206] : [255, 161, 40]);
  const top = sc([Math.min(255, Math.round(rgb[0] + (255 - rgb[0]) * 0.08)), Math.min(255, Math.round(rgb[1] + (255 - rgb[1]) * 0.08)), Math.min(255, Math.round(rgb[2] + (255 - rgb[2]) * 0.08))]);
  const mid = sc([Math.round(rgb[0] * 0.62), Math.round(rgb[1] * 0.62), Math.round(rgb[2] * 0.62)]);
  const bot = sc([Math.round(rgb[0] * 0.30), Math.round(rgb[1] * 0.30), Math.round(rgb[2] * 0.30)]);
  return `linear-gradient(180deg, ${{rgbCss(top)}} 0%, ${{rgbCss(mid)}} 52%, ${{rgbCss(bot)}} 100%)`;
]]]"""


LIGHT_FG_JS = """[[[
  if (!entity || entity.state !== 'on') return '#ffffff';
  const rgb = entity.attributes.rgb_color;
  if (!rgb) return '#ffffff';
  const br = entity.attributes.brightness != null ? entity.attributes.brightness / 255 : 0.85;
  const scale = 0.86 + 0.14 * Math.pow(Math.max(0, Math.min(1, br)), 0.65);
  const lum = (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) * scale;
  return lum > 205 ? '#1b1b1d' : '#ffffff';
]]]"""

LIGHT_SUB_FG_JS = """[[[
  if (!entity || entity.state !== 'on') return 'rgba(255,255,255,0.62)';
  const rgb = entity.attributes.rgb_color;
  if (!rgb) return 'rgba(255,255,255,0.78)';
  const br = entity.attributes.brightness != null ? entity.attributes.brightness / 255 : 0.85;
  const scale = 0.86 + 0.14 * Math.pow(Math.max(0, Math.min(1, br)), 0.65);
  const lum = (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) * scale;
  return lum > 205 ? 'rgba(27,27,29,0.72)' : 'rgba(255,255,255,0.78)';
]]]"""

HUE_GRADIENT_JS = make_hue_gradient_js([])
HUE_BORDER_JS = "[[[ return 'none'; ]]]"
HUE_SHADOW_JS = "[[[ return 'inset 0 1px 0 rgba(255,255,255,0.08), 0 2px 6px rgba(0,0,0,0.34)'; ]]]"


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
        self.title: str = options.get(CONF_TITLE) or dash_cfg.get("title") or DEFAULT_TITLE
        self.hide_header: bool = bool(options.get(CONF_HIDE_HEADER, dash_cfg.get("hide_header", DEFAULT_HIDE_HEADER)))
        self.show_zones: bool = bool(options.get(CONF_SHOW_ZONES, dash_cfg.get("show_zones", DEFAULT_SHOW_ZONES)))
        self.status_bar_min_px: int = int(options.get(CONF_STATUS_BAR_MIN_PX, dash_cfg.get("status_bar_min_px", DEFAULT_STATUS_BAR_MIN_PX)))
        self.room_top_spacer_px: int = int(options.get(CONF_ROOM_TOP_SPACER_PX, dash_cfg.get("room_top_spacer_px", DEFAULT_ROOM_TOP_SPACER_PX)))
        self.wordmark_font: str = options.get(CONF_WORDMARK_FONT) or dash_cfg.get("wordmark_font") or DEFAULT_WORDMARK_FONT
        self.body_font: str = options.get(CONF_BODY_FONT) or dash_cfg.get("body_font") or DEFAULT_BODY_FONT

        self.room_order: list[str] = list(cfg.get("room_order") or [])
        self.room_overrides: dict[str, dict[str, Any]] = dict(cfg.get("room_overrides") or {})
        self.light_overrides: dict[str, tuple[str, str]] = {
            eid: (v["name"], v["icon"]) if isinstance(v, dict) else tuple(v)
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
        self.home_extra_toggle_entities: list[str] = list(home_toggle.get("extra_entities") or [])
        self.home_toggle_script: str | None = home_toggle.get("script")

    def _room_toggle_action(self, room_entity: str) -> tuple[list[str] | None, dict[str, Any]]:
        """Build extra-entity watch list and tap_action for a room toggle."""
        extra_from_lights = [e for e, _, _ in self.extra_room_lights.get(room_entity, [])]
        ov_extra, ov_script = self.toggle_overrides.get(room_entity, ([], None))
        extra_on = list(dict.fromkeys([*extra_from_lights, *ov_extra]))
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
        tap_action: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        w = "50px" if size == "normal" else "44px"
        h = "28px" if size == "normal" else "24px"
        knob = "22px" if size == "normal" else "18px"
        offset = "24px" if size == "normal" else "22px"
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
                  return `<div style="position:relative;width:{w};height:{h};border-radius:999px;background:${{bg}};transition:background 0.2s ease;">
                    <div style="position:absolute;top:3px;left:${{left}};width:{knob};height:{knob};border-radius:50%;background:#ffffff;box-shadow:0 1px 4px rgba(0,0,0,0.35);transition:left 0.2s ease;"></div>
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
        if extra_on_entities:
            card["triggers_update"] = check_entities
        return card

    def _make_draggable_slider(self, entity_id: str) -> dict[str, Any]:
        return {
            "type": "custom:hue-style-brightness-slider",
            "entity": entity_id,
            "throttle_ms": 150,
            "transition": 0.1,
        }

    def _make_room_card(self, room: dict[str, Any]) -> dict[str, Any]:
        member_ids = [e for e, _, _ in room["lights"]]
        extra_on, tap_action = self._room_toggle_action(room["entity"])
        toggle_card = self._make_pill_toggle(
            room["entity"],
            on_color="rgba(0,0,0,0.28)",
            off_color="rgba(255,255,255,0.20)",
            size="normal",
            extra_on_entities=extra_on,
            tap_action=tap_action,
        )
        return {
            "type": "custom:button-card",
            "entity": room["entity"],
            "triggers_update": [room["entity"]] + member_ids,
            "name": room["name"],
            "icon": room["icon"],
            "show_state": False,
            "tap_action": {"action": "navigate", "navigation_path": f"/{self.url_path}/{room['slug']}"},
            "hold_action": tap_action,
            "custom_fields": {
                "toggle": {"card": toggle_card},
                "slider": {"card": self._make_draggable_slider(room["entity"])},
            },
            "styles": {
                "card": [
                    {"background": make_hue_gradient_js(member_ids)},
                    {"background-repeat": "no-repeat"},
                    {"background-clip": "border-box"},
                    {"border": HUE_BORDER_JS},
                    {"box-shadow": HUE_SHADOW_JS},
                    {"border-radius": "10px"},
                    {"padding": "16px 14px 10px 14px"},
                    {"margin-bottom": "3px"},
                    {"overflow": "visible"},
                ],
                "grid": [
                    {"grid-template-areas": '"i n toggle" "slider slider slider"'},
                    {"grid-template-columns": "38px 1fr 54px"},
                    {"grid-template-rows": "38px 24px"},
                    {"align-items": "center"},
                    {"row-gap": "10px"},
                ],
                "icon": [{"color": "#ffffff"}, {"width": "26px"}, {"height": "26px"}],
                "name": [
                    {"color": "#ffffff"}, {"font-family": self.body_font},
                    {"font-size": "15px"}, {"font-weight": "500"}, {"justify-self": "start"},
                    {"padding-left": "4px"}, {"letter-spacing": "-0.1px"},
                ],
                "custom_fields": {
                    "toggle": [{"justify-self": "end"}, {"align-self": "center"}],
                    "slider": [{"width": "100%"}, {"overflow": "visible"}],
                },
            },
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
        fallback_circle_bg, active_bg, icon = SCENE_STYLES.get(key, DEFAULT_SCENE_STYLE)
        circle_bg = self.scene_palettes.get(scene_entity, fallback_circle_bg)
        safe_label = scene_label.replace("'", "\\'")
        is_solid_dot = icon == "mdi:circle"
        member_ids = member_entities or []
        triggers = [select_entity, scene_entity, room_entity] + member_ids
        active_bg_css = active_bg if "gradient" in active_bg else f"linear-gradient(180deg, {active_bg} 0%, #312316 100%)"
        dyn_flag = "true" if is_dynamic else "false"
        auto_dyn_flag = "true" if self.bridge_meta.scene_auto_dynamic.get(scene_entity) else "false"
        room_members_json = json.dumps(member_ids)
        active_card_bg_js = f"""[[[
          if (!entity || entity.state !== '{safe_label}') {{
            return 'linear-gradient(180deg, #3c3a37 0%, #33312e 100%)';
          }}
          const roomEnt = states['{room_entity}'];
          if (!roomEnt || roomEnt.state !== 'on') {{
            return '{active_bg_css}';
          }}
          {_HUE_COLOR_HELPERS_JS}
          const memberIds = {room_members_json};
          const onMembers = memberIds
            .map((id) => states[id])
            .filter((s) => s && s.state === 'on' && (s.attributes.rgb_color || s.attributes.color_temp_kelvin != null));
          if (onMembers.length >= 2) {{
            const cols = onMembers.map(rawRGB).reverse();
            let maxD = 0;
            for (let i = 0; i < cols.length; i++) {{
              for (let j = i + 1; j < cols.length; j++) {{
                maxD = Math.max(maxD, dist(cols[i], cols[j]));
              }}
            }}
            if (maxD > 35) {{
              const stops = cols.map((c, idx) => {{
                const pct = Math.round((idx / (cols.length - 1)) * 100);
                return `${{rgbCss(c)}} ${{pct}}%`;
              }}).join(', ');
              return `linear-gradient(180deg, rgba(0,0,0,0.02) 0%, rgba(0,0,0,0.14) 52%, rgba(0,0,0,0.44) 100%), linear-gradient(90deg, ${{stops}})`;
            }}
          }}
          if (isCTEntity(roomEnt)) {{
            const [top, mid, bot] = kelvinTriple(roomEnt.attributes.color_temp_kelvin);
            return `linear-gradient(180deg, ${{rgbCss(top)}} 0%, ${{rgbCss(mid)}} 52%, ${{rgbCss(bot)}} 100%)`;
          }}
          const rgb = roomEnt.attributes.rgb_color;
          if (rgb) {{
            const top = [Math.min(255, Math.round(rgb[0] + (255 - rgb[0]) * 0.12)), Math.min(255, Math.round(rgb[1] + (255 - rgb[1]) * 0.12)), Math.min(255, Math.round(rgb[2] + (255 - rgb[2]) * 0.12))];
            const mid = [Math.round(rgb[0] * 0.70), Math.round(rgb[1] * 0.70), Math.round(rgb[2] * 0.70)];
            const bot = [Math.round(rgb[0] * 0.36), Math.round(rgb[1] * 0.36), Math.round(rgb[2] * 0.36)];
            return `linear-gradient(180deg, ${{rgbCss(top)}} 0%, ${{rgbCss(mid)}} 52%, ${{rgbCss(bot)}} 100%)`;
          }}
          return '{active_bg_css}';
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
                      const isActive = entity && entity.state === '{safe_label}';
                      const canDyn = {dyn_flag} || (states['{scene_entity}'] && states['{scene_entity}'].attributes.is_dynamic === true);
                      const autoDyn = {auto_dyn_flag};
                      const isPlaying = {room_members_json}.some(id => states[id] && states[id].attributes.dynamics === 'dynamic_palette');
                      if (!isActive) return (autoDyn && canDyn);
                      return (canDyn && !isPlaying);
                    ]]]"""
                },
            },
            "custom_fields": {
                "swatch": f"""[[[
                  const isActive = entity && entity.state === '{safe_label}';
                  const canDyn = {dyn_flag} || (states['{scene_entity}'] && states['{scene_entity}'].attributes.is_dynamic === true);
                  const isPlaying = {room_members_json}.some(id => states[id] && states[id].attributes.dynamics === 'dynamic_palette');
                  if (isActive && canDyn) {{
                    const discBg = isPlaying ? 'rgba(255,255,255,0.30)' : 'rgba(255,255,255,0.24)';
                    const svg = isPlaying
                      ? `<svg viewBox="0 0 24 24" width="21" height="21" style="display:block;"><rect x="5" y="5" width="14" height="14" rx="3.2" fill="#ffffff"/></svg>`
                      : `<svg viewBox="0 0 24 24" width="26" height="26" style="display:block;transform:translateX(1.5px);"><path fill="#ffffff" d="M8.5 5.14c-1.08-.65-2.5.12-2.5 1.38v10.96c0 1.26 1.42 2.03 2.5 1.38l9.14-5.48c1.05-.63 1.05-2.13 0-2.76L8.5 5.14z"/></svg>`;
                    return `<div style="width:46px;height:46px;border-radius:50%;background:${{discBg}};box-shadow:0 4px 12px rgba(0,0,0,0.30);display:flex;align-items:center;justify-content:center;">${{svg}}</div>`;
                  }}
                  const inner = {'""' if is_solid_dot else f'`<ha-icon icon="{icon}" style="--mdc-icon-size:22px;color:rgba(255,255,255,0.92);filter:drop-shadow(0 1px 2px rgba(0,0,0,0.35));"></ha-icon>`'};
                  return `<div style="width:46px;height:46px;border-radius:50%;background:{circle_bg};box-shadow:0 4px 12px rgba(0,0,0,0.30);display:flex;align-items:center;justify-content:center;">${{inner}}</div>`;
                ]]]"""
            },
            "styles": {
                "card": [
                    {"background": active_card_bg_js},
                    {"background-repeat": "no-repeat"},
                    {"border": "none"},
                    {"box-shadow": f"""[[[ return entity && entity.state === '{safe_label}' ? 'inset 0 1px 0 rgba(255,255,255,0.16), 0 4px 14px rgba(0,0,0,0.38)' : 'inset 0 1px 0 rgba(255,255,255,0.06), 0 2px 6px rgba(0,0,0,0.28)'; ]]]"""},
                    {"border-radius": "10px"}, {"padding": "12px 6px 10px 6px"}, {"height": "102px"}, {"width": "100%"}, {"box-sizing": "border-box"},
                ],
                "grid": [{"grid-template-areas": '"swatch" "n"'}, {"grid-template-rows": "1fr 22px"}, {"justify-items": "center"}, {"align-items": "center"}, {"row-gap": "6px"}],
                "custom_fields": {
                    "swatch": [{"overflow": "visible"}, {"display": "flex"}, {"align-items": "center"}, {"justify-content": "center"}],
                },
                "name": [
                    {"color": "#ffffff"}, {"font-family": self.body_font}, {"font-size": "12px"}, {"font-weight": "500"},
                    {"white-space": "nowrap"}, {"overflow": "hidden"}, {"text-overflow": "ellipsis"}, {"max-width": "100%"}, {"text-align": "center"},
                ],
            },
            "card_mod": {"style": ":host { display: block !important; width: 100% !important; max-width: none !important; height: 102px !important; } ha-card { width: 100% !important; max-width: none !important; height: 102px !important; box-sizing: border-box !important; }"},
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
                              const bg = on ? 'rgba(0,0,0,0.34)' : 'rgba(255,255,255,0.18)';
                              const left = on ? '25px' : '3px';
                              return `<div style="position:relative;width:52px;height:28px;border-radius:999px;background:${bg};transition:background 0.2s ease;">
                                <div style="position:absolute;top:3px;left:${left};width:22px;height:22px;border-radius:50%;background:#ffffff;box-shadow:0 1px 4px rgba(0,0,0,0.38);transition:left 0.2s ease;"></div>
                              </div>`;
                            ]]]"""
                        },
                        "styles": {
                            "card": [
                                {"background": "rgba(0,0,0,0.14)"}, {"border": "none"}, {"border-top": "1px solid rgba(255,255,255,0.06)"},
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
                    {"background": HUE_GRADIENT_JS}, {"background-repeat": "no-repeat"}, {"background-clip": "border-box"},
                    {"border": "none"}, {"box-shadow": HUE_SHADOW_JS}, {"border-radius": "12px"},
                    {"padding": "14px 0px 0px 0px"}, {"height": "154px"}, {"width": "100%"}, {"box-sizing": "border-box"}, {"overflow": "hidden"},
                ],
                "grid": [{"grid-template-areas": '"i" "n" "pct" "toggle_bar"'}, {"grid-template-rows": "34px 1fr 14px 46px"}, {"justify-items": "center"}, {"align-items": "center"}, {"row-gap": "2px"}],
                "icon": [{"color": "[[[ if (entity && entity.state === 'unavailable') return 'rgba(255,255,255,0.38)'; " + LIGHT_FG_JS[3:] }, {"width": "28px"}, {"height": "28px"}],
                "name": [{"color": LIGHT_FG_JS}, {"font-family": self.body_font}, {"font-size": "11.5px"}, {"font-weight": "500"}, {"white-space": "normal"}, {"line-height": "1.2"}, {"text-align": "center"}, {"padding": "0 6px"}],
                "custom_fields": {
                    "pct": [{"color": LIGHT_SUB_FG_JS}, {"font-family": self.body_font}, {"font-size": "10.5px"}, {"font-weight": "500"}, {"align-self": "end"}, {"padding-bottom": "4px"}],
                    "toggle_bar": [{"width": "100%"}, {"align-self": "end"}],
                },
            },
            "card_mod": {"style": ":host { display: block !important; width: 100% !important; max-width: none !important; height: 154px !important; } ha-card { width: 100% !important; max-width: none !important; height: 154px !important; box-sizing: border-box !important; }"},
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
    ) -> dict[str, Any]:
        triggers = [e for e in (primary_entity, battery_entity, temp_entity, lux_entity) if e]
        temp_js = f"states['{temp_entity}']" if temp_entity else "null"
        lux_js = f"states['{lux_entity}']" if lux_entity else "null"
        bat_js = f"states['{battery_entity}']" if battery_entity else "null"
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
                  const parts = [];
                  if (entity) {{
                    const dc = entity.attributes.device_class;
                    if (dc === 'motion' || dc === 'occupancy') parts.push(entity.state === 'on' ? 'Motion' : 'Clear');
                    else if (dc === 'door' || dc === 'window' || dc === 'opening') parts.push(entity.state === 'on' ? 'Open' : 'Closed');
                  }}
                  const t = {temp_js};
                  if (t && t.state && t.state !== 'unknown' && t.state !== 'unavailable') {{
                    parts.push(`${{parseFloat(t.state).toFixed(1)}}°`);
                  }}
                  const lx = {lux_js};
                  if (lx && lx.state && lx.state !== 'unknown' && lx.state !== 'unavailable' && parts.length < 2) {{
                    parts.push(`${{Math.round(parseFloat(lx.state))}} lx`);
                  }}
                  return `<span style="color:rgba(255,255,255,0.58);font-size:11.5px;font-weight:400;">${{parts.join(' · ')}}</span>`;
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
                  const label = (active.attributes.friendly_name || 'Hue Sync').replace('Hue Bridge Entertainment area ', '');
                  return `<div style="display:flex;align-items:center;gap:10px;padding:10px 14px;border-radius:12px;background:linear-gradient(90deg, rgba(67,233,123,0.22) 0%, rgba(56,182,255,0.22) 50%, rgba(166,77,255,0.22) 100%);border:1px solid rgba(255,255,255,0.12);">
                    <ha-icon icon="mdi:television-ambient-light" style="--mdc-icon-size:20px;color:#ffffff;"></ha-icon>
                    <span style="color:#ffffff;font-size:13px;font-weight:600;">Sync active · ${{label}}</span>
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
        return {
            "type": "custom:button-card",
            "entity": switch_entity,
            "name": title,
            "icon": icon,
            "show_state": False,
            "tap_action": {"action": "toggle"},
            "custom_fields": {
                "sub": f'<span style="color:rgba(255,255,255,0.58);font-size:12px;line-height:1.3;">{subtitle}</span>',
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
        extra_on, tap_action = self._room_toggle_action(room["entity"])
        toggle_card = self._make_pill_toggle(
            room["entity"],
            on_color="rgba(0,0,0,0.28)",
            off_color="rgba(255,255,255,0.20)",
            size="normal",
            extra_on_entities=extra_on,
            tap_action=tap_action,
        )
        return {
            "type": "custom:button-card",
            "entity": room["entity"],
            "triggers_update": [room["entity"]] + member_ids,
            "name": room["name"],
            "show_icon": False,
            "show_state": False,
            "tap_action": {"action": "more-info"},
            "custom_fields": {
                "back": {
                    "card": {
                        "type": "custom:button-card", "icon": "mdi:arrow-left", "show_name": False,
                        "tap_action": {"action": "navigate", "navigation_path": f"/{self.url_path}/home"},
                        "styles": {"card": [{"background": "rgba(0,0,0,0.22)"}, {"border-radius": "50%"}, {"width": "38px"}, {"height": "38px"}, {"border": "none"}, {"box-shadow": "none"}], "icon": [{"color": "#ffffff"}, {"width": "20px"}]},
                    }
                },
                "more": {
                    "card": {
                        "type": "custom:button-card", "entity": room["entity"], "icon": "mdi:dots-horizontal", "show_name": False,
                        "tap_action": {"action": "more-info"},
                        "styles": {"card": [{"background": "rgba(0,0,0,0.22)"}, {"border-radius": "50%"}, {"width": "38px"}, {"height": "38px"}, {"border": "none"}, {"box-shadow": "none"}], "icon": [{"color": "#ffffff"}, {"width": "20px"}]},
                    }
                },
                "toggle": {"card": toggle_card},
                "sub": "[[[ if (!entity || entity.state !== 'on') return ''; const anyDyn = " + json.dumps(member_ids) + ".some(id => states[id] && states[id].attributes.dynamics === 'dynamic_palette'); return anyDyn ? 'Dynamics' : ''; ]]]",
                "slider": {"card": self._make_draggable_slider(room["entity"])},
            },
            "styles": {
                "card": [
                    {"background": make_hue_gradient_js(member_ids)}, {"background-repeat": "no-repeat"}, {"background-clip": "border-box"},
                    {"border": "none"}, {"box-shadow": "0 6px 18px rgba(0,0,0,0.42)"}, {"border-radius": "0 0 16px 16px"},
                    {"padding": f"calc(max(var(--safe-area-inset-top, 0px), env(safe-area-inset-top, 0px), {self.status_bar_min_px}px) + 12px) 16px 14px 16px"},
                    {"margin": "0px"}, {"width": "100%"}, {"max-width": "none"}, {"box-sizing": "border-box"}, {"overflow": "visible"},
                ],
                "grid": [{"grid-template-areas": '"back n more toggle" "back sub more toggle" "slider slider slider slider"'}, {"grid-template-columns": "48px 1fr 44px 56px"}, {"grid-template-rows": "38px auto 26px"}, {"align-items": "center"}, {"row-gap": "6px"}],
                "name": [{"color": "#ffffff"}, {"font-family": self.body_font}, {"font-size": "17px"}, {"font-weight": "600"}, {"justify-self": "start"}, {"padding-left": "6px"}, {"text-shadow": "0 1px 3px rgba(0,0,0,0.22)"}],
                "custom_fields": {
                    "back": [{"justify-self": "start"}], "more": [{"justify-self": "end"}],
                    "sub": [{"color": "rgba(255,255,255,0.85)"}, {"font-family": self.body_font}, {"font-size": "11px"}, {"font-weight": "500"}, {"justify-self": "start"}, {"padding-left": "6px"}, {"margin-top": "-6px"}],
                    "toggle": [{"justify-self": "end"}], "slider": [{"width": "100%"}, {"overflow": "visible"}],
                },
            },
            "card_mod": {"style": f":host {{ position: fixed !important; top: 0 !important; left: 0 !important; right: 0 !important; height: auto !important; z-index: 40 !important; display: block !important; width: 100% !important; max-width: none !important; margin: 0 !important; }} ha-card {{ width: 100% !important; max-width: none !important; margin: 0 !important; border-radius: 0 0 16px 16px !important; padding-top: calc(max(var(--safe-area-inset-top, 0px), env(safe-area-inset-top, 0px), {self.status_bar_min_px}px) + 12px) !important; }}"},
        }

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
            extra_from_rooms = [e for items in self.extra_room_lights.values() for e, _, _ in items]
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
                "card_mod": {"style": {".": "#root { display: grid !important; grid-auto-flow: column !important; grid-template-rows: 102px 102px !important; grid-auto-columns: 90px !important; grid-template-columns: none !important; gap: 8px !important; overflow-x: auto !important; overflow-y: hidden !important; scrollbar-width: none !important; padding-bottom: 2px !important; -webkit-overflow-scrolling: touch !important; } #root > * { width: 100% !important; max-width: none !important; min-width: 0 !important; justify-self: stretch !important; align-self: stretch !important; } #root button-card { width: 100% !important; max-width: none !important; display: block !important; } #root::-webkit-scrollbar { display: none !important; }"}},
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
                self._make_sensor_card(pe, lbl, bat, tmp, lux, ico)
                for pe, lbl, bat, tmp, lux, ico in room.get("sensors", [])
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
            "cards": [{"type": "vertical-stack", "cards": cards}],
        }

    def discover(self) -> tuple[
        list[dict[str, Any]],
        list[dict[str, Any]],
        dict[str, list[tuple[str, str, bool]]],
        list[tuple[list[str], str, str | None, str]],
        list[tuple[str, str, str | None, str | None, str | None, str]],
        list[tuple[int, str, str, str, str, str | None]],
        list[str],
    ]:
        """Discover Hue rooms, lights, scenes, switches, and automations natively from HA."""
        states = self.hass.states.async_all()
        state_map = {s.entity_id: s for s in states}

        dev_reg = dr.async_get(self.hass)
        ent_reg = er.async_get(self.hass)
        area_reg = ar.async_get(self.hass)

        areas = {a.id: a.name for a in area_reg.async_list_areas()}
        ents_by_dev: dict[str, list[str]] = defaultdict(list)
        for entry in ent_reg.entities.values():
            if entry.device_id and not entry.disabled:
                ents_by_dev[entry.device_id].append(entry.entity_id)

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
            a = rs.attributes
            name = a.get("friendly_name", eid)
            ov = self.room_overrides.get(eid, {})
            slug = ov.get("slug", slugify(name))
            arch_icon = icon_for_room_archetype(self.bridge_meta.room_archetypes.get(eid), self.use_hue_icons)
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
            member_eids.sort(
                key=lambda m: (0, override_keys.index(m))
                if m in self.light_overrides
                else (1, state_map[m].attributes.get("friendly_name", m))
            )

            lights: list[tuple[str, str, str]] = []
            for m in member_eids:
                if m in self.light_overrides:
                    lbl, ico = self.light_overrides[m]
                else:
                    lbl = state_map[m].attributes.get("friendly_name", m)
                    ico = icon_for_light_archetype(self.bridge_meta.light_archetypes.get(m), self.use_hue_icons) or guess_light_icon(lbl, self.use_hue_icons)
                lights.append((m, lbl, ico))
            for extra in self.extra_room_lights.get(eid, []):
                if extra[0] in state_map:
                    lights.append(extra)

            room = {
                "slug": slug,
                "name": name,
                "entity": eid,
                "select": select_eid,
                "icon": icon,
                "lights": lights,
                "controls": [],
                "sensors": [],
                "automations": [],
                "scene_group": name,
            }
            rooms.append(room)
            room_by_entity[eid] = room
            for aid, aname in areas.items():
                if aname.lower() == name.lower() or aid == eid.replace("light.", ""):
                    room_by_area[aid] = room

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
                    if m in self.light_overrides:
                        lbl, ico = self.light_overrides[m]
                    else:
                        lbl = state_map[m].attributes.get("friendly_name", m)
                        ico = icon_for_light_archetype(self.bridge_meta.light_archetypes.get(m), self.use_hue_icons) or guess_light_icon(lbl, self.use_hue_icons)
                    z_lights.append((m, lbl, ico))
                zone = {
                    "slug": slug,
                    "name": name,
                    "entity": eid,
                    "select": select_eid,
                    "icon": icon,
                    "lights": z_lights,
                    "controls": [],
                    "sensors": [],
                    "automations": [],
                    "scene_group": name,
                }
                zones.append(zone)
                room_by_entity[eid] = zone

        # 4. Discover ALL Hue switches, tap dials, smart buttons, and Hue motion/contact sensors
        all_switches: list[tuple[list[str], str, str | None, str]] = []
        all_sensors: list[tuple[str, str, str | None, str | None, str | None, str]] = []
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
                    sensor_tuple = (primary, dev_name, bat, temp_ent, lux_ent, s_ico)
                    all_sensors.append(sensor_tuple)
                    if device.area_id and device.area_id in room_by_area:
                        room_by_area[device.area_id]["sensors"].append(sensor_tuple)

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
        all_room_entities = [r["entity"] for r in rooms]

        home_cards: list[dict[str, Any]] = [
            self._make_tab_header("Home", all_room_entities=all_room_entities, show_all_toggle=True),
        ]
        if sync_entities:
            home_cards.append(self._make_sync_banner(sync_entities))
        home_cards.append(self._make_section_label("Rooms"))
        for room in rooms:
            home_cards.append(self._make_room_card(room))
        if zones:
            home_cards.append(self._make_section_label("Zones"))
            for zone in zones:
                home_cards.append(self._make_room_card(zone))
        home_cards.extend([self._make_bottom_spacer(), self._make_bottom_nav("home")])
        home_view = {
            "title": "Home",
            "path": "home",
            "icon": "mdi:home",
            "cards": [{"type": "vertical-stack", "cards": home_cards}],
        }

        auto_cards: list[dict[str, Any]] = [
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
            "cards": [{"type": "vertical-stack", "cards": auto_cards}],
        }

        sw_cards = [self._make_control_card(evs, lbl, bat, ico) for evs, lbl, bat, ico in all_switches]
        switches_stack: list[dict[str, Any]] = [
            self._make_tab_header("Switches"),
            self._make_section_label("Hue Dimmer Switches & Buttons"),
            {
                "type": "grid", "square": False, "columns": 2, "cards": sw_cards,
                "card_mod": {"style": "#root > * { width: 100% !important; min-width: 0 !important; justify-self: stretch !important; } #root button-card { width: 100% !important; max-width: none !important; display: block !important; }"},
            },
        ]
        if all_sensors:
            sensor_cards = [self._make_sensor_card(pe, lbl, bat, tmp, lux, ico) for pe, lbl, bat, tmp, lux, ico in all_sensors]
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
            "rooms": len(rooms),
            "zones": len(zones),
            "lights": sum(len(r["lights"]) for r in rooms),
            "scenes": sum(len(v) for v in scenes_by_group.values()),
            "switches": len(all_switches),
            "sensors": len(all_sensors),
            "automations": len(all_automations),
            "sync_areas": len(sync_entities),
        }
        return config, summary
