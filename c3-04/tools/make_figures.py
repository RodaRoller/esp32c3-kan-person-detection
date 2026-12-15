"""Figures of the C3-04 report and thesis, from the session files and the LUT cost model.

Usage (from c3-04/, after lut_cost_model.py):
  python tools/make_figures.py
Writes PDF (vector, for the thesis) and PNG (200 dpi, for previews) to figures/. Needs matplotlib, the only
dependency outside the standard library in c3-04 (pip install matplotlib).

Figures:
  fig1_latenza_vettori     median latency per vector on the SuperMini; V05 highlighted
  fig2_costo_lut           median latency vs LUT evaluations per inference, with the least-squares line
  fig3_simulato_fisico     Wokwi (simulated) vs SuperMini (physical) medians, one point per vector
  fig4_residui             residuals of the two lines, SuperMini vs Wokwi
  fig5_memoria             flash and RAM split into engine, test bench, rest of the firmware, free
Simulated and physical values are never drawn as the same series; each figure says which one it shows.
"""

import argparse
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter, MaxNLocator  # noqa: E402

# Reference palette (light surface) and chart ink.
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
FREE = "#efefef"
INK, INK2, GRID, SURFACE = "#191919", "#666666", "#e7e7e7", "#ffffff"
WIDTH = 6.3  # inches: text width of an A4 page with 2.5 cm margins


def it(value, decimals=0):
    text = f"{value:,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return text.replace("-", "−")


def axis_it(decimals=0):
    return FuncFormatter(lambda v, _: it(v, decimals))


def style():
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": GRID, "axes.linewidth": 1.0,
        "axes.labelcolor": INK2, "axes.titlesize": 9, "xtick.color": INK2, "ytick.color": INK2,
        "xtick.major.size": 0, "ytick.major.size": 0, "axes.grid": True, "grid.color": GRID,
        "grid.linewidth": 0.8, "grid.linestyle": "-", "axes.axisbelow": True, "figure.facecolor": SURFACE,
        "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE, "pdf.fonttype": 42, "legend.frameon": False,
    })


def clean(ax, grid_axis="y"):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(True, axis=grid_axis)
    ax.grid(False, axis="x" if grid_axis == "y" else "y")


def save(fig, out, name):
    out.mkdir(parents=True, exist_ok=True)
    for ext, kw in (("pdf", {}), ("png", {"dpi": 200})):
        fig.savefig(out / f"{name}.{ext}", bbox_inches="tight", metadata={"CreationDate": None}
                    if ext == "pdf" else None, **kw)
    plt.close(fig)
    print(f"{name}: pdf, png")


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def short(vid):
    return vid.split("_", 1)[0]


def fig_latency(phys, out):
    rows = [r for r in phys if not r["vector_id"].startswith("ALL_")]
    names = [r["vector_id"] for r in rows][::-1]
    med = [float(r["t_us_median"]) / 1000 for r in rows][::-1]
    fig, ax = plt.subplots(figsize=(WIDTH, 3.9))
    colors = [ORANGE if n.startswith("V05") else BLUE for n in names]
    ax.barh(names, med, height=0.55, color=colors)
    for y, (n, v) in enumerate(zip(names, med)):
        ax.text(v + 0.3, y, it(v, 2), va="center", ha="left", fontsize=8, color=INK, zorder=4,
                bbox={"boxstyle": "square,pad=0.1", "facecolor": SURFACE, "edgecolor": "none"})
    allv = [float(r["t_us_median"]) / 1000 for r in phys if r["vector_id"] == "ALL_OK"][0]
    ax.axvline(allv, color=INK2, lw=1.2, ls=(0, (6, 4)))
    ax.text(allv, len(names) - 0.35, f"mediana complessiva {it(allv, 2)} ms", ha="center", va="bottom",
            fontsize=8, color=INK2)
    ax.set_xlim(0, 36)
    ax.set_xlabel("Tempo di una chiamata a head::forward(), mediana di 100 misure (ms)")
    ax.xaxis.set_major_formatter(axis_it())
    ax.tick_params(axis="y", labelsize=8)
    ax.set_title("ESP32-C3 SuperMini, 160 MHz (misura fisica)", loc="left", color=INK2)
    clean(ax, "x")
    save(fig, out, "fig1_latenza_vettori")


