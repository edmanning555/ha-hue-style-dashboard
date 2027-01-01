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
    touch-action: pan-y;
  }
  .hit-area {
    position: relative;
    width: 100%;
    height: 24px;
    display: flex;
    align-items: center;
    cursor: pointer;
    touch-action: pan-y;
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
    this._pendingTouch = false;
    this._pointerId = null;
    this._startX = 0;
    this._startY = 0;
    this._value = 0;
    this._lastSentPct = null;
    this._lastSendTime = 0;
    this._lastMovePct = null;
    this._lastMoveTime = 0;
    this._dragVelocity = 0;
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
    this._hitArea.addEventListener("pointercancel", (e) => this._onPointerCancel(e));
  }

  setConfig(config) {
    if (!config || !config.entity) {
      throw new Error("hue-style-brightness-slider requires an entity");
    }
    this._config = {
      ...config,
      throttle_ms: 120,
      transition_ms: 300,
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
    // Adaptive deadband: ignore small jitter on slow drags (2%) and mid-whip noise on fast drags (6%).
    const deadband = this._dragVelocity >= 120 ? 6 : 2;
    if (!isFinal && this._lastSentPct !== null && Math.abs(pct - this._lastSentPct) < deadband) {
      return;
    }
    this._lastSentPct = pct;
    this._lastSendTime = Date.now();
    this._ignoreExternalUntil = Date.now() + 1400;
    this._sawOnSinceSend = false;

    const transitionMs = isFinal ? 200 : this._config.transition_ms;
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

  _beginDrag(e) {
    this._pendingTouch = false;
    this._dragging = true;
    this._pointerId = e.pointerId;
    this.classList.add("dragging");
    this._lastSentPct = null;
    this._lastMovePct = null;
    this._lastMoveTime = Date.now();
    this._dragVelocity = 0;
    try {
      this._hitArea.setPointerCapture(e.pointerId);
    } catch (_) {}
  }

  _onPointerDown(e) {
    if (e.button !== undefined && e.button !== 0 && e.pointerType === "mouse") return;
    e.stopPropagation();
    this._pointerId = e.pointerId;
    if (e.pointerType === "touch") {
      // Wait for horizontal movement (or a clean tap release) before dimming so vertical scrolls win.
      this._pendingTouch = true;
      this._startX = e.clientX;
      this._startY = e.clientY;
      return;
    }
    e.preventDefault();
    this._beginDrag(e);
    const pct = this._pctFromEvent(e);
    this._applyVisual(pct / 100, true);
    this._scheduleSend(pct);
  }

  _onPointerMove(e) {
    if (this._pendingTouch && e.pointerId === this._pointerId) {
      const dx = Math.abs(e.clientX - this._startX);
      const dy = Math.abs(e.clientY - this._startY);
      if (dx < 6 && dy < 6) return;
      if (dy > dx) {
        // Vertical scroll intent: abort and let the page scroll cleanly.
        this._pendingTouch = false;
        this._pointerId = null;
        return;
      }
      e.stopPropagation();
      e.preventDefault();
      this._beginDrag(e);
      const pct = this._pctFromEvent(e);
      this._applyVisual(pct / 100, true);
      this._scheduleSend(pct);
      return;
    }
    if (!this._dragging || e.pointerId !== this._pointerId) return;
    e.stopPropagation();
    e.preventDefault();
    const pct = this._pctFromEvent(e);
    const now = Date.now();
    if (this._lastMovePct !== null && now > this._lastMoveTime) {
      const dt = (now - this._lastMoveTime) / 1000;
      const instVel = Math.abs(pct - this._lastMovePct) / dt;
      this._dragVelocity = this._dragVelocity * 0.5 + instVel * 0.5;
    }
    this._lastMovePct = pct;
    this._lastMoveTime = now;
    this._applyVisual(pct / 100, true);
    this._scheduleSend(pct);
  }

  _onPointerUp(e) {
    if (e.pointerId !== this._pointerId) return;
    if (this._pendingTouch) {
      // Deliberate stationary tap on the slider bar.
      e.stopPropagation();
      this._pendingTouch = false;
      this._pointerId = null;
      const pct = this._pctFromEvent(e);
      this._applyVisual(pct / 100, true);
      this._send(pct, true);
      return;
    }
    if (!this._dragging) return;
    e.stopPropagation();
    this._dragging = false;
    this._pointerId = null;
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

  _onPointerCancel(e) {
    if (e.pointerId !== this._pointerId && this._pointerId !== null) return;
    this._pendingTouch = false;
    this._dragging = false;
    this._pointerId = null;
    this.classList.remove("dragging");
    if (this._throttleTimer) {
      clearTimeout(this._throttleTimer);
      this._throttleTimer = null;
    }
    try {
      this._hitArea.releasePointerCapture(e.pointerId);
    } catch (_) {}
    this._renderFromState();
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
      if (!id.startsWith("light.")) {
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

/**
 * Reusable Hue-style room card usable on ANY Home Assistant dashboard.
 * Fetches the exact auto-synced room card config from the integration backend
 * (hue_style_dashboard/get_room_card) so gradients, adaptive text, member
 * lights, attached smart plugs, icons, and the live slider never go stale.
 *
 * Usage:
 *   type: custom:hue-style-room-card
 *   entity: light.lounge
 *   # Optional overrides:
 *   name: Living Room
 *   icon: mdi:sofa
 *   show_slider: true
 *   navigation_path: /hue-style/lounge
 *   tap_action:
 *     action: more-info
 *   hold_action:
 *     action: toggle
 *   margin_bottom: 0px
 */
class HueStyleRoomCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = null;
    this._hass = null;
    this._card = null;
    this._fetchSeq = 0;
    this._fetching = false;
    this._retryTimer = null;
    this._retries = 0;
    this._loadedEntity = null;
    this._resizeObserver = null;
    this._container = document.createElement("div");
    this._container.style.cssText = "display:block;width:100%;height:100%;";
    const style = document.createElement("style");
    style.textContent = ":host { display: block; width: 100%; height: 100%; }";
    this.shadowRoot.appendChild(style);
    this.shadowRoot.appendChild(this._container);
  }

  static getConfigElement() {
    return document.createElement("hue-style-room-card-editor");
  }

  static getStubConfig(hass) {
    if (hass && hass.states) {
      const room = Object.values(hass.states).find(
        (s) =>
          s.entity_id.startsWith("light.") &&
          s.attributes &&
          s.attributes.is_hue_group &&
          s.attributes.hue_type === "room"
      );
      if (room) {
        return { entity: room.entity_id };
      }
    }
    return { entity: "light.lounge" };
  }

  setConfig(config) {
    if (!config || !config.entity) {
      throw new Error("hue-style-room-card requires an 'entity' (e.g. light.lounge)");
    }
    const prevEntity = this._config ? this._config.entity : null;
    this._config = { ...config };
    this._retries = 0;
    if (this._retryTimer) {
      clearTimeout(this._retryTimer);
      this._retryTimer = null;
    }
    if (prevEntity !== this._config.entity || !this._card) {
      this._card = null;
      this._loadedEntity = null;
      this._renderPlaceholder();
    }
    if (this._hass) {
      this._loadCard();
    }
  }

  set hass(hass) {
    this._hass = hass;
    if (this._card) {
      this._card.hass = hass;
    }
    if (this._config && !this._card && !this._fetching && this._loadedEntity !== this._config.entity && !this._retryTimer) {
      this._loadCard();
    }
  }

  connectedCallback() {
    if (this._config && this._hass && !this._card && !this._fetching) {
      this._loadCard();
    }
    this._startResizeObserver();
  }

  disconnectedCallback() {
    if (this._retryTimer) {
      clearTimeout(this._retryTimer);
      this._retryTimer = null;
    }
    if (this._resizeObserver) {
      this._resizeObserver.disconnect();
      this._resizeObserver = null;
    }
  }

  _isConstrainedToOneRow(h) {
    if (h <= 0 || h >= 78) return false;
    let el = this;
    for (let i = 0; i < 6 && el; i += 1) {
      const parent = el.parentElement || (el.getRootNode && el.getRootNode().host);
      if (!parent || parent === document.body) break;
      const gr = getComputedStyle(parent).gridRowEnd;
      if (gr && gr !== "auto") {
        return gr === "span 1" || gr === "1";
      }
      el = parent;
    }
    return false;
  }

  _startResizeObserver() {
    if (this._resizeObserver || typeof ResizeObserver === "undefined") return;
    this._resizeObserver = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (!entry || !this._card || (this._config && this._config.show_slider === false)) return;
      const h = entry.contentRect.height;
      if (h <= 0) return;
      if (this._isConstrainedToOneRow(h)) {
        this._card.setAttribute("data-hue-tight", "");
      } else {
        this._card.removeAttribute("data-hue-tight");
      }
    });
    this._resizeObserver.observe(this);
  }

  _syncTightState() {
    if (!this._card || (this._config && this._config.show_slider === false)) return;
    const h = this.getBoundingClientRect().height;
    if (this._isConstrainedToOneRow(h)) {
      this._card.setAttribute("data-hue-tight", "");
    } else if (h >= 78) {
      this._card.removeAttribute("data-hue-tight");
    }
  }

  getCardSize() {
    return this._config && this._config.show_slider === false ? 1 : 2;
  }

  getGridOptions() {
    return {
      columns: 12,
      min_columns: 6,
      rows: "auto",
      min_rows: 1,
    };
  }

  _renderPlaceholder() {
    const h = this._config && this._config.show_slider === false ? 70 : 98;
    this._container.innerHTML = `<div style="min-height:${h}px;height:100%;border-radius:10px;background:linear-gradient(180deg,#3c3a37 0%,#343230 100%);box-shadow:inset 0 1px 0 rgba(255,255,255,0.06),0 2px 6px rgba(0,0,0,0.30);"></div>`;
  }

  _renderError(prefix, codeText, suffix, detailText) {
    const box = document.createElement("div");
    box.style.cssText =
      "padding:14px 16px;border-radius:10px;background:#2c2d30;color:rgba(255,255,255,0.85);font-size:12.5px;line-height:1.4;border:1px solid rgba(255,255,255,0.10);";
    box.appendChild(document.createTextNode(prefix));
    if (codeText) {
      const code = document.createElement("code");
      code.textContent = codeText;
      box.appendChild(code);
    }
    if (suffix) {
      box.appendChild(document.createTextNode(suffix));
    }
    if (detailText) {
      box.appendChild(document.createElement("br"));
      const span = document.createElement("span");
      span.style.opacity = "0.65";
      span.textContent = detailText;
      box.appendChild(span);
    }
    this._container.replaceChildren(box);
  }

  _applyStyleEntry(list, prop, value) {
    if (!Array.isArray(list)) return;
    const idx = list.findIndex((item) => item && Object.prototype.hasOwnProperty.call(item, prop));
    if (idx >= 0) {
      list[idx] = { [prop]: value };
    } else {
      list.push({ [prop]: value });
    }
  }

  _applyOverrides(baseCard) {
    const cfg = JSON.parse(JSON.stringify(baseCard));
    const ov = this._config || {};

    if (ov.name !== undefined) cfg.name = ov.name;
    if (ov.icon !== undefined) cfg.icon = ov.icon;
    if (ov.tap_action !== undefined) {
      cfg.tap_action = ov.tap_action;
    } else if (ov.navigation_path !== undefined) {
      cfg.tap_action = { action: "navigate", navigation_path: ov.navigation_path };
    }
    if (ov.hold_action !== undefined) cfg.hold_action = ov.hold_action;

    cfg.styles = cfg.styles || {};
    cfg.styles.card = cfg.styles.card || [];
    this._applyStyleEntry(
      cfg.styles.card,
      "margin-bottom",
      ov.margin_bottom !== undefined ? ov.margin_bottom : "0px"
    );
    this._applyStyleEntry(cfg.styles.card, "height", "100%");
    this._applyStyleEntry(cfg.styles.card, "box-sizing", "border-box");

    const compact = ov.show_slider === false;
    const baseCardMod = cfg.card_mod && typeof cfg.card_mod.style === "string" ? cfg.card_mod.style : "";
    const alignCss = compact ? "align-content: center !important;" : "align-content: space-between !important;";
    const tightCss = compact
      ? ""
      : `
:host([data-hue-tight]) ha-card { padding: 4px 14px 4px 14px !important; }
:host([data-hue-tight]) #container {
  grid-template-rows: 28px 18px !important;
  row-gap: 2px !important;
  align-content: center !important;
}
:host([data-hue-tight]) #slider { margin-top: -2px !important; }`;
    cfg.card_mod = {
      ...(cfg.card_mod || {}),
      style: `${baseCardMod}\n:host { display: block !important; width: 100% !important; height: 100% !important; }\nha-card { height: 100% !important; box-sizing: border-box !important; }\n#container { height: 100% !important; ${alignCss} }${tightCss}`,
    };

    if (compact) {
      if (cfg.custom_fields) {
        delete cfg.custom_fields.slider;
      }
      cfg.styles.grid = cfg.styles.grid || [];
      this._applyStyleEntry(cfg.styles.grid, "grid-template-areas", '"i n toggle"');
      this._applyStyleEntry(cfg.styles.grid, "grid-template-rows", "38px");
      this._applyStyleEntry(cfg.styles.grid, "row-gap", "0px");
      this._applyStyleEntry(cfg.styles.card, "padding", "16px 14px");
    }

    return cfg;
  }

  async _loadCard() {
    if (!this._hass || !this._config) return;
    const seq = ++this._fetchSeq;
    const entityId = this._config.entity;
    this._fetching = true;

    try {
      const resp = await this._hass.callWS({
        type: "hue_style_dashboard/get_room_card",
        entity_id: entityId,
      });
      if (seq !== this._fetchSeq) return;

      if (!resp || !resp.card) {
        // Retry briefly right after HA startup while the initial dashboard sync completes.
        if (this._retries < 4) {
          this._retries += 1;
          const delay = 800 * this._retries;
          this._retryTimer = setTimeout(() => {
            this._retryTimer = null;
            this._loadCard();
          }, delay);
          return;
        }
        const availText =
          resp && Array.isArray(resp.available) && resp.available.length
            ? `Available: ${resp.available.join(", ")}`
            : "";
        this._loadedEntity = entityId;
        this._renderError("Room ", entityId, " was not found in Hue-Style Lighting Dashboard.", availText);
        return;
      }

      const finalCfg = this._applyOverrides(resp.card);
      const helpers = await window.loadCardHelpers();
      if (seq !== this._fetchSeq) return;

      const cardEl = helpers.createCardElement(finalCfg);
      cardEl.hass = this._hass;
      this._container.replaceChildren(cardEl);
      this._card = cardEl;
      this._loadedEntity = entityId;
      this._syncTightState();
      this._startResizeObserver();
    } catch (err) {
      if (seq !== this._fetchSeq) return;
      this._loadedEntity = entityId;
      const errMsg = err && err.message ? err.message : String(err);
      this._renderError("Failed to load Hue-Style room card for ", entityId, `: ${errMsg}`, "");
    } finally {
      if (seq === this._fetchSeq) {
        this._fetching = false;
      }
    }
  }
}

if (!customElements.get("hue-style-room-card")) {
  customElements.define("hue-style-room-card", HueStyleRoomCard);
}

/**
 * Native Home Assistant visual editor for custom:hue-style-room-card.
 * Uses HA's built-in <ha-form> populated with live rooms from hue_style_dashboard/list_rooms.
 */
class HueStyleRoomCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._rooms = null;
    this._loadingRooms = false;
    this._form = null;
    this._lastConfigKey = "";
  }

  setConfig(config) {
    this._config = { ...(config || {}) };
    this._lastConfigKey = JSON.stringify(this._config);
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    if (this._form) {
      this._form.hass = hass;
    }
    if (hass && this._rooms === null && !this._loadingRooms) {
      this._fetchRooms();
    }
  }

  async _fetchRooms() {
    if (!this._hass) return;
    this._loadingRooms = true;
    try {
      const resp = await this._hass.callWS({ type: "hue_style_dashboard/list_rooms" });
      if (resp && Array.isArray(resp.rooms) && resp.rooms.length) {
        this._rooms = resp.rooms.map((r) => ({ value: r.entity, label: r.name }));
      }
    } catch (_err) {
      // Fallback to Hue room light groups if WS is temporarily unavailable.
    }
    if (!this._rooms && this._hass && this._hass.states) {
      this._rooms = Object.values(this._hass.states)
        .filter((s) => s.entity_id.startsWith("light.") && s.attributes && s.attributes.is_hue_group)
        .sort((a, b) => String(a.attributes.friendly_name || a.entity_id).localeCompare(String(b.attributes.friendly_name || b.entity_id)))
        .map((s) => ({ value: s.entity_id, label: String(s.attributes.friendly_name || s.entity_id) }));
    }
    if (!this._rooms) {
      this._rooms = [];
    }
    this._loadingRooms = false;
    this._render();
  }

  _tapModeFromConfig(cfg) {
    if (cfg.navigation_path) return "navigate";
    const ta = cfg.tap_action;
    if (!ta) return "default";
    if (ta.action === "more-info") return "more-info";
    if (ta.action === "toggle") return "toggle";
    if (ta.action === "none") return "none";
    if (ta.action === "navigate") return "navigate";
    return "default";
  }

  _formData() {
    const cfg = this._config || {};
    const tapMode = this._tapModeFromConfig(cfg);
    const navPath = cfg.navigation_path || (cfg.tap_action && cfg.tap_action.action === "navigate" ? cfg.tap_action.navigation_path : "") || "";
    return {
      entity: cfg.entity || "",
      name: cfg.name || "",
      icon: cfg.icon || "",
      show_slider: cfg.show_slider !== false,
      tap_mode: tapMode,
      navigation_path: navPath,
    };
  }

  _formSchema(tapMode) {
    const options = [...(this._rooms || [])];
    const currentEntity = this._config && this._config.entity;
    if (currentEntity && !options.some((o) => o.value === currentEntity)) {
      options.unshift({ value: currentEntity, label: currentEntity });
    }
    const schema = [
      {
        name: "entity",
        required: true,
        selector: options.length
          ? { select: { options, mode: "dropdown", custom_value: true } }
          : { entity: { domain: "light" } },
      },
      { name: "name", selector: { text: {} } },
      { name: "icon", selector: { icon: {} } },
      { name: "show_slider", selector: { boolean: {} } },
      {
        name: "tap_mode",
        selector: {
          select: {
            mode: "dropdown",
            options: [
              { value: "default", label: "Open Hue-Style room view (default)" },
              { value: "more-info", label: "Open Home Assistant more-info dialog" },
              { value: "toggle", label: "Toggle room on / off" },
              { value: "navigate", label: "Navigate to custom path" },
              { value: "none", label: "No action" },
            ],
          },
        },
      },
    ];
    if (tapMode === "navigate") {
      schema.push({ name: "navigation_path", selector: { text: {} } });
    }
    return schema;
  }

  _computeLabel(schema) {
    const labels = {
      entity: "Room",
      name: "Custom name (optional)",
      icon: "Custom icon (optional)",
      show_slider: "Show brightness slider",
      tap_mode: "Tap action",
      navigation_path: "Navigation path (e.g. /hue-style/lounge)",
    };
    return labels[schema.name] || schema.name;
  }

  _onValueChanged(ev) {
    ev.stopPropagation();
    const val = (ev.detail && ev.detail.value) || {};
    const next = { ...this._config, type: this._config.type || "custom:hue-style-room-card" };

    if (val.entity) next.entity = val.entity;
    if (val.name && String(val.name).trim()) next.name = String(val.name).trim();
    else delete next.name;

    if (val.icon && String(val.icon).trim()) next.icon = String(val.icon).trim();
    else delete next.icon;

    if (val.show_slider === false) next.show_slider = false;
    else delete next.show_slider;

    delete next.navigation_path;
    const mode = val.tap_mode || "default";
    if (mode === "default") {
      delete next.tap_action;
    } else if (mode === "more-info") {
      next.tap_action = { action: "more-info" };
    } else if (mode === "toggle") {
      next.tap_action = { action: "toggle" };
    } else if (mode === "none") {
      next.tap_action = { action: "none" };
    } else if (mode === "navigate") {
      const p = (val.navigation_path || "").trim();
      if (p) {
        next.tap_action = { action: "navigate", navigation_path: p };
      } else {
        next.tap_action = { action: "navigate", navigation_path: "/hue-style/home" };
      }
    }

    const key = JSON.stringify(next);
    if (key === this._lastConfigKey) return;
    this._config = next;
    this._lastConfigKey = key;
    this._render();
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: next }, bubbles: true, composed: true }));
  }

  _render() {
    if (!this._form) {
      this.shadowRoot.innerHTML = `<style>:host { display: block; }</style>`;
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (s) => this._computeLabel(s);
      this._form.addEventListener("value-changed", (e) => this._onValueChanged(e));
      this.shadowRoot.appendChild(this._form);
    }
    const data = this._formData();
    if (this._hass) this._form.hass = this._hass;
    this._form.schema = this._formSchema(data.tap_mode);
    this._form.data = data;
  }
}

