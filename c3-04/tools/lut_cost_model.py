"""LUT evaluations per inference and their cost: why the latency of the F0 head depends on the input.

Usage (from c3-04/):
  python tools/lut_cost_model.py

For every reference vector it counts, layer by layer, the inputs inside the spline domain [t_0, t_K] of that
layer, with the same float32 test as kan::locate(). An input inside the domain costs OUT LUT evaluations, one per
outgoing edge: two FP16 metadata values and two 8-bit samples read from flash, dequantized and interpolated. An
input outside skips them: its spline term is zero and only the SiLU branch remains (kan_engine.h,
layer_forward). Layer 1 inputs come from the reference file; the inputs of layers 2-4 are the activations h1, h2,
h3 of the session trace, which is identical on every platform.

For each session it fits, over the 14 vectors, median time = a + b * N_lut by least squares, and reports a, b,
R², the residuals, the leave-one-out error and the correlation between the residuals of the two sessions. It
also checks how much the slope depends on single vectors: it refits without each one and reports the fit
without the most influential vector (V05, the only one far from N = 2,064), with its extrapolated time. The
fit is descriptive: it shows how much of the time follows the number of LUT evaluations, not why each residual
occurs. Only the standard library is used.

Outputs:
  results/lut_cost_model.csv   one row per vector: inputs in domain and LUT evaluations per layer, times, fits
  results/lut_cost_fit.json    coefficients and quality of the fits
"""

import argparse
import csv
import json
import re
import statistics
import struct
import sys
from bisect import bisect_right
from pathlib import Path

from csv_schema import DEFAULT_REFERENCE, expected_vectors

ROOT = Path(__file__).resolve().parents[2]
TABLES = ROOT / "c3-03" / "lib" / "kan_data_f0" / "kan_tables.cpp"
SIZES = [(64, 24), (24, 16), (16, 8), (8, 2)]  # (IN, OUT) of the four layers
INPUTS = ["x", "h1", "h2", "h3"]               # input of each layer: reference x, then the trace activations
K, L = 11, 16
MHZ = 160


def f32(value):
    """Round to float32, as the firmware stores the value."""
    return struct.unpack("<f", struct.pack("<f", value))[0]


