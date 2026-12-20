/**
 * Sekeyure Browser Capture Module (client/sekeyure-client.js)
 * 
 * Framework-agnostic keystroke dynamics capture library.
 * Complies strictly with Privacy Invariants P1, P2, P5:
 * - Listens exclusively on the attached HTMLInputElement during focus (P5)
 * - Local pairing map keyed by event.code deleted immediately on keyup
 * - Returns relative timings in milliseconds; never outputs key identity (P1, P2)
 */

class SekeyureCapture {
  /**
   * @param {HTMLInputElement} inputElement
   * @param {Object} [options]
   * @param {Function} [options.onInvalid]
   * @param {string} [options.clientVersion]
   */
  constructor(inputElement, options = {}) {
    if (!inputElement) {
      throw new Error("SekeyureCapture requires a target HTMLInputElement");
    }
    this.inputElement = inputElement;
    this.options = options;
    this.clientVersion = options.clientVersion || "0.1.0";

    this.activeDowns = new Map(); // code -> raw_perf_now
    this.completedEvents = []; // Array of { down: rel_ms, up: rel_ms }
    this.firstKeydownTs = null;
    this.invalidReasons = new Set();
    this.isListening = false;
    this.deltas = [];
    this.lastKeydownTs = null;

    // Bound event handlers
    this._handleKeyDown = this._onKeyDown.bind(this);
    this._handleKeyUp = this._onKeyUp.bind(this);
    this._handleFocus = this._onFocus.bind(this);
    this._handleBlur = this._onBlur.bind(this);
    this._handlePaste = this._onPaste.bind(this);
    this._handleDrop = this._onDrop.bind(this);

    this._detectTouchDevice();
    this._attachLifecycleListeners();
  }

  _detectTouchDevice() {
    if (typeof window !== "undefined") {
      const isTouch = ("ontouchstart" in window || navigator.maxTouchPoints > 0) &&
                      !window.matchMedia("(pointer: fine)").matches;
      if (isTouch) {
        this._flagInvalid("touch_device");
      }
    }
  }

  _attachLifecycleListeners() {
    this.inputElement.addEventListener("focus", this._handleFocus);
    this.inputElement.addEventListener("blur", this._handleBlur);
    this.inputElement.addEventListener("paste", this._handlePaste);
    this.inputElement.addEventListener("drop", this._handleDrop);
  }

  start() {
    if (this.isListening) return;
    this.isListening = true;
    this.inputElement.addEventListener("keydown", this._handleKeyDown);
    this.inputElement.addEventListener("keyup", this._handleKeyUp);
  }

  stop() {
    if (!this.isListening) return;
    this.isListening = false;
    this.inputElement.removeEventListener("keydown", this._handleKeyDown);
    this.inputElement.removeEventListener("keyup", this._handleKeyUp);
  }

  reset() {
    this.activeDowns.clear();
    this.completedEvents = [];
    this.firstKeydownTs = null;
    this.invalidReasons.clear();
    this.deltas = [];
    this.lastKeydownTs = null;
    this._detectTouchDevice();
  }

  destroy() {
    this.stop();
    this.inputElement.removeEventListener("focus", this._handleFocus);
    this.inputElement.removeEventListener("blur", this._handleBlur);
    this.inputElement.removeEventListener("paste", this._handlePaste);
    this.inputElement.removeEventListener("drop", this._handleDrop);
    this.reset();
  }

  _onFocus() {
    this.start();
  }

  _onBlur() {
    // Flag any keys still down on blur as incomplete
    if (this.activeDowns.size > 0) {
      this._flagInvalid("incomplete_pairs");
    }
    this.stop();
  }

  _onPaste() {
    this._flagInvalid("paste");
  }

  _onDrop() {
    this._flagInvalid("drop");
  }

  _flagInvalid(reason) {
    this.invalidReasons.add(reason);
    if (typeof this.options.onInvalid === "function") {
      this.options.onInvalid(Array.from(this.invalidReasons));
    }
  }

