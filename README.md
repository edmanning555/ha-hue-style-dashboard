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
- **Scenes & dynamic animations:** 2-row horizontally scrollable `MY SCENES` carousel with Play/Stop toggling for dynamic scenes (`hue.activate_scene`).
- **Switch & battery cards:** Displays accessory icons, last-press timestamps, and colour-coded battery indicators across both room views and the dedicated `Switches` tab.
- **Non-Hue smart plugs & lights:** Attach any non-Hue `switch.*` or `light.*` entity into a room via optional YAML overrides — built-in `hue_style_dashboard.toggle_room` and `hue_style_dashboard.toggle_all` services automatically keep room and whole-home switches in sync.
- **Mobile-first layout:** Floating full-bleed room header with safe-area padding, frosted 3-tab bottom navigation (`HOME` · `AUTOMATIONS` · `SWITCHES`), and a top-left sidebar drawer toggle.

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

---

## Optional YAML Overrides

Pure auto-discovery works without any YAML files. If you want custom room ordering, custom icons, extra non-Hue plugs inside a room, or custom routine subtitles:

1. Copy [`config.example.yaml`](config.example.yaml) to `/config/hue_dashboard_config.yaml`.
2. Open **Settings → Devices & Services → Hue-Style Lighting Dashboard → Configure** and enter `/config/hue_dashboard_config.yaml` in **Optional YAML overrides file path**.

---

## License

MIT — see [`LICENSE`](LICENSE).
