"""Static icon mappings, scene fallback styles, and button-card JS gradient templates."""

from __future__ import annotations

import json
import re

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
    "recessed_ceiling": ("hue:recessed-ceiling", "mdi:ceiling-light"),
    "single_spot": ("hue:single-spot", "mdi:spotlight"),
    "ground_spot": ("hue:floor-spot", "mdi:spotlight-beam"),
    "spot_bulb": ("hue:bulb-spot", "mdi:spotlight"),
    "flood_bulb": ("hue:bulb-flood", "mdi:spotlight-beam"),
    "pendant_round": ("hue:pendant-round", "mdi:ceiling-light-outline"),
    "pendant_long": ("hue:pendant-long", "mdi:ceiling-light-outline"),
    "table_shade": ("hue:table-shade", "mdi:lamp"),
    "table_wash": ("hue:desk-lamp", "mdi:lamp"),
    "flexible_lamp": ("hue:desk-lamp", "mdi:desk-lamp"),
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
    """Return icon for a Hue CLIP v2 room/zone archetype."""
    if not archetype or archetype not in ROOM_ARCHETYPE_ICONS:
        return None
    hue_ico, mdi_ico = ROOM_ARCHETYPE_ICONS[archetype]
    return hue_ico if use_hue_icons else mdi_ico


def icon_for_light_archetype(archetype: str | None, use_hue_icons: bool) -> str | None:
    """Return icon for a Hue CLIP v2 light fixture archetype."""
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


HUE_SCENE_ICONS: dict[str, str] = {
    "rest": "hue:scene-rest",
    "read": "hue:scene-read",
    "relax": "hue:scene-relax",
    "concentrate": "hue:scene-concentrate",
    "energise": "hue:scene-energize",
    "energize": "hue:scene-energize",
    "nightlight": "hue:scene-nightlight",
    "bright": "hue:scene-bright",
    "dimmed": "hue:scene-dimmed",
    "natural light": "hue:scene-natural-light",
}

