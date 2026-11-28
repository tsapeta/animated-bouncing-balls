"""Exports the metrics of one run from an Instruments trace into a JSON file.

The trace must use the Animation Hitches template plus the Activity Monitor instrument (see
record.sh). Times are in seconds from the start of the trace, durations in milliseconds unless
noted. Only the Python standard library is needed.

Usage: python3 export_metrics.py <run.trace> <out.metrics.json>

Keys in the JSON file:
  hitches    start time of each hitch of the app (s)
  swaps      frames shown on the display, per whole second of the trace
  am         Activity Monitor samples of the app: [start (s), duration (s), CPU %, footprint MiB]
  frames     each frame shown on the display: [time shown (s), time on screen (ms)]
  lifetimes  each frame's lifetime, from the start of its work to display: [start (s), ms]
  cpu        CPU per whole second of the trace, in % of one core, from the system-wide
             cpu-state table: [second, app, render server (backboardd), kernel without idle]
"""
import json
import subprocess
import sys
import xml.etree.ElementTree as ET

APP = ""  # the launched app's process name, read from the trace


def table(trace, schema):
    """Rows of one table of the trace, as dicts of column mnemonic to value."""
    xpath = f'/trace-toc/run[@number="1"]/data/table[@schema="{schema}"]'
    out = subprocess.run(
        ["xcrun", "xctrace", "export", "--input", trace, "--xpath", xpath],
        capture_output=True, text=True, check=True,
    ).stdout
    root = ET.fromstring(out)
    columns = [c.findtext("mnemonic") for c in root.iter("col")]
    ids = {}

    # The export writes each value once with an id, and later rows refer to it with ref.
    def value(element):
        if element.get("ref"):
            return ids[element.get("ref")]
        v = {"fmt": element.get("fmt"), "text": (element.text or "").strip(),
             "children": [value(c) for c in element]}
        if element.get("id"):
            ids[element.get("id")] = v
        return v

    return [dict(zip(columns, [value(c) for c in row])) for row in root.iter("row")]


def launched_process(trace):
    """The name of the process the recording launched (the app)."""
    toc = subprocess.run(["xcrun", "xctrace", "export", "--input", trace, "--toc"],
                         capture_output=True, text=True, check=True).stdout
    for p in ET.fromstring(toc).iter("process"):
        if p.get("type") == "launched":
            return p.get("name")
    sys.exit("the trace has no launched process")


def num(v):
    try:
        return float(v["text"])
    except (TypeError, KeyError, ValueError):
        return None


def cpu_per_second(trace):
    """App, render server and kernel CPU per second, from every core's running threads.

    The app's own CPU is not enough: Core Animation interpolates CSS-style animations in the
    render server, backboardd, a separate process. Kernel idle threads are not work.
    """
    xpath = '/trace-toc/run[@number="1"]/data/table[@schema="cpu-state"]'
    p = subprocess.Popen(["xcrun", "xctrace", "export", "--input", trace, "--xpath", xpath],
                         stdout=subprocess.PIPE)
    ids, busy = {}, {}

    def value(el):
        if el.get("ref"):
            return ids[el.get("ref")]
        v = (el.get("fmt") or "", (el.text or "").strip())
        if el.get("id"):
            ids[el.get("id")] = v
        return v

    for _, el in ET.iterparse(p.stdout, events=("end",)):
        if el.tag == "row":
            start, _, state, duration, process, thread = (value(c) for c in list(el)[:6])
            name = process[0].rsplit(" (", 1)[0]
            who = {APP: 1, "backboardd": 2, "kernel": 3}.get(name)
            if who and state[0].startswith("Running") and not thread[0].startswith("idle"):
                t, end = float(start[1]) / 1e9, (float(start[1]) + float(duration[1])) / 1e9
                while t < end:  # split the interval at whole seconds
                    second = int(t)
                    step = min(end, second + 1) - t
                    busy.setdefault(second, [second, 0.0, 0.0, 0.0])[who] += 100 * step
                    t += step
            el.clear()
        elif el.get("id"):
            ids[el.get("id")] = (el.get("fmt") or "", (el.text or "").strip())
    p.wait()
    return [[s, round(a, 2), round(b, 2), round(k, 2)] for s, a, b, k in sorted(busy.values())]


def is_app(row):
    return (row["process"]["fmt"] or "").startswith(APP + " (")


def main(trace, out):
    global APP
    APP = launched_process(trace)
    data = {
        "hitches": sorted(num(r["start"]) / 1e9 for r in table(trace, "hitches") if is_app(r)),
        "swaps": [int(num(r["count"])) for r in table(trace, "displayed-surfaces-per-second")],
        "am": [],
        "frames": [[round(num(r["start"]) / 1e9, 5), round(num(r["duration"]) / 1e6, 3)]
                   for r in table(trace, "displayed-surfaces-interval")],
        "lifetimes": [[round(num(r["start"]) / 1e9, 5), round(num(r["duration"]) / 1e6, 3)]
                      for r in table(trace, "hitches-frame-lifetimes")],
        "cpu": cpu_per_second(trace),
    }
    for r in table(trace, "activity-monitor-process-live"):
        if not is_app(r):
            continue
        cpu = num(r["cpu-percent"]) if r.get("cpu-percent") else None
        mem = num(r["memory-physical-footprint"]) if r.get("memory-physical-footprint") else None
        data["am"].append([round(num(r["start"]) / 1e9, 3), round(num(r["duration"]) / 1e9, 3),
                           cpu, mem / 1048576 if mem is not None else None])
    with open(out, "w") as f:
        json.dump(data, f)
    print(f"{out}: {APP}, {len(data['frames'])} frames, {len(data['hitches'])} hitches, {len(data['am'])} CPU and memory samples")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
