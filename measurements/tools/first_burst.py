"""Finds the first burst of a run with -benchStartDelay, in a metrics file or in a screen recording.

Usage:
  python3 first_burst.py trace <run.metrics.json>
  python3 first_burst.py video <run.mov>          (needs numpy)

Trace: the screen is still during the start delay, so the display shows one frame for more than
1 s. The first burst is the next frame shown.

Video: the first frame with colored balls in the center, on the gray scene background, after a frame
of the empty scene. The empty scene comes first, so a splash icon in the center does not count.
"""
import json
import subprocess
import sys

BACKGROUND = (242, 242, 247)


def from_trace(path):
    frames = sorted(json.load(open(path))["frames"])
    for (s0, d0), (s1, _) in zip(frames, frames[1:]):
        if s0 > 0.5 and d0 > 1000:
            print(f"still frame at {s0:.3f} s for {d0:.0f} ms; first burst at {s1:.4f} s (trace time)")
            return s1
    sys.exit("no still frame longer than 1 s found")


def from_video(path):
    import numpy as np

    w, h = 201, 437
    times = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=pts_time",
         "-of", "csv=p=0", path], capture_output=True, text=True, check=True).stdout.split()
    times = [float(t) for t in times if t.strip()]
    p = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={w}:{h}", "-fps_mode", "passthrough",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    empty_seen = False
    try:
        for i, t in enumerate(times):
            buf = p.stdout.read(w * h * 3)
            if len(buf) < w * h * 3:
                break
            f = np.frombuffer(buf, np.uint8).reshape(h, w, 3).astype(int)
            corner = np.abs(f[5:40, 5:40] - np.array(BACKGROUND)).sum(2).mean()
            center = f[h // 2 - 40:h // 2 + 40, w // 2 - 40:w // 2 + 40]
            colored = ((center.max(2) - center.min(2)) > 60).mean()
            if corner < 12 and colored < 0.002:
                empty_seen = True
            if empty_seen and corner < 12 and colored > 0.02:
                print(f"first frame with balls at {t:.3f} s (video time)")
                return t
    finally:
        p.kill()
    sys.exit("no frame with balls found")


if __name__ == "__main__":
    {"trace": from_trace, "video": from_video}[sys.argv[1]](sys.argv[2])