def fig_cost(cost, fit, out):
    f = fit["phys_us"]
    xs = [int(r["lut_evals"]) for r in cost]
    ys = [float(r["phys_t_us_median"]) / 1000 for r in cost]
    fig, ax = plt.subplots(figsize=(WIDTH, 3.6))
    x_line = [0, 2200]
    ax.plot(x_line, [(f["a"] + f["b"] * x) / 1000 for x in x_line], color=INK2, lw=1.2, ls=(0, (6, 4)), zorder=1)
    ax.scatter(xs, ys, s=36, color=BLUE, edgecolor=SURFACE, linewidth=1.5, zorder=3)
    labels = {"V05": (12, -4, "left"), "V13": (-10, -2, "right"), "V12": (-10, 2, "right"),
              "V07": (-10, 8, "right"), "V00": (8, -10, "left"), "V08": (8, 6, "left")}
    for r, x, y in zip(cost, xs, ys):
        key = short(r["vector_id"])
        if key in labels:
            dx, dy, ha = labels[key]
            ax.annotate(r["vector_id"], (x, y), xytext=(dx, dy), textcoords="offset points", fontsize=8,
                        color=INK, ha=ha, va="center")
    ax.text(60, 32.5, f"retta: t = {it(f['a'] / 1000, 2)} ms + {it(f['b'], 2)} µs × N   (R² = {it(f['r2'], 3)})",
            fontsize=8, color=INK2, ha="left", va="top")
    ax.set_xlim(0, 2200)
    ax.set_ylim(0, 34)
    ax.set_xlabel("Valutazioni LUT per inferenza, N (ingressi nel dominio × archi uscenti, 4 strati)")
    ax.set_ylabel("Mediana (ms)")
    ax.xaxis.set_major_formatter(axis_it())
    ax.yaxis.set_major_formatter(axis_it())
    ax.set_title("ESP32-C3 SuperMini (misura fisica): il tempo segue il numero di valutazioni LUT",
                 loc="left", color=INK2)
    clean(ax, "both")
    save(fig, out, "fig2_costo_lut")


