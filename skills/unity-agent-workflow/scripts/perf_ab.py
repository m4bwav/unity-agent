#!/usr/bin/env python3
# harvestwright: rd-coastal-sandbox https://www.reddit.com/comments/1yg4zit/ tier - 2026-12-12 (ideas only, written fresh)
"""perf_ab.py: compare two builds' frame times without fooling yourself.

Runs build A and build B alternately (A, B, A, B, ...), waits before each run until the GPU has cooled below a
gate, takes the median and p95 frame time of every run, measures the noise floor as the spread of the per-run
medians within each build (after removing a steady drift across the session, fitted together with the gap),
and calls a winner only when the gap between the builds is larger than that noise.

  python perf_ab.py --a "<command for build A>" --b "<command for build B>" [--runs 6]
                    [--frames FILE] [--metric median|p95] [--cool-below 60] [--temp-cmd "<cmd>"]
                    [--poll 5] [--cool-timeout 600] [--order alternate|sequential] [--out result.json]

Frame times come from the run's stdout, or from --frames FILE (read after each run, deleted before it): every
number on a line is read as one frame time in ms (a CSV "frame,ms" row gives its last number). Without
--temp-cmd it uses nvidia-smi when present; with neither, the gate is skipped and the JSON says so.
Prints one JSON object. Exit 0 with a verdict, 1 on a failed run or no frame times, 2 on usage errors.
"""
import argparse
import json
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

NUM = re.compile(r"-?\d+(?:\.\d+)?")
NVSMI = "nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits"


def parse_frames(text):
    vals = []
    for line in text.splitlines():
        nums = NUM.findall(line)
        if nums:
            vals.append(float(nums[-1]))
    return vals


