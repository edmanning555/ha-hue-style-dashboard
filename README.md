# Hue-Style Lighting Dashboard for Home Assistant

An unofficial, auto-discovering, Hue-inspired Lovelace lighting dashboard integration for Home Assistant.

Install via HACS, add the integration from **Settings → Devices & Services**, and your rooms, individual lights, scenes, dynamic scene controls, dimmer/tap-dial switches, and Bridge routines are automatically discovered and kept in sync whenever you add or rename devices.

> **Disclaimer:** This is an independent, unofficial community project inspired by modern smart-lighting app layouts. It is **not affiliated with, endorsed by, or sponsored by Signify Holding or Philips Hue**. No proprietary logos, artwork, scene photography, or app screenshots are included. All third-party Lovelace cards and icon packs remain separate external installs.

---

## Features

- **Zero-config UI setup:** Add via Home Assistant's UI Config Flow (no Long-Lived Access Tokens, `.env` files, or `shell_command` glue).
- **Live auto-sync:** Listens to Home Assistant's device, entity, and area registries (with a 15-second debounce) so newly added rooms, bulbs, scenes, switches, or routines appear automatically.
- **Dynamic room & bulb gradients:** Continuous Kelvin colour-temperature ramp (`2000K`–`6500K`), multi-colour room gradients when bulbs in a room are set to different colours, and brightness-weighted shading.
- **Live-updating room dimmer sliders:** Built-in custom slider (`hue-style-brightness-slider`) with a direct local Hue Bridge CLIP v2 fast-path (`hue_style_dashboard/set_brightness`) and single-slot latest-value-wins pacing for smooth, real-time dimming while you drag (automatically falling back to `light.turn_on` for non-Hue lights).
- **Scenes & dynamic animations:** 2-row horizontally scrollable `MY SCENES` carousel using real Hue scene colour palettes, live room-matched active tile gradients, `auto_dynamic` first-tap animation support, and Play/Stop controls (`hue.activate_scene`).
- **Switch & battery cards:** Displays accessory icons, last-press timestamps, and colour-coded battery indicators across both room views and the dedicated `Switches` tab.
- **Non-Hue smart plugs & lights:** Attach any non-Hue `switch.*` or `light.*` entity into a room via optional YAML overrides — built-in `hue_style_dashboard.toggle_room` and `hue_style_dashboard.toggle_all` services automatically keep room and whole-home switches in sync.
- **Mobile-first layout:** Floating full-bleed room header with safe-area padding, frosted 3-tab bottom navigation (`HOME` · `AUTOMATIONS` · `SWITCHES`), and a top-left sidebar drawer toggle.

---

## How Local Hue Bridge CLIP v2 Metadata Is Used

During initial setup, Home Assistant startup, and every automatic or manual dashboard sync, the integration combines Home Assistant's states and registries with read-only metadata fetched directly over your local LAN from your Hue Bridge's CLIP v2 API. It reuses Home Assistant's existing Hue integration credentials — **no extra API keys or configuration are required**.

| CLIP v2 Resource | What It Enriches Automatically |
|---|---|
| `GET /clip/v2/resource/room` & `zone` | Exact room & zone archetypes (`living_room`, `kids_bedroom`, `kitchen`, `bathroom`, `garden`, etc.) for accurate icons, plus optional **Show Hue Zones** support in Configure. |
| `GET /clip/v2/resource/light` | Exact fixture archetypes (`hue_iris`, `hue_lily`, `ceiling_round`, `spot_bulb`, `table_shade`, `hue_lightstrip`, `plug`, etc.) for accurate light tile icons. |
| `GET /clip/v2/resource/scene` & `smart_scene` | Real scene colour palettes (`xy` and `mirek` converted to sRGB gradients) for every scene swatch (including custom scenes and time-of-day Smart Scenes like *Natural light*), `auto_dynamic` flags, and dynamic scene speeds. |
| `GET /clip/v2/resource/behavior_instance` | Routine trigger times (`07:30`), recurrence days (`Tu, We, Fr`), fade durations (`15 min`), sunset/sunrise offsets, and target room links for Hue Bridge automations. |
| `GET /clip/v2/resource/zigbee_connectivity` | Tracks unreachable/powered-off bulbs so light tiles show a subtle `Unreachable` status when cut off at a wall switch. |
| `GET /clip/v2/resource/entertainment_configuration` | Detects Hue Sync / Entertainment areas and shows a compact live `Sync active` banner on Home only while streaming. |
| `PUT /clip/v2/resource/grouped_light/{id}` & `scene/{id}` | Powers the built-in `hue_style_dashboard/set_brightness` live-dimming fast-path (`200ms` latest-value-wins pacing) and the `hue_style_dashboard.set_scene_speed` service. |

