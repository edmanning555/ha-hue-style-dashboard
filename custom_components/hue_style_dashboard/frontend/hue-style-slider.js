/**
 * Live-updating Hue-style brightness slider custom Lovelace card.
 * Sends throttled brightness updates via hue_style_dashboard/set_brightness
 * (direct local Hue Bridge CLIP v2 fast-path with server-side latest-value-wins dropping),
 * falling back transparently to light.turn_on if needed.
 */

const SLIDER_STYLE = `
  :host {
    display: block;
    width: 100%;
    box-sizing: border-box;
    user-select: none;
    -webkit-user-select: none;
    touch-action: none;
  }
  .hit-area {
    position: relative;
    width: 100%;
    height: 24px;
    display: flex;
    align-items: center;
    cursor: pointer;
    touch-action: none;
  }
  .track {
    position: relative;
    width: 100%;
    height: 8px;
    border-radius: 999px;
    background: var(--track-bg, rgba(255, 255, 255, 0.09));
    overflow: visible;
    transition: background 0.42s cubic-bezier(0.22, 1, 0.36, 1);
  }
  .fill {
    position: absolute;
    left: 0;
    top: 0;
    bottom: 0;
    width: calc(var(--value, 0) * 100%);
    border-radius: 999px;
    background: var(--track-active, transparent);
    opacity: var(--fill-opacity, 0);
    pointer-events: none;
    transition: width 0.28s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.42s cubic-bezier(0.22, 1, 0.36, 1);
  }
  .knob {
    position: absolute;
    top: 50%;
    left: clamp(0px, calc(var(--value, 0) * 100% - 8px), calc(100% - 16px));
    transform: translateY(-50%);
    width: 16px;
    height: 16px;
    border-radius: 50%;
    background: #ffffff;
    box-shadow: 0 1px 4px rgba(0, 0, 0, 0.40);
    opacity: var(--knob-opacity, 0);
    transition: opacity 0.42s cubic-bezier(0.22, 1, 0.36, 1), left 0.28s cubic-bezier(0.22, 1, 0.36, 1);
    pointer-events: none;
    z-index: 2;
  }
  :host(.dragging) .fill,
  :host(.dragging) .knob {
    transition: opacity 0.15s ease;
  }
`;

const ACTIVE_GRADIENT =
  "linear-gradient(90deg, rgba(255, 255, 255, 0.14) 0%, rgba(255, 255, 255, 0.48) 55%, rgba(255, 255, 255, 0.90) 100%)";