SCENE_STYLES: dict[str, tuple[str, str, str]] = {
    "energise": ("linear-gradient(135deg, #9ce0ec 0%, #6bbdd2 52%, #509fb9 100%)", "#1f5a75", "mdi:white-balance-sunny"),
    "energize": ("linear-gradient(135deg, #9ce0ec 0%, #6bbdd2 52%, #509fb9 100%)", "#1f5a75", "mdi:white-balance-sunny"),
    "concentrate": ("linear-gradient(135deg, #cff3f8 0%, #a2e2ec 52%, #7ccad8 100%)", "#306173", "mdi:target"),
    "read": ("linear-gradient(135deg, #fff8c0 0%, #f7e19c 55%, #e5c674 100%)", "#7a612c", "mdi:book-open-variant"),
    "relax": ("linear-gradient(135deg, #ffd866 0%, #f6ba36 52%, #e09614 100%)", "#7a4d0e", "mdi:yin-yang"),
    "rest": ("linear-gradient(135deg, #f8851a 0%, #de6400 52%, #b54800 100%)", "#a14600", "mdi:sleep"),
    "nightlight": ("linear-gradient(135deg, #d84b10 0%, #a9320a 52%, #751f0c 100%)", "#661908", "mdi:weather-night"),
    "super dark": ("radial-gradient(circle at 30% 30%, #ff1e1e, #7a0000)", "#590000", "mdi:moon-waning-crescent"),
    "bright": ("linear-gradient(135deg, #ffffff 0%, #fbf0c2 55%, #e8d38d 100%)", "#7c6b35", "mdi:brightness-7"),
    "dimmed": ("linear-gradient(135deg, #e8aa54 0%, #c98532 52%, #9a5d1c 100%)", "#4a2d12", "mdi:brightness-5"),
    "natural light": ("linear-gradient(135deg, #fff5d1 0%, #f6d57d 55%, #dfa94a 100%)", "#7d6029", "mdi:sun-clock"),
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
    "bedtime": ("linear-gradient(145deg, #ff7a22 0%, #ee5808 100%)", "#6e320c", "mdi:circle"),
    "settle": ("linear-gradient(145deg, #ff6d12 0%, #e54e00 100%)", "#7a2e00", "mdi:circle"),
    "singapore": ("linear-gradient(135deg in oklab, #ff6b6b 0%, #2e8b57 100%)", "linear-gradient(135deg, #2e8b57 0%, #5f27cd 100%)", "mdi:city"),
    "tyrell": ("linear-gradient(135deg in oklab, #ffa94d 0%, #2b5876 100%)", "linear-gradient(135deg, #2b5876 0%, #c86428 100%)", "mdi:lightbulb-on-outline"),
    "high light": ("linear-gradient(145deg, #fff8dc 0%, #f5e6b8 100%)", "#786e52", "mdi:circle"),
    "low light": ("linear-gradient(145deg, #ffb433 0%, #f5940c 100%)", "#4a2710", "mdi:circle"),
    "ambience": ("linear-gradient(135deg in oklab, #ffd978 0%, #e8f1ee 55%, #8fd8ec 100%)", "#664821", "mdi:circle"),
    "shower": ("linear-gradient(145deg, #fff8d4 0%, #f7ebb5 100%)", "#2c5a70", "mdi:circle"),
    "shine": ("radial-gradient(circle at 30% 30%, #fff0a5, #f5b942)", "#70531c", "mdi:star"),
    "sleepy": ("radial-gradient(circle at 30% 30%, #c79081, #5e3b30)", "#4a2d24", "mdi:sleep"),
    "storybook": ("radial-gradient(circle at 30% 30%, #fbc8d4, #9795f0)", "#514a70", "mdi:book-open-page-variant"),
    "unwind": ("radial-gradient(circle at 30% 30%, #e6b980, #6f4c3e)", "#4a3328", "mdi:tea"),
    # Cities & Places
    "tokyo": ("linear-gradient(135deg, #ff2e88 0%, #6c2bd9 55%, #00d2ff 100%)", "#4c1d6e", "mdi:city-variant-outline"),
    "chinatown": ("radial-gradient(circle at 30% 30%, #ff4d4d, #800020)", "#6e1420", "mdi:lantern"),
    "honolulu": ("linear-gradient(135deg, #ff9966 0%, #ff5e62 50%, #38b6ff 100%)", "#6e2c3a", "mdi:palm-tree"),
    "miami": ("linear-gradient(135deg, #ff4fd8 0%, #38e8ff 100%)", "#4d2b6e", "mdi:palm-tree"),
    "motown": ("linear-gradient(135deg, #ffb347 0%, #9b4dca 100%)", "#57296b", "mdi:music-note"),
    "palm beach": ("radial-gradient(circle at 30% 30%, #ffe08a, #38b6ff)", "#2f5f75", "mdi:beach"),
    "fairfax": ("radial-gradient(circle at 30% 30%, #ffd280, #cc5500)", "#6e3810", "mdi:city"),
    "oslo": ("radial-gradient(circle at 30% 30%, #cfd9df, #4b6cb7)", "#2c4166", "mdi:snowflake"),
    "cancun": ("linear-gradient(135deg, #ff9a44 0%, #fc6076 100%)", "#752c36", "mdi:beach"),
    "ibiza": ("linear-gradient(135deg, #ff4fd8 0%, #ff9933 100%)", "#6e2b4a", "mdi:music"),
    # Nature & Sky
    "spring blossom": ("radial-gradient(circle at 30% 30%, #ffd1dc, #77dd77)", "#3e6147", "mdi:flower-tulip-outline"),
    "emerald isle": ("radial-gradient(circle at 30% 30%, #56ab2f, #134e5e)", "#1a4a42", "mdi:clover"),
    "starlight": ("radial-gradient(circle at 30% 30%, #a1c4fd, #1e2a5a)", "#202e5c", "mdi:star-four-points"),
    "galaxy": ("linear-gradient(135deg, #667eea 0%, #764ba2 50%, #ff4f81 100%)", "#412763", "mdi:orbit"),
    "nebula": ("linear-gradient(135deg, #c471ed 0%, #12c2e9 100%)", "#36386e", "mdi:creation"),
    "blood moon": ("radial-gradient(circle at 30% 30%, #ff3b30, #590000)", "#5c1111", "mdi:moon-full"),
    "frosty dawn": ("radial-gradient(circle at 30% 30%, #e0f7fa, #80deea)", "#2e5e66", "mdi:snowflake-variant"),
    "winter mountain": ("radial-gradient(circle at 30% 30%, #e6f2ff, #5c7cfa)", "#2d3f6e", "mdi:image-filter-hdr"),
    "autumn gold": ("radial-gradient(circle at 30% 30%, #ffb347, #a04000)", "#6e320a", "mdi:leaf-maple"),
    "golden pond": ("radial-gradient(circle at 30% 30%, #ffe066, #3b7a57)", "#3c5933", "mdi:waves"),
    "lake placid": ("radial-gradient(circle at 30% 30%, #89f7fe, #2b5876)", "#24475e", "mdi:waves"),
    "midsummer sun": ("radial-gradient(circle at 30% 30%, #fff3a1, #ff8c00)", "#784c0c", "mdi:white-balance-sunny"),
    "ocean dawn": ("linear-gradient(135deg, #ff9a9e 0%, #4facfe 100%)", "#365070", "mdi:weather-sunrise"),
    "sunbeam": ("radial-gradient(circle at 30% 30%, #fff9c4, #fbc02d)", "#755f1a", "mdi:weather-sunny"),
    "valley dawn": ("radial-gradient(circle at 30% 30%, #ffd280, #76b852)", "#4a5c2c", "mdi:weather-sunrise"),
    "blue planet": ("radial-gradient(circle at 30% 30%, #4facfe, #003366)", "#163b66", "mdi:earth"),
    "emerald flutter": ("radial-gradient(circle at 30% 30%, #43e97b, #0f766e)", "#14524a", "mdi:butterfly-outline"),
    # Cozy, Effects & Moods
    "fireplace": ("radial-gradient(circle at 30% 30%, #ff9a2e, #991f00)", "#6b2308", "mdi:fireplace"),
    "candlelight": ("radial-gradient(circle at 30% 30%, #ffcf70, #b35900)", "#663608", "mdi:candle"),
    "prism": ("linear-gradient(135deg, #ff3b30 0%, #ffcc00 33%, #34c759 66%, #007aff 100%)", "#3b476e", "mdi:triangle-outline"),
    "vapor wave": ("linear-gradient(135deg, #ff4fd8 0%, #7b2ff7 50%, #00e5ff 100%)", "#4c2270", "mdi:sine-wave"),
    "ruby glow": ("radial-gradient(circle at 30% 30%, #ff4f81, #7a0026)", "#5e1129", "mdi:diamond-stone"),
    "cosy": ("radial-gradient(circle at 30% 30%, #ffcf87, #9e5316)", "#5e3310", "mdi:sofa-outline"),
    "cozy": ("radial-gradient(circle at 30% 30%, #ffcf87, #9e5316)", "#5e3310", "mdi:sofa-outline"),
    "movie": ("radial-gradient(circle at 30% 30%, #5c6bc0, #1a237e)", "#1f2759", "mdi:movie-open-outline"),
    "gaming": ("linear-gradient(135deg, #00f5a0 0%, #00d9f5 50%, #9b4dca 100%)", "#323b6e", "mdi:gamepad-variant-outline"),
    "focus": ("radial-gradient(circle at 30% 30%, #eef9ff, #9dd4ea)", "#306173", "mdi:target"),
    "daylight": ("radial-gradient(circle at 30% 30%, #ffffff, #d4f1ff)", "#476673", "mdi:white-balance-sunny"),
    "morning": ("radial-gradient(circle at 30% 30%, #ffe6a3, #89cff0)", "#4f6170", "mdi:weather-sunset-up"),
    "evening": ("radial-gradient(circle at 30% 30%, #ff9966, #4b3b6b)", "#4d324f", "mdi:weather-sunset-down"),
    "club": ("linear-gradient(135deg, #ff2e88 0%, #8f2eff 50%, #00d2ff 100%)", "#4c1d6e", "mdi:speaker"),
    "rhythm": ("linear-gradient(135deg, #ff6b6b 0%, #feca57 50%, #54a0ff 100%)", "#573b66", "mdi:waveform"),
    # Seasonal & Holiday
    "golden star": ("radial-gradient(circle at 30% 30%, #fff0a5, #c98a1c)", "#6b4c14", "mdi:star"),
    "silent night": ("radial-gradient(circle at 30% 30%, #90caf9, #1a237e)", "#1b2859", "mdi:weather-night"),
    "snow sparkle": ("radial-gradient(circle at 30% 30%, #ffffff, #90caf9)", "#355570", "mdi:snowflake"),
    "under the tree": ("linear-gradient(135deg, #2e7d32 0%, #c62828 55%, #f9a825 100%)", "#3b4728", "mdi:pine-tree"),
    "festive fun": ("linear-gradient(135deg, #ff4d4d 0%, #ffd700 50%, #2ecc71 100%)", "#5c3b28", "mdi:party-popper"),
    "crystalline": ("radial-gradient(circle at 30% 30%, #e0f7fa, #b388ff)", "#433c6e", "mdi:snowflake"),
    "valentine": ("radial-gradient(circle at 30% 30%, #ff85a2, #b3003b)", "#6e1432", "mdi:heart"),
    "love": ("radial-gradient(circle at 30% 30%, #ff85a2, #b3003b)", "#6e1432", "mdi:heart"),
    "halloween": ("linear-gradient(135deg, #ff6a00 0%, #6a0dad 100%)", "#592252", "mdi:halloween"),
}

