"""Serial log of a C3-04 timing run (or of the C3-03 F0 firmware) -> trace JSONL and CSV files.

Usage (from c3-04/):
  python tools/log_to_csv.py results/wokwi-timing-f0.log --platform wokwi --out-prefix results/wokwi-timing-f0 \
      --build-log results/build_c3_timing_f0.log --freeze results/freeze_c3_timing_f0.json
  python tools/log_to_csv.py results/supermini-f0.log --platform supermini --out-prefix results/supermini-f0

The platform is mandatory: wokwi -> measurement_kind "simulated", supermini -> "physical". Memory figures that are
properties of the binary (build log, sizeof, constants) get measurement_kind "static".

Run 1 is the reference run (protocol §3.6) and is the default. The script never picks another run by itself: a
later run is converted only with --run N and a stated --reason, recorded in the CSV files (run_role, run_reason).

The session is checked before anything is written (protocol §9). For the C3-04 firmware: every vector of the
reference file in TRACE, SAMPLES and CYCLES, exactly once and in the expected status; 100 samples per vector;
same_output 100/100; the approved protocol parameters; TIMER, TIMING BEGIN/END, RAM, MEM and STACK lines; the
ELF prefix of the log matching the manifest (--freeze, mandatory). For the C3-03 firmware: the complete trace,
the RAM line and both MEM lines. A session that fails any check is reported as not valid and no file is written.

Outputs, for the parts present in the log:
  <prefix>_trace.jsonl      the TRACE block of that run, for verify_trace.py
  <prefix>_timing_raw.csv   one row per timed sample (C3-04 firmware only)
  <prefix>_memory.csv       one row per memory figure, from the log and, if given, from the build log
The column elf_sha256 holds what the firmware prints: the first 16 hex digits of the SHA-256 of firmware.elf.
"""

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

from csv_schema import (DEFAULT_REFERENCE, MEASUREMENT_KIND, MEMORY, PROTOCOL, REFERENCE_RUN, STATIC_KIND,
                        TIMING_RAW, expected_vectors)

TAG = re.compile(r"^C3-0([34]) (\w+)(.*)$")
TOKEN = re.compile(r"(\w+)=(\S+)")


def tokens(text):
    return dict(TOKEN.findall(text))


def new_run(number):
    return {"run": number, "meta": {}, "protocol": {}, "model": {}, "timer": {}, "ram": {}, "mem": {},
            "stack": {}, "trace": [], "samples": {}, "cycles": {}, "duplicates": [], "timing_begin": False,
            "timing_end": {}, "complete": False, "abort": None, "trace_complete": False, "legacy": False,
            "last": ""}


def parse_c304(lines):
    runs, current, in_trace = {}, None, False
    for raw in lines:
        line = raw.strip()
        if in_trace and line.startswith("{"):
            current["trace"].append(line)
            continue
        m = TAG.match(line)
        if not m or m.group(1) != "4":
            continue
        kind, rest = m.group(2), m.group(3)
        kv = tokens(rest)
        if kind == "META":
            current = runs[int(kv["run"])] = new_run(int(kv["run"]))
            current["meta"] = kv
            current["last"] = line[:60]
            continue
        if current is None or kind == "READY":
            continue
        current["last"] = line[:60]
        if kind == "PROTOCOL":
            current["protocol"] = kv
        elif kind == "MODEL":
            current["model"] = kv
        elif kind == "ABORT":
            current["abort"] = rest.strip()
        elif kind == "TRACE":
            in_trace = rest.strip().startswith("BEGIN")
            if not in_trace:
                current["trace_complete"] = True
        elif kind == "TIMER":
            current["timer"] = kv
        elif kind == "TIMING":
            if rest.strip().startswith("BEGIN"):
                current["timing_begin"] = True
            elif rest.strip().startswith("END"):
                current["timing_end"] = kv
        elif kind in ("SAMPLES", "CYCLES"):
            table = current[kind.lower()]
            vector = kv.get("vector", "?")
            if vector in table:
                current["duplicates"].append(f"{kind} {vector}")
            table[vector] = kv
        elif kind in ("RAM", "MEM", "STACK"):
            current[kind.lower()] = kv
        elif kind == "DONE":
            current["complete"] = True
    return runs


