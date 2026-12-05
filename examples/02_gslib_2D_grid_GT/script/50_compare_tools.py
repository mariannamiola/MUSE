#!/usr/bin/env python3
"""
MUSE versus GSLIB sgsim and R gstat on cluster.dat, with the exhaustive reference field true.dat.

Inputs
  - MUSE realizations (back-transformed) of 10_test_MUSE_02_gslib_2D_grid_GT.sh
  - GSLIB / gstat realizations of benchmark/run_benchmark.sh (benchmark/results)
  - data/true.dat, data/cluster.dat, benchmark/inputs/params.json

Output (in <MUSE project>/out/validation/_paper)
  fig_muse_gslib_gstat.pdf/png   maps (mean, conditional std), variogram, CDF and accuracy plot
  table_runs.csv/.tex            metrics of each run against the reference field
  table_pairs.csv/.tex           inter-tool versus seed-to-seed differences of the E-type maps
  table_realizations.csv/.tex    statistics of the single realizations (200 per tool): mean, variance, KS distance
                                 from the declustered data and from the true field, RMSE of the normal-score
                                 variogram from the input model and from the true-field variogram, data error;
                                 the "True field" row gives the RMSE of the true-field variogram from the model
  fig_realizations.pdf/png       true field and two realizations per tool

Usage
  python3 50_compare_tools.py [MUSE project dir, default ../../MUSE_test/02_gslib_2D_grid_GT]
"""

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap, LogNorm, Normalize
from scipy.stats import norm

SCRIPT_DIR = Path(__file__).resolve().parent
EXAMPLE_DIR = SCRIPT_DIR.parent
BENCH = EXAMPLE_DIR / "benchmark"

NX = NY = 50
P_LEVELS = np.round(np.arange(0.05, 1.0, 0.05), 2)   # accuracy plot probability intervals
MAX_LAG = 25

# categorical slots 1-3 of the reference palette (fixed order: MUSE, GSLIB, gstat)
COLORS = {"MUSE": "#2a78d6", "GSLIB": "#eb6834", "gstat": "#1baf7a"}
INK, INK_2, GRID = "#1a1a19", "#5f5e5a", "#d9d8d2"

# one-hue sequential ramps (light -> dark): blue for the mean, orange for the std
CMAP_MEAN = LinearSegmentedColormap.from_list(
    "blue", ["#f4f8fd", "#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"])
CMAP_STD = LinearSegmentedColormap.from_list(
    "orange", ["#fdf5f1", "#fbd9c8", "#f6b294", "#f08a60", "#eb6834", "#c4501f", "#963c15", "#6b2a0e"])

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "font.size": 8,
    "axes.titlesize": 8.5,
    "axes.labelsize": 8,
    "axes.linewidth": 0.6,
    "axes.edgecolor": INK_2,
    "xtick.labelsize": 7,
    "ytick.labelsize": 7,
    "xtick.direction": "in",
    "ytick.direction": "in",
    "legend.fontsize": 7,
    "legend.frameon": False,
    "figure.dpi": 150,
    "savefig.dpi": 300,
    "pdf.fonttype": 42,
})


# ─────────────────────────────────────────────
#  I/O (all the fields are returned in GSLIB order: x fastest)
# ─────────────────────────────────────────────
def load_gslib_out(path, nsim):
    vals = np.loadtxt(path, skiprows=3)
    return vals.reshape(nsim, NY * NX)


def load_muse(project, var, nsim):
    folder = project / "out" / "compute" / f"{var}_OMNI3D_area" / "_varspace"
    sims = np.array([np.loadtxt(folder / f"{var}_{i:04d}.csv") for i in range(nsim)])
    # MUSE quad mesh: cells numbered with y fastest -> transpose to x fastest
    return sims.reshape(nsim, NX, NY).transpose(0, 2, 1).reshape(nsim, NY * NX)


def load_timings():
    f = BENCH / "results" / "timings.csv"
    if not f.exists():
        return {}
    out = {}
    for line in f.read_text().splitlines()[1:]:
        tool, seed, *sec = line.split(",")
        out[(tool, int(seed))] = float(".".join(sec))     # tolerate a decimal comma
    return out


# ─────────────────────────────────────────────
#  METRICS
# ─────────────────────────────────────────────
def normal_scores(sims):
    """Rank transform of each realization to a standard normal distribution."""
    n = sims.shape[1]
    y = norm.ppf((np.arange(n) + 0.5) / n)
    out = np.empty_like(sims)
    for k, s in enumerate(sims):
        out[k, np.argsort(s, kind="stable")] = y
    return out