DEFAULT_SCENE_STYLE = ("radial-gradient(circle at 30% 30%, #ffe29f, #d97706)", "#6e430c", "mdi:palette-outline")

HUE_COLOR_HELPERS_JS = """
  const kelvinStops = [
    [2000, [247, 173, 68]],
    [2188, [240, 183, 93]],
    [2512, [246, 208, 128]],
    [2890, [248, 228, 182]],
    [4000, [248, 244, 232]],
    [6500, [218, 240, 255]],
  ];
  const lerp = (a, b, t) => Math.round(a + (b - a) * t);
  const kelvinRGB = (k) => {
    const c = Math.max(2000, Math.min(6500, k || 2700));
    let lo = kelvinStops[0], hi = kelvinStops[kelvinStops.length - 1];
    for (let i = 0; i < kelvinStops.length - 1; i++) {
      if (c >= kelvinStops[i][0] && c <= kelvinStops[i + 1][0]) {
        lo = kelvinStops[i]; hi = kelvinStops[i + 1]; break;
      }
    }
    const t = hi[0] === lo[0] ? 0 : (c - lo[0]) / (hi[0] - lo[0]);
    return [lerp(lo[1][0], hi[1][0], t), lerp(lo[1][1], hi[1][1], t), lerp(lo[1][2], hi[1][2], t)];
  };
  const hueCurve = (br) => {
    const brc = Math.pow(Math.max(0, Math.min(1, br)), 0.72);
    return [
      [0,   1.00],
      [15,  0.76 + 0.12 * brc],
      [30,  0.56 + 0.24 * brc],
      [50,  0.44 + 0.28 * brc],
      [70,  0.36 + 0.28 * brc],
      [100, 0.32 + 0.24 * brc],
    ];
  };
  const satRich = (rgb, br) => {
    const brc = Math.pow(Math.max(0, Math.min(1, br)), 0.72);
    const mx = Math.max(rgb[0], rgb[1], rgb[2]);
    const mn = Math.min(rgb[0], rgb[1], rgb[2]);
    if (mx - mn > 60 && br < 0.5) {
      const floor = mn * 0.92 * Math.max(0, 1 - brc * 1.5);
      const span = Math.max(1, mx - floor);
      const scale = 0.91 + 0.09 * brc;
      return rgb.map((c) => Math.min(255, Math.max(0, Math.round(255 * scale * Math.max(0, (c - floor) / span)))));
    }
    return rgb;
  };
  const isCTEntity = (ent) => {
    const m = ent.attributes.color_mode;
    const ct = ent.attributes.color_temp_kelvin;
    return m === 'color_temp' || (ct != null && m !== 'xy' && m !== 'rgb' && m !== 'hs');
  };
  const rawRGB = (ent) => {
    if (isCTEntity(ent)) return kelvinRGB(ent.attributes.color_temp_kelvin);
    return ent.attributes.rgb_color || [255, 161, 40];
  };
  const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
  const rgbCss = (c) => `rgb(${c[0]},${c[1]},${c[2]})`;
  const scaleRgb = (c, m) => [
    Math.min(255, Math.max(0, Math.round(c[0] * m))),
    Math.min(255, Math.max(0, Math.round(c[1] * m))),
    Math.min(255, Math.max(0, Math.round(c[2] * m))),
  ];
  const hueVerticalGradient = (baseRgb, br) => {
    const stops = hueCurve(br)
      .map(([pct, m]) => `${rgbCss(scaleRgb(baseRgb, m))} ${pct}%`)
      .join(', ');
    return `linear-gradient(180deg, ${stops})`;
  };
  const hueShadeOverlay = (br) => {
    const stops = hueCurve(br)
      .map(([pct, m]) => `rgba(0,0,0,${(1 - m).toFixed(2)}) ${pct}%`)
      .join(', ');
    return `linear-gradient(180deg, ${stops})`;
  };
  const rgbToHsl = (c) => {
    const r = c[0] / 255, g = c[1] / 255, b = c[2] / 255;
    const mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn;
    let h = 0, s = 0;
    const l = (mx + mn) / 2;
    if (d > 0) {
      s = l > 0.5 ? d / (2 - mx - mn) : d / (mx + mn);
      if (mx === r) h = ((g - b) / d + (g < b ? 6 : 0)) * 60;
      else if (mx === g) h = ((b - r) / d + 2) * 60;
      else h = ((r - g) / d + 4) * 60;
    }
    return [h, s, l];
  };
  const sortVividCols = (rawCols) => {
    const items = rawCols.map((rgb) => ({ rgb, hsl: rgbToHsl(rgb) }));
    items.sort((a, b) => a.hsl[0] - b.hsl[0]);
    if (items.length >= 2) {
      let maxGap = -1, splitIdx = 0;
      for (let i = 0; i < items.length; i++) {
        const cur = items[i].hsl[0];
        const nxt = i + 1 < items.length ? items[i + 1].hsl[0] : items[0].hsl[0] + 360;
        if (nxt - cur > maxGap) { maxGap = nxt - cur; splitIdx = (i + 1) % items.length; }
      }
      if (splitIdx > 0) items.push(...items.splice(0, splitIdx));
    }
    return items.map((it) => it.rgb);
  };
  const buildVividStops = (rawCols) => {
    const sorted = sortVividCols(rawCols);
    return sorted.map((c, idx) => `${rgbCss(c)} ${Math.round((idx / (sorted.length - 1)) * 100)}%`).join(', ');
  };
"""


