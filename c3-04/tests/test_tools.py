"""Tests of the C3-04 tools on the committed Wokwi session and on altered copies of it.

Run from c3-04/:  python -m unittest discover -s tests -v

Every altered log is built at run time in a temporary folder from results/wokwi-timing-f0.log (or from the
C3-03 Wokwi log): nothing here is measurement data. Only the standard library is used.
"""

import csv
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

C304 = Path(__file__).resolve().parents[1]
ROOT = C304.parent
TOOLS = C304 / "tools"
RESULTS = C304 / "results"
LOG = RESULTS / "wokwi-timing-f0.log"
FREEZE = RESULTS / "freeze_c3_timing_f0.json"
BUILD = RESULTS / "build_c3_timing_f0.log"
C303_LOG = ROOT / "c3-03" / "results" / "wokwi-f0.log"


def run(script, *args, cwd=C304):
    return subprocess.run([sys.executable, str(TOOLS / script), *map(str, args)], cwd=cwd,
                          capture_output=True, text=True)


def lines_of(path):
    return path.read_text(encoding="utf-8").splitlines()


def run_block(lines, number):
    """The lines of run 1, from META to DONE, renumbered."""
    start = next(i for i, ln in enumerate(lines) if ln.startswith("C3-04 META run=1"))
    end = next(i for i, ln in enumerate(lines) if ln.startswith("C3-04 DONE run=1"))
    return [ln.replace("run=1", f"run={number}") for ln in lines[start:end + 1]]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def write_log(self, lines, name="altered.log"):
        path = self.tmp / name
        path.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8", newline="")  # CRLF, as the firmware
        return path

    def convert(self, log, *extra, freeze=FREEZE, platform="wokwi"):
        args = [log, "--platform", platform, "--out-prefix", self.tmp / "out" / "s"]
        if freeze is not None:
            args += ["--freeze", freeze]
        return run("log_to_csv.py", *args, *extra)

    def outputs(self):
        folder = self.tmp / "out"
        return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []

    def assertInvalid(self, result, *fragments):
        self.assertNotEqual(result.returncode, 0, result.stdout)
        text = result.stdout + result.stderr
        for fragment in fragments:
            self.assertIn(fragment, text)
        self.assertEqual(self.outputs(), [], "an invalid session must not write files")


class LogToCsvTest(Base):
    def altered(self, change):
        return self.write_log([change(ln) for ln in lines_of(LOG)])

    def drop(self, pattern):
        return self.write_log([ln for ln in lines_of(LOG) if not re.search(pattern, ln)])

    def test_valid_session(self):
        r = self.convert(LOG, "--build-log", BUILD)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("SESSION VALID", r.stdout)
        with open(self.tmp / "out" / "s_timing_raw.csv", newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 1400)
        self.assertEqual({r["run_role"] for r in rows}, {"reference"})
        with open(self.tmp / "out" / "s_memory.csv", newline="", encoding="utf-8") as f:
            kinds = {m["metric"]: m["measurement_kind"] for m in csv.DictReader(f)}
        self.assertEqual(kinds["ram_static_used"], "static")
        self.assertEqual(kinds["tables"], "static")
        self.assertEqual(kinds["forward_stack_net"], "simulated")

    def test_missing_samples_line(self):  # the case found by the supervisor
        r = self.convert(self.drop(r"^C3-04 SAMPLES run=1 vector=V07_"))
        self.assertInvalid(r, "SESSION INVALID", "SAMPLES: 1 of 14 vectors missing (V07_relu_like_wide)")

    def test_short_samples_line(self):
        r = self.convert(self.altered(lambda ln: re.sub(r"(t_us=\d+),\d+", r"\1", ln)
                                      if ln.startswith("C3-04 SAMPLES run=1 vector=V03_") else ln))
        self.assertInvalid(r, "SAMPLES V03_lut_samples: 99 integer samples required 100")

    def test_output_differs(self):
        r = self.convert(self.altered(lambda ln: ln.replace("same_output=100/100", "same_output=99/100")
                                      if "vector=V05_" in ln else ln))
        self.assertInvalid(r, "same_output 99/100")

    def test_duplicate_samples_line(self):
        lines = lines_of(LOG)
        i = next(i for i, ln in enumerate(lines) if ln.startswith("C3-04 SAMPLES run=1 vector=V02_"))
        r = self.convert(self.write_log(lines[:i + 1] + [lines[i]] + lines[i + 1:]))
        self.assertInvalid(r, "duplicate line: SAMPLES V02_knots_shifted")

    def test_missing_cycles_line(self):
        self.assertInvalid(self.convert(self.drop(r"^C3-04 CYCLES run=1 vector=V11_")),
                           "CYCLES: 1 of 14 vectors missing")

    def test_missing_trace_vector(self):
        self.assertInvalid(self.convert(self.drop(r'^\{"id":"V09_normal"')), "TRACE: 1 of 14 vectors missing")

    def test_non_protocol_rounds(self):
        r = self.convert(self.altered(lambda ln: ln.replace("timed_rounds=100", "timed_rounds=50")))
        self.assertInvalid(r, "PROTOCOL timed_rounds=50, approved value 100")

    def test_missing_stack_line(self):
        self.assertInvalid(self.convert(self.drop(r"^C3-04 STACK ")), "STACK line missing")

    def test_freeze_is_mandatory(self):
        r = self.convert(LOG, freeze=None)
        self.assertInvalid(r, "--freeze is mandatory")

    def test_freeze_mismatch(self):
        frozen = json.loads(FREEZE.read_text(encoding="utf-8"))
        frozen["binaries"]["firmware.elf"]["sha256"] = "0" * 64
        other = self.tmp / "other_freeze.json"
        other.write_text(json.dumps(frozen), encoding="utf-8")
        self.assertInvalid(self.convert(LOG, freeze=other), "does not match")


