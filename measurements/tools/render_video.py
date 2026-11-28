"""Renders the side-by-side video: two phone screen recordings plus live charts from the traces.

Usage: python3 render_video.py <config.json> <out.mp4>

The config file (see measurements/comparison.json) names the recordings and metrics files of the
left and right panels, the time of the first burst in each, the labels and footer text, and with
"cpu": "app+render" charts the app plus the render server (iOS) or the compositor (Android) instead of the
app alone. "cpu_max", "mem_max", "missed_max", "latency_max", and "mem_title" change the charts. Paths
are relative to the config file. Needs Pillow, ffmpeg, and the SF font of macOS
(/System/Library/Fonts/SFNS.ttf).

Scene time 0 is the first burst. The video shows 0.5 s before it and 31 s after it.
"""
import json
import math
import os
import statistics
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

CONFIG, OUT = sys.argv[1], sys.argv[2]
BASE_DIR = os.path.dirname(os.path.abspath(CONFIG))
cfg = json.load(open(CONFIG))
FPS = 60
T_START, T_END = -0.5, 31.0
W, H = 1920, 1080
VERSIONS = ("left", "right")

BG = (247, 247, 248); CARD = (255, 255, 255); BORDER = (225, 225, 230)
TEXT = (28, 28, 30); MUTED = (110, 110, 115); GRID = (232, 232, 236)
COLOR = {"left": (37, 125, 224), "right": (244, 114, 48)}


def font(size, weight="Regular"):
    f = ImageFont.truetype("/System/Library/Fonts/SFNS.ttf", size)
    try:
        f.set_variation_by_name(weight)
    except Exception:
        pass
    return f


F = {k: font(*v) for k, v in {
    "title": (34, "Semibold"), "subtitle": (19, "Regular"), "label": (26, "Semibold"),
    "sublabel": (17, "Regular"), "counter": (30, "Semibold"), "counterlabel": (17, "Regular"),
    "ctitle": (20, "Semibold"), "cnote": (15, "Regular"), "axis": (14, "Regular"),
    "readout": (17, "Semibold"), "footer": (14, "Regular"),
}.items()}


# ---- metrics, converted to scene time ----
def windowed_median(points, width=0.5):
    out, t = [], width
    while t <= T_END + 1e-9:
        vals = [v for s, v in points if t - width <= s < t]
        if vals:
            out.append((t, statistics.median(vals)))
        t += width
    return out


def clip_at_zero(points):
    """Drops points before the first burst, with an interpolated point at 0 s."""
    out, prev = [], None
    for x, y in sorted(points):
        if x < 0:
            prev = (x, y)
            continue
        if prev is not None and not out:
            out.append((0.0, prev[1] + (y - prev[1]) * (0 - prev[0]) / (x - prev[0])))
        out.append((x, y))
    return out


data = {}
for m in VERSIONS:
    run = cfg["runs"][m]
    raw = json.load(open(os.path.join(BASE_DIR, run["metrics"])))
    t0 = run["trace_t0"]
    # Missed frames at the app's own frame rate: the frame interval is the median time a frame
    # stays on screen. Each due time that passes while the previous frame is still on screen is one
    # missed frame (a frame shown for 1.5 or 2 intervals = 1 missed, 3 intervals = 2 missed).
    frames = [(s - t0, d) for s, d in raw["frames"] if 0 <= s - t0 <= T_END]
    interval = statistics.median(d for _, d in frames)
    missed = sorted(s + j * interval / 1000 for s, d in frames
                    for j in range(1, max(0, math.floor(d / interval - 0.1)) + 1))
    # Frame latency: from the start of a frame's work to when it appears on screen.
    lifetimes = [(s - t0, d) for s, d in raw["lifetimes"] if 0 <= s - t0 <= T_END]
    # Activity Monitor values cover [start, start + duration]. With "cpu": "app+render", the chart
    # adds the render server, where Core Animation plays CSS-style animations (export_metrics.py), or
    # on Android the compositor (export_android.py).
    if cfg.get("cpu") == "app+render":
        cpu = [(second + 0.5 - t0, app + render) for second, app, render, _ in raw["cpu"]]
    else:
        cpu = [(s + d / 2 - t0, c) for s, d, c, _ in raw["am"] if c is not None and d > 0.5]
    mem = [(s + d - t0, mm) for s, d, _, mm in raw["am"] if mm is not None and d > 0.5]
    print(m, f"frame interval {interval:.2f} ms, missed frames at own rate: {len(missed)}")
    data[m] = {"missed": missed, "cpu": clip_at_zero(cpu), "mem": clip_at_zero(mem),
               "latency": windowed_median(lifetimes), "shown": sorted(s for s, _ in frames)}