def make_room_on_js(member_entities: list[str] | None = None) -> str:
    """Return '1' if any member light or attached switch is on (avoiding Hue grouped_light's ~1s lag), else '0'."""
    members = list(member_entities or [])
    if not members:
        return HUE_ON_OPACITY_JS
    members_json = json.dumps(members)
    return f"[[[ return {members_json}.some((id) => states[id] && states[id].state === 'on') ? '1' : '0'; ]]]"


def make_hue_gradient_js(member_entities: list[str] | None = None) -> str:
    """Return button-card JS template for dynamic room/light gradients (caches last ON gradient for smooth fade-out)."""
    members_json = json.dumps(member_entities or [])
    return f"""[[[
  window._hueLastBg = window._hueLastBg || {{}};
  window._hueMultiHold = window._hueMultiHold || {{}};
  const memberIds = {members_json};
  const isOn = memberIds.length > 0
    ? memberIds.some((id) => states[id] && states[id].state === 'on')
    : Boolean(entity && entity.state === 'on');
  if (!isOn) {{
    if (entity) delete window._hueMultiHold[entity.entity_id];
    return (entity && window._hueLastBg[entity.entity_id]) || 'transparent';
  }}
  {HUE_COLOR_HELPERS_JS}
  const anyLightOn = memberIds.some((id) => id.startsWith('light.') && states[id] && states[id].state === 'on');
  const switchOnlyOn = memberIds.length > 0 && !anyLightOn;
  const onMembers = memberIds
    .map((id) => states[id])
    .filter((s) => s && s.state === 'on' && (s.attributes.rgb_color || s.attributes.color_temp_kelvin != null));

  let avgBr = (!switchOnlyOn && entity && entity.attributes.brightness != null) ? entity.attributes.brightness / 255 : 0.85;
  if (onMembers.length > 0) {{
    const sumBr = onMembers.reduce((acc, s) => acc + (s.attributes.brightness != null ? s.attributes.brightness / 255 : 0.85), 0);
    avgBr = sumBr / onMembers.length;
  }}

  let grad = null;
  let fgSample = null;
  if (switchOnlyOn) {{
    // Non-Hue smart plug/switch (e.g. Fairy Lights) is the only thing on in the room -> neutral white glow.
    grad = hueVerticalGradient([216, 213, 206], 0.85);
  }} else if (onMembers.length >= 2) {{
    const cols = onMembers.map((s) => isCTEntity(s) ? kelvinRGB(s.attributes.color_temp_kelvin) : satRich(s.attributes.rgb_color || [255, 161, 40], avgBr));
    let maxD = 0;
    for (let i = 0; i < cols.length; i++) {{
      for (let j = i + 1; j < cols.length; j++) {{
        maxD = Math.max(maxD, dist(cols[i], cols[j]));
      }}
    }}
    if (maxD > 35) {{
      const stops = buildVividStops(cols);
      grad = `${{hueShadeOverlay(avgBr)}}, linear-gradient(90deg in oklab, ${{stops}})`;
      fgSample = sortVividCols(cols)[0];
      if (entity) {{
        window._hueMultiHold[entity.entity_id] = {{ grad, fgSample, ts: Date.now() }};
      }}
    }}
  }} else if (memberIds.length >= 2 && entity) {{
    // Hold the multi-colour gradient briefly (1200ms) during staggered Zigbee turn-off so a single lingering bulb doesn't flash across the card.
    const hold = window._hueMultiHold[entity.entity_id];
    if (hold && (Date.now() - hold.ts) < 1200) {{
      grad = hold.grad;
    }}
  }}

  if (!grad && !switchOnlyOn && entity && isCTEntity(entity)) {{
    grad = hueVerticalGradient(kelvinRGB(entity.attributes.color_temp_kelvin), avgBr);
  }}

  if (!grad) {{
    const src = onMembers[0] || entity;
    const isSwitch = entity && entity.entity_id.startsWith('switch.');
    const baseRgb = isSwitch
      ? [216, 213, 206]
      : (src && isCTEntity(src)
        ? kelvinRGB(src.attributes.color_temp_kelvin)
        : satRich((src && src.attributes.rgb_color) || [255, 161, 40], avgBr));
    grad = hueVerticalGradient(baseRgb, isSwitch ? 0.85 : avgBr);
  }}

  if (entity) window._hueLastBg[entity.entity_id] = grad;
  return grad;
]]]"""