# C3-03 firmware (release c3-03-f0): boot, buffers, model, trace and memory lines in a different format.
C303_BOOT = re.compile(r"C3-03 BOOT \| (\S+) \| (\d+) MHz \| flash=(\d+) B \| Arduino=(\S+) \| IDF=(\S+) \| GCC=(\S+)")
C303_RAM = re.compile(r"C3-03 RAM static buffers \| input=(\d+) B \| trace=(\d+) B \| json=(\d+) B")
C303_MODEL = re.compile(r"C3-03 MODEL (\S+) \| tables (\d+) B in flash \| (\d+) arrays \| CRC (\w+)")
C303_STACK = re.compile(r"C3-03 MEM stack size=(\d+) B \| stack used max=(\d+) B \| stack free min=(\d+) B")
C303_HEAP = re.compile(r"C3-03 MEM heap size=(\d+) B \| heap free=(\d+) B \| heap free min=(\d+) B")
C303_TRACE = re.compile(r"C3-03 TRACE (BEGIN|END) run=(\d+)")


def parse_c303(lines):
    runs, current, in_trace, boot, ram, model = {}, None, False, {}, {}, {}
    for raw in lines:
        line = raw.strip()
        if in_trace and line.startswith("{"):
            current["trace"].append(line)
            continue
        if m := C303_BOOT.search(line):
            boot = {"chip": m.group(1), "cpu_mhz": m.group(2), "flash_size": m.group(3), "arduino": m.group(4),
                    "idf": m.group(5), "gcc": m.group(6), "firmware": "c3-03-f0"}
        elif m := C303_RAM.search(line):
            ram = {"engine_input_B": m.group(1), "engine_trace_B": m.group(2), "test_json_B": m.group(3)}
        elif m := C303_MODEL.search(line):
            model = {"model": m.group(1), "tables_B": m.group(2), "arrays": m.group(3), "crc": m.group(4)}
        elif "C3-03 ABORT" in line and current is not None:
            current["abort"] = line
        elif m := C303_TRACE.search(line):
            number = int(m.group(2))
            if m.group(1) == "BEGIN":
                current = runs[number] = new_run(number)
                current.update(meta=dict(boot), ram=dict(ram), model=dict(model), legacy=True)
                in_trace = True
            elif current is not None and current["run"] == number:
                in_trace = False
                current["trace_complete"] = True
        elif current is not None and (m := C303_STACK.search(line)):
            current["mem"].update(loop_stack_B=m.group(1), loop_stack_used_max_B=m.group(2),
                                  loop_stack_free_min_B=m.group(3))
        elif current is not None and (m := C303_HEAP.search(line)):
            size, free, free_min = (int(g) for g in m.groups())
            current["mem"].update(heap_size_B=str(size), heap_free_B=str(free), heap_free_min_B=str(free_min),
                                  heap_used_peak_B=str(size - free_min))
            current["complete"] = current["trace_complete"]
    return runs


# ---------------------------------------------------------------- session checks (protocol §9)

C304_LINES = {  # line -> keys it must carry
    "RAM": ("engine_input_B", "engine_trace_B", "test_json_B", "test_expected_B", "test_samples_B"),
    "MEM": ("loop_stack_B", "loop_stack_used_max_B", "heap_size_B", "heap_free_B", "heap_free_min_B",
            "heap_used_peak_B"),
    "STACK": ("probe_task_B", "baseline_used_B", "forward_used_B", "forward_net_B"),
}
C303_LINES = {
    "RAM": ("engine_input_B", "engine_trace_B", "test_json_B"),
    "MEM": ("loop_stack_B", "loop_stack_used_max_B", "heap_size_B", "heap_free_min_B"),
}


def listed(items, limit=6):
    return ", ".join(items[:limit]) + (f" and {len(items) - limit} more" if len(items) > limit else "")


def is_count_list(text, count):
    values = text.split(",")
    return len(values) == count and all(v.isdigit() for v in values)