def grid_variogram(field):
    """Omnidirectional semivariogram on the grid (average of the x and y lags 1..MAX_LAG)."""
    f = field.reshape(NY, NX)
    gam = []
    for h in range(1, MAX_LAG + 1):
        dx = f[:, h:] - f[:, :-h]
        dy = f[h:, :] - f[:-h, :]
        gam.append(0.5 * (np.mean(dx ** 2) + np.mean(dy ** 2)) / 2)
    return np.array(gam)


def spherical(h, nugget, cc, a):
    r = np.minimum(h / a, 1.0)
    return np.where(h > 0, nugget + cc * (1.5 * r - 0.5 * r ** 3), 0.0)


def accuracy(sims, truth, mask):
    """Fraction of true values within the symmetric p-probability intervals (Deutsch 1997) and G."""
    xi = []
    for p in P_LEVELS:
        lo, hi = np.quantile(sims[:, mask], [(1 - p) / 2, (1 + p) / 2], axis=0)
        t = truth[mask]
        xi.append(np.mean((t >= lo) & (t <= hi)))
    xi = np.array(xi)
    a = (xi >= P_LEVELS).astype(float)
    goodness = 1 - np.mean((3 * a - 2) * (xi - P_LEVELS))
    return xi, goodness


def run_metrics(sims, truth, data_idx, data_val, mask):
    etype = sims.mean(0)
    xi, goodness = accuracy(sims, truth, mask)
    real_means = sims.mean(1)
    return {
        "mean_of_means": real_means.mean(),
        "sd_of_means": real_means.std(ddof=1),
        "mean_variance": sims.var(1, ddof=1).mean(),
        "data_err": np.abs(sims[:, data_idx] - data_val).max(),
        "rmse": np.sqrt(np.mean((etype[mask] - truth[mask]) ** 2)),
        "bias": np.mean(etype[mask] - truth[mask]),
        "corr": np.corrcoef(etype[mask], truth[mask])[0, 1],
        "mean_cstd": sims.std(0, ddof=1)[mask].mean(),
        "G": goodness,
        "xi": xi,
        "etype": etype,
        "cstd": sims.std(0, ddof=1),
    }


def ks_distance(values, ref, ref_weights=None):
    """Kolmogorov-Smirnov distance between the ECDF of values and the (weighted) ECDF of ref."""
    w = np.ones(ref.size) if ref_weights is None else ref_weights
    order = np.argsort(ref)
    ref_s, cw = ref[order], np.cumsum(w[order]) / w.sum()
    vs = np.sort(values)
    x = np.union1d(vs, ref_s)
    f_val = np.searchsorted(vs, x, side="right") / vs.size
    f_ref = np.concatenate([[0.0], cw])[np.searchsorted(ref_s, x, side="right")]
    return np.max(np.abs(f_val - f_ref))


def true_field_variogram(truth):
    """Omnidirectional normal-score variogram of the exhaustive reference field (same lags as the realizations)."""
    return grid_variogram(normal_scores(truth[None, :])[0])


def model_variogram(vario):
    return spherical(np.arange(1, MAX_LAG + 1), vario["nugget"], vario["partial_sill"], vario["range"])


def realization_stats(sims, sims_ns, data_idx, data_val, weights, truth, vario):
    """Statistics of the single realizations (minimum acceptance criteria, Leuangthong et al. 2004).
    The normal-score variogram of each realization is compared with the input model (vario_rmse) and with the
    normal-score variogram of the exhaustive reference field (vario_rmse_true)."""
    gmod = model_variogram(vario)
    gtrue = true_field_variogram(truth)
    g = np.array([grid_variogram(s) for s in sims_ns])
    vrmse = np.sqrt(((g - gmod) ** 2).mean(1))
    vrmse_true = np.sqrt(((g - gtrue) ** 2).mean(1))
    m, s2 = sims.mean(1), sims.var(1, ddof=1)
    return {
        "n": len(sims),
        "real_mean": (m.mean(), m.std(ddof=1)),
        "real_var": (s2.mean(), s2.std(ddof=1)),
        "ks_decl": np.array([ks_distance(r, data_val, weights) for r in sims]),
        "ks_true": np.array([ks_distance(r, truth) for r in sims]),
        "vario_rmse": vrmse,
        "vario_rmse_true": vrmse_true,
        "data_err": np.abs(sims[:, data_idx] - data_val).max(),
    }


