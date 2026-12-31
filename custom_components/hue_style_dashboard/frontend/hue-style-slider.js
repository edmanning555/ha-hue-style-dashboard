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
    this.style.setProperty("--track-bg", isActive ? "rgba(0, 0, 0, 0.28)" : "rgba(255, 255, 255, 0.09)");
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