HUE_ON_OPACITY_JS = "[[[ return entity && entity.state === 'on' ? '1' : '0'; ]]]"

HUE_FADE_CARD_MOD = """
ha-card {
  position: relative !important;
  overflow: hidden !important;
}
ha-card::before {
  content: "" !important;
  position: absolute !important;
  inset: 0 !important;
  border-radius: inherit !important;
  background: var(--hue-bg, transparent) !important;
  background-repeat: no-repeat !important;
  opacity: var(--hue-on, 0) !important;
  transition: opacity 0.42s cubic-bezier(0.22, 1, 0.36, 1) !important;
  pointer-events: none !important;
  z-index: 0 !important;
}
#container {
  position: relative !important;
  z-index: 1 !important;
}
"""


def make_room_fg_js(
    member_entities: list[str] | None = None,
    dark: str = "#1b1b1d",
    light: str = "#ffffff",
    off: str = "#ffffff",
) -> str:
    """Return adaptive foreground/surface JS template for room headers and cards."""
    members_json = json.dumps(member_entities or [])
    return f"""[[[
  const memberIds = {members_json};
  const isOn = memberIds.length > 0
    ? memberIds.some((id) => states[id] && states[id].state === 'on')
    : Boolean(entity && entity.state === 'on');
  if (!isOn) return '{off}';
  {HUE_COLOR_HELPERS_JS}
  const anyLightOn = memberIds.some((id) => id.startsWith('light.') && states[id] && states[id].state === 'on');
  const switchOnlyOn = memberIds.length > 0 && !anyLightOn;
  const onMembers = memberIds
    .map((id) => states[id])
    .filter((s) => s && s.state === 'on' && (s.attributes.rgb_color || s.attributes.color_temp_kelvin != null));

  let avgBr = (!switchOnlyOn && entity && entity.attributes.brightness != null) ? entity.attributes.brightness / 255 : 0.85;
  if (onMembers.length > 0) {{
    const sumBr = onMembers.reduce((acc, s) => acc + (s.attributes.brightness != null ? s.attributes.brightness / 255 : 0.85), 0);
    avgBr = sumBr / onMembers.length;
  }}
  const textScale = hueCurve(switchOnlyOn ? 0.85 : avgBr)[1][1];

  let sampleRgb = null;
  if (switchOnlyOn) {{
    sampleRgb = [216, 213, 206];
  }} else if (onMembers.length >= 2) {{
    const cols = onMembers.map((s) => isCTEntity(s) ? kelvinRGB(s.attributes.color_temp_kelvin) : satRich(s.attributes.rgb_color || [255, 161, 40], avgBr));
    let maxD = 0;
    for (let i = 0; i < cols.length; i++) {{
      for (let j = i + 1; j < cols.length; j++) {{
        maxD = Math.max(maxD, dist(cols[i], cols[j]));
      }}
    }}
    if (maxD > 35) {{
      sampleRgb = sortVividCols(cols)[0];
    }}
  }} else if (memberIds.length >= 2 && entity && window._hueMultiHold) {{
    const hold = window._hueMultiHold[entity.entity_id];
    if (hold && hold.fgSample && (Date.now() - hold.ts) < 1200) {{
      sampleRgb = hold.fgSample;
    }}
  }}
  if (!sampleRgb) {{
    const src = onMembers[0] || entity;
    sampleRgb = src && isCTEntity(src)
      ? kelvinRGB(src.attributes.color_temp_kelvin)
      : satRich((src && src.attributes.rgb_color) || [255, 161, 40], avgBr);
  }}
  const lum = (0.299 * sampleRgb[0] + 0.587 * sampleRgb[1] + 0.114 * sampleRgb[2]) * textScale;
  return lum > 172 ? '{dark}' : '{light}';
]]]"""


