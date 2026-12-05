#!/usr/bin/env python3
"""
Collect the results of 30_run_T4.sh: automatic 3D variography of MUSE against the ground truth, with two
baselines computed with GSTools on the same data (normal scores, as in MUSE):
  - oracle: directional variograms along the TRUE principal axes (known orientation) and a fit of the true
    family; the difference with MUSE separates the error of the direction search from the finite-sample error;
  - isotropic: one omnidirectional range, to show how much modelling the anisotropy matters.

Usage: python3 31_collect_T4.py <T4 working directory>
Output (in the working directory): T4_runs.csv, T4_table.tex, T4_errors.pdf/png
Requires numpy, scipy, matplotlib and gstools.
"""
import csv
import importlib.util
import json
import sys
from pathlib import Path

import gstools as gs
import matplotlib.pyplot as plt
import numpy as np
from scipy.stats import norm

SCRIPT_DIR = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("cmp", SCRIPT_DIR / "20_compare_ground_truth.py")
cmp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cmp)

CFG_ORDER = ["base", "n1000", "n500", "clust", "sph", "gau", "weak", "strong"]

# GSTools model and conversion of len_scale into the effective range of the MUSE convention
GS_MODELS = {"EXPONENTIAL": (gs.Exponential, 3.0),            # gamma = 95% of the sill at 3 len_scale
             "SPHERICAL": (gs.Spherical, 1.0),                # sill reached at len_scale
             "GAUSSIAN": (gs.Gaussian, 2.0 * np.sqrt(3.0 / np.pi))}   # 95% of the sill at 1.954 len_scale

BINS = np.linspace(0.0, 90.0, 46)       # 2 m lag classes
MIN_PAIRS = 30


def normal_scores(v):
    out = np.empty_like(v)
    out[np.argsort(v, kind="stable")] = norm.ppf((np.arange(v.size) + 0.5) / v.size)
    return out


MAX_RANGE = 300.0                       # twice the horizontal size of the domain


def fit_range(bc, gam, counts, family, dim):
    """Fit of the given family with free nugget and sill fixed to 1 (normal scores); effective range.
    The range is bounded to MAX_RANGE: a fit at the bound (no sill reached) is returned as nan."""
    model_cls, to_range = GS_MODELS[family]
    ok = np.isfinite(gam) & (counts >= MIN_PAIRS)
    m = model_cls(dim=dim)
    m.len_scale_bounds = [1e-3, MAX_RANGE / to_range]
    m.fit_variogram(bc[ok], gam[ok], nugget=True, sill=1.0)
    r = to_range * m.len_scale
    return (np.nan if r >= 0.99 * MAX_RANGE else r), m.nugget


def baselines(data_dir, gt):
    x, y, z, v = np.loadtxt(data_dir / "data.csv", delimiter=";", skiprows=6, unpack=True)
    pos = np.vstack([x, y, z])
    v = normal_scores(v)
    axes = np.array(cmp.setrot_pure_rows(gt["azimuth"], gt["roll"], gt["pitch"]))   # rows = true axes
    res = {}
    for name, axis in zip(("max", "min", "z"), axes):
        bc, gam, cnt = gs.vario_estimate(pos, v, BINS, direction=[axis], angles_tol=np.pi / 12,
                                         bandwidth=8.0, return_counts=True)
        # with a single direction GSTools returns 1D arrays
        gam, cnt = np.atleast_2d(gam)[0], np.atleast_2d(cnt)[0]
        res[name], res[f"nugget_{name}"] = fit_range(bc, gam, cnt, gt["model"], dim=1)
    bc, gam, cnt = gs.vario_estimate(pos, v, BINS, return_counts=True)
    res["iso"], res["nugget_iso"] = fit_range(bc, gam, cnt, gt["model"], dim=3)
    return res


def rel(est, true):
    return round(100.0 * (est - true) / true, 1)