class HueStyleBrightnessSlider extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = null;
    this._hass = null;
    this._dragging = false;
    this._value = 0;
    this._lastSentPct = null;
    this._lastSendTime = 0;
    this._throttleTimer = null;
    this._ignoreExternalUntil = 0;
    this._sawOnSinceSend = false;

    this.shadowRoot.innerHTML = `
      <style>${SLIDER_STYLE}</style>
      <div class="hit-area" role="slider" aria-valuemin="1" aria-valuemax="100" aria-valuenow="0">
        <div class="track">
          <div class="fill"></div>
          <div class="knob"></div>
        </div>
      </div>
    `;

    this._hitArea = this.shadowRoot.querySelector(".hit-area");
    this._track = this.shadowRoot.querySelector(".track");

    this.addEventListener("click", (e) => {
      e.stopPropagation();
      e.preventDefault();
    });
    this.addEventListener("touchstart", (e) => e.stopPropagation(), { passive: true });
    this.addEventListener("mousedown", (e) => e.stopPropagation());

    this._hitArea.addEventListener("pointerdown", (e) => this._onPointerDown(e));
    this._hitArea.addEventListener("pointermove", (e) => this._onPointerMove(e));
    this._hitArea.addEventListener("pointerup", (e) => this._onPointerUp(e));
    this._hitArea.addEventListener("pointercancel", (e) => this._onPointerUp(e));
  }

  setConfig(config) {
    if (!config || !config.entity) {
      throw new Error("hue-style-brightness-slider requires an entity");
    }
    this._config = {
      ...config,
      throttle_ms: 100,
      transition_ms: 100,
    };
    this._renderFromState();
  }

  _getRoomState(hass) {
    const st = hass.states[this._config.entity];
    const members = Array.isArray(this._config.members) ? this._config.members : [];
    const onMembers = members
      .map((id) => hass.states[id])
      .filter((s) => s && s.state === "on");
    const isOn = members.length > 0 ? onMembers.length > 0 : Boolean(st && st.state === "on");
    return { st, onMembers, isOn };
  }

  set hass(hass) {
    this._hass = hass;
    if (this._dragging || !this._config) return;
    if (Date.now() < this._ignoreExternalUntil) {
      const { isOn } = this._getRoomState(hass);
      if (isOn) {
        this._sawOnSinceSend = true;
        return;
      }
      if (!this._sawOnSinceSend) return;
      this._ignoreExternalUntil = 0;
    }
    this._renderFromState();
  }

  getCardSize() {
    return 1;
  }

  _pctFromEvent(e) {
    const rect = this._track.getBoundingClientRect();
    if (!rect.width) return 1;
    const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    return Math.max(1, Math.min(100, Math.round(ratio * 100)));
  }

  _applyVisual(ratio, isActive) {
    const clamped = Math.max(0, Math.min(1, ratio));
    this._value = clamped;
    this.style.setProperty("--value", String(clamped));
    this.style.setProperty("--knob-opacity", isActive ? "1" : "0");
    this.style.setProperty("--track-bg", isActive ? "rgba(0, 0, 0, 0.14)" : "rgba(255, 255, 255, 0.09)");
    this.style.setProperty("--track-active", ACTIVE_GRADIENT);
    this.style.setProperty("--fill-opacity", isActive ? "1" : "0");
    this._hitArea.setAttribute("aria-valuenow", String(Math.round(clamped * 100)));
  }

  _renderFromState() {
    if (!this._hass || !this._config) return;
    const { st, onMembers, isOn } = this._getRoomState(this._hass);
    if (!isOn) {
      // Keep last fill width while fading opacity out so turn-off doesn't shrink awkwardly.
      this.style.setProperty("--knob-opacity", "0");
      this.style.setProperty("--fill-opacity", "0");
      this.style.setProperty("--track-bg", "rgba(255, 255, 255, 0.09)");
      this._hitArea.setAttribute("aria-valuenow", "0");
      return;
    }
    let br = st && st.attributes.brightness != null ? st.attributes.brightness / 255 : 0;
    if (onMembers.length > 0) {
      const sum = onMembers.reduce(
        (acc, s) => acc + (s.attributes.brightness != null ? s.attributes.brightness / 255 : 0.85),
        0
      );
      br = sum / onMembers.length;
    }
    this._applyVisual(br, true);
  }

  _send(pct, isFinal = false) {
    if (!this._hass || !this._config) return;
    if (!isFinal && this._lastSentPct !== null && Math.abs(pct - this._lastSentPct) < 2) {
      return;
    }
    this._lastSentPct = pct;
    this._lastSendTime = Date.now();
    this._ignoreExternalUntil = Date.now() + 900;
    this._sawOnSinceSend = false;

    const transitionMs = isFinal ? 100 : this._config.transition_ms;
    if (typeof this._hass.callWS === "function") {
      this._hass
        .callWS({
          type: "hue_style_dashboard/set_brightness",
          entity_id: this._config.entity,
          brightness_pct: pct,
          transition_ms: transitionMs,
          final: isFinal,
        })
        .catch(() => {
          this._hass.callService("light", "turn_on", {
            entity_id: this._config.entity,
            brightness_pct: pct,
            transition: transitionMs / 1000,
          });
        });
    } else {
      this._hass.callService("light", "turn_on", {
        entity_id: this._config.entity,
        brightness_pct: pct,
        transition: transitionMs / 1000,
      });
    }
  }

  _scheduleSend(pct) {
    const throttle = this._config ? this._config.throttle_ms : 85;
    const elapsed = Date.now() - this._lastSendTime;
    if (elapsed >= throttle) {
      if (this._throttleTimer) {
        clearTimeout(this._throttleTimer);
        this._throttleTimer = null;
      }
      this._send(pct, false);
    } else if (!this._throttleTimer) {
      this._throttleTimer = setTimeout(() => {
        this._throttleTimer = null;
        if (this._dragging) {
          this._send(Math.max(1, Math.round(this._value * 100)), false);
        }
      }, throttle - elapsed);
    }
  }

  _onPointerDown(e) {
    if (e.button !== undefined && e.button !== 0 && e.pointerType === "mouse") return;
    e.stopPropagation();
    e.preventDefault();
    this._dragging = true;
    this.classList.add("dragging");
    this._lastSentPct = null;
    try {
      this._hitArea.setPointerCapture(e.pointerId);
    } catch (_) {}
    const pct = this._pctFromEvent(e);
    this._applyVisual(pct / 100, true);
    this._scheduleSend(pct);
  }

  _onPointerMove(e) {
    if (!this._dragging) return;
    e.stopPropagation();
    e.preventDefault();
    const pct = this._pctFromEvent(e);
    this._applyVisual(pct / 100, true);
    this._scheduleSend(pct);
  }

  _onPointerUp(e) {
    if (!this._dragging) return;
    e.stopPropagation();
    this._dragging = false;
    this.classList.remove("dragging");
    try {
      this._hitArea.releasePointerCapture(e.pointerId);
    } catch (_) {}
    if (this._throttleTimer) {
      clearTimeout(this._throttleTimer);
      this._throttleTimer = null;
    }
    const pct = this._pctFromEvent(e);
    this._applyVisual(pct / 100, true);
    this._send(pct, true);
  }
}

