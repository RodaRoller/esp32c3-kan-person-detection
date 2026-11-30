"""Extract one complete run of the C3-03 firmware from a serial log (Wokwi or SuperMini).

The firmware prints each run between "C3-03 TRACE BEGIN run=N" and "C3-03 TRACE END run=N".
A serial log can hold several runs, or the tail of a run started before the monitor was opened:
verify_trace.py would then see duplicate or truncated lines. This script keeps a single complete run.

Usage (from c3-03/):
  python tools/extract_run.py results/wokwi-f0.log results/wokwi-f0.jsonl            # last complete run
  python tools/extract_run.py results/supermini-f0.log results/supermini-f0.jsonl --run 2
"""

import argparse
import re
import sys
from pathlib import Path

BEGIN = re.compile(r"C3-03 TRACE BEGIN run=(\d+)")
END = re.compile(r"C3-03 TRACE END run=(\d+)")


def complete_runs(lines):
    runs, current, number = {}, None, None
    for line in lines:
        text = line.strip()
        begin, end = BEGIN.search(text), END.search(text)
        if begin:
            current, number = [text], int(begin.group(1))
        elif end and current is not None and int(end.group(1)) == number:
            runs[number] = current + [text]
            current = None
        elif current is not None:
            current.append(text)
    return runs


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("log", type=Path, help="serial log saved from Wokwi or from the monitor")
    ap.add_argument("out", type=Path, help="output file with a single run, for verify_trace.py")
    ap.add_argument("--run", type=int, help="run number (default: the last complete run)")
    args = ap.parse_args()

    lines = args.log.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    for line in lines:
        if "C3-03 ABORT" in line or "CRC MISMATCH" in line:
            print(f"log reports a table mismatch: {line.strip()}", file=sys.stderr)
    runs = complete_runs(lines)
    if not runs:
        sys.exit("no complete run (TRACE BEGIN ... TRACE END) in the log")
    number = args.run if args.run is not None else max(runs)
    if number not in runs:
        sys.exit(f"run {number} not found; complete runs: {sorted(runs)}")

    block = runs[number]
    args.out.write_text("\n".join(block) + "\n", encoding="utf-8", newline="\n")
    n_json = sum(1 for line in block if line.startswith("{"))
    print(f"run {number}: {n_json} JSON lines written to {args.out} (complete runs in the log: {sorted(runs)})")


if __name__ == "__main__":
    main()
