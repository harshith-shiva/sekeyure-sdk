/**
 * Sekeyure Browser Capture Library (frontend/src/client/sekeyure-client.ts)
 * 
 * Strict Invariants:
 * - P1: No key identities logged or returned
 * - P2: Timestamps strictly relative to first keydown (0.0 ms)
 * - P5: Attaches strictly to the given HTMLInputElement while focused
 */

export interface CaptureEvent {
  down: number;
  up: number;
}

export interface CaptureMeta {
  n: number;
  duration_ms: number;
  client_version: string;
  timer_resolution_ms: number;
  invalid_reasons: string[];
}

export interface CapturePayload {
  events: CaptureEvent[];
  meta: CaptureMeta;
}

export interface CaptureOptions {
  onInvalid?: (reasons: string[]) => void;
  onStroke?: (eventCount: number, latestPayload: CapturePayload) => void;
  clientVersion?: string;
}

export class SekeyureCapture {
  private inputElement: HTMLInputElement;
  private options: CaptureOptions;
  private clientVersion: string;

  private activeDowns: Map<string, number> = new Map();
  private completedEvents: CaptureEvent[] = [];
  private firstKeydownTs: number | null = null;
  private lastKeydownTs: number | null = null;
  private initialValueLength = 0;
  private invalidReasons: Set<string> = new Set();
  private isListening = false;

  private _handleKeyDown: (e: KeyboardEvent) => void;
  private _handleKeyUp: (e: KeyboardEvent) => void;
  private _handleInput: (e: Event) => void;
  private _handleFocus: () => void;
  private _handleBlur: () => void;
  private _handlePaste: () => void;
  private _handleDrop: () => void;

  constructor(inputElement: HTMLInputElement, options: CaptureOptions = {}) {
    this.inputElement = inputElement;
    this.options = options;
    this.clientVersion = options.clientVersion || "0.1.0";

    this._handleKeyDown = this._onKeyDown.bind(this);
    this._handleKeyUp = this._onKeyUp.bind(this);
    this._handleInput = this._onInput.bind(this);
    this._handleFocus = this._onFocus.bind(this);
    this._handleBlur = this._onBlur.bind(this);
    this._handlePaste = this._onPaste.bind(this);
    this._handleDrop = this._onDrop.bind(this);

    this._detectTouchDevice();
    this._attachLifecycleListeners();
  }

  private _detectTouchDevice() {
    if (typeof window !== "undefined") {
      const isTouch =
        ("ontouchstart" in window || navigator.maxTouchPoints > 0) &&
        !window.matchMedia("(pointer: fine)").matches;
      if (isTouch) {
        this._flagInvalid("touch_device");
      }
    }
  }

  private _attachLifecycleListeners() {
    this.inputElement.addEventListener("focus", this._handleFocus);
    this.inputElement.addEventListener("blur", this._handleBlur);
    this.inputElement.addEventListener("paste", this._handlePaste);
    this.inputElement.addEventListener("drop", this._handleDrop);
    this.inputElement.addEventListener("input", this._handleInput);
  }

  public start() {
    if (this.isListening) return;
    this.isListening = true;
    this.initialValueLength = this.inputElement.value ? this.inputElement.value.length : 0;
    this.inputElement.addEventListener("keydown", this._handleKeyDown);
    this.inputElement.addEventListener("keyup", this._handleKeyUp);
  }

  public stop() {
    if (!this.isListening) return;
    this.isListening = false;
    this.inputElement.removeEventListener("keydown", this._handleKeyDown);
    this.inputElement.removeEventListener("keyup", this._handleKeyUp);
  }

  public reset() {
    this.activeDowns.clear();
    this.completedEvents = [];
    this.firstKeydownTs = null;
    this.lastKeydownTs = null;
    this.initialValueLength = 0;
    this.invalidReasons.clear();
    this._detectTouchDevice();
  }

  public destroy() {
    this.stop();
    this.inputElement.removeEventListener("focus", this._handleFocus);
    this.inputElement.removeEventListener("blur", this._handleBlur);
    this.inputElement.removeEventListener("paste", this._handlePaste);
    this.inputElement.removeEventListener("drop", this._handleDrop);
    this.inputElement.removeEventListener("input", this._handleInput);
    this.reset();
  }

  private _onFocus() {
    this.start();
  }

  private _onBlur() {
    if (this.activeDowns.size > 0) {
      this._flagInvalid("incomplete_pairs");
    }
    this.stop();
  }

  private _onPaste() {
    this._flagInvalid("paste");
  }

