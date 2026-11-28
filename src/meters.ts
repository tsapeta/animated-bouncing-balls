import { useCallback, useEffect, useState } from 'react';
import { type FrameInfo, useFrameCallback, useSharedValue } from 'react-native-reanimated';
import { scheduleOnRN } from 'react-native-worklets';

/** Frames per second of `requestAnimationFrame` on the JavaScript thread, sampled once per second. */
export function useJsFps() {
  const [fps, setFps] = useState(0);

  useEffect(() => {
    let frames = 0;
    let windowStart = performance.now();
    let handle = 0;
    const tick = (now: number) => {
      frames += 1;
      const elapsed = now - windowStart;
      if (elapsed >= 1000) {
        setFps(Math.round((frames * 1000) / elapsed));
        frames = 0;
        windowStart = now;
      }
      handle = requestAnimationFrame(tick);
    };
    handle = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(handle);
  }, []);

  return fps;
}

export type UiFrameStats = { fps: number; dropped: number };

/**
 * Frames per second on the UI thread, and the total count of missed vsyncs since the meter started.
 * The vsync interval is the shortest frame interval seen so far (at least 6.9 ms, so 144 Hz at most).
 * A frame that takes 2.0 intervals counts as 1 missed frame.
 *
 * In the core Animated version, this meter is the only Reanimated code that runs. Hide the meters
 * for CPU and memory measurements.
 */
export function useUiFrameStats(): UiFrameStats {
  const [stats, setStats] = useState<UiFrameStats>({ fps: 0, dropped: 0 });
  const frames = useSharedValue(0);
  const windowStart = useSharedValue(-1);
  const interval = useSharedValue(1000);
  const dropped = useSharedValue(0);

  // `useFrameCallback` registers the callback again whenever its identity changes, and the first
  // call after a registration has no previous frame. Keep the callback stable, so that the HUD's
  // re-renders do not restart the measurement window.
  const onFrame = useCallback(
    ({ timestamp, timeSincePreviousFrame }: FrameInfo) => {
      'worklet';
      if (timeSincePreviousFrame === null) {
        frames.set(0);
        windowStart.set(timestamp);
        return;
      }
      const vsync = Math.min(interval.get(), Math.max(timeSincePreviousFrame, 6.9));
      interval.set(vsync);
      const missed = Math.max(0, Math.round(timeSincePreviousFrame / vsync) - 1);
      if (missed > 0) {
        dropped.set(dropped.get() + missed);
      }
      frames.set(frames.get() + 1);

      const elapsed = timestamp - windowStart.get();
      if (elapsed >= 1000) {
        scheduleOnRN(setStats, {
          fps: Math.round((frames.get() * 1000) / elapsed),
          dropped: dropped.get(),
        });
        frames.set(0);
        windowStart.set(timestamp);
      }
    },
    [frames, windowStart, interval, dropped]
  );

  useFrameCallback(onFrame);

  return stats;
}

/** Whole seconds since the component mounted, updated once per second. */
export function useElapsedSeconds() {
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    const start = performance.now();
    const timer = setInterval(() => setSeconds(Math.floor((performance.now() - start) / 1000)), 1000);
    return () => clearInterval(timer);
  }, []);

  return seconds;
}