def pct(xs, p):
    s = sorted(xs)
    k = (len(s) - 1) * p / 100.0
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def ols(xs, ys):
    """Least squares for three regressors by the normal equations (no numpy)."""
    n = len(xs[0])
    m = [[sum(x[i] * x[j] for x in xs) for j in range(n)] + [sum(x[i] * y for x, y in zip(xs, ys))] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        m[col], m[piv] = m[piv], m[col]
        for r in range(n):
            if r != col and m[col][col]:
                f = m[r][col] / m[col][col]
                m[r] = [a - f * b for a, b in zip(m[r], m[col])]
    return [m[i][n] / m[i][i] for i in range(n)]


def run_cmd(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)


def read_temp(cmd):
    try:
        p = run_cmd(cmd)
        nums = NUM.findall(p.stdout)
        return float(nums[0]) if p.returncode == 0 and nums else None
    except OSError:
        return None


def cool(a):
    """Wait until the temperature reads below the gate. Returns (start temp, end temp, seconds waited, ok)."""
    if a.temp_cmd is None:
        return None, None, 0.0, None
    t0 = time.time()
    first = t = read_temp(a.temp_cmd)
    if t is None:
        return None, None, 0.0, None
    while t is not None and t >= a.cool_below:
        if time.time() - t0 > a.cool_timeout:
            return first, t, round(time.time() - t0, 1), False
        time.sleep(a.poll)
        t = read_temp(a.temp_cmd)
    return first, t, round(time.time() - t0, 1), True


def main(argv=None):
    ap = argparse.ArgumentParser(prog="perf_ab.py")
    ap.add_argument("--a", required=True, help="command that runs build A once (the fixed audit scene)")
    ap.add_argument("--b", required=True, help="command that runs build B once")
    ap.add_argument("--runs", type=int, default=6, help="runs per build (at least 2, for a noise floor)")
    ap.add_argument("--frames", help="file the run writes frame times to (default: its stdout)")
    ap.add_argument("--metric", choices=["median", "p95"], default="median")
    ap.add_argument("--cool-below", type=float, default=60.0, help="GPU temperature gate in C before each run")
    ap.add_argument("--temp-cmd", help="command printing the GPU temperature (default: nvidia-smi if present)")
    ap.add_argument("--poll", type=float, default=5.0)
    ap.add_argument("--cool-timeout", type=float, default=600.0)
    ap.add_argument("--order", choices=["alternate", "sequential"], default="alternate",
                    help="sequential (all A, then all B) only to show what alternation protects against")
    ap.add_argument("--out", help="also write the JSON here")
    a = ap.parse_args(argv)
    if a.runs < 2:
        ap.error("--runs must be at least 2")
    if a.temp_cmd is None and shutil.which("nvidia-smi"):
        a.temp_cmd = NVSMI
    order = (["A", "B"] * a.runs) if a.order == "alternate" else (["A"] * a.runs + ["B"] * a.runs)
    runs, res = [], {"A": [], "B": []}
    for i, side in enumerate(order):
        t_start, t_end, waited, ok = cool(a)
        if a.frames:
            Path(a.frames).unlink(missing_ok=True)
        p = run_cmd(a.a if side == "A" else a.b)
        if p.returncode != 0:
            print(json.dumps({"ok": False, "error": f"run {i} ({side}) exited {p.returncode}",
                              "stderr": p.stderr[-500:]}, indent=1))
            return 1
        text = Path(a.frames).read_text(errors="replace") if a.frames and Path(a.frames).exists() else p.stdout
        ft = parse_frames(text)
        if not ft:
            print(json.dumps({"ok": False, "error": f"run {i} ({side}) gave no frame times"}, indent=1))
            return 1
        v = statistics.median(ft) if a.metric == "median" else pct(ft, 95)
        res[side].append(v)
        runs.append({"i": i, "build": side, "frames": len(ft), "median_ms": round(statistics.median(ft), 3),
                     "p95_ms": round(pct(ft, 95), 3), "temp_before": t_end, "cooled_s": waited,
                     "gate_ok": ok})
    ma, mb = statistics.median(res["A"]), statistics.median(res["B"])
    if a.order == "alternate":
        # fit v = c + slope * run + gap * isB, so a steady drift (heat soak, background load) does not bias the gap;
        # the noise floor is the A-vs-A (and B-vs-B) spread left after removing that drift
        xs = [(1.0, float(i), 1.0 if s == "B" else 0.0) for i, s in enumerate(order)]
        ys = [res[s][order[:i].count(s)] for i, s in enumerate(order)]
        c, slope, gap = ols(xs, ys)
        resid = {"A": [], "B": []}
        for (one, i, isb), y, s in zip(xs, ys, order):
            resid[s].append(y - (c + slope * i + gap * isb))
        spread_a, spread_b = max(resid["A"]) - min(resid["A"]), max(resid["B"]) - min(resid["B"])
    else:
        slope, gap = None, mb - ma
        spread_a, spread_b = max(res["A"]) - min(res["A"]), max(res["B"]) - min(res["B"])
    noise = max(spread_a, spread_b)
    if abs(gap) <= noise:
        verdict = "no difference"
    else:
        verdict = "B faster" if gap < 0 else "B slower"
    gate = "skipped (no temperature command)" if a.temp_cmd is None else (
        "ok" if all(r["gate_ok"] for r in runs) else "timed out on some runs (see runs)")
    o = {"ok": True, "metric": a.metric, "order": a.order, "runs_per_build": a.runs,
         "A_ms": round(ma, 3), "B_ms": round(mb, 3), "gap_ms": round(gap, 3),
         "drift_ms_per_run": None if slope is None else round(slope, 3),
         "noise_ms": round(noise, 3), "noise_A_ms": round(spread_a, 3), "noise_B_ms": round(spread_b, 3),
         "verdict": verdict, "win": verdict == "B faster", "cool_gate": gate, "cool_below_c": a.cool_below,
         "runs": runs}
    s = json.dumps(o, indent=1)
    if a.out:
        Path(a.out).write_text(s + "\n")
    print(s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
