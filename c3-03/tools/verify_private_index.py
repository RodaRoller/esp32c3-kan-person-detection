"""Check a private reference file against the index stored in a git tag (default: c3-02-r2).

The index is read with `git show <tag>:<path>`, so the check uses exactly what the tag records,
not a copy in the working tree. Only the standard library is needed.

Usage (from c3-03/):
  python tools/verify_private_index.py --file ../private/c3-02/reference_vectors_mhist.json
"""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

DEFAULT_TAG = "c3-02-r2"
DEFAULT_INDEX = "c3-02/results/checkpoint/reference_vectors_mhist_index.json"


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True).stdout


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--file", type=Path, required=True, help="private reference file to check")
    ap.add_argument("--tag", default=DEFAULT_TAG)
    ap.add_argument("--index", default=DEFAULT_INDEX, help="path of the index inside the tag, from the repo root")
    args = ap.parse_args()

    commit = git("rev-parse", f"{args.tag}^{{commit}}").decode().strip()
    index = json.loads(git("show", f"{args.tag}:{args.index}").decode("utf-8"))
    data = args.file.read_bytes()
    actual = hashlib.sha256(data).hexdigest()
    reference = json.loads(data.decode("utf-8"))

    expected = index["private_file_sha256"]
    index_ids = [v["id"] for v in index["vectors"]]
    file_ids = [v["id"] for v in reference["vectors"]]
    checks = {
        "SHA-256": actual == expected,
        "model_id": reference.get("model_id") == index.get("model_id"),
        "ids": file_ids == index_ids,
    }

    print(f"tag      {args.tag} -> commit {commit}")
    print(f"index    {args.tag}:{args.index}")
    print(f"file     {args.file.as_posix()} ({len(data)} B)")
    print(f"SHA-256  file  {actual}")
    print(f"SHA-256  index {expected}  {'match' if checks['SHA-256'] else 'DIFFERENT'}")
    print(f"model_id file {reference.get('model_id')!r}, index {index.get('model_id')!r}  "
          f"{'match' if checks['model_id'] else 'DIFFERENT'}")
    matched = sum(a == b for a, b in zip(file_ids, index_ids))
    print(f"ids      {matched}/{len(index_ids)} match in the same order"
          + ("" if checks["ids"] else f" (file has {len(file_ids)} ids)"))
    for k in range(0, len(index_ids), 4):
        print("         " + ", ".join(index_ids[k:k + 4]))
    ok = all(checks.values())
    print("RESULT   " + ("PASS" if ok else "FAIL: " + ", ".join(k for k, v in checks.items() if not v)))
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as exc:
        sys.exit(f"FAIL: git {' '.join(exc.cmd[1:])}: {exc.stderr.decode(errors='replace').strip()}")
    except (OSError, KeyError, ValueError) as exc:
        sys.exit(f"FAIL: {exc}")