if (!customElements.get("hue-style-brightness-slider")) {
  customElements.define("hue-style-brightness-slider", HueStyleBrightnessSlider);
}

const HUE_AMBIENT_STYLE_ID = "hue-style-dark-mode-override";
const HUE_AMBIENT_DARK_CSS = `
  :root, html, body {
    color-scheme: dark !important;
    background-color: #141416 !important;
    --primary-background-color: #141416 !important;
    --secondary-background-color: #1c1c1e !important;
    --card-background-color: #242426 !important;
    --ha-card-background: #242426 !important;
    --primary-text-color: #ffffff !important;
    --secondary-text-color: rgba(255, 255, 255, 0.62) !important;
    --app-header-background-color: #141416 !important;
    --app-header-text-color: #ffffff !important;
    --lovelace-background: #141416 !important;
    --divider-color: rgba(255, 255, 255, 0.08) !important;
  }
`;

const HUE_AMBIENT_KELVIN = [
  [2000, [247, 173, 68]],
  [2188, [240, 183, 93]],
  [2512, [246, 208, 128]],
  [2890, [248, 228, 182]],
  [4000, [248, 244, 232]],
  [6500, [218, 240, 255]],
];

function _hueAmbientKelvinRGB(k) {
  const c = Math.max(2000, Math.min(6500, k || 2700));
  let lo = HUE_AMBIENT_KELVIN[0];
  let hi = HUE_AMBIENT_KELVIN[HUE_AMBIENT_KELVIN.length - 1];
  for (let i = 0; i < HUE_AMBIENT_KELVIN.length - 1; i++) {
    if (c >= HUE_AMBIENT_KELVIN[i][0] && c <= HUE_AMBIENT_KELVIN[i + 1][0]) {
      lo = HUE_AMBIENT_KELVIN[i];
      hi = HUE_AMBIENT_KELVIN[i + 1];
      break;
    }
  }
  const t = hi[0] === lo[0] ? 0 : (c - lo[0]) / (hi[0] - lo[0]);
  const mix = (a, b) => Math.round(a + (b - a) * t);
  return [mix(lo[1][0], hi[1][0]), mix(lo[1][1], hi[1][1]), mix(lo[1][2], hi[1][2])];
}

