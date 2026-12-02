"""Decision agreement between a C3-03 trace and its reference (F0 or M-hist), vector by vector.

verify_trace.py already fails on any disagreement; this script shows the margins behind the decisions,
in particular for the vectors close to the threshold d = 0. It only prints to the screen.

Usage (from c3-03/):
  python tools/decision_table.py ../c3-02/results/reference_vectors.json results/pc-f0.jsonl
"""

import argparse
import json
import math
from pathlib import Path


def read_rows(path):
    rows = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line.startswith("{"):
            row = json.loads(line)
            rows[row["id"]] = row
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("reference", type=Path)
    ap.add_argument("trace", type=Path)
    args = ap.parse_args()

    refs = json.loads(args.reference.read_text(encoding="utf-8"))["vectors"]
    rows = read_rows(args.trace)
    n_valid = n_agree = n_invalid = n_rejected = 0
    print(f"{'id':<34}{'d reference':>16}{'d trace':>16}  {'reference':<10}{'trace':<10}ok")
    for ref in refs:
        row = rows.get(ref["id"], {})
        if any(not math.isfinite(x) for x in ref["x"]):
            n_invalid += 1
            ok = row.get("status") == "reject"
            n_rejected += ok
            print(f"{ref['id']:<34}{'-':>16}{'-':>16}  {'reject':<10}{row.get('status', 'missing'):<10}{'yes' if ok else 'NO'}")
            continue
        n_valid += 1
        z0, z1 = ref["lut_reference"]["logits"]
        golden = ref.get("decision_lut_reference", ref.get("decision_argmax"))
        decision = row.get("decision", "missing")
        ok = decision == golden
        n_agree += ok
        print(f"{ref['id']:<34}{z1 - z0:>16.9g}{row.get('d', float('nan')):>16.9g}  {golden:<10}{decision:<10}{'yes' if ok else 'NO'}")
    print(f"\ndecisions: {n_agree}/{n_valid} valid vectors agree; rejected: {n_rejected}/{n_invalid} non-finite vectors")


if __name__ == "__main__":
    main()
