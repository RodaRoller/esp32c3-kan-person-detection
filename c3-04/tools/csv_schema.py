"""Column schema of the C3-04 CSV files and the approved protocol parameters, shared by the C3-04 tools.

Run it to rewrite the header-only templates in c3-04/templates/:
  python tools/csv_schema.py templates
"""

import csv
import json
import math
import sys
from pathlib import Path

# Platform given on the command line -> kind of measurement. Never pooled across kinds.
MEASUREMENT_KIND = {"wokwi": "simulated", "supermini": "physical"}
# Memory figures that are properties of the binary (build log, sizeof, constants): identical on every platform.
STATIC_KIND = "static"

# Parameters approved for C3-04 (protocol §3.4, §3.6): a session with other values is not valid.
PROTOCOL = {"warmup_rounds": 10, "timed_rounds": 100, "order": "round_robin", "pause_ticks": 1,
            "window": "head::forward"}
REFERENCE_RUN = 1

# Frozen expected outputs (protocol §6): they define which vectors a session must contain.
DEFAULT_REFERENCE = Path(__file__).resolve().parents[2] / "c3-02" / "results" / "reference_vectors.json"


def expected_vectors(path):
    """[(id, expected status)] in the order of the reference file: "reject" for non-finite inputs, else "ok"."""
    refs = json.loads(Path(path).read_text(encoding="utf-8"))["vectors"]
    ids = [r["id"] for r in refs]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError(f"{path}: no vectors or duplicate ids")
    return [(r["id"], "ok" if all(math.isfinite(x) for x in r["x"]) else "reject") for r in refs]


# Context repeated on every row, so that each CSV file is self-contained.
# run_role: "reference" for run 1; "additional" for a later run, used only with a stated run_reason.
CONTEXT = [
    "platform", "measurement_kind", "log_file", "log_sha256", "run", "run_role", "run_reason", "firmware",
    "elf_sha256", "model_id", "chip", "chip_rev", "mac", "cpu_mhz", "flash_mode", "flash_mhz", "arduino", "idf",
    "gcc",
]

# One row per timed sample.
TIMING_RAW = CONTEXT + [
    "warmup_rounds", "timed_rounds", "order", "window", "vector_id", "status", "round",
    "t_us", "cycles", "cycles_valid", "same_output_rounds",
]

# One row per memory figure.
MEMORY = CONTEXT + ["metric", "value", "unit", "source", "note"]

# One row per session (platform, build, model, log, run) and vector, plus pooled rows (ALL_OK, ALL_REJECT).
# checks: validity problems (a session with any of them is not valid); notes: declared limits, e.g. cycles_invalid.
TIMING_SUMMARY = [
    "platform", "measurement_kind", "firmware", "elf_sha256", "model_id", "log_sha256", "run", "run_role", "cpu_mhz",
    "warmup_rounds", "timed_rounds", "vector_id", "status", "n",
    "t_us_min", "t_us_p05", "t_us_p25", "t_us_median", "t_us_mean", "t_us_p75", "t_us_p95", "t_us_max",
    "t_us_iqr", "t_us_stdev", "t_us_cv_pct", "cycles_median", "cycles_per_us_median", "same_output", "checks",
    "notes",
]

TEMPLATES = {"timing_raw.csv": TIMING_RAW, "memory.csv": MEMORY, "timing_summary.csv": TIMING_SUMMARY}


def write_templates(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, columns in TEMPLATES.items():
        with open(folder / name, "w", newline="", encoding="utf-8") as f:
            csv.writer(f, lineterminator="\n").writerow(columns)
        print(f"{folder / name}: {len(columns)} columns")


if __name__ == "__main__":
    write_templates(Path(sys.argv[1] if len(sys.argv) > 1 else "templates"))
