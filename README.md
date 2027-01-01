# Hue-Style Lighting Dashboard for Home Assistant

An unofficial, auto-discovering, Hue-inspired Lovelace lighting dashboard integration for Home Assistant.

Install via HACS, add the integration from **Settings → Devices & Services**, and your rooms, individual lights, scenes, dynamic scene controls, dimmer/tap-dial switches, and Bridge routines are automatically discovered and kept in sync whenever you add or rename devices.

> **Disclaimer:** This is an independent, unofficial community project inspired by modern smart-lighting app layouts. It is **not affiliated with, endorsed by, or sponsored by Signify Holding or Philips Hue**. No proprietary logos, artwork, scene photography, or app screenshots are included. All third-party Lovelace cards and icon packs remain separate external installs.

---

## Screenshots

<p align="center">
  <img src="docs/screenshots/home.png" alt="Home overview showing dynamic room gradients and ambient glow" width="260" />
  <img src="docs/screenshots/room.png" alt="Room view showing scenes, individual lights, controls, and automations" width="260" />
  <img src="docs/screenshots/switches.png" alt="Switches and sensors tab showing battery levels and timestamps" width="260" />
</p>

*Home overview, room view (with active dynamic scene), and switches/sensors tab.*

---

## Features

- **Zero-config UI setup & customization:** Add and customize everything via Home Assistant's UI (**Configure** menu) — no Long-Lived Access Tokens, `.env` files, `shell_command` glue, or required YAML files.
- **Live auto-sync + device controls:** Listens to Home Assistant's device, entity, and area registries (with a 15-second debounce) and exposes a **Sync dashboard** button plus diagnostic status sensors (**Last synced**, **Discovered rooms**, **Discovered lights**) directly on the integration's device card.
- **Reusable Room Card for any dashboard:** Includes `custom:hue-style-room-card` with a native Home Assistant visual editor (`getConfigElement`) so you can drop any auto-synced room, zone, or custom room card onto any other dashboard.
- **Dynamic room & bulb gradients:** Concave brightness-weighted vertical gradients, shortest-arc OKLab multi-colour room gradients, adaptive dark/light text contrast, smooth cross-fade transitions, and a dynamic ambient backdrop glow on Home with scoped dark mode.
- **Live-updating room dimmer sliders:** Built-in custom slider (`hue-style-brightness-slider`) with single-slot latest-value-wins pacing calling Home Assistant's public `light.turn_on` action for smooth, real-time dimming while you drag (with touch direction-lock so scrolling stays effortless).
- **Scenes & dynamic animations:** 2-row horizontally scrollable `MY SCENES` carousel using calibrated core scene discs + live Hue Bridge colour palettes, live room-matched active tile gradients, `auto_dynamic` first-tap animation support, and Play/Stop controls (`hue.activate_scene`).
- **Non-Hue lights, plugs, sensors & custom rooms:** Automatically gathers non-Hue lights and room sensors (motion, contact, temperature, humidity, illuminance) in matching Home Assistant areas, with UI pickers to attach extra `light`/`switch`/`input_boolean`/`fan`/sensor entities to any room, create standalone custom (non-Hue) rooms, rename/re-icon/reorder/hide rooms & entities, or exclude unwanted entities from auto-discovery.
- **Switch & battery cards:** Displays accessory icons, last-press timestamps, and colour-coded battery indicators across both room views and the dedicated `Switches` tab.
- **Mobile-first layout:** Floating full-bleed room header with safe-area padding, frosted 3-tab bottom navigation (`HOME` · `AUTOMATIONS` · `SWITCHES`), and a top-left sidebar drawer toggle.
- **Non-destructive Lovelace Dashboard Strategy:** Renders the entire dashboard dynamically via `strategy: { type: custom:hue-style }` — never overwrites stored dashboards and never modifies Home Assistant's internal dashboard collection.

---

## Optional Local Hue Bridge Metadata Pairing

By default, the integration uses only standard Home Assistant states and public actions (`light.turn_on`, `hue.activate_scene`) — **it never reads credentials from Home Assistant's built-in `hue` integration**.

If you want extra read-only metadata fetched directly over your local LAN from your Hue Bridge's CLIP v2 API, open **Settings → Devices & Services → Hue-Style Lighting Dashboard → Configure → Pair local Hue Bridge (optional)**, press the physical Link Button on your Bridge, enter its IP address, and submit within 30 seconds. The integration stores its **own** application key inside its own config entry and can be unpaired at any time.

| Read-Only CLIP v2 Resource | What It Enriches Automatically |
|---|---|
| `GET /clip/v2/resource/room` & `zone` | Exact room & zone archetypes (`living_room`, `kids_bedroom`, `kitchen`, `bathroom`, `garden`, etc.) for accurate icons, plus optional **Show Hue Zones** support in Configure. |
| `GET /clip/v2/resource/light` | Exact fixture archetypes (`hue_iris`, `hue_lily`, `ceiling_round`, `spot_bulb`, `table_shade`, `hue_lightstrip`, `plug`, etc.) for accurate light tile icons. |
| `GET /clip/v2/resource/scene` & `smart_scene` | Real scene colour palettes (`xy` and `mirek` converted to sRGB gradients) for every scene swatch (including custom scenes and time-of-day Smart Scenes like *Natural light*), `auto_dynamic` flags, and dynamic scene speeds. |
| `GET /clip/v2/resource/behavior_instance` | Routine trigger times (`07:30`), recurrence days (`Tu, We, Fr`), fade durations (`15 min`), sunset/sunrise offsets, and target room links for Hue Bridge automations. |
| `GET /clip/v2/resource/zigbee_connectivity` | Tracks unreachable/powered-off bulbs so light tiles show a subtle `Unreachable` status when cut off at a wall switch. |
| `GET /clip/v2/resource/entertainment_configuration` | Detects Hue Sync / Entertainment areas and shows a compact live `Sync active` banner on Home only while streaming. |