def main():
    base = Path(sys.argv[1])
    dirs = {d.name[4:]: d for d in base.glob("cfg_*")}
    rows = []
    for c in [c for c in CFG_ORDER if c in dirs] + sorted(set(dirs) - set(CFG_ORDER)):
        d = dirs[c]
        gt = json.load(open(d / "data" / "ground_truth.json"))
        out = json.load(open(next((d / "work").rglob("out/vario/phi_DIR3D/phi.json"))))
        ell, fit0 = out["ellipsoid"], out["planes_vario"][0]["fit_experimental_vario"][0]
        R = cmp.setrot_pure_rows(gt["azimuth"], gt["roll"], gt["pitch"])
        b = baselines(d / "data", gt)
        rows.append({
            "cfg": c, "n": gt["n_points"], "model": gt["model"].lower()[:3],
            "ranges": f"{gt['range_max']:g}/{gt['range_min']:g}/{gt['range_z']:g}",
            "n_planes": out["info_vario"]["n_planes"],
            "valid": ell["is_valid"], "family": fit0["type"],
            "family_ok": fit0["type"].lower()[:3] == gt["model"].lower()[:3],
            "muse_max": round(ell["max_semiaxis"], 1), "muse_min": round(ell["min_semiaxis"], 1),
            "muse_z": round(ell["z_semiaxis"], 1),
            "err_max_%": rel(ell["max_semiaxis"], gt["range_max"]),
            "err_min_%": rel(ell["min_semiaxis"], gt["range_min"]),
            "err_z_%": rel(ell["z_semiaxis"], gt["range_z"]),
            "ang_max": round(cmp.axis_angle_deg(R[0], ell["max_axis_dir"]), 1),
            "ang_min": round(cmp.axis_angle_deg(R[1], ell["min_axis_dir"]), 1),
            "ang_z": round(cmp.axis_angle_deg(R[2], ell["z_axis_dir"]), 1),
            "nugget_true": gt["nugget"], "nugget_muse": round(fit0["nugget"], 3),
            "residual": round(ell["fit_residual"], 3),
            "oracle_err_max_%": rel(b["max"], gt["range_max"]),
            "oracle_err_min_%": rel(b["min"], gt["range_min"]),
            "oracle_err_z_%": rel(b["z"], gt["range_z"]),
            "oracle_nugget": round(float(np.mean([b["nugget_max"], b["nugget_min"], b["nugget_z"]])), 3),
            "iso_range": round(b["iso"], 1),
        })
        print(f"{c}: done")

    with open(base / "T4_runs.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)

    # compact LaTeX table: range errors of MUSE and of the oracle, axis errors of MUSE, isotropic range
    L = ["\\begin{tabular}{llrrrrrrrrrr}", "\\hline",
         " & & \\multicolumn{3}{c}{MUSE range error (\\%)} & \\multicolumn{3}{c}{MUSE axis error ($^\\circ$)} & "
         "\\multicolumn{3}{c}{Oracle range error (\\%)} & Isotropic \\\\",
         "Config. & Family & max & min & third & max & min & third & max & min & third & range \\\\", "\\hline"]
    def e(x):
        return "n.s." if np.isnan(x) else f"{x:+.1f}"

    for r in rows:
        fam = r["family"] + ("" if r["family_ok"] else "$^{*}$")
        L.append(f"{r['cfg']} & {fam} & {e(r['err_max_%'])} & {e(r['err_min_%'])} & {e(r['err_z_%'])} & "
                 f"{r['ang_max']:.1f} & {r['ang_min']:.1f} & {r['ang_z']:.1f} & {e(r['oracle_err_max_%'])} & "
                 f"{e(r['oracle_err_min_%'])} & {e(r['oracle_err_z_%'])} & {r['iso_range']:.1f} \\\\")
    L += ["\\hline", "\\end{tabular}"]
    (base / "T4_table.tex").write_text("\n".join(L) + "\n")

    print("\n" + "\t".join(rows[0]))
    for r in rows:
        print("\t".join(str(v) for v in r.values()))

    plot(rows, base / "T4_errors")


def plot(rows, out_base):
    plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
                         "font.size": 8, "axes.linewidth": 0.6, "xtick.direction": "in", "ytick.direction": "in",
                         "legend.frameon": False, "pdf.fonttype": 42})
    cfg = [r["cfg"] for r in rows]
    y = np.arange(len(cfg))[::-1]
    axes_names = [("max", "major"), ("min", "minor"), ("z", "third")]
    colors = {"MUSE": "#2a78d6", "Oracle": "#eb6834"}
    fig, axs = plt.subplots(1, 2, figsize=(6.85, 2.9), gridspec_kw={"width_ratios": [1.4, 1], "wspace": 0.35})
    off = {"max": -0.22, "min": 0.0, "z": 0.22}
    marks = {"max": "o", "min": "s", "z": "^"}
    ax = axs[0]
    ax.axvline(0, color="#1a1a19", lw=0.6)
    for k, lab in axes_names:
        ax.scatter([r[f"err_{k}_%"] for r in rows], y + off[k], color=colors["MUSE"], marker=marks[k], s=18,
                   label=f"MUSE, {lab} axis")
        ax.scatter([r[f"oracle_err_{k}_%"] for r in rows], y + off[k], facecolor="none", edgecolor=colors["Oracle"],
                   marker=marks[k], s=18, label=f"Oracle, {lab} axis")
    ax.set_yticks(y, cfg)
    ax.set_xlabel("Relative range error (%)")
    ax.set_title("(a) Effective ranges", pad=3)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=3, fontsize=6.5, handletextpad=0.2)
    ax = axs[1]
    for k, lab in axes_names:
        ax.scatter([r[f"ang_{k}"] for r in rows], y + off[k], color=colors["MUSE"], marker=marks[k], s=18,
                   label=f"{lab} axis")
    ax.set_yticks(y, [])
    ax.set_xlim(left=0)
    ax.set_xlabel("Axis misorientation (degree)")
    ax.set_title("(b) Principal axes, MUSE", pad=3)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=3, fontsize=6.5, handletextpad=0.2)
    fig.savefig(out_base.with_suffix(".pdf"), bbox_inches="tight", pad_inches=0.02)
    fig.savefig(out_base.with_suffix(".png"), dpi=300, bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)


if __name__ == "__main__":
    main()