# ─────────────────────────────────────────────
#  FIGURE
# ─────────────────────────────────────────────
def map_axes(ax, title):
    ax.set_xticks([0, 25, 50])
    ax.set_yticks([0, 25, 50])
    ax.set_xlim(0, 50)
    ax.set_ylim(0, 50)
    ax.set_aspect("equal")
    ax.set_title(title, pad=3)
    ax.tick_params(length=2)


def make_figure(truth, data, weights, runs, sims_ns, params, out_base):
    v = params["vario"]
    extent = (0, 50, 0, 50)
    norm_mean = LogNorm(vmin=0.1, vmax=50, clip=True)
    std_max = np.percentile(np.concatenate([r["cstd"] for r in runs.values()]), 99)
    norm_std = Normalize(vmin=0, vmax=std_max)

    fig = plt.figure(figsize=(6.85, 5.9))
    gs = fig.add_gridspec(3, 4, height_ratios=[1, 1, 1.1], hspace=0.40, wspace=0.12,
                          left=0.06, right=0.9, top=0.96, bottom=0.08)

    tools = ["MUSE", "GSLIB", "gstat"]
    letters = iter("abcdefghijk")

    # row 1: reference field and E-type maps
    ax = fig.add_subplot(gs[0, 0])
    im_mean = ax.imshow(truth.reshape(NY, NX), origin="lower", extent=extent, cmap=CMAP_MEAN, norm=norm_mean)
    map_axes(ax, f"({next(letters)})")
    ax.set_ylabel("Northing [m]")
    for j, tool in enumerate(tools, start=1):
        ax = fig.add_subplot(gs[0, j])
        ax.imshow(runs[tool]["etype"].reshape(NY, NX), origin="lower", extent=extent, cmap=CMAP_MEAN, norm=norm_mean)
        map_axes(ax, f"({next(letters)})")
        ax.set_yticklabels([])
    cax = ax.inset_axes([1.06, 0.0, 0.05, 1.0])         # colorbar beside the last map of the row
    cb = fig.colorbar(im_mean, cax=cax)
    cb.set_label("p_c (log scale)")
    cb.ax.tick_params(labelsize=6.5, length=2)

    # row 2: conditioning data and conditional standard deviation
    ax = fig.add_subplot(gs[1, 0])
    ax.scatter(data[:, 0], data[:, 1], c=data[:, 2], cmap=CMAP_MEAN, norm=norm_mean,
               s=6 + 22 * weights / weights.max(), edgecolor=INK_2, linewidth=0.3)
    map_axes(ax, f"({next(letters)})")
    ax.set_xlabel("Easting [m]")
    ax.set_ylabel("Northing [m]")
    for j, tool in enumerate(tools, start=1):
        ax = fig.add_subplot(gs[1, j])
        im_std = ax.imshow(runs[tool]["cstd"].reshape(NY, NX), origin="lower", extent=extent,
                           cmap=CMAP_STD, norm=norm_std)
        map_axes(ax, f"({next(letters)})")
        ax.set_yticklabels([])
        ax.set_xlabel("Easting [m]")
    cax = ax.inset_axes([1.06, 0.0, 0.05, 1.0])         # colorbar beside the last map of the row
    cb = fig.colorbar(im_std, cax=cax)
    cb.set_label("Conditional std")
    cb.ax.tick_params(labelsize=6.5, length=2)

    # row 3: diagnostics
    sub = gs[2, :].subgridspec(1, 3, wspace=0.38)

    # (i) variogram reproduction in normal score space
    ax = fig.add_subplot(sub[0, 0])
    lags = np.arange(1, MAX_LAG + 1)
    for tool in tools:
        g = np.array([grid_variogram(s) for s in sims_ns[tool]])
        lo, med, hi = np.percentile(g, [5, 50, 95], axis=0)
        ax.fill_between(lags, lo, hi, color=COLORS[tool], alpha=0.18, linewidth=0)
        ax.plot(lags, med, color=COLORS[tool], lw=1.2, label=tool)
    hh = np.linspace(0, MAX_LAG, 200)
    ax.plot(hh, spherical(hh, v["nugget"], v["partial_sill"], v["range"]), color=INK, lw=1.2, ls="--",
            label="Input model")
    ax.set_xlim(0, MAX_LAG)
    ax.set_ylim(0, 1.3)
    ax.set_xlabel(r"$h$ [m]")
    ax.set_ylabel(r"$\gamma(h)$")
    ax.set_title(f"({next(letters)})", pad=3)
    ax.legend(loc="lower right", handlelength=1.6)

    # (j) CDF reproduction against the reference field
    ax = fig.add_subplot(sub[0, 1])
    xs = np.logspace(-2, 2, 200)
    for tool in tools:
        sims = runs[tool]["sims"]
        cdfs = np.array([np.searchsorted(np.sort(s), xs, side="right") / s.size for s in sims])
        lo, hi = np.percentile(cdfs, [5, 95], axis=0)
        ax.fill_between(xs, lo, hi, color=COLORS[tool], alpha=0.30, linewidth=0, label=tool)
    ts = np.sort(truth)
    ax.plot(ts, np.arange(1, ts.size + 1) / ts.size, color=INK, lw=1.2, label="Reference")
    ax.set_xscale("log")
    ax.set_xlim(1e-2, 1e2)
    ax.set_ylim(0, 1)
    ax.set_xlabel("p_c")
    ax.set_ylabel("F(p_c)")
    ax.set_title(f"({next(letters)})", pad=3)
    ax.legend(loc="lower right", handlelength=1.2)

    # (k) accuracy plot
    ax = fig.add_subplot(sub[0, 2])
    ax.plot([0, 1], [0, 1], color=INK, lw=0.8, ls="--")
    for tool in tools:
        ax.plot(P_LEVELS, runs[tool]["xi"], color=COLORS[tool], lw=1.2, marker="o", ms=3,
                label=f"{tool} (G={runs[tool]['G']:.2f})")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_aspect("equal")
    ax.set_xlabel("Probability interval p")
    ax.set_ylabel("Fraction of true values in interval")
    ax.set_title(f"({next(letters)})", pad=3)
    ax.legend(loc="lower right", handlelength=1.2)

    fig.savefig(out_base.with_suffix(".pdf"), bbox_inches="tight", pad_inches=0.02)
    fig.savefig(out_base.with_suffix(".png"), bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)