All light and scene control always goes through public Home Assistant actions (`light.turn_on` for dimming and `hue.activate_scene` for scenes and dynamic speed).

**Fallbacks & precedence:** UI customizations (from **Configure**) take priority over optional YAML overrides, which in turn take priority over auto-discovered metadata. If you do not pair a Bridge (or for non-Hue entities), the integration falls back seamlessly to Home Assistant states and built-in icon/colour defaults.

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
5. Pick your dashboard key (default `hue-style`), sidebar title, icon, and options, then click **Submit**.
6. Create the dashboard cleanly using the built-in **Dashboard Strategy** (nothing is ever overwritten):
   - Go to **Settings → Dashboards → + Add Dashboard → New dashboard from scratch**.
   - Open your new dashboard → **Edit** (pencil icon) → **⋮ → Raw configuration editor**.
   - Replace the YAML with:

```yaml
strategy:
  type: custom:hue-style
```

   - Save and exit edit mode. *(If you have multiple configured entries, add `url_path: your-key` under `strategy:`.)*

### Manual Installation
1. Copy `custom_components/hue_style_dashboard` into your Home Assistant `/config/custom_components/` directory.
2. Restart Home Assistant and add **Hue-Style Lighting Dashboard** under **Settings → Devices & Services**.

---

## Reusable Room Card (Use on Any Dashboard)

Add any auto-synced Hue room, zone, or custom room card to **any** Home Assistant dashboard via **Add Card → Hue-Style Room Card** (includes a visual editor) or via YAML:

```yaml
type: custom:hue-style-room-card
entity: light.lounge
```

Optional per-card overrides:

```yaml
type: custom:hue-style-room-card
entity: light.lounge
name: Living Room
icon: mdi:sofa
show_slider: true
tap_action:
  action: more-info
```

Because the card fetches its live config from the integration (`hue_style_dashboard/get_room_card`), any added lights, smart plugs, icons, or styling updates automatically flow through to every dashboard using it.

---

## Configuring in the UI

Open **Settings → Devices & Services → Hue-Style Lighting Dashboard → Configure** to manage everything from the UI:

- **Dashboard settings:** Title, icon, top-bar hiding, auto-sync, Hue Zones toggle, automatic non-Hue area light & sensor discovery, spacing, fonts, and optional YAML overrides file path.
- **Pair local Hue Bridge (optional):** Pair with your Bridge using its physical link button to store this integration's own read-only API key (or unpair at any time).
- **Manage extra lights, plugs, toggles & sensors in a room:** Attach any `light`, `switch`, `input_boolean`, `fan`, `binary_sensor`, or `sensor` entity to a room.
- **Rename, re-icon, reorder, or hide a room:** Override display name, icon, Home screen sort order, or hide any Hue room, zone, or custom room.
- **Rename or change icon for a light, plug, toggle, or sensor:** Customize individual entity labels and icons without editing YAML.
- **Manage custom (non-Hue) rooms:** Build full Hue-style room cards and subviews for non-Hue areas (such as a garden, porch, or utility room).
- **Exclude entities from automatic discovery:** Ignore specific non-Hue lights or sensors (such as device status LEDs) during area discovery.
- **Home header toggle extras:** Attach extra entities to the top-right whole-home toggle.

---

## Device Entities & Services

The integration creates a **Dashboard** device in **Settings → Devices & Services** with:
- **Sync dashboard** (`button`) — triggers an immediate dashboard re-sync from the UI.
- **Last synced** (`sensor`, diagnostic) — timestamp of the last sync with full discovery counts in attributes.
- **Discovered rooms** & **Discovered lights** (`sensor`, diagnostic) — live room and light/toggle counts.

| Service | Description |
|---|---|
| `hue_style_dashboard.sync_dashboard` | Manually re-discovers all rooms, lights, scenes, switches, sensors, and routines and updates the dashboard (supports optional response data). |
| `hue_style_dashboard.toggle_room` | Smart toggle for a room group plus any attached `light.*` / `switch.*` / `input_boolean.*` / `fan.*` entities (turns all off if any is on, otherwise turns all on). |
| `hue_style_dashboard.toggle_all` | Smart whole-home toggle across all discovered rooms, custom rooms, and extra entities. |
| `hue_style_dashboard.set_scene_speed` | Sets the animation speed (`0.0`–`1.0`) of a Hue dynamic scene via the public `hue.activate_scene` action. |

---

## Optional YAML Overrides

Everything common can now be configured directly in the UI. For advanced or version-controlled overrides (custom automation subtitles, custom toggle scripts, etc.):

1. Copy [`config.example.yaml`](config.example.yaml) to `/config/hue_dashboard_config.yaml`.
2. Open **Settings → Devices & Services → Hue-Style Lighting Dashboard → Configure → Dashboard settings** and enter `/config/hue_dashboard_config.yaml` in **Optional YAML overrides file path**.

---

## License

MIT — see [`LICENSE`](LICENSE).