def fig_sim_phys(cost, fit, out):
    xs = [float(r["phys_t_us_median"]) / 1000 for r in cost]
    ys = [float(r["sim_t_us_median"]) / 1000 for r in cost]
    ratios = sorted(y / x for x, y in zip(xs, ys))
    mid = ratios[len(ratios) // 2] if len(ratios) % 2 else (ratios[len(ratios) // 2 - 1] + ratios[len(ratios) // 2]) / 2
    fig, ax = plt.subplots(figsize=(WIDTH, 3.6))
    ax.plot([0, 34], [0, 34 * mid], color=INK2, lw=1.2, ls=(0, (6, 4)), zorder=1)
    ax.text(33.5, 60, f"retta: Wokwi = {it(mid, 2)} × SuperMini\n(mediana dei rapporti)", fontsize=8,
            color=INK2, ha="right", va="bottom")
    ax.scatter(xs, ys, s=36, color=BLUE, edgecolor=SURFACE, linewidth=1.5, zorder=3)
    for r, x, y in zip(cost, xs, ys):
        if short(r["vector_id"]) == "V05":
            ax.annotate(f"V05_out_of_domain: rapporto {it(y / x, 2)}", (x, y), xytext=(10, 6),
                        textcoords="offset points", fontsize=8, color=INK, ha="left")
    ax.set_xlim(0, 34)
    ax.set_ylim(0, 240)
    ax.set_xlabel("SuperMini, mediana (ms, misura fisica)")
    ax.set_ylabel("Wokwi, mediana (ms, simulato)")
    ax.xaxis.set_major_formatter(axis_it())
    ax.yaxis.set_major_formatter(axis_it())
    ax.set_title(f"Simulato e fisico per vettore: rapporti da {it(ratios[0], 2)} a {it(ratios[-1], 2)}",
                 loc="left", color=INK2)
    clean(ax, "both")
    save(fig, out, "fig3_simulato_fisico")


def fig_residuals(cost, fit, out):
    xs = [float(r["phys_residual_us"]) / 1000 for r in cost]
    ys = [float(r["sim_residual_us"]) / 1000 for r in cost]
    fig, ax = plt.subplots(figsize=(WIDTH, 3.4))
    ax.axhline(0, color=INK2, lw=1.0)
    ax.axvline(0, color=INK2, lw=1.0)
    ax.scatter(xs, ys, s=36, color=BLUE, edgecolor=SURFACE, linewidth=1.5, zorder=3)
    offsets = {"V00": (8, -2, "left"), "V01": (8, 6, "left"), "V02": (8, -8, "left"), "V05": (8, 0, "left"),
               "V03": (-8, -8, "right")}
    for r, x, y in zip(cost, xs, ys):
        key = short(r["vector_id"])
        if key in offsets:
            dx, dy, ha = offsets[key]
            ax.annotate(r["vector_id"], (x, y), xytext=(dx, dy), textcoords="offset points", fontsize=8,
                        color=INK, ha=ha, va="center")
    ax.text(0.6, 3.6, "altri 9 vettori", fontsize=8, color=INK, ha="left", va="center")
    ax.text(0.02, 0.96, f"correlazione di Pearson {it(fit['residual_correlation_phys_sim'], 3)}",
            transform=ax.transAxes, fontsize=8, color=INK2, va="top")
    ax.set_xlim(-1.8, 0.9)
    ax.set_xlabel("Residuo SuperMini rispetto alla sua retta (ms, fisico)")
    ax.set_ylabel("Residuo Wokwi (ms, simulato)")
    ax.xaxis.set_major_formatter(axis_it(1))
    ax.yaxis.set_major_formatter(axis_it())
    ax.set_title("A parità di valutazioni LUT, lo scarto dalla retta si ripete nelle due piattaforme",
                 loc="left", color=INK2)
    clean(ax, "both")
    save(fig, out, "fig4_residui")


def fig_memory(mem, out):
    from matplotlib.patches import Patch

    m = {r["metric"]: int(r["value"]) for r in mem}
    kb = 1 / 1024
    engine = m["buffer_engine_input"] + m["buffer_engine_trace"]
    test = m["buffer_test_json"] + m["buffer_test_expected"] + m["buffer_test_samples"]
    flash = [("Tabelle del modello", m["tables"], BLUE, SURFACE),
             ("Resto dell'immagine (codice, framework)", m["flash_app_used"] - m["tables"], AQUA, INK),
             ("Libero nella partizione app0", m["flash_app_partition"] - m["flash_app_used"], FREE, INK)]
    ram = [("Motore: buffer", engine, BLUE, SURFACE), ("Banco di prova: buffer", test, ORANGE, INK),
           ("Resto della RAM statica", m["ram_static_used"] - engine - test, AQUA, INK),
           ("Heap: picco usato (task e framework)", m["heap_used_peak"], YELLOW, INK)]
    fig, axes = plt.subplots(2, 1, figsize=(WIDTH, 3.3), gridspec_kw={"hspace": 1.6})
    titles = (f"Flash: immagine dell'applicazione nella partizione app0 ({it(m['flash_app_partition'] * kb)} KiB)",
              "RAM dati: RAM statica e picco di heap a runtime (misura fisica)")
    for ax, parts, title in zip(axes, (flash, ram), titles):
        left = 0.0
        total = sum(p[1] for p in parts) * kb
        for label, value, color, ink in parts:
            ax.barh([0], [value * kb], left=left, height=0.6, color=color, edgecolor=SURFACE, linewidth=2)
            if value * kb > 0.08 * total:
                ax.text(left + value * kb / 2, 0, f"{it(value * kb, 1)} KiB", ha="center", va="center",
                        fontsize=8, color=ink)
            left += value * kb
        ax.set_yticks([])
        ax.set_xlim(0, left)
        ax.set_ylim(-0.45, 1.05)
        ax.xaxis.set_major_locator(MaxNLocator(6))
        ax.xaxis.set_major_formatter(axis_it())
        ax.set_xlabel("KiB", labelpad=2)
        ax.set_title(title, loc="left", color=INK2)
        clean(ax, "x")
        ax.spines["left"].set_visible(False)
        ax.legend(handles=[Patch(facecolor=c, label=lbl) for lbl, _, c, _ in parts], loc="upper left",
                  bbox_to_anchor=(0, -0.62), ncol=len(parts) if len(parts) < 4 else 2, fontsize=7.5,
                  handlelength=1.2, columnspacing=1.2, labelcolor=INK2)
    axes[1].annotate(f"motore: {it(engine)} B", (engine * kb / 2, 0.3), xytext=(1.2, 0.72), textcoords="data",
                     fontsize=8, color=INK, va="center",
                     arrowprops={"arrowstyle": "-", "color": INK2, "lw": 0.8, "shrinkA": 1, "shrinkB": 0})
    save(fig, out, "fig5_memoria")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--phys", type=Path, default=Path("results/supermini-timing-f0"))
    ap.add_argument("--cost", type=Path, default=Path("results/lut_cost"))
    ap.add_argument("--out", type=Path, default=Path("figures"))
    args = ap.parse_args()
    style()
    phys = read_csv(args.phys.with_name(args.phys.name + "_summary.csv"))
    mem = read_csv(args.phys.with_name(args.phys.name + "_memory.csv"))
    cost = read_csv(args.cost.with_name(args.cost.name + "_model.csv"))
    fit = json.loads(args.cost.with_name(args.cost.name + "_fit.json").read_text(encoding="utf-8"))
    fig_latency(phys, args.out)
    fig_cost(cost, fit, args.out)
    fig_sim_phys(cost, fit, args.out)
    fig_residuals(cost, fit, args.out)
    fig_memory(mem, args.out)


if __name__ == "__main__":
    main()