function _hueAmbientHue(rgb) {
  const r = rgb[0] / 255, g = rgb[1] / 255, b = rgb[2] / 255;
  const mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn;
  if (!d) return 0;
  if (mx === r) return ((g - b) / d + (g < b ? 6 : 0)) * 60;
  if (mx === g) return ((b - r) / d + 2) * 60;
  return ((r - g) / d + 4) * 60;
}

class HueStyleAmbientBg extends HTMLElement {
  constructor() {
    super();
    this._config = null;
    this._hass = null;
    this._lastKey = null;
    this._backdrop = null;
    this._layerA = null;
    this._layerB = null;
    this._useA = true;
    this._viewHost = null;
  }

  setConfig(config) {
    this._config = config || {};
    this._updateAmbient();
  }

  set hass(hass) {
    this._hass = hass;
    this._updateAmbient();
  }

  getCardSize() {
    return 0;
  }

  connectedCallback() {
    this.style.cssText = "position:fixed;width:0;height:0;overflow:hidden;pointer-events:none;margin:0;padding:0;";
    window._hueStyleDarkCount = (window._hueStyleDarkCount || 0) + 1;
    if (window._hueStyleDarkTimer) {
      clearTimeout(window._hueStyleDarkTimer);
      window._hueStyleDarkTimer = null;
    }
    if (!document.getElementById(HUE_AMBIENT_STYLE_ID)) {
      const style = document.createElement("style");
      style.id = HUE_AMBIENT_STYLE_ID;
      style.textContent = HUE_AMBIENT_DARK_CSS;
      document.head.appendChild(style);
    }
    this._ensureBackdrop();
    this._updateAmbient();
  }

  disconnectedCallback() {
    window._hueStyleDarkCount = Math.max(0, (window._hueStyleDarkCount || 0) - 1);
    if (this._backdrop && this._backdrop.parentNode) {
      this._backdrop.parentNode.removeChild(this._backdrop);
    }
    this._backdrop = null;
    this._layerA = null;
    this._layerB = null;
    this._lastKey = null;
    if (window._hueStyleDarkCount === 0) {
      window._hueStyleDarkTimer = setTimeout(() => {
        window._hueStyleDarkTimer = null;
        if (!window._hueStyleDarkCount) {
          const el = document.getElementById(HUE_AMBIENT_STYLE_ID);
          if (el) el.remove();
        }
      }, 120);
    }
  }

  _findViewRoot() {
    let node = this;
    while (node) {
      const root = node.getRootNode && node.getRootNode();
      if (!root || root === document) break;
      const host = root.host;
      if (host && /^HUI-.*-VIEW$/i.test(host.tagName)) {
        return { host, root };
      }
      node = host;
    }
    return null;
  }

  _ensureBackdrop() {
    if (!this._config || !this._config.ambient) return;
    if (this._backdrop && this._backdrop.isConnected) return;
    const found = this._findViewRoot();
    if (!found) return;
    const { host, root } = found;
    this._viewHost = host;
    host.style.setProperty("background", "#141416", "important");
    host.style.setProperty("isolation", "isolate");

    const wrap = document.createElement("div");
    wrap.className = "hue-style-ambient-wrap";
    wrap.style.cssText = "position:fixed;inset:0;z-index:-1;pointer-events:none;background:#141416;overflow:hidden;";
    const mkLayer = (op) => {
      const d = document.createElement("div");
      d.style.cssText = `position:absolute;inset:0;opacity:${op};transition:opacity 0.9s cubic-bezier(0.22,1,0.36,1);pointer-events:none;`;
      return d;
    };
    this._layerA = mkLayer(1);
    this._layerB = mkLayer(0);
    wrap.appendChild(this._layerA);
    wrap.appendChild(this._layerB);
    root.insertBefore(wrap, root.firstChild);
    this._backdrop = wrap;
  }