  _onKeyDown(e) {
    // Ignore repeat and composition
    if (e.repeat || e.isComposing) return;

    // Check edit keys: Backspace, Delete, arrows, Home, End, or Ctrl/Cmd + A
    const editKeys = ["Backspace", "Delete", "ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"];
    if (editKeys.includes(e.key) || ((e.ctrlKey || e.metaKey) && (e.key === "a" || e.key === "A"))) {
      this._flagInvalid("edit_keys");
      return;
    }

    // Ignore pure modifier keys
    const modifierKeys = ["Shift", "Control", "Alt", "Meta", "CapsLock", "AltGraph", "Fn"];
    if (modifierKeys.includes(e.key) || modifierKeys.includes(e.code)) {
      return;
    }

    const ts = performance.now();

    // Timer resolution estimation
    if (this.lastKeydownTs !== null) {
      const delta = ts - this.lastKeydownTs;
      if (delta > 0.001) {
        this.deltas.push(delta);
      }
      // Check idle gap > 10,000 ms (10 seconds)
      if (delta > 10000.0) {
        this._flagInvalid("idle_gap");
      }
    }
    this.lastKeydownTs = ts;

    if (this.firstKeydownTs === null) {
      this.firstKeydownTs = ts;
    }

    const code = e.code || `key_${this.activeDowns.size}`;
    this.activeDowns.set(code, ts);
  }

  _onKeyUp(e) {
    // Ignore pure modifier keys
    const modifierKeys = ["Shift", "Control", "Alt", "Meta", "CapsLock", "AltGraph", "Fn"];
    if (modifierKeys.includes(e.key) || modifierKeys.includes(e.code)) {
      return;
    }

    const ts = performance.now();
    const code = e.code || "";

    if (this.activeDowns.has(code)) {
      const downTs = this.activeDowns.get(code);
      this.activeDowns.delete(code);

      const relDown = downTs - this.firstKeydownTs;
      const relUp = ts - this.firstKeydownTs;

      this.completedEvents.push({
        down: parseFloat(relDown.toFixed(1)),
        up: parseFloat(relUp.toFixed(1)),
      });
    } else {
      // Keyup with no recorded press (Backspace, or a key held before focus): ignore
    }
  }

  _estimateTimerResolution() {
    if (this.deltas.length === 0) return 0.1;
    const minDelta = Math.min(...this.deltas);
    return parseFloat(minDelta.toFixed(3));
  }

  getPayload() {
    // Check if any keys are still pressed down
    if (this.activeDowns.size > 0) {
      this._flagInvalid("incomplete_pairs");
    }

    // Check autofill: length of input value vs key events count
    const fieldLen = this.inputElement.value ? this.inputElement.value.length : 0;
    if (fieldLen > 0 && fieldLen !== this.completedEvents.length) {
      this._flagInvalid("autofill");
    }

    // Estimate timer resolution
    const timerRes = this._estimateTimerResolution();
    if (timerRes >= 1.0) {
      this._flagInvalid("timer_coarse");
    }

    // Sort events strictly by down timestamp
    const sorted = [...this.completedEvents].sort((a, b) => a.down - b.down);

    let durationMs = 0.0;
    if (sorted.length > 0) {
      durationMs = parseFloat(Math.max(...sorted.map(e => e.up)).toFixed(1));
    }

    return {
      events: sorted,
      meta: {
        n: sorted.length,
        duration_ms: durationMs,
        client_version: this.clientVersion,
        timer_resolution_ms: timerRes,
        invalid_reasons: Array.from(this.invalidReasons),
      },
    };
  }
}

// Support browser globals or ES exports
if (typeof module !== "undefined" && module.exports) {
  module.exports = { SekeyureCapture };
}
if (typeof window !== "undefined") {
  window.SekeyureCapture = SekeyureCapture;
}
