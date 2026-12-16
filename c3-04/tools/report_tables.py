"""Tables of the C3-04 report, generated from the session files: simulated (Wokwi) and physical (SuperMini).

Usage (from c3-04/):
  python tools/report_tables.py --report C3-04_rapporto.md           # rewrite the tables in the report
  python tools/report_tables.py --report C3-04_rapporto.md --check   # exit 1 if the tables are out of date

Each table sits in the report between <!-- tab:NAME --> and <!-- /tab:NAME -->; only those blocks are rewritten.
Session files are found by prefix (outputs of log_to_csv.py and summarize_timing.py):
  <prefix>_trace.jsonl, <prefix>_memory.csv, <prefix>_timing_raw.csv, <prefix>_summary.csv
A missing file leaves its cells as "—": the report can be built before the physical logs arrive.

Equivalence uses the checks of c3-03/verify_trace.py. Simulated and physical times stay in separate columns;
their ratio and rank correlation characterize the simulator only (protocol §5). Only the standard library is used.
"""

import argparse
import csv
import hashlib
import json
import math
import re
import statistics
import sys
from pathlib import Path

from csv_schema import DEFAULT_REFERENCE, MEASUREMENT_KIND, expected_vectors
from log_to_csv import parse_c303, parse_c304

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "c3-03"))
import verify_trace  # noqa: E402  (c3-03/verify_trace.py, the equivalence check of C3-03)

DASH = "—"
SUP = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")


# ---------------------------------------------------------------- formatting (Italian conventions)

def num(value, decimals=0):
    """12345.6 -> '12.345,6'; None or '' -> dash."""
    if value in (None, ""):
        return DASH
    value = float(value)
    text = f"{value:,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return text.replace("-", "−")


def rank_text(value):
    return DASH if value is None else (num(value) if value == int(value) else num(value, 1))


def sci(value):
    if value is None:
        return DASH
    if value == 0:
        return "0"
    mant, exp = f"{value:.2e}".split("e")
    return f"{mant.replace('.', ',')}·10{str(int(exp)).translate(SUP)}"


def table(header, rows, source):
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines) + f"\n\n_Fonte: {source}._"


# ---------------------------------------------------------------- session files

