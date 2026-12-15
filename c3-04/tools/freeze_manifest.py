"""Freeze a C3-04 measurement: SHA-256 of configuration, firmware sources, inputs, expected outputs,
procedure and binaries, with the git commit they come from.

Usage (from c3-04/, after `pio run`):
  python tools/freeze_manifest.py --env c3_timing --out results/freeze_c3_timing_f0.json

The ELF SHA-256 recorded here is the one the firmware prints in its META line (esptool writes it into the
image), so a serial log can be tied to this manifest, and through it to a commit. Only the standard library is used.
"""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # repository root

GROUPS = {
    "configuration": ["c3-04/platformio.ini", "c3-04/wokwi.toml", "c3-04/diagram.json"],
    "firmware_sources": ["c3-04/src/main.cpp", "c3-03/lib/kan_head/kan_engine.h", "c3-03/lib/kan_head/kan_head.h",
                         "c3-03/lib/kan_head/kan_head.cpp", "c3-03/lib/kan_head/kan_trace.h",
                         "c3-03/lib/kan_head/kan_trace.cpp"],
    "tables": ["c3-03/lib/kan_data_f0/kan_tables.h", "c3-03/lib/kan_data_f0/kan_tables.cpp",
               "c3-02/results/lut/layer0.npz", "c3-02/results/lut/layer1.npz", "c3-02/results/lut/layer2.npz",
               "c3-02/results/lut/layer3.npz"],
    "inputs": ["c3-03/lib/kan_data_f0/kan_vectors.h", "c3-03/lib/kan_data_f0/kan_vectors.cpp"],
    "expected_outputs": ["c3-02/results/reference_vectors.json"],
    "procedure": ["c3-04/C3-04_protocollo.md", "c3-04/tools/csv_schema.py", "c3-04/tools/log_to_csv.py",
                  "c3-04/tools/summarize_timing.py", "c3-04/tools/report_tables.py", "c3-04/tools/lut_cost_model.py",
                  "c3-04/tools/make_figures.py", "c3-04/tools/freeze_manifest.py",
                  "c3-04/tests/test_tools.py", "c3-03/verify_trace.py"],
}
BINARIES = ["firmware.elf", "firmware.bin", "bootloader.bin", "partitions.bin"]
BOOT_APP0 = Path.home() / ".platformio/packages/framework-arduinoespressif32/tools/partitions/boot_app0.bin"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True).stdout.strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--env", default="c3_timing", help="PlatformIO environment of the build")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    manifest = {"git": {}, "binaries": {}}
    missing = []
    for group, files in GROUPS.items():
        manifest[group] = {}
        for rel in files:
            path = ROOT / rel
            if path.is_file():
                manifest[group][rel] = {"sha256": sha256(path), "bytes": path.stat().st_size}
            else:
                missing.append(rel)
    build = ROOT / "c3-04" / ".pio" / "build" / args.env
    for name in BINARIES:
        path = build / name
        if path.is_file():
            manifest["binaries"][name] = {"sha256": sha256(path), "bytes": path.stat().st_size, "env": args.env}
        else:
            missing.append(f"c3-04/.pio/build/{args.env}/{name}")
    if BOOT_APP0.is_file():
        manifest["binaries"]["boot_app0.bin"] = {"sha256": sha256(BOOT_APP0), "bytes": BOOT_APP0.stat().st_size,
                                                 "source": "framework-arduinoespressif32/tools/partitions"}
    tracked = [rel for files in GROUPS.values() for rel in files]
    manifest["git"] = {"commit": git("rev-parse", "HEAD"),
                       "modified_or_untracked": git("status", "--porcelain", "--", *tracked).splitlines()}
    if missing:
        sys.exit("FAIL: missing files (run pio run first):\n  " + "\n  ".join(missing))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    n_files = sum(len(v) for k, v in manifest.items() if k != "git")
    print(f"{n_files} files hashed -> {args.out}")
    print(f"commit {manifest['git']['commit'][:12]}; firmware.elf SHA-256 {manifest['binaries']['firmware.elf']['sha256']}")
    if manifest["git"]["modified_or_untracked"]:
        print("WARNING: sources not committed, the manifest does not match the commit:")
        for line in manifest["git"]["modified_or_untracked"]:
            print("  " + line)


if __name__ == "__main__":
    main()