**Fallbacks & precedence:** Any explicit entries in your optional YAML overrides file always take priority over auto-discovered metadata. If a Bridge is unreachable or for non-Hue entities, the integration falls back seamlessly to Home Assistant states, built-in icon/colour defaults, and `light.turn_on`.

---

## External Frontend Prerequisites (Installed Separately)

This integration **does not bundle** third-party frontend cards or icon packs. Install the following via HACS (Frontend) or locally in `/config/www/community/`:

### Required External Cards
1. [`button-card`](https://github.com/custom-cards/button-card) (v7+)
2. [`lovelace-card-mod`](https://github.com/thomasloven/lovelace-card-mod) (v4+)
3. [`kiosk-mode`](https://github.com/NemesisRE/kiosk-mode) (v16+) — only needed if **Hide Home Assistant top bar** is enabled

*(If any required external card is missing, the integration creates a friendly Home Assistant Repair notice listing which ones to install.)*

### Optional External Icon Pack
- [`hass-hue-icons`](https://github.com/arallsopp/hass-hue-icons) (v1.2+) — automatically detected when installed; if omitted, the dashboard cleanly falls back to built-in Material Design Icons (`mdi:*`).

---

## Installation

### Via HACS (Custom Repository)
1. Open **HACS → Integrations → ⋮ → Custom repositories**.
2. Add `https://github.com/edmanning555/ha-hue-style-dashboard` as category **Integration**.
3. Install **Hue-Style Lighting Dashboard** and restart Home Assistant.
4. Go to **Settings → Devices & Services → + Add Integration** and search for **Hue-Style Lighting Dashboard**.
5. Pick your dashboard URL path (default `hue-style`), sidebar title, icon, and options, then click **Submit**.

### Manual Installation
1. Copy `custom_components/hue_style_dashboard` into your Home Assistant `/config/custom_components/` directory.
2. Restart Home Assistant and add **Hue-Style Lighting Dashboard** under **Settings → Devices & Services**.

---

## Services

| Service | Description |
|---|---|
| `hue_style_dashboard.sync_dashboard` | Manually re-discovers all rooms, lights, scenes, switches, and routines and updates the dashboard (supports optional response data). |
| `hue_style_dashboard.toggle_room` | Smart toggle for a room group plus any attached extra `light.*` / `switch.*` entities (turns all off if any is on, otherwise turns all on). |
| `hue_style_dashboard.toggle_all` | Smart whole-home toggle across all discovered rooms and extra entities. |
| `hue_style_dashboard.set_scene_speed` | Sets the animation speed (`0.0`–`1.0`) of a Hue dynamic scene directly via CLIP v2. |

---

## Optional YAML Overrides

Pure auto-discovery works without any YAML files. If you want custom room ordering, custom icons, extra non-Hue plugs inside a room, or custom routine subtitles:

1. Copy [`config.example.yaml`](config.example.yaml) to `/config/hue_dashboard_config.yaml`.
2. Open **Settings → Devices & Services → Hue-Style Lighting Dashboard → Configure** and enter `/config/hue_dashboard_config.yaml` in **Optional YAML overrides file path**.

---

## License

MIT — see [`LICENSE`](LICENSE).