def read_knots(path):
    text = path.read_text(encoding="utf-8")
    knots = []
    for layer in range(len(SIZES)):
        m = re.search(rf"L{layer}_KNOTS\[K \+ 1\] = \{{(.*?)\}};", text, re.S)
        if m is None:
            sys.exit(f"FAIL: L{layer}_KNOTS not found in {path}")
        values = [f32(float(v.rstrip("f"))) for v in re.findall(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?f?", m.group(1))]
        if len(values) != K + 1 or values != sorted(values):
            sys.exit(f"FAIL: L{layer}_KNOTS: {len(values)} values, {K + 1} increasing values required")
        knots.append(values)
    return knots


def interp_weight(knots, x):
    """w of kan::locate(), in float32: weight of the second LUT sample."""
    xc = min(max(x, knots[0]), knots[K])
    k = min(max(bisect_right(knots, xc) - 1, 0), K - 1)
    denom = max(f32(knots[k + 1] - knots[k]), f32(1e-12))
    u = min(max(f32(f32(xc - knots[k]) / denom), 0.0), 1.0)
    pos = f32(u * (L - 1))
    return f32(pos - min(int(pos), L - 1))


def count(knots, inputs):
    """Per layer: inputs in the closed domain, LUT evaluations, edges with w = 0, edges with input exactly 0."""
    row, w0, zero = {}, 0, 0
    for layer, ((n_in, n_out), xs) in enumerate(zip(SIZES, inputs), 1):
        kn = knots[layer - 1]
        inside = [x for x in xs if kn[0] <= x <= kn[K]]
        row[f"inputs_in_domain_l{layer}"] = len(inside)
        row[f"lut_evals_l{layer}"] = len(inside) * n_out
        w0 += sum(n_out for x in inside if interp_weight(kn, x) == 0.0)
        zero += sum(n_out for x in xs if x == 0.0)
    row["lut_evals"] = sum(row[f"lut_evals_l{n}"] for n in range(1, len(SIZES) + 1))
    row["edges_w0"], row["edges_zero_input"] = w0, zero
    return row


def fit(xs, ys):
    """Least squares y = a + b x, with R², residuals and leave-one-out RMSE."""
    def line(px, py):
        mx, my = statistics.fmean(px), statistics.fmean(py)
        b = sum((x - mx) * (y - my) for x, y in zip(px, py)) / sum((x - mx) ** 2 for x in px)
        return my - b * mx, b

    a, b = line(xs, ys)
    pred = [a + b * x for x in xs]
    res = [y - p for y, p in zip(ys, pred)]
    my = statistics.fmean(ys)
    r2 = 1 - sum(r * r for r in res) / sum((y - my) ** 2 for y in ys)
    loo = []
    for i in range(len(xs)):
        ai, bi = line(xs[:i] + xs[i + 1:], ys[:i] + ys[i + 1:])
        loo.append(ys[i] - (ai + bi * xs[i]))
    return {"a": a, "b": b, "r2": r2, "max_abs_residual": max(abs(r) for r in res),
            "loo_rmse": statistics.fmean([e * e for e in loo]) ** 0.5, "n": len(xs)}, pred, res


def sensitivity(ids, xs, ys, full):
    """Jackknife on the slope: refit without each vector; then the fit without the most influential one."""
    base = fit(xs, ys)[0]
    slopes = []
    for i in range(len(xs)):
        f = fit(xs[:i] + xs[i + 1:], ys[:i] + ys[i + 1:])[0]
        slopes.append((f["b"], ids[i]))
    worst = max(range(len(xs)), key=lambda i: abs(slopes[i][0] - base["b"]))
    f = fit(xs[:worst] + xs[worst + 1:], ys[:worst] + ys[worst + 1:])[0]
    others = [b for i, (b, _) in enumerate(slopes) if i != worst]
    return {
        "most_influential": ids[worst],
        "without": {"a": f["a"], "b": f["b"], "r2": f["r2"], "n": f["n"],
                    "lut_share_at_max_evals": f["b"] * full / (f["a"] + f["b"] * full),
                    "predicted_excluded": f["a"] + f["b"] * xs[worst], "measured_excluded": ys[worst]},
        "slope_range_without_one_other": [min(others), max(others)],
    }


def pearson(u, v):
    mu, mv = statistics.fmean(u), statistics.fmean(v)
    return (sum((a - mu) * (b - mv) for a, b in zip(u, v))
            / (sum((a - mu) ** 2 for a in u) * sum((b - mv) ** 2 for b in v)) ** 0.5)


def summary(path):
    with open(path, newline="", encoding="utf-8") as f:
        return {r["vector_id"]: r for r in csv.DictReader(f)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--reference", type=Path, default=DEFAULT_REFERENCE)
    ap.add_argument("--trace", type=Path, default=Path("results/supermini-timing-f0_trace.jsonl"),
                    help="session trace with h1, h2, h3 (the inputs of layers 2-4)")
    ap.add_argument("--tables", type=Path, default=TABLES, help="generated F0 tables, for the knots of each layer")
    ap.add_argument("--phys", type=Path, default=Path("results/supermini-timing-f0_summary.csv"))
    ap.add_argument("--sim", type=Path, default=Path("results/wokwi-timing-f0_summary.csv"))
    ap.add_argument("--out", type=Path, default=Path("results/lut_cost_model.csv"))
    ap.add_argument("--fit-out", type=Path, default=Path("results/lut_cost_fit.json"))
    args = ap.parse_args()

    knots = read_knots(args.tables)
    refs = {r["id"]: r for r in json.loads(args.reference.read_text(encoding="utf-8"))["vectors"]}
    trace = {}
    for line in args.trace.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            trace[row["id"]] = row
    phys, sim = summary(args.phys), summary(args.sim)
    ids = [v for v, status in expected_vectors(args.reference) if status == "ok"]
    missing = [v for v in ids if v not in trace or v not in phys or v not in sim]
    if missing:
        sys.exit(f"FAIL: vectors missing from the trace or a summary: {', '.join(missing)}")

    rows = []
    for vid in ids:
        inputs = [[f32(v) for v in refs[vid]["x"]]] + [[f32(v) for v in trace[vid][key]] for key in INPUTS[1:]]
        for (n_in, _), xs, key in zip(SIZES, inputs, INPUTS):
            if len(xs) != n_in:
                sys.exit(f"FAIL: {vid}: {key} has {len(xs)} values, {n_in} expected")
        row = {"vector_id": vid, **count(knots, inputs),
               "phys_t_us_median": float(phys[vid]["t_us_median"]),
               "phys_cycles_median": float(phys[vid]["cycles_median"]) if phys[vid]["cycles_median"] else "",
               "sim_t_us_median": float(sim[vid]["t_us_median"])}
        rows.append(row)

    n_lut = [r["lut_evals"] for r in rows]
    fits = {}
    fits["phys_us"], pred_p, res_p = fit(n_lut, [r["phys_t_us_median"] for r in rows])
    fits["sim_us"], pred_s, res_s = fit(n_lut, [r["sim_t_us_median"] for r in rows])
    if all(r["phys_cycles_median"] != "" for r in rows):
        fits["phys_cycles"], _, _ = fit(n_lut, [r["phys_cycles_median"] for r in rows])
    for r, p, e, q, s in zip(rows, pred_p, res_p, pred_s, res_s):
        r.update(phys_fit_us=round(p, 1), phys_residual_us=round(e, 1), sim_fit_us=round(q, 1),
                 sim_residual_us=round(s, 1))
    full = max(n_lut)
    for key in ("phys_us", "sim_us"):
        f = fits[key]
        f["lut_share_at_max_evals"] = f["b"] * full / (f["a"] + f["b"] * full)
    ids_ok = [r["vector_id"] for r in rows]
    fits["phys_us"]["sensitivity"] = sensitivity(ids_ok, n_lut, [r["phys_t_us_median"] for r in rows], full)
    fits["sim_us"]["sensitivity"] = sensitivity(ids_ok, n_lut, [r["sim_t_us_median"] for r in rows], full)
    fits["residual_correlation_phys_sim"] = pearson(res_p, res_s)
    fits["residual_same_sign"] = sum((p > 0) == (q > 0) for p, q in zip(res_p, res_s))
    fits["ratio_sim_phys"] = {"a": fits["sim_us"]["a"] / fits["phys_us"]["a"],
                              "b": fits["sim_us"]["b"] / fits["phys_us"]["b"]}
    fits["lut_evals_max"] = full
    fits["domain"] = [[k[0], k[K]] for k in knots]
    fits["sources"] = {"reference": args.reference.name, "trace": args.trace.name, "phys": args.phys.name,
                       "sim": args.sim.name}

    columns = list(rows[0])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    args.fit_out.write_text(json.dumps(fits, indent=2) + "\n", encoding="utf-8", newline="\n")

    print(f"{'vector':<22}{'in-domain inputs L1-L4':>24}{'LUT evals':>11}{'SuperMini us':>14}{'resid':>8}"
          f"{'Wokwi us':>11}{'resid':>9}")
    for r in rows:
        dom = "/".join(str(r[f"inputs_in_domain_l{n}"]) for n in range(1, 5))
        print(f"{r['vector_id']:<22}{dom:>24}{r['lut_evals']:>11}{r['phys_t_us_median']:>14.1f}"
              f"{r['phys_residual_us']:>8.0f}{r['sim_t_us_median']:>11.1f}{r['sim_residual_us']:>9.0f}")
    for key, label in (("phys_us", "SuperMini (physical)"), ("sim_us", "Wokwi (simulated)")):
        f = fits[key]
        print(f"{label}: t = {f['a']:.1f} us + {f['b']:.3f} us x N_lut; R2 {f['r2']:.4f}; "
              f"max |residual| {f['max_abs_residual']:.0f} us; LOO RMSE {f['loo_rmse']:.0f} us; "
              f"LUT share at N_lut = {full}: {100 * f['lut_share_at_max_evals']:.1f}%")
    if "phys_cycles" in fits:
        f = fits["phys_cycles"]
        print(f"SuperMini cycles: {f['a']:.0f} + {f['b']:.1f} x N_lut (R2 {f['r2']:.4f})")
    print(f"correlation of the residuals, SuperMini vs Wokwi: {fits['residual_correlation_phys_sim']:.3f}; "
          f"same sign in {fits['residual_same_sign']} of {len(rows)} vectors")
    for key, label in (("phys_us", "SuperMini"), ("sim_us", "Wokwi")):
        sens = fits[key]["sensitivity"]
        w = sens["without"]
        lo, hi = sens["slope_range_without_one_other"]
        print(f"{label}, without {sens['most_influential']} (most influential): b {w['b']:.3f} us, R2 {w['r2']:.4f}, "
              f"LUT share {100 * w['lut_share_at_max_evals']:.1f}%, {sens['most_influential']} extrapolated "
              f"{w['predicted_excluded']:.0f} us vs {w['measured_excluded']:.0f} measured; "
              f"without any other vector b stays in {lo:.3f}-{hi:.3f} us")
    print(f"-> {args.out}, {args.fit_out}")


if __name__ == "__main__":
    main()