def series_until(points, t):
    """Points with x <= t, plus an interpolated point at t."""
    pts = [p for p in points if p[0] <= t]
    nxt = [p for p in points if p[0] > t]
    if pts and nxt:
        (x0, y0), (x1, y1) = pts[-1], nxt[0]
        pts = pts + [(t, y0 + (y1 - y0) * (t - x0) / (x1 - x0))]
    return pts


def missed_until(m, t):
    return sum(1 for h in data[m]["missed"] if h <= t)


def fps_at(m, t):
    """Frames shown on the device in the last second of scene time."""
    return sum(1 for s in data[m]["shown"] if t - 1 <= s < t)


# ---- layout ----
# The panels keep the aspect ratio of the left recording: 322 x 700 for an iPhone 16 Pro.
_size = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                        "-of", "csv=p=0", os.path.join(BASE_DIR, cfg["runs"]["left"]["video"])],
                       capture_output=True, text=True, check=True).stdout.split()[0].split(",")
VH = 700
VW = round(VH * int(_size[0]) / int(_size[1]))
PANELS = {"left": (80, 196), "right": (462, 196)}
COLS = [(880, 1360), (1380, 1860)]
ROWS = [196, 556]
CH = 340
def axis(key, default):
    top = cfg.get(key, default)
    return {"ymax": top, "ticks": [0, top // 2, top]}


CHARTS = [
    {"key": "cpu", "title": "CPU usage", "note": cfg["cpu_note"], **axis("cpu_max", 100),
     "fmt": lambda v: f"{v:.0f}%", "x": COLS[0], "y": ROWS[0]},
    {"key": "mem", "title": cfg.get("mem_title", "Memory footprint"), "note": "MiB", **axis("mem_max", 100),
     "fmt": lambda v: f"{v:.0f} MiB", "x": COLS[1], "y": ROWS[0]},
    {"key": "missed", "title": "Missed frames", "note": "total, at the app's own frame rate", **axis("missed_max", 50),
     "fmt": lambda v: f"{v:.0f}", "x": COLS[0], "y": ROWS[1]},
    {"key": "latency", "title": "Frame latency", "note": "ms, start of frame work to display, median",
     **axis("latency_max", 40), "fmt": lambda v: f"{v:.0f} ms", "x": COLS[1], "y": ROWS[1]},
]
PL, PR, PT, PB = 52, 22, 80, 30   # plot margins inside a chart card


def plot_box(c):
    return c["x"][0] + PL, c["y"] + PT, c["x"][1] - PR, c["y"] + CH - PB


def to_xy(c, t, v):
    x0, y0, x1, y1 = plot_box(c)
    return x0 + (x1 - x0) * (t / T_END), y1 - (y1 - y0) * min(v, c["ymax"]) / c["ymax"]


base = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(base)
d.text((80, 40), cfg["title"], font=F["title"], fill=TEXT)
d.text((80, 86), cfg["subtitle"], font=F["subtitle"], fill=MUTED)
for m, (x, y) in PANELS.items():
    d.ellipse((x, y - 62, x + 14, y - 48), fill=COLOR[m])
    d.text((x + 22, y - 70), cfg["runs"][m]["name"], font=F["label"], fill=TEXT)
    d.text((x, y - 34), cfg["runs"][m]["subtitle"], font=F["sublabel"], fill=MUTED)
    d.rounded_rectangle((x - 2, y - 2, x + VW + 1, y + VH + 1), radius=42, outline=(209, 209, 214), width=2)
for c in CHARTS:
    cx0, cx1 = c["x"]
    d.rounded_rectangle((cx0, c["y"], cx1, c["y"] + CH), radius=16, fill=CARD, outline=BORDER, width=1)
    d.text((cx0 + 20, c["y"] + 14), c["title"], font=F["ctitle"], fill=TEXT)
    d.text((cx0 + 20, c["y"] + 42), c["note"], font=F["cnote"], fill=MUTED)
    x0, y0, x1, y1 = plot_box(c)
    for v in c["ticks"]:
        _, yy = to_xy(c, 0, v)
        d.line((x0, yy, x1, yy), fill=GRID, width=1)
        d.text((x0 - 10, yy), str(v), font=F["axis"], fill=MUTED, anchor="rm")
    for s in range(10, int(T_END) + 1, 10):
        xx, _ = to_xy(c, s, 0)
        d.text((xx, y1 + 8), f"{s} s", font=F["axis"], fill=MUTED, anchor="mt")
for i, line in enumerate(cfg["footer"]):
    d.text((80, 994 + 20 * i), line, font=F["footer"], fill=MUTED)

tmp = tempfile.mkdtemp()
mask_path = os.path.join(tmp, "mask.png")
mask = Image.new("L", (VW, VH), 0)
ImageDraw.Draw(mask).rounded_rectangle((0, 0, VW - 1, VH - 1), radius=40, fill=255)
mask.save(mask_path)

dur = T_END - T_START
cmd = ["ffmpeg", "-v", "error", "-y",
       "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
for m in VERSIONS:
    run = cfg["runs"][m]
    cmd += ["-ss", f"{run['video_t0'] + T_START:.3f}", "-t", f"{dur:.3f}",
            "-i", os.path.join(BASE_DIR, run["video"])]
cmd += ["-loop", "1", "-i", mask_path]
fc = (f"[3:v]format=gray,split[m1][m2];"
      f"[1:v]fps={FPS},scale={VW}:{VH},format=rgba[a0];[a0][m1]alphamerge[a];"
      f"[2:v]fps={FPS},scale={VW}:{VH},format=rgba[b0];[b0][m2]alphamerge[b];"
      f"[0:v][a]overlay={PANELS['left'][0]}:{PANELS['left'][1]}:eof_action=pass[t];"
      f"[t][b]overlay={PANELS['right'][0]}:{PANELS['right'][1]}:eof_action=pass,"
      f"scale=out_range=tv,format=yuv420p[out]")
cmd += ["-filter_complex", fc, "-map", "[out]", "-t", f"{dur:.3f}", "-c:v", "libx264", "-preset", "medium",
        "-crf", "18", "-r", str(FPS), "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709",
        "-color_trc", "bt709", "-movflags", "+faststart", OUT]
ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)

frames_total = int(round(dur * FPS))
for k in range(frames_total):
    t = T_START + k / FPS
    img = base.copy()
    d = ImageDraw.Draw(img)
    for m, (x, y) in PANELS.items():
        missed = missed_until(m, t) if t >= 0 else 0
        fps = fps_at(m, t) if t >= 1 else None
        d.text((x, y + VH + 14), "Missed frames", font=F["counterlabel"], fill=MUTED)
        d.text((x + VW, y + VH + 8), f"{missed:,}", font=F["counter"], fill=TEXT, anchor="ra")
        d.text((x, y + VH + 52), "Frames per second on device", font=F["counterlabel"], fill=MUTED)
        d.text((x + VW, y + VH + 50), "" if fps is None else f"{fps}", font=F["readout"], fill=TEXT, anchor="ra")
    if t > 0:
        for c in CHARTS:
            readouts = []
            for m in VERSIONS:
                if c["key"] == "missed":
                    pts = [(0.0, 0)]
                    for i, h in enumerate(data[m]["missed"]):
                        if h > t:
                            break
                        pts += [(h, i), (h, i + 1)]
                    pts.append((t, missed_until(m, t)))
                else:
                    pts = series_until(data[m][c["key"]], t)
                if len(pts) >= 2:
                    d.line([to_xy(c, px, py) for px, py in pts], fill=COLOR[m], width=3, joint="curve")
                if pts:
                    hx, hy = to_xy(c, pts[-1][0], pts[-1][1])
                    d.ellipse((hx - 5, hy - 5, hx + 5, hy + 5), fill=COLOR[m], outline=CARD, width=2)
                    readouts.append((m, c["fmt"](pts[-1][1])))
            rx = c["x"][1] - 20
            for m, txt in reversed(readouts):
                tw = d.textlength(txt, font=F["readout"])
                d.text((rx - tw, c["y"] + 16), txt, font=F["readout"], fill=TEXT)
                d.ellipse((rx - tw - 18, c["y"] + 22, rx - tw - 8, c["y"] + 32), fill=COLOR[m])
                rx -= tw + 34
    ff.stdin.write(img.tobytes())
ff.stdin.close()
ff.wait()
print("done", OUT, frames_total, "frames, exit", ff.returncode)