class Session:
    def __init__(self, prefix, label):
        self.prefix, self.label = prefix, label
        self.memory = self._csv("_memory.csv")
        self.summary = self._csv("_summary.csv")
        raw = self._csv("_timing_raw.csv")
        self.raw_first = raw[0] if raw else None
        path = self.path("_trace.jsonl")
        self.trace_lines = ([ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
                            if path.is_file() else None)
        # The original log, next to the CSV files: its SHA-256 must be the one the CSV files record.
        self.log_ok, self.timer, self.timing_end = None, {}, {}
        ctx = self.context
        log = self.prefix.parent / ctx["log_file"] if ctx.get("log_file") else None
        if log is not None and log.is_file():
            self.log_ok = hashlib.sha256(log.read_bytes()).hexdigest() == ctx["log_sha256"]
            run = parse_c304(log.read_text(encoding="utf-8-sig", errors="replace").splitlines()).get(int(ctx["run"]))
            if run:
                self.timer, self.timing_end = run["timer"], run["timing_end"]

    def path(self, suffix):
        return self.prefix.with_name(self.prefix.name + suffix)

    def _csv(self, suffix):
        path = self.path(suffix)
        if not path.is_file():
            return None
        with open(path, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    @property
    def present(self):
        return self.memory is not None or self.trace_lines is not None

    @property
    def context(self):
        rows = self.memory or ([self.raw_first] if self.raw_first else [])
        return rows[0] if rows else {}

    def metric(self, name):
        for r in self.memory or []:
            if r["metric"] == name:
                return int(r["value"])
        return None

    def vector(self, vid):
        for r in self.summary or []:
            if r["vector_id"] == vid:
                return r
        return None

    def name(self, suffix):
        return f"`{self.path(suffix).as_posix()}`"


def equivalence(session, refs):
    """verify_trace checks on the session trace: (passed, total, worst errors, decisions, failure)."""
    if session.trace_lines is None:
        return None
    rows = {}
    for line in session.trace_lines:
        row = json.loads(line)
        rows[row["id"]] = row
    worst = dict.fromkeys(verify_trace.WIDTHS, 0.0)
    passed, failure = 0, ""
    for ref in refs:
        try:
            if ref["id"] not in rows:
                raise ValueError(f"{ref['id']}: missing")
            verify_trace.check_vector(ref, rows[ref["id"]], worst)
            passed += 1
        except ValueError as e:
            failure = failure or str(e)
    decisions = [rows[r["id"]].get("decision") for r in refs if r["id"] in rows]
    return {"passed": passed, "total": len(refs), "worst": worst, "failure": failure,
            "person": decisions.count("person"), "no_person": decisions.count("no_person")}


def same_trace(a, b):
    if a is None or b is None:
        return DASH
    return "sì" if a == b else "no"


# ---------------------------------------------------------------- tables

def tab_oggetti(freeze_path):
    if not freeze_path.is_file():
        return table(["Oggetto", "Identità"], [[DASH, DASH]], f"`{freeze_path.as_posix()}` (assente)")
    m = json.loads(freeze_path.read_text(encoding="utf-8"))
    rows = [["Commit del congelamento", f"`{m['git'].get('commit', DASH)}`"]]
    for name, info in m.get("binaries", {}).items():
        rows.append([f"`{name}`", f"SHA-256 `{info['sha256']}`"])
    for group in ("expected_outputs", "inputs"):
        for rel, info in m.get(group, {}).items():
            rows.append([f"`{rel}`", f"SHA-256 `{info['sha256']}`"])
    proto = m.get("procedure", {}).get("c3-04/C3-04_protocollo.md")
    if proto:
        rows.append(["Protocollo al congelamento", f"SHA-256 `{proto['sha256']}`"])
    return table(["Oggetto", "Identità"], rows, f"`{freeze_path.as_posix()}`")


def tab_ambiente(sessions):
    def cell(s, key):
        return s.context.get(key) or DASH if s.present else DASH

    def run_cell(s):
        if not s.present:
            return DASH
        c = s.context
        reason = f"; motivo: {c['run_reason']}" if c.get("run_reason") else ""
        return f"{c.get('run', DASH)} ({c.get('run_role', DASH)}{reason})"

    def cycles(s):
        if not s.summary:
            return DASH
        return "no: solo µs" if "cycles_invalid" in s.summary[0].get("notes", "") else "sì"

    rows = [
        ["Tipo di misura"] + [MEASUREMENT_KIND.get(s.context.get("platform"), DASH) if s.present else DASH
                              for s in sessions],
        ["Firmware"] + [cell(s, "firmware") for s in sessions],
        ["Log"] + [f"`{s.context['log_file']}`" if s.present else DASH for s in sessions],
        ["SHA-256 del log (inizio)"] + [f"`{s.context['log_sha256'][:16]}`" if s.present else DASH for s in sessions],
        ["Run (ruolo)"] + [run_cell(s) for s in sessions],
        ["Chip, revisione"] + [f"{cell(s, 'chip')}, rev {cell(s, 'chip_rev')}" if s.present else DASH
                               for s in sessions],
        ["CPU (MHz)"] + [cell(s, "cpu_mhz") for s in sessions],
        ["Flash (modo, MHz)"] + [f"{cell(s, 'flash_mode')}, {cell(s, 'flash_mhz')}" if s.present else DASH
                                 for s in sessions],
        ["Arduino, IDF, GCC"] + [f"{cell(s, 'arduino')}, {cell(s, 'idf')}, {cell(s, 'gcc')}" if s.present else DASH
                                 for s in sessions],
        ["ELF (prefisso SHA-256)"] + [f"`{cell(s, 'elf_sha256')}`" if s.present and s.context.get("elf_sha256")
                                      else DASH for s in sessions],
        ["Contatore di cicli valido"] + [cycles(s) for s in sessions],
    ]
    return table(["", *[s.label for s in sessions]], rows,
                 ", ".join(s.name("_memory.csv") for s in sessions))


def tab_validita(sessions, eq, freeze_path, expected, release_path):
    frozen_elf, frozen_bins = "", {}
    if freeze_path.is_file():
        binaries = json.loads(freeze_path.read_text(encoding="utf-8"))["binaries"]
        frozen_elf = binaries["firmware.elf"]["sha256"]
        frozen_bins = {k: v["sha256"] for k, v in binaries.items() if k.endswith(".bin")}
    release = {}
    if release_path.is_file():
        release = json.loads(release_path.read_text(encoding="utf-8")).get("c3-04-timing-f0-r1", {})

    def c1(s):
        return "ok (log_to_csv)" if s.memory is not None else DASH

    def c3e(s):
        e = eq.get(s.label)
        return DASH if e is None else ("PASS" if e["passed"] == e["total"] else "FAIL") + f" {e['passed']}/{e['total']}"

    def c3(s):
        if not s.summary:
            return DASH
        vec = [r for r in s.summary if not r["vector_id"].startswith("ALL_")]
        good = sum(r["same_output"] == f"{r['timed_rounds']}/{r['timed_rounds']}" for r in vec)
        return f"100/100 su {good}/{len(expected)} vettori" if good == len(vec) else f"diverso su {len(vec) - good}"

    def c2(s):
        if not s.summary:
            return DASH
        vec = [r for r in s.summary if not r["vector_id"].startswith("ALL_")]
        n = {r["n"] for r in vec}
        return f"{len(vec)}/{len(expected)} vettori × {'/'.join(sorted(n))} campioni"

    def c5(s):
        if not s.summary or not s.raw_first:
            return DASH
        r0, raw = s.summary[0], s.raw_first
        return f"W={r0['warmup_rounds']}, R={r0['timed_rounds']}, {raw['order']}, {raw['window']}"

    def c6(s):
        elf = s.context.get("elf_sha256", "") if s.present else ""
        if not elf:
            return DASH
        text = "ELF: " + ("sì" if frozen_elf.startswith(elf) else "no")
        if s.context.get("platform") == "supermini" and release:
            same = all(frozen_bins.get(k) == v for k, v in release.items()) and len(release) == len(frozen_bins)
            text += f"; {len(release)} binari della release: " + ("sì" if same else "no")
        return text

    def c0(s):
        if not s.present:
            return DASH
        return {None: "log assente", True: "sì", False: "no: SHA-256 diverso"}[s.log_ok]

    rows = [
        ["Log originale accanto ai CSV, stesso SHA-256"] + [c0(s) for s in sessions],
        ["1. CRC delle tabelle, nessun ABORT"] + [c1(s) for s in sessions],
        ["2. Completezza"] + [c2(s) for s in sessions],
        ["3. Equivalenza (`verify_trace.py`)"] + [c3e(s) for s in sessions],
        ["4. `same_output`"] + [c3(s) for s in sessions],
        ["5. Parametri approvati"] + [c5(s) for s in sessions],
        ["6. ELF e binari = manifesto"] + [c6(s) for s in sessions],
    ]
    return table(["Criterio (protocollo §9)", *[s.label for s in sessions]], rows,
                 "file di sessione e manifesto; una sessione non valida non produce CSV")


def tab_equivalenza(sessions, eq, reference_trace_label):
    first = sessions[0]

    def worst(s, stage):
        e = eq.get(s.label)
        return DASH if e is None else sci(e["worst"][stage])

    rows = [["Esito"] + [DASH if eq.get(s.label) is None else
                         ("PASS" if eq[s.label]["passed"] == eq[s.label]["total"] else "FAIL")
                         + f" {eq[s.label]['passed']}/{eq[s.label]['total']}" for s in sessions]]
    for stage in verify_trace.WIDTHS:
        rows.append([f"Errore normalizzato massimo, {stage}"] + [worst(s, stage) for s in sessions])
    rows.append(["Decisioni person / no_person"] + [DASH if eq.get(s.label) is None else
                                                     f"{eq[s.label]['person']} / {eq[s.label]['no_person']}"
                                                     for s in sessions])
    rows.append([f"Traccia identica, carattere per carattere, a {reference_trace_label}"]
                + [DASH if s is first else same_trace(first.trace_lines, s.trace_lines) for s in sessions])
    return table(["", *[s.label for s in sessions]], rows,
                 f"tracce `_trace.jsonl`; errore = |y − ref| / max(1, |ref|), tolleranza {sci(verify_trace.TOL)}")


def tab_tempi_fisici(phys, expected):
    rows = []
    for vid, _ in expected + [("ALL_OK", "ok")]:
        r = phys.vector(vid)
        if r is None:
            rows.append([f"`{vid}`"] + [DASH] * 10)
            continue
        spread = int(float(r["t_us_max"])) - int(float(r["t_us_min"]))
        rows.append([f"`{vid}`", r["n"], num(r["t_us_min"]), num(r["t_us_median"], 1), num(r["t_us_p95"], 1),
                     num(r["t_us_max"]), num(spread), num(r["t_us_iqr"], 1), num(r["t_us_cv_pct"], 3),
                     num(r["cycles_median"]), num(r["cycles_per_us_median"], 3)])
    text = table(["Vettore", "n", "min", "mediana", "p95", "max", "max − min", "IQR", "CV %",
                  "cicli (mediana)", "cicli/µs"], rows,
                 f"{phys.name('_summary.csv')}; tempi in µs (`esp_timer`), cicli da `mpccr`; tutti i vettori "
                 f"nello stato `ok`")
    vec = [phys.vector(v) for v, _ in expected if phys.vector(v)]
    if vec:
        worst = max(vec, key=lambda r: float(r["t_us_median"]))
        peak = max(vec, key=lambda r: int(r["t_us_max"]))
        text += (f"\n\nCaso peggiore per mediana: `{worst['vector_id']}`, {num(worst['t_us_median'], 1)} µs. "
                 f"Massimo assoluto: {num(peak['t_us_max'])} µs (`{peak['vector_id']}`).")
    return text


def ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    result = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            result[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return result


def spearman(a, b):
    ra, rb = ranks(a), ranks(b)
    ma, mb = statistics.fmean(ra), statistics.fmean(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return cov / den if den else None


def tab_tempi_confronto(sim, phys, expected):
    ids = [v for v, _ in expected]
    sim_med = {v: float(sim.vector(v)["t_us_median"]) for v in ids if sim.vector(v)}
    phys_med = {v: float(phys.vector(v)["t_us_median"]) for v in ids if phys.vector(v)}
    both = [v for v in ids if v in sim_med and v in phys_med]
    sim_rank = dict(zip(sim_med, ranks(list(sim_med.values())))) if sim_med else {}
    phys_rank = dict(zip(phys_med, ranks(list(phys_med.values())))) if phys_med else {}
    rows = []
    for v in ids:
        ratio = sim_med[v] / phys_med[v] if v in both and phys_med[v] else None
        rows.append([f"`{v}`", num(phys_med.get(v), 1), num(sim_med.get(v), 1),
                     num(ratio, 2) if ratio is not None else DASH,
                     rank_text(phys_rank.get(v)), rank_text(sim_rank.get(v))])
    text = table(["Vettore", "SuperMini, mediana (µs, fisico)", "Wokwi, mediana (µs, simulato)",
                  "Wokwi / SuperMini", "Rango SuperMini", "Rango Wokwi"], rows,
                 f"{phys.name('_summary.csv')}, {sim.name('_summary.csv')}; rango 1 = più veloce")
    if len(both) >= 3:
        ratios = [sim_med[v] / phys_med[v] for v in both]
        rho = spearman([phys_med[v] for v in both], [sim_med[v] for v in both])
        text += (f"\n\nRapporto Wokwi / SuperMini da {num(min(ratios), 2)} a {num(max(ratios), 2)}; correlazione "
                 f"di rango di Spearman tra i due ordinamenti ρ = {num(rho, 3)} su {len(both)} vettori. "
                 f"Caratterizzano il simulatore, non le prestazioni del chip.")
    return text


def tab_timer(sessions):
    def t(s, key):
        return s.timer.get(key, DASH) if s.timer else DASH

    rows = [
        ["Overhead di `esp_timer`, minimo / mediana (µs)"]
        + [f"{t(s, 'us_overhead_min')} / {t(s, 'us_overhead_median')}" if s.timer else DASH for s in sessions],
        ["Overhead del contatore di cicli, minimo / mediana (cicli)"]
        + [f"{t(s, 'cycles_overhead_min')} / {t(s, 'cycles_overhead_median')}" if s.timer else DASH for s in sessions],
        ["Cicli per µs su 20 ms (valido se 160 ± 1%)"]
        + [num(t(s, "cycles_per_us"), 3) if s.timer else DASH for s in sessions],
        ["Contatore di cicli valido"] + [{"1": "sì", "0": "no"}.get(t(s, "cycles_valid"), DASH) for s in sessions],
        ["Durata della fase di misura, `elapsed_ms` (ms)"]
        + [num(s.timing_end.get("elapsed_ms")) if s.timing_end else DASH for s in sessions],
    ]
    return table(["", *[s.label for s in sessions]], rows,
                 "righe TIMER e TIMING END dei log originali; l'overhead non è sottratto dai campioni")


def tab_costo_lut(cost_csv):
    if not cost_csv.is_file():
        return table(["Vettore", "Ingressi nel dominio"], [[DASH, DASH]], f"`{cost_csv.as_posix()}` (assente)")
    with open(cost_csv, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out = []
    for r in rows:
        dom = " / ".join(r[f"inputs_in_domain_l{n}"] for n in range(1, 5))
        evals = " + ".join(r[f"lut_evals_l{n}"] for n in range(1, 5)) + f" = {num(r['lut_evals'])}"
        out.append([f"`{r['vector_id']}`", dom, evals, num(float(r["phys_t_us_median"]) / 1000, 3),
                    num(float(r["phys_fit_us"]) / 1000, 3), num(r["phys_residual_us"]),
                    num(float(r["sim_t_us_median"]) / 1000, 1), num(r["sim_residual_us"])])
    return table(["Vettore", "Ingressi nel dominio, L1 / L2 / L3 / L4", "Valutazioni LUT, L1 + L2 + L3 + L4",
                  "SuperMini, mediana (ms)", "SuperMini, retta (ms)", "Residuo (µs)", "Wokwi, mediana (ms, simulato)",
                  "Residuo Wokwi (µs)"], out,
                 f"`{cost_csv.as_posix()}` (`tools/lut_cost_model.py`); ingressi di L1 dal file di riferimento, "
                 f"di L2–L4 dalla traccia (h1, h2, h3); dominio di ogni strato [−2,2; 2,2] in float32")


def tab_costo_lut_fit(fit_json):
    if not fit_json.is_file():
        return table(["", "SuperMini (fisico)", "Wokwi (simulato)"], [[DASH, DASH, DASH]],
                     f"`{fit_json.as_posix()}` (assente)")
    f = json.loads(fit_json.read_text(encoding="utf-8"))
    p, s, c = f["phys_us"], f["sim_us"], f.get("phys_cycles", {})
    full = f["lut_evals_max"]
    rows = [
        ["Parte costante a (ms)", num(p["a"] / 1000, 3), num(s["a"] / 1000, 3), num(s["a"] / p["a"], 2)],
        ["Costo per valutazione LUT b (µs)", num(p["b"], 3), num(s["b"], 3), num(s["b"] / p["b"], 2)],
        ["Costo per valutazione LUT b (cicli)", num(c.get("b"), 0) if c else DASH, DASH, DASH],
        ["R²", num(p["r2"], 4), num(s["r2"], 4), DASH],
        ["Residuo massimo (µs)", num(p["max_abs_residual"]), num(s["max_abs_residual"]), DASH],
        ["Errore leave-one-out, RMSE (µs)", num(p["loo_rmse"]), num(s["loo_rmse"]), DASH],
        [f"Quota delle LUT a {num(full)} valutazioni", num(100 * p["lut_share_at_max_evals"], 1) + " %",
         num(100 * s["lut_share_at_max_evals"], 1) + " %", DASH],
    ]
    if "sensitivity" in p and "sensitivity" in s:
        sp, ss = p["sensitivity"], s["sensitivity"]
        wp, ws = sp["without"], ss["without"]
        vid = sp["most_influential"]
        short = vid.split("_", 1)[0]
        rows += [
            [f"Senza `{short}` ({wp['n']} vettori): costo b (µs)", num(wp["b"], 3), num(ws["b"], 3),
             num(ws["b"] / wp["b"], 2)],
            [f"Senza `{short}`: R²", num(wp["r2"], 4), num(ws["r2"], 4), DASH],
            [f"Senza `{short}`: quota delle LUT a {num(full)} valutazioni",
             num(100 * wp["lut_share_at_max_evals"], 1) + " %", num(100 * ws["lut_share_at_max_evals"], 1) + " %",
             DASH],
            [f"Senza `{short}`: `{short}` estrapolato / misurato (ms)",
             f"{num(wp['predicted_excluded'] / 1000, 2)} / {num(wp['measured_excluded'] / 1000, 3)}",
             f"{num(ws['predicted_excluded'] / 1000, 1)} / {num(ws['measured_excluded'] / 1000, 1)}", DASH],
            ["Costo b togliendo uno qualsiasi degli altri vettori (µs)",
             "–".join(num(v, 3) for v in sp["slope_range_without_one_other"]),
             "–".join(num(v, 3) for v in ss["slope_range_without_one_other"]), DASH],
        ]
    text = table(["Retta t = a + b · N_LUT sulle mediane dei 14 vettori", "SuperMini (fisico)", "Wokwi (simulato)",
                  "Wokwi / SuperMini"], rows, f"`{fit_json.as_posix()}` (`tools/lut_cost_model.py`)")
    same = f.get("residual_same_sign")
    return text + (f"\n\nResidui delle due sessioni: correlazione di Pearson "
                   f"{num(f['residual_correlation_phys_sim'], 3)}"
                   + (f"; stesso segno in {same} vettori su {p['n']}" if same is not None else "") + ".")


MEMORY_ROWS = [
    ("flash_app_used", "Immagine dell'applicazione in flash", "build"),
    ("flash_app_partition", "Partizione app0", "build"),
    ("tables", "Tabelle del modello (flash, const)", "firmware"),
    ("ram_static_used", "RAM statica (.data + .bss)", "build"),
    ("buffer_engine_input", "Buffer del motore: ingresso", "sizeof"),
    ("buffer_engine_trace", "Buffer del motore: attivazioni e uscita", "sizeof"),
    ("buffer_test_json", "Banco di prova: riga JSON", "sizeof"),
    ("buffer_test_expected", "Banco di prova: uscite attese", "sizeof"),
    ("buffer_test_samples", "Banco di prova: campioni", "sizeof"),
    ("loop_stack_size", "Stack del task loop (dimensione)", "firmware"),
    ("loop_stack_used_max", "Stack del task loop, massimo usato (stampa compresa)", "runtime"),
    ("probe_baseline_used", "Task sonda senza forward(): stack usato", "runtime"),
    ("probe_forward_used", "Task sonda con forward(): stack usato", "runtime"),
    ("forward_stack_net", "Stack netto di forward()", "derivata"),
    ("heap_size", "Heap: dimensione", "runtime"),
    ("heap_free_min", "Heap: minimo libero dall'avvio", "runtime"),
    ("heap_used_peak", "Heap: picco usato (stack dei task compresi)", "derivata"),
    ("ram_data_peak_estimate", "Stima del picco di RAM dati", "derivata"),
]
STATIC_METRICS = {"flash_app_used", "flash_app_partition", "tables", "ram_static_used", "buffer_engine_input",
                  "buffer_engine_trace", "buffer_test_json", "buffer_test_expected", "buffer_test_samples",
                  "loop_stack_size"}


def tab_memoria(sim, phys):
    rows = []
    for metric, label, source in MEMORY_ROWS:
        a, b = sim.metric(metric), phys.metric(metric)
        if metric in STATIC_METRICS:
            value = b if b is not None else a
            flag = " (≠ tra i log)" if a is not None and b is not None and a != b else ""
            rows.append([label, source, num(value) + flag, DASH, DASH, DASH])
        else:
            diff = num(b - a) if a is not None and b is not None else DASH
            rows.append([label, source, DASH, num(a), num(b), diff])
    return table(["Grandezza (B)", "Fonte", "Binario (statico)", "Wokwi (simulato)", "SuperMini (fisico)",
                  "Fisico − simulato"], rows, f"{sim.name('_memory.csv')}, {phys.name('_memory.csv')}")


def tab_ripartizione(sim, phys):
    def m(name):
        value = phys.metric(name)
        return value if value is not None else sim.metric(name)

    engine = sum(v for v in (m("buffer_engine_input"), m("buffer_engine_trace")) if v is not None)
    test = sum(v for v in (m("buffer_test_json"), m("buffer_test_expected"), m("buffer_test_samples"))
               if v is not None)
    static, flash, tables = m("ram_static_used"), m("flash_app_used"), m("tables")

    def pair(name):
        return f"{num(sim.metric(name))} / {num(phys.metric(name))}"

    rows = [
        ["Motore: tabelle e buffer", num(tables), num(engine), f"forward(): {pair('forward_stack_net')}",
         "nessuna allocazione"],
        ["Banco di prova (solo firmware di misura)", DASH, num(test), DASH, DASH],
        ["Resto del firmware: codice (motore compreso), framework, dati",
         num(flash - tables) if flash is not None and tables is not None else DASH,
         num(static - engine - test) if static is not None else DASH,
         f"loop: {pair('loop_stack_used_max')}", f"picco: {pair('heap_used_peak')}"],
        ["Totale", num(flash), num(static), DASH, DASH],
    ]
    return table(["Parte", "Flash (B)", "RAM statica (B)", "Stack (B), Wokwi / SuperMini",
                  "Heap (B), Wokwi / SuperMini"], rows,
                 "stesse fonti della tabella precedente; stack e heap a runtime, il resto dal binario")


def tab_f0(f0, phys, refs, c303_wokwi_log):
    sim_mem, sim_trace = {}, None
    if c303_wokwi_log.is_file():
        runs = parse_c303(c303_wokwi_log.read_text(encoding="utf-8-sig", errors="replace").splitlines())
        if 1 in runs:
            sim_mem, sim_trace = runs[1]["mem"], runs[1]["trace"]
    e = equivalence(f0, refs)
    e_sim = equivalence(type("Trace", (), {"trace_lines": sim_trace})(), refs) if sim_trace else None

    def val(metric, key):
        return num(f0.metric(metric)), num(sim_mem.get(key))

    rows = [
        ["Log, run (ruolo)", f"`{f0.context['log_file']}`, run {f0.context.get('run')} "
                             f"({f0.context.get('run_role')})" if f0.present else DASH, "`c3-03/results/wokwi-f0.log`, run 1"],
        ["Equivalenza (`verify_trace.py`)", DASH if e is None else
         ("PASS" if e["passed"] == e["total"] else "FAIL") + f" {e['passed']}/{e['total']}",
         DASH if e_sim is None else ("PASS" if e_sim["passed"] == e_sim["total"] else "FAIL")
         + f" {e_sim['passed']}/{e_sim['total']}"],
        ["Errore normalizzato massimo (h1, h2, h3, logits)"]
        + [DASH if x is None else ", ".join(sci(x["worst"][k]) for k in verify_trace.WIDTHS) for x in (e, e_sim)],
        ["Traccia identica a quella della sessione C3-04 sulla SuperMini", same_trace(f0.trace_lines, phys.trace_lines),
         DASH],
        ["Traccia identica a quella Wokwi di C3-03", same_trace(f0.trace_lines, sim_trace), DASH],
        ["Stack del task loop, massimo usato (B)", *val("loop_stack_used_max", "loop_stack_used_max_B")],
        ["Heap: dimensione (B)", *val("heap_size", "heap_size_B")],
        ["Heap: picco usato (B)", *val("heap_used_peak", "heap_used_peak_B")],
    ]
    return table(["", "SuperMini (fisico), release `c3-03-f0`", "Wokwi (simulato), C3-03"], rows,
                 f"{f0.name('_memory.csv')}, {f0.name('_trace.jsonl')}, `c3-03/results/wokwi-f0.log`")


# ---------------------------------------------------------------- report update

BLOCK = re.compile(r"(<!-- tab:(\w+) -->\n)(.*?)(<!-- /tab:\2 -->)", re.S)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--report", type=Path, default=Path("C3-04_rapporto.md"))
    ap.add_argument("--sim", type=Path, default=Path("results/wokwi-timing-f0"))
    ap.add_argument("--phys", type=Path, default=Path("results/supermini-timing-f0"))
    ap.add_argument("--f0", type=Path, default=Path("results/supermini-f0"))
    ap.add_argument("--freeze", type=Path, default=Path("results/freeze_c3_timing_f0.json"))
    ap.add_argument("--release", type=Path, default=Path("results/supermini-release.json"),
                    help="SHA-256 of the release files written to the board (from the supervisor)")
    ap.add_argument("--cost", type=Path, default=Path("results/lut_cost"),
                    help="prefix of the outputs of lut_cost_model.py (_model.csv, _fit.json)")
    ap.add_argument("--reference", type=Path, default=DEFAULT_REFERENCE)
    ap.add_argument("--check", action="store_true", help="exit 1 if the report tables are not up to date")
    args = ap.parse_args()

    refs = json.loads(args.reference.read_text(encoding="utf-8"))["vectors"]
    expected = expected_vectors(args.reference)
    sim = Session(args.sim, "Wokwi (simulato)")
    phys = Session(args.phys, "SuperMini (fisico)")
    f0 = Session(args.f0, "SuperMini F0")
    sessions = [sim, phys]
    eq = {s.label: equivalence(s, refs) for s in sessions}

    tables = {
        "oggetti": tab_oggetti(args.freeze),
        "ambiente": tab_ambiente(sessions),
        "validita": tab_validita(sessions, eq, args.freeze, expected, args.release),
        "equivalenza": tab_equivalenza(sessions, eq, "Wokwi"),
        "tempi_fisici": tab_tempi_fisici(phys, expected),
        "tempi_confronto": tab_tempi_confronto(sim, phys, expected),
        "timer": tab_timer(sessions),
        "costo_lut": tab_costo_lut(args.cost.with_name(args.cost.name + "_model.csv")),
        "costo_lut_fit": tab_costo_lut_fit(args.cost.with_name(args.cost.name + "_fit.json")),
        "memoria": tab_memoria(sim, phys),
        "ripartizione": tab_ripartizione(sim, phys),
        "f0": tab_f0(f0, phys, refs, ROOT / "c3-03" / "results" / "wokwi-f0.log"),
    }

    text = args.report.read_text(encoding="utf-8")
    found = {m.group(2) for m in BLOCK.finditer(text)}
    if found != set(tables):
        sys.exit(f"FAIL: table blocks in {args.report.name}: missing {sorted(set(tables) - found)}, "
                 f"unknown {sorted(found - set(tables))}")
    new = BLOCK.sub(lambda m: m.group(1) + tables[m.group(2)] + "\n" + m.group(4), text)
    status = {s.label: "present" if s.present else "missing" for s in (sim, phys, f0)}
    if args.check:
        if new != text:
            sys.exit(f"FAIL: tables in {args.report.name} are out of date; run without --check")
        print(f"{args.report.name}: {len(tables)} tables up to date ({status})")
        return
    if new != text:
        args.report.write_text(new, encoding="utf-8", newline="\n")
    print(f"{args.report.name}: {len(tables)} tables {'rewritten' if new != text else 'unchanged'} ({status})")


if __name__ == "__main__":
    main()
