"""Prints the numbers of one run that the README tables use.

Usage: python3 summarize.py <run.metrics.json> <first burst, trace time in s>

The window is the first 31 s after the first burst. Bursts come at 0, 4, 8, 12, and 16 s, so
"250 balls" is the part from 20 s (CPU and memory) or 17 s (latency) to 31 s.

Missed frames are counted at the app's own frame rate: the median time a frame stays on screen.
Each due time that passes while the previous frame is still on screen counts as one missed frame
(a frame shown for 1.5 or 2 intervals = 1 missed, 3 intervals = 2 missed).
"""
import json
import math
import statistics
import sys

WINDOW = 31.0
BURSTS = [0, 4, 8, 12, 16]


def main(path, t0):
    d = json.load(open(path))
    frames = [(s - t0, ms) for s, ms in d["frames"] if 0 <= s - t0 <= WINDOW]
    interval = statistics.median(ms for _, ms in frames)
    missed = [(s, max(0, math.floor(ms / interval - 0.1))) for s, ms in frames]
    near_burst = lambda s: any(b - 0.1 <= s <= b + 0.1 for b in BURSTS)
    hitches = [h - t0 for h in d["hitches"] if 0 <= h - t0 <= WINDOW]
    latency = [ms for s, ms in d["lifetimes"] if 17 <= s - t0 <= WINDOW]
    cpu = [c for s, _, c, _ in d["am"] if c is not None and 20 <= s - t0 <= WINDOW]
    mem = [m for s, _, _, m in d["am"] if m is not None and 20 <= s - t0 <= WINDOW]
    span = frames[-1][0] - frames[0][0]

    print(f"frame interval (median time on screen)   {interval:.2f} ms")
    print(f"frames shown per second                  {len(frames) / span:.1f}")
    print(f"missed frames at the app's own rate      {sum(k for _, k in missed)}")
    print(f"  within 0.1 s of a burst                {sum(k for s, k in missed if near_burst(s))}")
    print(f"  after the last burst (17 s to 31 s)    {sum(k for s, k in missed if s >= 17)}")
    print(f"hitches                                  {len(hitches)}")
    print(f"frame latency at 250 balls (median)      {statistics.median(latency):.1f} ms")
    print(f"process CPU at 250 balls (mean)          {statistics.mean(cpu):.1f}% of one core")
    print(f"memory at 250 balls (mean)               {statistics.mean(mem):.1f} MiB ({d.get('memory', 'footprint')})")
    # The system-wide CPU of export_metrics.py (iOS) or export_android.py: Core Animation runs
    # CSS-style animations in the render server, so the app's own CPU leaves that work out.
    seconds = [r for r in d.get("cpu", []) if 20 <= r[0] + 0.5 - t0 <= WINDOW]
    if seconds:
        mean = lambda i: sum(r[i] for r in seconds) / len(seconds)
        print(f"CPU at 250 balls, per process            app {mean(1):.1f}%, render server or compositor "
              f"{mean(2):.1f}%, kernel {mean(3):.1f}% (sum of the first two {mean(1) + mean(2):.1f}%)")


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]))