# ─────────────────────────────────────────────
#  TABLES
# ─────────────────────────────────────────────
def write_tables(all_runs, truth, mask, timings, out_dir):
    cols = [("mean_of_means", "Mean", "{:.2f}"), ("sd_of_means", "SD of means", "{:.2f}"),
            ("rmse", "RMSE", "{:.2f}"), ("bias", "Bias", "{:+.2f}"), ("corr", "Corr.", "{:.3f}"),
            ("mean_cstd", "Mean cond. std", "{:.2f}"), ("G", "G", "{:.3f}"), ("data_err", "Max data err.", "{:.1e}")]

    rows = []
    for (tool, seed), m in all_runs.items():
        t = timings.get((tool.lower(), seed))
        rows.append([tool, str(seed)] + [f.format(m[k]) for k, _, f in cols]
                    + ["" if t is None else f"{t:.2f}"])
    header = ["Tool", "Seed / set"] + [c[1] for c in cols] + ["Time [s]"]
    ref = ["Reference", "-", f"{truth.mean():.2f}", "-", "-", "-", "-", "-", "-", "-", ""]

    with open(out_dir / "table_runs.csv", "w") as f:
        f.write(";".join(header) + "\n")
        for r in [ref] + rows:
            f.write(";".join(r) + "\n")
    with open(out_dir / "table_runs.tex", "w") as f:
        f.write("\\begin{tabular}{ll" + "r" * (len(header) - 2) + "}\n\\hline\n")
        f.write(" & ".join(header) + " \\\\\n\\hline\n")
        for r in [ref] + rows:
            f.write(" & ".join(r) + " \\\\\n")
        f.write("\\hline\n\\end{tabular}\n")

    print("\n" + " | ".join(f"{h:>14}" for h in header))
    for r in [ref] + rows:
        print(" | ".join(f"{c:>14}" for c in r))

    # inter-tool versus seed-to-seed differences of the E-type maps (non-data nodes)
    keys = list(all_runs)
    pairs = []
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            a, b = all_runs[keys[i]]["etype"][mask], all_runs[keys[j]]["etype"][mask]
            kind = "seed-to-seed" if keys[i][0] == keys[j][0] else "inter-tool"
            pairs.append((f"{keys[i][0]} {keys[i][1]}", f"{keys[j][0]} {keys[j][1]}", kind,
                          np.sqrt(np.mean((a - b) ** 2)), np.corrcoef(a, b)[0, 1]))
    with open(out_dir / "table_pairs.csv", "w") as f:
        f.write("Run A;Run B;Type;RMSE E-type;Corr. E-type\n")
        for p in pairs:
            f.write(f"{p[0]};{p[1]};{p[2]};{p[3]:.3f};{p[4]:.4f}\n")
    with open(out_dir / "table_pairs.tex", "w") as f:
        f.write("\\begin{tabular}{lllrr}\n\\hline\nRun A & Run B & Type & RMSE E-type & Corr. E-type \\\\\n\\hline\n")
        for p in sorted(pairs, key=lambda p: p[2], reverse=True):
            f.write(f"{p[0]} & {p[1]} & {p[2]} & {p[3]:.3f} & {p[4]:.4f} \\\\\n")
        f.write("\\hline\n\\end{tabular}\n")

    print("\nE-type differences (non-data nodes)")
    for p in sorted(pairs, key=lambda p: p[2], reverse=True):
        print(f"  {p[2]:>13}  {p[0]:>12} vs {p[1]:<12}  RMSE {p[3]:.3f}  corr {p[4]:.4f}")