class RunSelectionTest(Base):
    """Run 1 is the reference: no automatic fallback; another run only with --run N and --reason."""

    def log_with_incomplete_run1(self):
        lines = lines_of(LOG)
        cut = next(i for i, ln in enumerate(lines) if ln.startswith("C3-04 TIMING BEGIN run=1"))
        return self.write_log(lines[:cut + 1] + run_block(lines, 2))

    def test_incomplete_run1_does_not_fall_back(self):
        r = self.convert(self.log_with_incomplete_run1())
        self.assertInvalid(r, "run 1 is incomplete", "does not switch to another run", "--run N --reason")

    def test_other_run_needs_reason(self):
        self.assertInvalid(self.convert(self.log_with_incomplete_run1(), "--run", "2"),
                           "run 2 is not the reference run 1")

    def test_other_run_with_reason(self):
        reason = "run 1 interrupted: monitor closed during the timing phase"
        r = self.convert(self.log_with_incomplete_run1(), "--run", "2", "--reason", reason)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(self.tmp / "out" / "s_timing_raw.csv", newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual({(x["run"], x["run_role"], x["run_reason"]) for x in rows}, {("2", "additional", reason)})
        s = run("summarize_timing.py", self.tmp / "out" / "s_timing_raw.csv", "--out", self.tmp / "sum.csv")
        self.assertEqual(s.returncode, 0, s.stdout + s.stderr)
        self.assertIn("additional_run", s.stdout)

    def test_reason_only_for_other_runs(self):
        self.assertInvalid(self.convert(LOG, "--reason", "no reason needed"), "--reason is only for runs")


class LegacyC303Test(Base):
    def test_c303_log(self):
        r = self.convert(C303_LOG, freeze=None)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("trace: 14 lines", r.stdout)

    def test_c303_missing_trace_vector(self):
        lines = [ln for ln in lines_of(C303_LOG) if '"id":"V04_sample_midpoints"' not in ln]
        self.assertInvalid(self.convert(self.write_log(lines), freeze=None), "TRACE: 1 of 14 vectors missing")

    def test_c303_without_run1(self):
        lines = lines_of(C303_LOG)
        start = next(i for i, ln in enumerate(lines) if "C3-03 TRACE BEGIN run=2" in ln)
        boot = [ln for ln in lines[:start] if "C3-03 BOOT" in ln or "C3-03 RAM" in ln or "C3-03 MODEL" in ln]
        log = self.write_log(boot + lines[start:])
        self.assertInvalid(self.convert(log, freeze=None), "run 1 not in the log")
        r = self.convert(log, "--run", "2", "--reason", "boot run not captured by the monitor", freeze=None)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class SummarizeTest(Base):
    def raw_rows(self):
        r = self.convert(LOG)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(self.tmp / "out" / "s_timing_raw.csv", newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def summarize(self, rows):
        path = self.tmp / "raw.csv"
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        return run("summarize_timing.py", path, "--out", self.tmp / "summary.csv")

    def test_valid(self):
        r = self.summarize(self.raw_rows())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("all validity checks ok", r.stdout)
        with open(self.tmp / "summary.csv", newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual({x["checks"] for x in rows}, {"ok"})
        self.assertEqual({x["notes"] for x in rows}, {"cycles_invalid"})

    def assertNoSummary(self, result, fragment):
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(fragment, result.stdout + result.stderr)
        self.assertFalse((self.tmp / "summary.csv").exists())

    def test_missing_vector(self):
        rows = [x for x in self.raw_rows() if x["vector_id"] != "V12_person_branch_1"]
        self.assertNoSummary(self.summarize(rows), "1 of 14 vectors missing (V12_person_branch_1)")

    def test_missing_sample(self):
        rows = self.raw_rows()
        del rows[250]
        self.assertNoSummary(self.summarize(rows), "99 samples")

    def test_tampered_same_output(self):
        rows = self.raw_rows()
        for x in rows:
            if x["vector_id"] == "V00_zeros":
                x["same_output_rounds"] = "98"
        self.assertNoSummary(self.summarize(rows), "same_output")


class LutCostModelTest(Base):
    """Domain counts of the cost model, on the committed sessions (physical and simulated)."""

    def test_v05_and_fit(self):
        r = run("lut_cost_model.py", "--out", self.tmp / "model.csv", "--fit-out", self.tmp / "fit.json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(self.tmp / "model.csv", newline="", encoding="utf-8") as f:
            rows = {x["vector_id"]: x for x in csv.DictReader(f)}
        v05 = rows["V05_out_of_domain"]
        self.assertEqual((v05["inputs_in_domain_l1"], v05["lut_evals_l2"], v05["lut_evals"]), ("0", "304", "448"))
        self.assertEqual(rows["V00_zeros"]["lut_evals"], "2064")
        self.assertEqual(rows["V01_knots"]["edges_w0"], "1536")
        fit = json.loads((self.tmp / "fit.json").read_text(encoding="utf-8"))
        self.assertGreater(fit["phys_us"]["r2"], 0.95)
        sens = fit["phys_us"]["sensitivity"]  # the supervisor's check: 8.49 us, R2 0.846, V05 16.66 ms
        self.assertEqual(sens["most_influential"], "V05_out_of_domain")
        self.assertAlmostEqual(sens["without"]["b"], 8.49, places=2)
        self.assertAlmostEqual(sens["without"]["r2"], 0.846, places=3)
        self.assertAlmostEqual(sens["without"]["predicted_excluded"] / 1000, 16.66, places=2)
        self.assertEqual(fit["residual_same_sign"], 14)


class ReportTablesTest(Base):
    def setUp(self):
        super().setUp()
        (self.tmp / "results").mkdir()
        for p in RESULTS.glob("wokwi-timing-f0*"):
            shutil.copy(p, self.tmp / "results")
        shutil.copy(FREEZE, self.tmp / "results")
        shutil.copy(C304 / "C3-04_rapporto.md", self.tmp / "report.md")

    def tables(self, *extra):
        return run("report_tables.py", "--report", self.tmp / "report.md", *extra, cwd=self.tmp)

    def test_simulated_only(self):
        r = self.tables()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = (self.tmp / "report.md").read_text(encoding="utf-8")
        self.assertIn("| 3. Equivalenza (`verify_trace.py`) | PASS 14/14 | — |", text)
        self.assertNotIn("| MAC |", text)  # the board MAC is not published
        self.assertEqual(self.tables("--check").returncode, 0)

    def test_check_detects_stale_tables(self):
        self.assertEqual(self.tables().returncode, 0)
        path = self.tmp / "report.md"
        path.write_text(path.read_text(encoding="utf-8").replace("PASS 14/14", "PASS 13/14", 1), encoding="utf-8",
                        newline="\n")
        r = self.tables("--check")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("out of date", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