  _computeAmbientBg() {
    const members = (this._config && Array.isArray(this._config.entities)) ? this._config.entities : [];
    const baseDark = "linear-gradient(180deg, #1b1c20 0%, #141416 58%)";
    if (!this._hass || !members.length) return baseDark;

    const lit = [];
    for (const id of members) {
      const s = this._hass.states[id];
      if (!s || s.state !== "on") continue;
      let rgb = null;
      let br = 0.75;
      if (id.startsWith("switch.")) {
        rgb = [216, 213, 206];
      } else {
        const a = s.attributes || {};
        const cm = a.color_mode;
        if (cm === "color_temp" || (a.color_temp_kelvin != null && cm !== "xy" && cm !== "rgb" && cm !== "hs")) {
          rgb = _hueAmbientKelvinRGB(a.color_temp_kelvin);
        } else if (Array.isArray(a.rgb_color)) {
          rgb = a.rgb_color;
        } else {
          rgb = [255, 161, 40];
        }
        br = a.brightness != null ? Math.max(0.05, a.brightness / 255) : 0.75;
      }
      lit.push({ rgb, br, hue: _hueAmbientHue(rgb) });
    }

    if (!lit.length) return baseDark;

    const avgBr = lit.reduce((acc, x) => acc + x.br, 0) / lit.length;
    const alpha = Math.min(0.24, 0.10 + 0.12 * Math.pow(avgBr, 0.65));

    // Bucket into up to 3 distinct hues along the top edge for Hue's soft atmospheric wash.
    lit.sort((a, b) => a.hue - b.hue);
    const groups = [];
    for (const item of lit) {
      const match = groups.find((g) => {
        const d = Math.abs(g.hue - item.hue);
        return Math.min(d, 360 - d) < 42;
      });
      if (match) {
        match.sum[0] += item.rgb[0];
        match.sum[1] += item.rgb[1];
        match.sum[2] += item.rgb[2];
        match.n += 1;
      } else {
        groups.push({ hue: item.hue, sum: [...item.rgb], n: 1 });
      }
    }
    const cols = groups.slice(0, 3).map((g) => [
      Math.round(g.sum[0] / g.n),
      Math.round(g.sum[1] / g.n),
      Math.round(g.sum[2] / g.n),
    ]);
    const rgba = (c, a) => `rgba(${c[0]},${c[1]},${c[2]},${a.toFixed(3)})`;

    if (cols.length === 1) {
      const c = cols[0];
      return `radial-gradient(ellipse 140% 56% at 50% 0%, ${rgba(c, alpha)} 0%, ${rgba(c, alpha * 0.42)} 42%, rgba(20,20,22,0) 88%), ${baseDark}`;
    }
    if (cols.length === 2) {
      return [
        `radial-gradient(ellipse 90% 54% at 15% 0%, ${rgba(cols[0], alpha)} 0%, rgba(20,20,22,0) 82%)`,
        `radial-gradient(ellipse 90% 54% at 85% 0%, ${rgba(cols[1], alpha)} 0%, rgba(20,20,22,0) 82%)`,
        baseDark,
      ].join(", ");
    }
    return [
      `radial-gradient(ellipse 75% 52% at 12% 0%, ${rgba(cols[0], alpha)} 0%, rgba(20,20,22,0) 82%)`,
      `radial-gradient(ellipse 75% 52% at 50% 0%, ${rgba(cols[1], alpha)} 0%, rgba(20,20,22,0) 82%)`,
      `radial-gradient(ellipse 75% 52% at 88% 0%, ${rgba(cols[2], alpha)} 0%, rgba(20,20,22,0) 82%)`,
      baseDark,
    ].join(", ");
  }

  _updateAmbient() {
    if (!this._config || !this._config.ambient) return;
    if (!this._backdrop) this._ensureBackdrop();
    if (!this._layerA || !this._layerB) return;
    const bg = this._computeAmbientBg();
    if (bg === this._lastKey) return;
    this._lastKey = bg;
    if (this._useA) {
      this._layerB.style.background = bg;
      this._layerB.style.opacity = "1";
      this._layerA.style.opacity = "0";
    } else {
      this._layerA.style.background = bg;
      this._layerA.style.opacity = "1";
      this._layerB.style.opacity = "0";
    }
    this._useA = !this._useA;
  }
}

if (!customElements.get("hue-style-ambient-bg")) {
  customElements.define("hue-style-ambient-bg", HueStyleAmbientBg);
}