def write_realization_table(stats, data_val, weights, truth, vario, out_dir):
    w = weights / weights.sum()
    # deviation of the exhaustive-field variogram from the input model: baseline for the variogram RMSE
    true_rmse = np.sqrt(np.mean((true_field_variogram(truth) - model_variogram(vario)) ** 2))
    dmean = np.sum(w * data_val)
    dvar = np.sum(w * (data_val - dmean) ** 2)

    def pm(t, f="{:.2f}"):
        return f"{f.format(t[0])} ± {f.format(t[1])}"

    def med(a, f="{:.3f}"):
        return f"{f.format(np.median(a))} [{f.format(np.percentile(a, 25))}, {f.format(np.percentile(a, 75))}]"

    header = ["Tool", "N real.", "Mean", "Variance", "KS vs decl. data", "KS vs true field",
              "Variogram RMSE", "Variogram RMSE vs true field", "Max data err."]
    rows = [["Declustered data", "-", f"{dmean:.2f}", f"{dvar:.2f}", "-", "-", "-", "-", "-"],
            ["True field", "-", f"{truth.mean():.2f}", f"{truth.var():.2f}", "-", "-", f"{true_rmse:.3f}", "-",
             "-"]]
    for tool, s in stats.items():
        rows.append([tool, str(s["n"]), pm(s["real_mean"]), pm(s["real_var"]), med(s["ks_decl"]),
                     med(s["ks_true"]), med(s["vario_rmse"]), med(s["vario_rmse_true"]), f"{s['data_err']:.1e}"])

    with open(out_dir / "table_realizations.csv", "w") as f:
        f.write(";".join(header) + "\n")
        for r in rows:
            f.write(";".join(r) + "\n")
    with open(out_dir / "table_realizations.tex", "w") as f:
        f.write("\\begin{tabular}{lrlllllll}\n\\hline\n" + " & ".join(header) + " \\\\\n\\hline\n")
        for r in rows:
            f.write(" & ".join(c.replace("±", "$\\pm$") for c in r) + " \\\\\n")
        f.write("\\hline\n\\end{tabular}\n")

    print("\nSingle realizations (median [first, third quartile] over the realizations; the variogram RMSE "
          "of the true field is the deviation of its normal-score variogram from the input model)")
    print(" | ".join(f"{h:>22}" for h in header))
    for r in rows:
        print(" | ".join(f"{c:>22}" for c in r))


