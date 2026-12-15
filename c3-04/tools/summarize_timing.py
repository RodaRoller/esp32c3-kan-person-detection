"""Summary of C3-04 timing samples: statistics per vector and pooled, per session (platform, build, log and run).

Usage (from c3-04/):
  python tools/summarize_timing.py results/wokwi-timing-f0_timing_raw.csv [more raw CSV ...] \
      --out results/wokwi-timing-f0_summary.csv

Samples are grouped by platform, measurement kind, firmware, ELF SHA-256, model, log and run: simulated (Wokwi)
and physical (SuperMini) samples are never pooled, nor are two sessions. Percentiles use linear interpolation
between order statistics (statistics.quantiles with method="inclusive", the same as numpy's default). Only the
standard library is used.

Every session is checked again before anything is written (protocol §9): all the vectors of the reference file,
each with rounds 0..99 exactly once, the expected status, same_output 100/100 and the approved parameters. If a
session fails, the script reports it as not valid and writes no summary. In the output, checks lists validity
problems (always "ok" in a written summary) and notes lists declared limits, e.g. cycles_invalid (µs only).
"""

import argparse
import csv
import statistics
import sys
from collections import OrderedDict
from pathlib import Path

from csv_schema import DEFAULT_REFERENCE, PROTOCOL, TIMING_SUMMARY, expected_vectors

GROUP_KEYS = ("platform", "measurement_kind", "firmware", "elf_sha256", "model_id", "log_sha256", "run")


def stats(values):
    q = statistics.quantiles(values, n=100, method="inclusive") if len(values) > 1 else [values[0]] * 99
    mean = statistics.fmean(values)
    stdev = statistics.stdev(values) if len(values) > 1 else 0.0
    return {
        "t_us_min": min(values), "t_us_p05": q[4], "t_us_p25": q[24], "t_us_median": statistics.median(values),
        "t_us_mean": mean, "t_us_p75": q[74], "t_us_p95": q[94], "t_us_max": max(values),
        "t_us_iqr": q[74] - q[24], "t_us_stdev": stdev, "t_us_cv_pct": 100.0 * stdev / mean if mean else 0.0,
    }


DECIMALS = {"t_us_stdev": 2, "t_us_cv_pct": 3, "cycles_per_us_median": 3}  # others: 1 decimal


def fmt(key, value):
    return f"{value:.{DECIMALS.get(key, 1)}f}" if isinstance(value, float) else value


def check_session(rows, expected):
    """Problems that make the session not valid (protocol §9)."""
    problems, timed = [], PROTOCOL["timed_rounds"]
    first = rows[0]
    for key in ("warmup_rounds", "timed_rounds"):
        values = {r[key] for r in rows}
        if values != {str(PROTOCOL[key])}:
            problems.append(f"{key} {sorted(values)}, approved value {PROTOCOL[key]}")
    for key in ("run_role", "cycles_valid", "cpu_mhz"):
        if len({r[key] for r in rows}) != 1:
            problems.append(f"{key} not constant within the session")
    by_vector = OrderedDict()
    for r in rows:
        by_vector.setdefault(r["vector_id"], []).append(r)
    status = dict(expected)
    missing = [v for v, _ in expected if v not in by_vector]
    extra = [v for v in by_vector if v not in status]
    if missing:
        problems.append(f"{len(missing)} of {len(expected)} vectors missing ({', '.join(missing)})")
    if extra:
        problems.append(f"vectors not in the reference ({', '.join(extra)})")
    for vid, vrows in by_vector.items():
        rounds = sorted(int(r["round"]) for r in vrows)
        if rounds != list(range(timed)):
            problems.append(f"{vid}: {len(vrows)} samples, rounds 0..{timed - 1} each once required")
        if {r["status"] for r in vrows} != {status.get(vid, "?")}:
            problems.append(f"{vid}: status {sorted({r['status'] for r in vrows})}, expected {status.get(vid)}")
        if {r["same_output_rounds"] for r in vrows} != {str(timed)}:
            problems.append(f"{vid}: same_output {sorted({r['same_output_rounds'] for r in vrows})}, required {timed}")
    if first["run_role"] != "reference" and not first.get("run_reason"):
        problems.append(f"run {first['run']} is not the reference run and has no run_reason")
    return problems, by_vector