LIGHT_FG_JS = """[[[
  if (!entity || entity.state !== 'on') return '#ffffff';
  const isSwitch = entity.entity_id.startsWith('switch.');
  const rgb = entity.attributes.rgb_color || (isSwitch ? [216, 213, 206] : null);
  if (!rgb) return '#ffffff';
  const br = isSwitch ? 0.85 : (entity.attributes.brightness != null ? entity.attributes.brightness / 255 : 0.85);
  const brc = Math.pow(Math.max(0, Math.min(1, br)), 0.72);
  const textScale = 0.76 + 0.12 * brc;
  const lum = (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) * textScale;
  return lum > 172 ? '#1b1b1d' : '#ffffff';
]]]"""

LIGHT_SUB_FG_JS = """[[[
  if (!entity || entity.state !== 'on') return 'rgba(255,255,255,0.62)';
  const isSwitch = entity.entity_id.startsWith('switch.');
  const rgb = entity.attributes.rgb_color || (isSwitch ? [216, 213, 206] : null);
  if (!rgb) return 'rgba(255,255,255,0.78)';
  const br = isSwitch ? 0.85 : (entity.attributes.brightness != null ? entity.attributes.brightness / 255 : 0.85);
  const brc = Math.pow(Math.max(0, Math.min(1, br)), 0.72);
  const textScale = 0.76 + 0.12 * brc;
  const lum = (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) * textScale;
  return lum > 172 ? 'rgba(27,27,29,0.78)' : 'rgba(255,255,255,0.80)';
]]]"""

HUE_GRADIENT_JS = make_hue_gradient_js([])
HUE_BORDER_JS = "[[[ return 'none'; ]]]"
HUE_SHADOW_JS = "[[[ return entity && entity.state === 'on' ? 'inset 0 1px 0 rgba(255,255,255,0.22), 0 2px 6px rgba(0,0,0,0.34)' : 'inset 0 1px 0 rgba(255,255,255,0.06), 0 2px 6px rgba(0,0,0,0.34)'; ]]]"