def check_trace(run, expected):
    """Every reference vector once, in order, with the expected status. Returns (problems, {id: status})."""
    problems, seen = [], {}
    if not run["trace_complete"]:
        problems.append("TRACE END missing: the trace block is incomplete")
    for n, line in enumerate(run["trace"], 1):
        try:
            row = json.loads(line)
        except ValueError:
            problems.append(f"TRACE line {n} is not valid JSON")
            continue
        vid = row.get("id")
        if vid in seen:
            problems.append(f"TRACE: {vid} appears more than once")
            continue
        seen[vid] = row.get("status")
    ids = [v for v, _ in expected]
    missing = [v for v in ids if v not in seen]
    extra = [v for v in seen if v not in dict(expected)]
    if missing:
        problems.append(f"TRACE: {len(missing)} of {len(ids)} vectors missing ({listed(missing)})")
    if extra:
        problems.append(f"TRACE: vectors not in the reference ({listed([str(v) for v in extra])})")
    if not missing and not extra and list(seen) != ids:
        problems.append("TRACE: vectors not in the order of the reference")
    for vid, status in expected:
        if vid in seen and seen[vid] != status:
            problems.append(f"TRACE {vid}: status {seen[vid]}, expected {status}")
    return problems, seen


def check_lines(run, required):
    problems = []
    for kind, keys in required.items():
        values = run[kind.lower()]
        absent = [k for k in keys if k not in values]
        if not values:
            problems.append(f"{kind} line missing")
        elif absent:
            problems.append(f"{kind} line without {listed(absent)}")
    return problems


def check_c304(run, expected):
    problems, trace_status = check_trace(run, expected)
    proto = run["protocol"]
    if not proto:
        problems.append("PROTOCOL line missing")
    else:
        for key, value in PROTOCOL.items():
            if proto.get(key) != str(value):
                problems.append(f"PROTOCOL {key}={proto.get(key, 'missing')}, approved value {value}")
        if proto.get("vectors") != str(len(expected)):
            problems.append(f"PROTOCOL vectors={proto.get('vectors', 'missing')}, the reference has {len(expected)}")
    if not run["meta"].get("elf_sha256"):
        problems.append("META line without elf_sha256")
    if not run["timer"]:
        problems.append("TIMER line missing")
    if not run["timing_begin"]:
        problems.append("TIMING BEGIN missing")
    if "elapsed_ms" not in run["timing_end"]:
        problems.append("TIMING END missing")

    timed = PROTOCOL["timed_rounds"]
    status = dict(expected)
    samples, cycles = run["samples"], run["cycles"]
    problems += [f"duplicate line: {d}" for d in run["duplicates"]]
    for kind, table in (("SAMPLES", samples), ("CYCLES", cycles)):
        missing = [v for v, _ in expected if v not in table]
        extra = [v for v in table if v not in status]
        if missing:
            problems.append(f"{kind}: {len(missing)} of {len(expected)} vectors missing ({listed(missing)})")
        if extra:
            problems.append(f"{kind}: vectors not in the reference ({listed(extra)})")
    timer_valid = run["timer"].get("cycles_valid")
    for vid, want in expected:
        s = samples.get(vid)
        if s is not None:
            if not is_count_list(s.get("t_us", ""), timed):
                got = len(s.get("t_us", "").split(",")) if s.get("t_us") else 0
                problems.append(f"SAMPLES {vid}: {got} integer samples required {timed}")
            if s.get("status") != want:
                problems.append(f"SAMPLES {vid}: status {s.get('status')}, expected {want}")
            if vid in trace_status and s.get("status") != trace_status[vid]:
                problems.append(f"SAMPLES {vid}: status differs from the trace phase")
            if s.get("same_output") != f"{timed}/{timed}":
                problems.append(f"SAMPLES {vid}: same_output {s.get('same_output', 'missing')}, "
                                f"required {timed}/{timed}")
        c = cycles.get(vid)
        if c is not None:
            if c.get("cycles_valid") != timer_valid:
                problems.append(f"CYCLES {vid}: cycles_valid={c.get('cycles_valid')}, TIMER says {timer_valid}")
            if c.get("cycles_valid") == "1" and not is_count_list(c.get("cycles", ""), timed):
                problems.append(f"CYCLES {vid}: {timed} integer values required")
            if c.get("cycles_valid") == "0" and c.get("cycles") != "NA":
                problems.append(f"CYCLES {vid}: cycles_valid=0 requires cycles=NA")
    return problems + check_lines(run, C304_LINES)


def check_c303(run, expected):
    problems, _ = check_trace(run, expected)
    if not run["meta"]:
        problems.append("C3-03 BOOT line missing")
    return problems + check_lines(run, C303_LINES)


# ---------------------------------------------------------------- identity and rows

