/**
 * Live-updating Hue-style brightness slider custom Lovelace card.
 * Throttles light.turn_on calls while dragging (~150ms) with smooth transitions
 * and guarantees a final update on release without triggering parent card taps.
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
    transition: background 0.15s ease;
  }
  .fill {
    position: absolute;
    left: 0;
    top: 0;
    bottom: 0;
    width: calc(var(--value, 0) * 100%);
    border-radius: 999px;
    background: var(--track-active, transparent);
    pointer-events: none;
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
    transition: opacity 0.15s ease;
    pointer-events: none;
    z-index: 2;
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
    this._pendingTimer = null;
    this._ignoreExternalUntil = 0;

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

    // Swallow clicks so interacting with the slider never triggers parent room navigation.
    this.addEventListener("click", (e) => {
      e.stopPropagation();
      e.preventDefault();
    });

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
      throttle_ms: 150,
      transition: 0.1,
      ...config,
    };
    this._renderFromState();
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._dragging && Date.now() >= this._ignoreExternalUntil) {
      this._renderFromState();
    }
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
    this.style.setProperty("--track-bg", isActive ? "rgba(0, 0, 0, 0.28)" : "rgba(255, 255, 255, 0.09)");
    this.style.setProperty("--track-active", isActive ? ACTIVE_GRADIENT : "transparent");
    this._hitArea.setAttribute("aria-valuenow", String(Math.round(clamped * 100)));
  }

  _renderFromState() {
    if (!this._hass || !this._config) return;
    const st = this._hass.states[this._config.entity];
    const isOn = Boolean(st && st.state === "on");
    const br = isOn && st.attributes.brightness != null ? st.attributes.brightness / 255 : 0;
    this._applyVisual(br, isOn);
  }

  _sendBrightness(pct, force = false) {
    if (!this._hass || !this._config) return;
    if (!force && pct === this._lastSentPct) return;
    this._lastSentPct = pct;
    this._lastSendTime = Date.now();
    this._hass.callService("light", "turn_on", {
      entity_id: this._config.entity,
      brightness_pct: pct,
      transition: this._config.transition,
    });
  }

  _scheduleLiveSend(pct) {
    const throttle = this._config ? this._config.throttle_ms : 150;
    const elapsed = Date.now() - this._lastSendTime;
    if (elapsed >= throttle) {
      if (this._pendingTimer) {
        clearTimeout(this._pendingTimer);
        this._pendingTimer = null;
      }
      this._sendBrightness(pct);
    } else if (!this._pendingTimer) {
      this._pendingTimer = setTimeout(() => {
        this._pendingTimer = null;
        if (this._dragging) {
          this._sendBrightness(Math.max(1, Math.round(this._value * 100)));
        }
      }, throttle - elapsed);
    }
  }

  _onPointerDown(e) {
    if (e.button !== undefined && e.button !== 0 && e.pointerType === "mouse") return;
    e.stopPropagation();
    e.preventDefault();
    this._dragging = true;
    this._lastSentPct = null;
    try {
      this._hitArea.setPointerCapture(e.pointerId);
    } catch (_) {
      // Ignore if pointer capture is unsupported
    }
    const pct = this._pctFromEvent(e);
    this._applyVisual(pct / 100, true);
    this._scheduleLiveSend(pct);
  }

  _onPointerMove(e) {
    if (!this._dragging) return;
    e.stopPropagation();
    e.preventDefault();
    const pct = this._pctFromEvent(e);
    this._applyVisual(pct / 100, true);
    this._scheduleLiveSend(pct);
  }

  _onPointerUp(e) {
    if (!this._dragging) return;
    e.stopPropagation();
    this._dragging = false;
    try {
      this._hitArea.releasePointerCapture(e.pointerId);
    } catch (_) {
      // Ignore
    }
    if (this._pendingTimer) {
      clearTimeout(this._pendingTimer);
      this._pendingTimer = null;
    }
    const pct = this._pctFromEvent(e);
    this._applyVisual(pct / 100, true);
    this._ignoreExternalUntil = Date.now() + 650;
    this._sendBrightness(pct, true);
  }
}

if (!customElements.get("hue-style-brightness-slider")) {
  customElements.define("hue-style-brightness-slider", HueStyleBrightnessSlider);
}