def make_realization_figure(truth, sims, out_base):
    """True field and two realizations per tool, same logarithmic colour scale as the main figure."""
    extent = (0, 50, 0, 50)
    norm_mean = LogNorm(vmin=0.1, vmax=50, clip=True)
    fig = plt.figure(figsize=(6.85, 3.6))
    gs = fig.add_gridspec(2, 4, hspace=0.32, wspace=0.12, left=0.06, right=0.9, top=0.93, bottom=0.1)
    letters = iter("abcdefgh")

    ax = fig.add_subplot(gs[0, 0])
    im = ax.imshow(truth.reshape(NY, NX), origin="lower", extent=extent, cmap=CMAP_MEAN, norm=norm_mean)
    map_axes(ax, f"({next(letters)}) True field")
    ax.set_ylabel("Northing [m]")
    right = []
    for j, tool in enumerate(["MUSE", "GSLIB", "gstat"], start=1):
        for i in range(2):
            ax = fig.add_subplot(gs[i, j])
            ax.imshow(sims[tool][i].reshape(NY, NX), origin="lower", extent=extent, cmap=CMAP_MEAN, norm=norm_mean)
            map_axes(ax, f"({next(letters)}) {tool}, realization {i + 1}")
            ax.set_yticklabels([])
            if i == 1:
                ax.set_xlabel("Easting [m]")
            if j == 3:
                right.append(ax)
    # colorbar beside the last column, spanning both rows (positions after the equal-aspect layout)
    fig.canvas.draw()
    top, bottom = right[0].get_position(), right[1].get_position()
    cax = fig.add_axes([top.x1 + 0.015, bottom.y0, 0.012, top.y1 - bottom.y0])
    cb = fig.colorbar(im, cax=cax)
    cb.set_label("p_c (log scale)")
    cb.ax.tick_params(labelsize=6.5, length=2)

    fig.savefig(out_base.with_suffix(".pdf"), bbox_inches="tight", pad_inches=0.02)
    fig.savefig(out_base.with_suffix(".png"), bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)


# ─────────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────────
def main():
    project = Path(sys.argv[1]) if len(sys.argv) > 1 else EXAMPLE_DIR.parent / "MUSE_test" / "02_gslib_2D_grid_GT"
    params = json.loads((BENCH / "inputs" / "params.json").read_text())
    nsim, seeds, var = params["nsim"], params["seeds"], params["variable"]

    truth = np.loadtxt(EXAMPLE_DIR / "data" / "true.dat", skiprows=4)[:, 0]
    data = np.loadtxt(EXAMPLE_DIR / "data" / "cluster.dat", skiprows=7)
    weights = np.loadtxt(BENCH / "inputs" / "cluster_w.dat", skiprows=6)[:, 3]
    data_idx = (np.floor(data[:, 1]) * NX + np.floor(data[:, 0])).astype(int)
    mask = np.ones(NX * NY, bool)
    mask[data_idx] = False                              # metrics on the unsampled nodes only

    # MUSE: the sGs seed is not exposed and depends on the realization index, so 2 x nsim realizations
    # of a single run are split into two independent sets (MUSE-to-MUSE baseline, as two seeds for the others)
    muse = load_muse(project, var, 2 * nsim)
    sims = {("MUSE", "1-100"): muse[:nsim], ("MUSE", "101-200"): muse[nsim:]}
    for seed in seeds:
        sims[("GSLIB", seed)] = load_gslib_out(BENCH / "results" / f"sgsim_{seed}.out", nsim)
        sims[("gstat", seed)] = load_gslib_out(BENCH / "results" / f"gstat_{seed}.out", nsim)

    all_runs = {}
    for key, s in sims.items():
        all_runs[key] = run_metrics(s, truth, data_idx, data[:, 2], mask)
        all_runs[key]["sims"] = s

    out_dir = project / "out" / "validation" / "_paper"
    out_dir.mkdir(parents=True, exist_ok=True)

    write_tables(all_runs, truth, mask, load_timings(), out_dir)

    # figure: first seed of each external tool
    fig_runs = {"MUSE": all_runs[("MUSE", "1-100")], "GSLIB": all_runs[("GSLIB", seeds[0])],
                "gstat": all_runs[("gstat", seeds[0])]}
    sims_ns = {t: normal_scores(r["sims"]) for t, r in fig_runs.items()}
    make_figure(truth, data, weights, fig_runs, sims_ns, params, out_dir / "fig_muse_gslib_gstat")

    # single realizations: both runs of each tool pooled (200 realizations per tool)
    pooled = {t: np.concatenate([s for (tool, _), s in sims.items() if tool == t]) for t in ("MUSE", "GSLIB", "gstat")}
    stats = {t: realization_stats(s, normal_scores(s), data_idx, data[:, 2], weights, truth, params["vario"])
             for t, s in pooled.items()}
    write_realization_table(stats, data[:, 2], weights, truth, params["vario"], out_dir)
    make_realization_figure(truth, {t: r["sims"] for t, r in fig_runs.items()}, out_dir / "fig_realizations")
    print(f"\nOutput written in {out_dir}")


if __name__ == "__main__":
    main()