BUILD_RAM = re.compile(r"^RAM:\s+\[.*\]\s+[\d.]+%\s+\(used (\d+) bytes from (\d+) bytes\)", re.M)
BUILD_FLASH = re.compile(r"^Flash:\s+\[.*\]\s+[\d.]+%\s+\(used (\d+) bytes from (\d+) bytes\)", re.M)

# The firmware prints the ELF SHA-256 with esp_ota_get_app_elf_sha256(), which in Arduino-ESP32 2.0.17
# (IDF 4.4, CONFIG_APP_RETRIEVE_LEN_ELF_SHA = 16) returns only its first 16 hex digits, as IDF prints at boot.
MIN_ELF_SHA_HEX = 16
HEX = set("0123456789abcdef")


def elf_prefix_matches(printed, full):
    """True if the hex prefix printed in the log is long enough and starts the full SHA-256 of firmware.elf."""
    return (len(printed) >= MIN_ELF_SHA_HEX and set(printed) <= HEX and len(full) == 64
            and full.startswith(printed))


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_freeze(manifest_path, printed_elf, reference_path):
    """The log and the reference file must belong to the frozen measurement. Returns the manifest commit."""
    frozen = json.loads(manifest_path.read_text(encoding="utf-8"))
    elf = str(frozen.get("binaries", {}).get("firmware.elf", {}).get("sha256", "")).lower()
    printed = printed_elf.lower()
    if not elf_prefix_matches(printed, elf):
        sys.exit(f"FAIL: ELF SHA-256 in the log ({printed or 'not printed'}) does not match {manifest_path.name} "
                 f"({elf[:16] or 'missing'}...); at least {MIN_ELF_SHA_HEX} hex digits are required")
    frozen_refs = {v.get("sha256") for v in frozen.get("expected_outputs", {}).values()}
    if sha256_file(reference_path) not in frozen_refs:
        sys.exit(f"FAIL: {reference_path.name} is not the expected-output file frozen in {manifest_path.name}")
    print(f"ELF SHA-256 matches {manifest_path.name}: the log prints the first {len(printed)} hex digits "
          f"(commit {frozen.get('git', {}).get('commit', '?')[:12]}); reference file frozen")


def context_of(run, args, log_sha):
    meta, model = run["meta"], run["model"]
    return {
        "platform": args.platform, "measurement_kind": MEASUREMENT_KIND[args.platform],
        "log_file": args.log.name, "log_sha256": log_sha, "run": run["run"],
        "run_role": "reference" if run["run"] == REFERENCE_RUN else "additional",
        "run_reason": (args.reason or "").strip(),
        "firmware": meta.get("firmware", ""), "elf_sha256": meta.get("elf_sha256", ""),
        "model_id": model.get("model", run["protocol"].get("model", "")),
        "chip": meta.get("chip", ""), "chip_rev": meta.get("chip_rev", ""), "mac": meta.get("mac", ""),
        "cpu_mhz": meta.get("cpu_mhz", ""), "flash_mode": meta.get("flash_mode", ""),
        "flash_mhz": meta.get("flash_mhz", ""), "arduino": meta.get("arduino", ""), "idf": meta.get("idf", ""),
        "gcc": meta.get("gcc", ""),
    }


def timing_rows(run, ctx):
    proto, rows = run["protocol"], []
    for vector, s in run["samples"].items():
        t_us = [int(v) for v in s["t_us"].split(",")]
        c = run["cycles"][vector]
        valid = c.get("cycles_valid") == "1"
        cycles = [int(v) for v in c["cycles"].split(",")] if valid else [None] * len(t_us)
        same = int(s["same_output"].split("/")[0])
        for r, (t, cy) in enumerate(zip(t_us, cycles)):
            rows.append(dict(ctx, warmup_rounds=proto["warmup_rounds"], timed_rounds=proto["timed_rounds"],
                             order=proto.get("order", ""), window=proto.get("window", ""), vector_id=vector,
                             status=s["status"], round=r, t_us=t, cycles="" if cy is None else cy,
                             cycles_valid=int(valid), same_output_rounds=same))
    return rows


STATIC_SOURCES = {"build_log", "firmware", "firmware_sizeof"}