if (!customElements.get("hue-style-room-card-editor")) {
  customElements.define("hue-style-room-card-editor", HueStyleRoomCardEditor);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "hue-style-room-card")) {
  window.customCards.push({
    type: "hue-style-room-card",
    name: "Hue-Style Room Card",
    description:
      "Reusable Hue-style room card (gradient, adaptive text, toggle & live slider) auto-synced from Hue-Style Lighting Dashboard.",
    preview: true,
  });
}

/**
 * Custom Lovelace Dashboard Strategy for Hue-Style Lighting Dashboard.
 * Generates the entire dashboard dynamically from the integration backend so
 * no stored dashboard is ever overwritten and no internal HA collections are touched.
 *
 * Usage in any Lovelace dashboard (Raw configuration editor):
 *   strategy:
 *     type: custom:hue-style
 */
class HueStyleDashboardStrategy extends HTMLElement {
  static async generate(config, hass) {
    const reqUrlPath = config && typeof config.url_path === "string" ? config.url_path : undefined;
    try {
      const resp = await hass.callWS({
        type: "hue_style_dashboard/get_dashboard_config",
        ...(reqUrlPath ? { url_path: reqUrlPath } : {}),
      });
      if (resp && resp.config) {
        return resp.config;
      }
    } catch (_err) {
      // Fall through to helpful setup card below.
    }
    return {
      title: "Hue-Style",
      views: [
        {
          title: "Home",
          path: "home",
          cards: [
            {
              type: "markdown",
              title: "Hue-Style Lighting Dashboard",
              content:
                "Dashboard configuration is still loading or not configured yet. Make sure the **Hue-Style Lighting Dashboard** integration is added under **Settings -> Devices & Services**, then refresh this page.",
            },
          ],
        },
      ],
    };
  }
}

if (!customElements.get("ll-strategy-dashboard-hue-style")) {
  customElements.define("ll-strategy-dashboard-hue-style", HueStyleDashboardStrategy);
}