def summarize(group_rows, key, by_vector):
    first = group_rows[0]
    timed = int(first["timed_rounds"])
    base = dict(zip(GROUP_KEYS, key), run_role=first["run_role"], cpu_mhz=first["cpu_mhz"],
                warmup_rounds=first["warmup_rounds"], timed_rounds=first["timed_rounds"])
    notes = []
    if first["cycles_valid"] != "1":
        notes.append("cycles_invalid")
    if first["run_role"] != "reference":
        notes.append("additional_run")
    note = ";".join(notes)
    out, pooled = [], {}
    for vector, rows in by_vector.items():
        t = [int(r["t_us"]) for r in rows]
        cycles = [int(r["cycles"]) for r in rows] if first["cycles_valid"] == "1" else []
        s = stats(t)
        out.append(dict(base, vector_id=vector, status=rows[0]["status"], n=len(t), **s,
                        cycles_median=statistics.median(cycles) if cycles else "",
                        cycles_per_us_median=(statistics.median(cycles) / s["t_us_median"]
                                              if cycles and s["t_us_median"] else ""),
                        same_output=f"{rows[0]['same_output_rounds']}/{timed}", checks="ok", notes=note))
        pooled.setdefault(rows[0]["status"], []).extend(zip(t, cycles or [None] * len(t)))
    for status, label in (("ok", "ALL_OK"), ("reject", "ALL_REJECT")):
        samples = pooled.get(status, [])
        if not samples:
            continue
        t = [s[0] for s in samples]
        cycles = [s[1] for s in samples if s[1] is not None]
        s = stats(t)
        vec_rows = [r for r in out if r["status"] == status]
        out.append(dict(base, vector_id=label, status=status, n=len(t), **s,
                        cycles_median=statistics.median(cycles) if cycles else "",
                        cycles_per_us_median=(statistics.median(cycles) / s["t_us_median"]
                                              if cycles and s["t_us_median"] else ""),
                        same_output=f"{len(vec_rows) * timed}/{len(vec_rows) * timed}", checks="ok", notes=note))
    return out


def print_group(key, rows):
    platform, kind, firmware, elf, model, log_sha, run = key
    print(f"\n== {platform} ({kind}) | firmware {firmware} | ELF {elf[:12] or '?'} | model {model} | "
          f"log {log_sha[:12]} | run {run} ({rows[0]['run_role']})")
    if kind == "simulated":
        print("   SIMULATED: Wokwi times are not hardware times. Next to physical times they only characterize "
              "the simulator (protocol §5).")
    head = f"{'vector':<34}{'n':>5}{'min':>9}{'p05':>9}{'median':>9}{'p95':>9}{'max':>9}{'cv%':>7}  {'cycles med':>11}  checks"
    print(head + "\n" + "-" * len(head))
    for r in rows:
        cyc = f"{r['cycles_median']:.0f}" if r["cycles_median"] != "" else "-"
        print(f"{r['vector_id']:<34}{r['n']:>5}{r['t_us_min']:>9}{r['t_us_p05']:>9.1f}{r['t_us_median']:>9.1f}"
              f"{r['t_us_p95']:>9.1f}{r['t_us_max']:>9}{r['t_us_cv_pct']:>7.2f}  {cyc:>11}  {r['checks']}")
    if rows[0]["notes"]:
        print(f"notes: {rows[0]['notes']}" + (" (cycle counter not valid: microseconds only)"
                                              if "cycles_invalid" in rows[0]["notes"] else ""))
    print("times in microseconds (esp_timer); cycles from mpccr")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("raw", type=Path, nargs="+", help="timing_raw CSV files from log_to_csv.py")
    ap.add_argument("--out", type=Path, required=True, help="summary CSV")
    ap.add_argument("--reference", type=Path, default=DEFAULT_REFERENCE,
                    help="reference vectors: the vectors every session must contain")
    args = ap.parse_args()
    expected = expected_vectors(args.reference)

    groups = OrderedDict()
    for path in args.raw:
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                groups.setdefault(tuple(row[k] for k in GROUP_KEYS), []).append(row)
    if not groups:
        sys.exit("FAIL: no samples")

    invalid, checked = [], []
    for key, rows in groups.items():
        problems, by_vector = check_session(rows, expected)
        if problems:
            invalid.append((key, problems))
        checked.append((key, rows, by_vector))
    if invalid:
        for key, problems in invalid:
            print(f"SESSION INVALID: {key[0]} ({key[1]}), log {key[5][:12]}, run {key[6]}, "
                  f"{len(problems)} problem(s) (protocol §9):")
            for p in problems:
                print(f"  - {p}")
        sys.exit(f"FAIL: {len(invalid)} of {len(groups)} session(s) not valid; no summary written")

    summary = []
    for key, rows, by_vector in checked:
        part = summarize(rows, key, by_vector)
        print_group(key, part)
        summary.extend(part)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=TIMING_SUMMARY, lineterminator="\n")
        writer.writeheader()
        writer.writerows({k: fmt(k, v) for k, v in r.items()} for r in summary)
    noted = sum(1 for r in summary if r["notes"])
    print(f"\n{len(summary)} rows, {len(groups)} session(s) -> {args.out}; all validity checks ok"
          + (f"; notes on {noted} rows" if noted else ""))


if __name__ == "__main__":
    main()
