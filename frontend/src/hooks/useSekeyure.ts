import { useEffect, useRef, useState, useCallback, RefObject } from "react";
import { SekeyureCapture, CapturePayload } from "../client/sekeyure-client";

export interface UseSekeyureReturn {
  getPayload: () => CapturePayload;
  reset: () => void;
  settle: () => Promise<void>;
  invalidReasons: string[];
  strokeCount: number;
  latestPayload: CapturePayload | null;
}

export function useSekeyure(
  inputRef: RefObject<HTMLInputElement | null>,
  options: { onInvalid?: (reasons: string[]) => void } = {}
): UseSekeyureReturn {
  const [invalidReasons, setInvalidReasons] = useState<string[]>([]);
  const [strokeCount, setStrokeCount] = useState<number>(0);
  const [latestPayload, setLatestPayload] = useState<CapturePayload | null>(null);

  const captureRef = useRef<SekeyureCapture | null>(null);

  useEffect(() => {
    const el = inputRef.current;
    if (!el) return;

    const cap = new SekeyureCapture(el, {
      onInvalid: (reasons) => {
        setInvalidReasons([...reasons]);
        if (options.onInvalid) options.onInvalid(reasons);
      },
      onStroke: (count, payload) => {
        setStrokeCount(count);
        setLatestPayload(payload);
      },
    });

    captureRef.current = cap;

    return () => {
      cap.destroy();
      captureRef.current = null;
    };
  }, [inputRef]);

  const getPayload = useCallback((): CapturePayload => {
    if (captureRef.current) {
      const p = captureRef.current.getPayload();
      setLatestPayload(p);
      setInvalidReasons(p.meta.invalid_reasons);
      return p;
    }
    return {
      events: [],
      meta: {
        n: 0,
        duration_ms: 0,
        client_version: "0.1.0",
        timer_resolution_ms: 0.1,
        invalid_reasons: ["no_capture_instance"],
      },
    };
  }, []);

  const reset = useCallback(() => {
    if (captureRef.current) {
      captureRef.current.reset();
    }
    setInvalidReasons([]);
    setStrokeCount(0);
    setLatestPayload(null);
  }, []);

  // Fast typists press Enter before releasing the last key: wait briefly for it
  const settle = useCallback(async () => {
    for (let i = 0; i < 20 && captureRef.current?.pendingKeys(); i++) {
      await new Promise((r) => setTimeout(r, 15));
    }
  }, []);

  return {
    settle,
    getPayload,
    reset,
    invalidReasons,
    strokeCount,
    latestPayload,
  };
}