def memory_rows(run, ctx, build_log):
    rows = []

    def add(metric, value, source, note=""):
        if value not in (None, ""):
            kind = STATIC_KIND if source in STATIC_SOURCES else ctx["measurement_kind"]
            rows.append(dict(ctx, measurement_kind=kind, metric=metric, value=int(value), unit="B", source=source,
                             note=note))

    if build_log is not None:
        text = build_log.read_text(encoding="utf-8-sig", errors="replace")
        if m := BUILD_FLASH.search(text):
            add("flash_app_used", m.group(1), "build_log", "application image in the app0 partition")
            add("flash_app_partition", m.group(2), "build_log", "app0 partition of default.csv")
        if m := BUILD_RAM.search(text):
            add("ram_static_used", m.group(1), "build_log", ".data + .bss in DRAM")
            add("ram_static_available", m.group(2), "build_log", "DRAM declared by the board profile")
    add("tables", run["model"].get("tables_B"), "firmware", "LUT, FP16 metadata, coefficients, knots (const, flash)")
    ram, mem, stack = run["ram"], run["mem"], run["stack"]
    add("buffer_engine_input", ram.get("engine_input_B"), "firmware_sizeof", "64 float32")
    add("buffer_engine_trace", ram.get("engine_trace_B"), "firmware_sizeof", "h1..logits, d, decision")
    add("buffer_test_json", ram.get("test_json_B"), "firmware_sizeof", "test firmware only")
    add("buffer_test_expected", ram.get("test_expected_B"), "firmware_sizeof", "test firmware only")
    add("buffer_test_samples", ram.get("test_samples_B"), "firmware_sizeof", "test firmware only")
    add("loop_stack_size", mem.get("loop_stack_B"), "firmware")
    add("loop_stack_used_max", mem.get("loop_stack_used_max_B"), "runtime", "loop task, printing included")
    add("heap_size", mem.get("heap_size_B"), "runtime")
    add("heap_free_end", mem.get("heap_free_B"), "runtime", "at the end of the run")
    later = "" if run["legacy"] or run["run"] == REFERENCE_RUN else "; includes the stack probe tasks of earlier runs"
    add("heap_free_min", mem.get("heap_free_min_B"), "runtime", "minimum since boot" + later)
    add("heap_used_peak", mem.get("heap_used_peak_B"), "derived",
        "heap_size - heap_free_min; task stacks included" + later)
    add("probe_task_stack", stack.get("probe_task_B"), "firmware")
    add("probe_baseline_used", stack.get("baseline_used_B"), "runtime", "probe task without forward()")
    add("probe_forward_used", stack.get("forward_used_B"), "runtime", "probe task running forward() on all vectors")
    add("forward_stack_net", stack.get("forward_net_B"), "derived", "probe_forward_used - probe_baseline_used")
    static = next((r["value"] for r in rows if r["metric"] == "ram_static_used"), None)
    peak = next((r["value"] for r in rows if r["metric"] == "heap_used_peak"), None)
    if static is not None and peak is not None:
        add("ram_data_peak_estimate", static + peak, "derived",
            "ram_static_used + heap_used_peak; excludes IRAM code and ROM data")
    return rows


