"""Column schema of the C3-04 CSV files, shared by log_to_csv.py and summarize_timing.py.

Run it to rewrite the header-only templates in c3-04/templates/:
  python tools/csv_schema.py templates
"""

import csv
import sys
from pathlib import Path

# Platform given on the command line -> kind of measurement. Never pooled across kinds.
MEASUREMENT_KIND = {"wokwi": "simulated", "supermini": "physical"}

# Context repeated on every row, so that each CSV file is self-contained.
CONTEXT = [
    "platform", "measurement_kind", "log_file", "log_sha256", "run", "firmware", "elf_sha256", "model_id",
    "chip", "chip_rev", "mac", "cpu_mhz", "flash_mode", "flash_mhz", "arduino", "idf", "gcc",
]

# One row per timed sample.
TIMING_RAW = CONTEXT + [
    "warmup_rounds", "timed_rounds", "order", "window", "vector_id", "status", "round",
    "t_us", "cycles", "cycles_valid", "same_output_rounds",
]

# One row per memory figure.
MEMORY = CONTEXT + ["metric", "value", "unit", "source", "note"]

# One row per platform, build, model and vector, plus pooled rows (ALL_OK, ALL_REJECT).
TIMING_SUMMARY = [
    "platform", "measurement_kind", "firmware", "elf_sha256", "model_id", "run", "cpu_mhz",
    "warmup_rounds", "timed_rounds", "vector_id", "status", "n",
    "t_us_min", "t_us_p05", "t_us_p25", "t_us_median", "t_us_mean", "t_us_p75", "t_us_p95", "t_us_max",
    "t_us_iqr", "t_us_stdev", "t_us_cv_pct", "cycles_median", "cycles_per_us_median", "same_output", "checks",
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
