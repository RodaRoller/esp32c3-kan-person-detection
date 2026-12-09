"""Summary of C3-04 timing samples: statistics per vector and pooled, per platform, build and run.

Usage (from c3-04/):
  python tools/summarize_timing.py results/wokwi-timing-f0_timing_raw.csv [more raw CSV ...] \
      --out results/timing_summary_f0.csv

Samples are grouped by platform, measurement kind, firmware, ELF SHA-256, model and run: simulated (Wokwi) and
physical (SuperMini) samples are never pooled. Percentiles use linear interpolation between order statistics
(statistics.quantiles with method="inclusive", the same as numpy's default). Only the standard library is used.
"""

import argparse
import csv
import statistics
import sys
from collections import OrderedDict
from pathlib import Path

from csv_schema import TIMING_SUMMARY

PROTOCOL = {"warmup_rounds": 10, "timed_rounds": 100}
GROUP_KEYS = ("platform", "measurement_kind", "firmware", "elf_sha256", "model_id", "run")


def stats(values):
    q = statistics.quantiles(values, n=100, method="inclusive") if len(values) > 1 else [values[0]] * 99
    mean = statistics.fmean(values)
    stdev = statistics.stdev(values) if len(values) > 1 else 0.0
    return {
        "t_us_min": min(values), "t_us_p05": q[4], "t_us_p25": q[24], "t_us_median": statistics.median(values),
        "t_us_mean": mean, "t_us_p75": q[74], "t_us_p95": q[94], "t_us_max": max(values),
        "t_us_iqr": q[74] - q[24], "t_us_stdev": stdev, "t_us_cv_pct": 100.0 * stdev / mean if mean else 0.0,
    }


def fmt(value):
    return f"{value:.1f}" if isinstance(value, float) else value


def summarize(group_rows, key):
    by_vector = OrderedDict()
    for row in group_rows:
        by_vector.setdefault(row["vector_id"], []).append(row)
    first = group_rows[0]
    base = dict(zip(GROUP_KEYS, key), cpu_mhz=first["cpu_mhz"], warmup_rounds=first["warmup_rounds"],
                timed_rounds=first["timed_rounds"])
    out, pooled = [], {"ok": [], "reject": []}
    for vector, rows in by_vector.items():
        t = [int(r["t_us"]) for r in rows]
        cycles_ok = all(r["cycles_valid"] == "1" for r in rows)
        cycles = [int(r["cycles"]) for r in rows] if cycles_ok else []
        same = int(rows[0]["same_output_rounds"])
        timed = int(first["timed_rounds"])
        checks = []
        if int(first["warmup_rounds"]) != PROTOCOL["warmup_rounds"] or timed != PROTOCOL["timed_rounds"]:
            checks.append("non_protocol_rounds")
        if len(t) != timed:
            checks.append(f"n={len(t)}")
        if same != timed:
            checks.append("output_differs")
        if not cycles_ok:
            checks.append("cycles_invalid")
        s = stats(t)
        row = dict(base, vector_id=vector, status=rows[0]["status"], n=len(t), **s,
                   cycles_median=statistics.median(cycles) if cycles else "",
                   cycles_per_us_median=(statistics.median(cycles) / s["t_us_median"]
                                         if cycles and s["t_us_median"] else ""),
                   same_output=f"{same}/{timed}", checks=";".join(checks) or "ok")
        out.append(row)
        pooled.setdefault(rows[0]["status"], []).extend(zip(t, cycles or [None] * len(t)))
    for status, label in (("ok", "ALL_OK"), ("reject", "ALL_REJECT")):
        samples = pooled.get(status, [])
        if not samples:
            continue
        t = [s[0] for s in samples]
        cycles = [s[1] for s in samples if s[1] is not None]
        s = stats(t)
        vec_rows = [r for r in out if r["status"] == status]
        checks = sorted({c for r in vec_rows for c in r["checks"].split(";") if c != "ok"})
        out.append(dict(base, vector_id=label, status=status, n=len(t), **s,
                        cycles_median=statistics.median(cycles) if len(cycles) == len(t) else "",
                        cycles_per_us_median=(statistics.median(cycles) / s["t_us_median"]
                                              if len(cycles) == len(t) and s["t_us_median"] else ""),
                        same_output=f"{sum(int(r['same_output'].split('/')[0]) for r in vec_rows)}/"
                                    f"{sum(int(r['same_output'].split('/')[1]) for r in vec_rows)}",
                        checks=";".join(checks) or "ok"))
    return out


def print_group(key, rows):
    platform, kind, firmware, elf, model, run = key
    print(f"\n== {platform} ({kind}) | firmware {firmware} | ELF {elf[:12] or '?'} | model {model} | run {run}")
    if kind == "simulated":
        print("   SIMULATED: Wokwi times are not hardware times and are not compared with them.")
    head = f"{'vector':<34}{'n':>5}{'min':>9}{'p05':>9}{'median':>9}{'p95':>9}{'max':>9}{'cv%':>7}  {'cycles med':>11}  checks"
    print(head + "\n" + "-" * len(head))
    for r in rows:
        cyc = f"{r['cycles_median']:.0f}" if r["cycles_median"] != "" else "-"
        print(f"{r['vector_id']:<34}{r['n']:>5}{r['t_us_min']:>9}{r['t_us_p05']:>9.1f}{r['t_us_median']:>9.1f}"
              f"{r['t_us_p95']:>9.1f}{r['t_us_max']:>9}{r['t_us_cv_pct']:>7.2f}  {cyc:>11}  {r['checks']}")
    print("times in microseconds (esp_timer); cycles from mpccr")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("raw", type=Path, nargs="+", help="timing_raw CSV files from log_to_csv.py")
    ap.add_argument("--out", type=Path, required=True, help="summary CSV")
    args = ap.parse_args()

    groups = OrderedDict()
    for path in args.raw:
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                groups.setdefault(tuple(row[k] for k in GROUP_KEYS), []).append(row)
    if not groups:
        sys.exit("FAIL: no samples")

    summary = []
    for key, rows in groups.items():
        part = summarize(rows, key)
        print_group(key, part)
        summary.extend(part)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=TIMING_SUMMARY, lineterminator="\n")
        writer.writeheader()
        writer.writerows({k: fmt(v) for k, v in r.items()} for r in summary)
    issues = [r for r in summary if r["checks"] != "ok"]
    print(f"\n{len(summary)} rows -> {args.out}; " + (f"{len(issues)} rows with checks to review" if issues
                                                       else "all checks ok"))


if __name__ == "__main__":
    main()
