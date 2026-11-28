"""Prints on which core types (performance or efficiency) iOS ran the app's main thread.

Usage: python3 cores.py <run.trace> <first burst, trace time in s>

Uses the Time Profiler samples in the Animation Hitches trace. Windows: 2 s to 12 s after the
first burst (50 to 150 balls) and 20 s to 31 s (250 balls).
"""
import collections
import io
import subprocess
import sys
import xml.etree.ElementTree as ET


def launched_process(trace):
    """The name of the process the recording launched (the app)."""
    toc = subprocess.run(["xcrun", "xctrace", "export", "--input", trace, "--toc"],
                         capture_output=True, text=True, check=True).stdout
    for p in ET.fromstring(toc).iter("process"):
        if p.get("type") == "launched":
            return p.get("name")
    sys.exit("the trace has no launched process")


WINDOWS = {"2 s to 12 s": (2, 12), "20 s to 31 s": (20, 31)}


def main(trace, t0):
    app = launched_process(trace)
    xpath = '/trace-toc/run[@number="1"]/data/table[@schema="time-profile"]'
    out = subprocess.run(["xcrun", "xctrace", "export", "--input", trace, "--xpath", xpath],
                         capture_output=True, text=True, check=True).stdout
    ids = {}
    counts = collections.defaultdict(collections.Counter)
    for _, el in ET.iterparse(io.StringIO(out), events=("end",)):
        if el.tag == "row":
            vals = {c.tag: ids[c.get("ref")] if c.get("ref") else (c.get("fmt"), (c.text or "").strip())
                    for c in el}
            t = float(vals["sample-time"][1]) / 1e9 - t0
            thread = vals["thread"][0] or ""
            if "Main Thread" in thread and f"({app}, pid:" in thread:
                core = "performance" if "P Core" in (vals["core"][0] or "") else "efficiency"
                for name, (a, b) in WINDOWS.items():
                    if a <= t < b:
                        counts[name][core] += 1
            el.clear()
        elif el.get("id"):
            ids[el.get("id")] = (el.get("fmt"), (el.text or "").strip())
    for name in WINDOWS:
        c = counts[name]
        n = sum(c.values()) or 1
        print(f"{name}: {n} main-thread samples, {100 * c['performance'] / n:.0f}% on performance cores, "
              f"{100 * c['efficiency'] / n:.0f}% on efficiency cores")


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]))
