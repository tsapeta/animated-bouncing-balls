"""Exports the metrics of one Android run from a Perfetto trace (tools/record_android.sh), in the
format of export_metrics.py, so that summarize.py, first_burst.py, and render_video.py read both.

Usage: python3 export_android.py <run.pftrace> <run.metrics.json> <package>
Needs the Perfetto Python package: pip install perfetto

Times are in s from the start of the trace. Keys:
  frames     [present time, ms on screen] of each app frame. The present time comes from
             SurfaceFlinger's frame timeline: the end of the display frame that showed the app frame.
             The time on screen lasts until the next app frame is presented.
  lifetimes  [present time, ms] from the start of the app's frame to its present time.
  hitches    present times of the app frames that Android's frame timeline marks as janky
             (a jank type other than None and Buffer Stuffing).
  swaps      app frames presented in each second.
  am         [start, 1, app CPU %, memory MiB] for each second. Memory is the app's RSS.
  cpu        [second, app, compositor, kernel] in % of one core, from the scheduler. The compositor is
             SurfaceFlinger plus the hardware composer service. Kernel counts kernel threads, without
             the idle threads.
  memory     the memory metric of `am`.
"""
import bisect
import json
import sys
from collections import Counter, defaultdict

from perfetto.trace_processor import TraceProcessor


def rows(tp, sql):
    return list(tp.query(sql))


def main(trace, out, package):
    tp = TraceProcessor(trace=trace)
    t0 = rows(tp, "select start_ts from trace_bounds")[0].start_ts
    s = lambda ts: (ts - t0) / 1e9
    app = [r.upid for r in rows(tp, f"select upid from process where name = '{package}'")]
    if not app:
        sys.exit(f"no process named {package} in the trace")
    upid = app[-1]

    # App frames on its main layer, each joined with the display frame that presented it.
    frames = rows(tp, f"""
        select a.ts, a.layer_name, a.present_type, a.jank_type, d.ts + d.dur as present
        from actual_frame_timeline_slice a
        join actual_frame_timeline_slice d on d.name = cast(a.display_frame_token as text)
        join process sf on d.upid = sf.upid and sf.name like '%surfaceflinger'
        where a.upid = {upid} and a.present_type != 'Dropped Frame'
        order by present""")
    layer = Counter(f.layer_name for f in frames).most_common(1)[0][0]
    frames = [f for f in frames if f.layer_name == layer]
    shown = sorted({f.present for f in frames})
    frames_out = [[round(s(a), 5), round((b - a) / 1e6, 3)] for a, b in zip(shown, shown[1:])]
    lifetimes = [[round(s(f.present), 5), round((f.present - f.ts) / 1e6, 3)] for f in frames]
    hitches = [round(s(f.present), 5) for f in frames
               if f.jank_type not in (None, "None", "Buffer Stuffing")]
    n = int(s(rows(tp, "select end_ts from trace_bounds")[0].end_ts)) + 1
    swaps = [0] * n
    for p in shown:
        swaps[int(s(p))] += 1

    # CPU time per second from the scheduler, split at the second boundaries.
    compositor = {r.upid for r in rows(tp, """
        select upid from process
        where name like '%surfaceflinger' or name like '%hardware.graphics.composer%'""")}
    # Kernel threads are children of kthreadd (pid 2).
    kthreadd = {r.upid for r in rows(tp, """
        select upid from process
        where pid = 2 or parent_upid in (select upid from process where pid = 2)""")}
    busy = defaultdict(lambda: [0.0, 0.0, 0.0])
    for r in rows(tp, """
            select s.ts, s.dur, t.upid, t.name from sched s join thread t using(utid)
            where s.utid != 0 and s.dur > 0"""):
        if r.upid == upid:
            k = 0
        elif r.upid in compositor:
            k = 1
        elif r.upid in kthreadd and not (r.name or "").startswith("swapper"):
            k = 2
        else:
            continue
        a, b = s(r.ts), s(r.ts + r.dur)
        while a < b:
            sec = int(a)
            end = min(b, sec + 1)
            busy[sec][k] += end - a
            a = end
    cpu = [[sec, *(round(v * 100, 2) for v in busy[sec])] for sec in range(n)]

    rss = rows(tp, f"""
        select c.ts, c.value from counter c join process_counter_track t on c.track_id = t.id
        where t.upid = {upid} and t.name = 'mem.rss' order by c.ts""")
    rss_t = [s(r.ts) for r in rss]
    am = []
    for sec in range(n):
        i = bisect.bisect_right(rss_t, sec + 1) - 1
        mem = rss[i].value / 1048576 if i >= 0 and rss_t[i] >= sec - 1 else None
        am.append([sec, 1.0, cpu[sec][1], mem])

    json.dump({"hitches": hitches, "swaps": swaps, "am": am, "frames": frames_out,
               "lifetimes": lifetimes, "cpu": cpu, "memory": "RSS"}, open(out, "w"))
    print(f"{out}: {len(frames_out)} frames on layer {layer!r}, {len(hitches)} janky, "
          f"{len(rss)} memory samples")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
