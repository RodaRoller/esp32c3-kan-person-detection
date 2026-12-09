"""Serial log of a C3-04 timing run (or of the C3-03 F0 firmware) -> trace JSONL and CSV files.

Usage (from c3-04/):
  python tools/log_to_csv.py results/wokwi-timing-f0.log --platform wokwi --out-prefix results/wokwi-timing-f0 \
      --build-log results/build_c3_timing_f0.log --freeze results/freeze_c3_timing_f0.json
  python tools/log_to_csv.py <SuperMini log of release c3-03-f0> --platform supermini --out-prefix results/supermini-f0

The platform is mandatory: wokwi -> measurement_kind "simulated", supermini -> "physical".
The first complete run is used (run 1: its memory figures are not affected by earlier runs), or the one given
with --run. Outputs, for the parts present in the log:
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

from csv_schema import MEASUREMENT_KIND, MEMORY, TIMING_RAW

TAG = re.compile(r"^C3-0([34]) (\w+)(.*)$")
TOKEN = re.compile(r"(\w+)=(\S+)")


def tokens(text):
    return dict(TOKEN.findall(text))


def new_run(number):
    return {"run": number, "meta": {}, "protocol": {}, "model": {}, "timer": {}, "ram": {}, "mem": {},
            "stack": {}, "trace": [], "samples": {}, "cycles": {}, "complete": False, "abort": None,
            "trace_complete": False, "legacy": False, "last": ""}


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
        elif kind == "SAMPLES":
            current["samples"][kv["vector"]] = kv
        elif kind == "CYCLES":
            current["cycles"][kv["vector"]] = kv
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


def context_of(run, args, log_sha):
    meta, model = run["meta"], run["model"]
    return {
        "platform": args.platform, "measurement_kind": MEASUREMENT_KIND[args.platform],
        "log_file": args.log.name, "log_sha256": log_sha, "run": run["run"],
        "firmware": meta.get("firmware", ""), "elf_sha256": meta.get("elf_sha256", ""),
        "model_id": model.get("model", run["protocol"].get("model", "")),
        "chip": meta.get("chip", ""), "chip_rev": meta.get("chip_rev", ""), "mac": meta.get("mac", ""),
        "cpu_mhz": meta.get("cpu_mhz", ""), "flash_mode": meta.get("flash_mode", ""),
        "flash_mhz": meta.get("flash_mhz", ""), "arduino": meta.get("arduino", ""), "idf": meta.get("idf", ""),
        "gcc": meta.get("gcc", ""),
    }


def timing_rows(run, ctx):
    proto, rows, warnings = run["protocol"], [], []
    timed = int(proto["timed_rounds"])
    for vector, s in run["samples"].items():
        t_us = [int(v) for v in s["t_us"].split(",")]
        c = run["cycles"].get(vector, {})
        valid = c.get("cycles_valid") == "1" and c.get("cycles", "NA") != "NA"
        cycles = [int(v) for v in c["cycles"].split(",")] if valid else [None] * len(t_us)
        same = int(s["same_output"].split("/")[0])
        if len(t_us) != timed or len(cycles) != timed:
            warnings.append(f"{vector}: {len(t_us)} samples instead of {timed}")
        if same != timed:
            warnings.append(f"{vector}: output differs from the trace phase in {timed - same} rounds")
        for r, (t, cy) in enumerate(zip(t_us, cycles)):
            rows.append(dict(ctx, warmup_rounds=proto["warmup_rounds"], timed_rounds=timed,
                             order=proto.get("order", ""), window=proto.get("window", ""), vector_id=vector,
                             status=s["status"], round=r, t_us=t, cycles="" if cy is None else cy,
                             cycles_valid=int(valid), same_output_rounds=same))
    return rows, warnings


def memory_rows(run, ctx, build_log):
    rows = []

    def add(metric, value, source, note=""):
        if value not in (None, ""):
            rows.append(dict(ctx, metric=metric, value=int(value), unit="B", source=source, note=note))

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
    add("loop_stack_size", mem.get("loop_stack_B"), "runtime")
    add("loop_stack_used_max", mem.get("loop_stack_used_max_B"), "runtime", "loop task, printing included")
    add("heap_size", mem.get("heap_size_B"), "runtime")
    add("heap_free_end", mem.get("heap_free_B"), "runtime", "at the end of the run")
    later = "" if run["legacy"] or run["run"] == 1 else "; includes the stack probe tasks of earlier runs"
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


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("log", type=Path)
    ap.add_argument("--platform", required=True, choices=sorted(MEASUREMENT_KIND))
    ap.add_argument("--out-prefix", type=Path, required=True)
    ap.add_argument("--run", type=int, help="run number (default: the first complete run)")
    ap.add_argument("--build-log", type=Path, help="PlatformIO build log of the same binary, for Flash and RAM")
    ap.add_argument("--freeze", type=Path,
                    help="freeze manifest: its firmware.elf SHA-256 must start with the prefix printed in the log")
    args = ap.parse_args()

    lines = args.log.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    runs = parse_c304(lines) or parse_c303(lines)
    if not runs:
        sys.exit("FAIL: no C3-04 or C3-03 run in the log")
    complete = sorted(n for n, r in runs.items() if r["complete"])
    number = args.run if args.run is not None else (complete[0] if complete else min(runs))
    run = runs.get(number)
    if run is None:
        sys.exit(f"FAIL: run {number} not in the log; runs: {sorted(runs)}")
    if run["abort"]:
        sys.exit(f"FAIL: run {number} aborted: {run['abort']}")
    if not run["complete"]:
        stop = f"; the log stops after '{run['last']}'" if run.get("last") else ""
        sys.exit(f"FAIL: run {number} is incomplete{stop}; complete runs: {complete}\n"
                 f"  The timing phase prints nothing between TIMING BEGIN and TIMING END: "
                 f"copy the log only after 'C3-04 DONE run={number}'.")
    if run["model"].get("crc", "ok").lower() != "ok":
        sys.exit(f"FAIL: run {number}: table CRC {run['model'].get('crc')}")

    log_sha = sha256_file(args.log)
    ctx = context_of(run, args, log_sha)
    kind = ctx["measurement_kind"]
    print(f"log {args.log.name} (SHA-256 {log_sha[:16]}...), run {number} of {sorted(runs)}, "
          f"platform {args.platform} -> {kind}")
    print(f"firmware {ctx['firmware']}, model {ctx['model_id']}, chip {ctx['chip']} rev {ctx['chip_rev'] or '?'}, "
          f"{ctx['cpu_mhz']} MHz, ELF SHA-256 {ctx['elf_sha256'][:16] or 'not printed'}")

    if args.freeze is not None:
        frozen = json.loads(args.freeze.read_text(encoding="utf-8"))
        elf = str(frozen.get("binaries", {}).get("firmware.elf", {}).get("sha256", "")).lower()
        printed = ctx["elf_sha256"].lower()
        if not elf_prefix_matches(printed, elf):
            sys.exit(f"FAIL: ELF SHA-256 in the log ({printed or 'not printed'}) does not match {args.freeze.name} "
                     f"({elf[:16] or 'missing'}...); at least {MIN_ELF_SHA_HEX} hex digits are required")
        print(f"ELF SHA-256 matches {args.freeze.name}: the log prints the first {len(printed)} hex digits "
              f"(commit {frozen.get('git', {}).get('commit', '?')[:12]})")

    prefix = args.out_prefix
    prefix.parent.mkdir(parents=True, exist_ok=True)
    if run["trace"]:
        trace_path = prefix.with_name(prefix.name + "_trace.jsonl")
        trace_path.write_text("\n".join(run["trace"]) + "\n", encoding="utf-8", newline="\n")
        print(f"trace: {len(run['trace'])} lines -> {trace_path}")
    if run["samples"]:
        rows, warnings = timing_rows(run, ctx)
        path = prefix.with_name(prefix.name + "_timing_raw.csv")
        write_csv(path, TIMING_RAW, rows)
        print(f"timing: {len(run['samples'])} vectors, {len(rows)} samples -> {path}")
        for w in warnings:
            print(f"WARNING {w}")
    mem = memory_rows(run, ctx, args.build_log)
    path = prefix.with_name(prefix.name + "_memory.csv")
    write_csv(path, MEMORY, mem)
    print(f"memory: {len(mem)} figures -> {path}")


if __name__ == "__main__":
    main()