def write_csv(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


# ---------------------------------------------------------------- main

def select_run(runs, args):
    """The reference run 1, or the run given with --run and a reason. Never a fallback."""
    reason = (args.reason or "").strip()
    if args.run != REFERENCE_RUN and not reason:
        sys.exit(f"FAIL: run {args.run} is not the reference run {REFERENCE_RUN}; "
                 f"a later run is used only with --reason stating why")
    if args.run == REFERENCE_RUN and reason:
        sys.exit(f"FAIL: --reason is only for runs other than the reference run {REFERENCE_RUN}")
    complete = sorted(n for n, r in runs.items() if r["complete"])
    hint = (f"\n  Run {REFERENCE_RUN} is the reference run: the script does not switch to another run. A later "
            f"complete run ({listed([str(n) for n in complete])}) can be converted only with --run N --reason '...'."
            if args.run == REFERENCE_RUN and complete else "")
    run = runs.get(args.run)
    if run is None:
        sys.exit(f"FAIL: run {args.run} not in the log; runs found: {sorted(runs)}{hint}")
    if run["abort"]:
        sys.exit(f"FAIL: run {args.run} aborted: {run['abort']}")
    if not run["complete"]:
        stop = f"; the log stops after '{run['last']}'" if run.get("last") else ""
        sys.exit(f"FAIL: run {args.run} is incomplete{stop}\n"
                 f"  The timing phase prints nothing between TIMING BEGIN and TIMING END: "
                 f"copy the log only after 'C3-04 DONE run={args.run}'.{hint}")
    if run["model"].get("crc", "").lower() != "ok":
        sys.exit(f"FAIL: run {args.run}: table CRC {run['model'].get('crc', 'not reported')}")
    return run


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("log", type=Path)
    ap.add_argument("--platform", required=True, choices=sorted(MEASUREMENT_KIND))
    ap.add_argument("--out-prefix", type=Path, required=True)
    ap.add_argument("--run", type=int, default=REFERENCE_RUN,
                    help=f"run to convert (default {REFERENCE_RUN}, the reference run); another run needs --reason")
    ap.add_argument("--reason", help="why a run other than the reference run is used; written to the CSV files")
    ap.add_argument("--reference", type=Path, default=DEFAULT_REFERENCE,
                    help="reference vectors: the vectors a session must contain (default: c3-02 F0 reference)")
    ap.add_argument("--build-log", type=Path, help="PlatformIO build log of the same binary, for Flash and RAM")
    ap.add_argument("--freeze", type=Path,
                    help="freeze manifest (mandatory for C3-04 logs): its firmware.elf SHA-256 must start with "
                         "the prefix printed in the log, and the reference file must be the frozen one")
    args = ap.parse_args()

    lines = args.log.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    runs = parse_c304(lines) or parse_c303(lines)
    if not runs:
        sys.exit("FAIL: no C3-04 or C3-03 run in the log")
    run = select_run(runs, args)
    legacy = run["legacy"]
    expected = expected_vectors(args.reference)

    log_sha = sha256_file(args.log)
    ctx = context_of(run, args, log_sha)
    print(f"log {args.log.name} (SHA-256 {log_sha[:16]}...), run {run['run']} ({ctx['run_role']}) of "
          f"{sorted(runs)}, platform {args.platform} -> {ctx['measurement_kind']}")
    if ctx["run_reason"]:
        print(f"reason for using run {run['run']}: {ctx['run_reason']}")
    print(f"firmware {ctx['firmware']}, model {ctx['model_id']}, chip {ctx['chip']} rev {ctx['chip_rev'] or '?'}, "
          f"{ctx['cpu_mhz']} MHz, ELF SHA-256 {ctx['elf_sha256'][:16] or 'not printed'}")

    if legacy and args.freeze is not None:
        sys.exit("FAIL: a C3-03 log has no ELF SHA-256; --freeze applies to C3-04 logs only")
    if not legacy:
        if args.freeze is None:
            sys.exit("FAIL: --freeze is mandatory for C3-04 logs (protocol §9, criterion 6)")
        check_freeze(args.freeze, ctx["elf_sha256"], args.reference)

    problems = check_c303(run, expected) if legacy else check_c304(run, expected)
    if problems:
        print(f"SESSION INVALID: run {run['run']}, {len(problems)} problem(s) (protocol §9); no file written:")
        for p in problems:
            print(f"  - {p}")
        sys.exit(1)
    if legacy:
        print(f"session complete: trace {len(expected)}/{len(expected)} vectors, RAM and MEM lines")
    else:
        timed = PROTOCOL["timed_rounds"]
        print(f"SESSION VALID: {len(expected)}/{len(expected)} vectors in TRACE, SAMPLES and CYCLES; "
              f"{timed} samples per vector; same_output {timed}/{timed}; W={PROTOCOL['warmup_rounds']}, R={timed}; "
              f"cycles_valid={run['timer'].get('cycles_valid')}")

    prefix = args.out_prefix
    prefix.parent.mkdir(parents=True, exist_ok=True)
    trace_path = prefix.with_name(prefix.name + "_trace.jsonl")
    trace_path.write_text("\n".join(run["trace"]) + "\n", encoding="utf-8", newline="\n")
    print(f"trace: {len(run['trace'])} lines -> {trace_path}")
    if not legacy:
        rows = timing_rows(run, ctx)
        path = prefix.with_name(prefix.name + "_timing_raw.csv")
        write_csv(path, TIMING_RAW, rows)
        print(f"timing: {len(run['samples'])} vectors, {len(rows)} samples -> {path}")
    mem = memory_rows(run, ctx, args.build_log)
    path = prefix.with_name(prefix.name + "_memory.csv")
    write_csv(path, MEMORY, mem)
    print(f"memory: {len(mem)} figures -> {path}")


if __name__ == "__main__":
    main()