  private _onDrop() {
    this._flagInvalid("drop");
  }

  private _onInput(e: Event) {
    const inputEvt = e as InputEvent;

    // An emptied field is a fresh start: forget earlier slips such as Backspace
    if (this.inputElement.value.length === 0) {
      this.reset();
      return;
    }
    
    // Catch browser auto-fill insertion types
    if (
      inputEvt.inputType === "insertReplacementText" ||
      inputEvt.inputType === "insertFromPaste"
    ) {
      this._flagInvalid("autofill");
      return;
    }

    // If input changed without keypresses logged
    if (this.firstKeydownTs === null && this.inputElement.value.length > 0) {
      this._flagInvalid("autofill");
    }
  }

  private _flagInvalid(reason: string) {
    this.invalidReasons.add(reason);
    if (this.options.onInvalid) {
      this.options.onInvalid(Array.from(this.invalidReasons));
    }
  }

  private _getKeyIdentifier(e: KeyboardEvent): string {
    return e.code || e.key || "unknown_key";
  }

  private _onKeyDown(e: KeyboardEvent) {
    if (e.repeat || e.isComposing) return;

    const editKeys = ["Backspace", "Delete", "ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"];
    if (editKeys.includes(e.key) || ((e.ctrlKey || e.metaKey) && (e.key === "a" || e.key === "A"))) {
      this._flagInvalid("edit_keys");
      return;
    }

    // Ignore non-character/navigation keys
    const ignoredKeys = [
      "Shift", "Control", "Alt", "Meta", "CapsLock", "AltGraph", "Fn",
      "Enter", "Tab", "Escape", "Pause", "PrintScreen", "Insert",
      "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12"
    ];
    if (ignoredKeys.includes(e.key) || ignoredKeys.includes(e.code)) {
      return;
    }

    // Check if input had pre-existing text before first keypress
    if (this.firstKeydownTs === null && this.inputElement.value.length > this.initialValueLength) {
      this._flagInvalid("autofill");
    }

    const ts = performance.now();

    if (this.lastKeydownTs !== null) {
      const delta = ts - this.lastKeydownTs;
      if (delta > 10000.0) {
        this._flagInvalid("idle_gap");
      }
    }
    this.lastKeydownTs = ts;

    if (this.firstKeydownTs === null) {
      this.firstKeydownTs = ts;
    }

    const keyId = this._getKeyIdentifier(e);
    this.activeDowns.set(keyId, ts);
  }

  private _onKeyUp(e: KeyboardEvent) {
    const ignoredKeys = [
      "Shift", "Control", "Alt", "Meta", "CapsLock", "AltGraph", "Fn",
      "Enter", "Tab", "Escape", "Pause", "PrintScreen", "Insert",
      "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12"
    ];
    if (ignoredKeys.includes(e.key) || ignoredKeys.includes(e.code)) {
      return;
    }

    const ts = performance.now();
    const keyId = this._getKeyIdentifier(e);

    if (this.activeDowns.has(keyId)) {
      const downTs = this.activeDowns.get(keyId)!;
      this.activeDowns.delete(keyId);

      const relDown = downTs - this.firstKeydownTs!;
      const relUp = ts - this.firstKeydownTs!;

      this.completedEvents.push({
        down: parseFloat(relDown.toFixed(1)),
        up: parseFloat(relUp.toFixed(1)),
      });

      if (this.options.onStroke) {
        this.options.onStroke(this.completedEvents.length, this.getPayload());
      }
    }
    // A release with no recorded press (Backspace, or a key held before focus) is ignored
  }

  public pendingKeys(): number {
    return this.activeDowns.size;
  }

  private _estimateTimerResolution(): number {
    if (typeof window === "undefined" || !window.performance) return 1.0;
    
    let last = performance.now();
    let minStep = Infinity;
    for (let i = 0; i < 20; i++) {
      let now = performance.now();
      while (now === last) {
        now = performance.now();
      }
      const step = now - last;
      if (step < minStep) minStep = step;
      last = now;
    }
    return parseFloat(minStep.toFixed(3));
  }

  public getPayload(): CapturePayload {
    const fieldLen = this.inputElement.value ? this.inputElement.value.length : 0;
    
    // Autofill check: text exists in field but no keydown events were ever captured
    if (fieldLen > 0 && this.completedEvents.length === 0 && this.activeDowns.size === 0) {
      this._flagInvalid("autofill");
    }

    const timerRes = this._estimateTimerResolution();
    if (timerRes >= 5.0) {
      this._flagInvalid("timer_coarse");
    }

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