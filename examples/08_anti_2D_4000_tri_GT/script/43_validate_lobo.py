#!/usr/bin/env python3
"""
Leave-one-borehole-out validation of the porosity (test T8), after 42_run_T8.sh.

The reference porosity is known only at the samples: Equation (2) draws phi uniformly within the interval of
the class, so away from the boreholes only its class-conditional distribution is known. The validation is
therefore made at the held-out boreholes: for each fold, the realizations of MUSE (sGs of phi, variogram
estimated without the borehole) are read in the mesh cell of each held-out sample (nearest centroid in the
unfolded section) and compared with the sample value.

Predictors (all in the unfolded section, with the samples of the other boreholes):
  MUSE          ensemble mean of the realizations; intervals and CRPS from the realizations
  IDW           anisotropic inverse distance (16 nearest samples, power 2, vertical distances scaled by 6,
                the radius ratio 1.5/0.25 of the deterministic maps of 30_validate_truth.py)
  NN            nearest sample (same anisotropic distance)
  Global mean   mean of the kept samples
  True-class midpoint  mid-point of the porosity interval of the TRUE class of the sample (not available in
                practice: it is the lower bound of the error, as phi is drawn at random within the class)

Metrics: RMSE, MAE, bias, coverage of the central 80% and 95% intervals, CRPS (empirical, ensemble), and the
fraction of ensemble means / realization values inside the interval of the true class.

Usage: python3 43_validate_lobo.py [T8 working directory, default ../../MUSE_test/08_anti_2D_4000_tri_GT_T8]
Output (in the working directory): T8_metrics.csv, T8_table.tex, T8_per_borehole.csv, T8_profiles.pdf/png
"""
import csv
import glob
import importlib.util
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("validate", SCRIPT_DIR / "30_validate_truth.py")
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)

CFG = json.load(open(SCRIPT_DIR / "truth_validation.json"))
FOLD = CFG["fold"]
V_SCALE = CFG["maps"]["radius_h"] / CFG["maps"]["radius_v"]     # 1.5 / 0.25 = 6
K_IDW = 16


def unfolded(x, z):
    return np.column_stack([x, z - v.unfold_shift(x, FOLD)])


def read_samples(path):
    names, data = v.read_muse_csv(str(path))
    return data                                           # X, Y, Z, phi, class


def crps_ensemble(ens, y):
    """Empirical CRPS of an ensemble (n_members x n_obs) for observations y."""
    ens = np.sort(ens, axis=0)
    m = ens.shape[0]
    term1 = np.mean(np.abs(ens - y[None, :]), axis=0)
    i = np.arange(1, m + 1)[:, None]
    term2 = np.sum((2 * i - m - 1) * ens, axis=0) / (m * m)    # = 0.5 E|X - X'|
    return term1 - term2


def idw(query, ref, vals, k=K_IDW, power=2.0):
    s = np.array([1.0, V_SCALE])
    q, r = query * s, ref * s
    d2 = (q ** 2).sum(1)[:, None] + (r ** 2).sum(1)[None, :] - 2 * q @ r.T
    d2 = np.maximum(d2, 1e-12)
    idx = np.argpartition(d2, k, axis=1)[:, :k]
    dk = np.take_along_axis(d2, idx, 1)
    w = 1.0 / dk ** (power / 2)
    pred = (w * vals[idx]).sum(1) / w.sum(1)
    nn = vals[idx[np.arange(len(q)), np.argmin(dk, axis=1)]]
    return pred, nn


def main():
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else SCRIPT_DIR.parents[1] / "MUSE_test" / "08_anti_2D_4000_tri_GT_T8"
    all_data = read_samples(SCRIPT_DIR.parent / "data" / CFG["samples"])
    # porosity interval of each class, from all the samples (Equation 2)
    cls_int = {int(c): (all_data[all_data[:, 4] == c, 3].min(), all_data[all_data[:, 4] == c, 3].max())
               for c in np.unique(all_data[:, 4])}

    pooled = {k: [] for k in ("y", "cls", "muse", "idw", "nn", "gmean", "oracle", "crps", "in80", "in95",
                              "real_in_class", "fold")}
    profiles = {}
    per_bh = []
    for f in sorted((base / "folds").glob("fold_P*"), key=lambda p: int(p.name[6:])):
        k = int(f.name[6:])
        held = np.loadtxt(f / "heldout.csv", delimiter=";", ndmin=2)
        kept = read_samples(f / "AMGA_GT_anti.csv")
        proj = base / "work" / f"lobo_P{k}"
        V, faces = v.read_obj(str(proj / "out" / "geometry" / "surf" / "anti.obj"))
        cent = np.array([V[fc].mean(axis=0) for fc in faces])
        nodes = unfolded(cent[:, 0], cent[:, 2])
        files = sorted(glob.glob(str(proj / "out" / "compute" / "phi_anti_DIR2D_geom_anti" / "_varspace" / "phi_*.csv")))
        R = np.array([np.loadtxt(p) for p in files])                   # n_real x n_cells
        if R.shape[1] != len(nodes):
            sys.exit(f"fold {k}: {R.shape[1]} values vs {len(nodes)} cells")

        q = unfolded(held[:, 0], held[:, 2])
        _, cell = v.nearest(q, nodes)
        ens = R[:, cell]                                               # n_real x n_held
        y, c = held[:, 3], held[:, 4].astype(int)
        p_idw, p_nn = idw(q, unfolded(kept[:, 0], kept[:, 2]), kept[:, 3])
        lo80, hi80 = np.quantile(ens, [0.10, 0.90], axis=0)
        lo95, hi95 = np.quantile(ens, [0.025, 0.975], axis=0)
        lo_c = np.array([cls_int[ci][0] for ci in c])
        hi_c = np.array([cls_int[ci][1] for ci in c])

        pooled["y"].append(y); pooled["cls"].append(c); pooled["muse"].append(ens.mean(0))
        pooled["idw"].append(p_idw); pooled["nn"].append(p_nn)
        pooled["gmean"].append(np.full(len(y), kept[:, 3].mean()))
        pooled["oracle"].append(0.5 * (lo_c + hi_c))
        pooled["crps"].append(crps_ensemble(ens, y))
        pooled["in80"].append((y >= lo80) & (y <= hi80)); pooled["in95"].append((y >= lo95) & (y <= hi95))
        pooled["real_in_class"].append(((ens >= lo_c) & (ens <= hi_c)).mean(0))
        pooled["fold"].append(np.full(len(y), k))
        profiles[k] = {"v": q[:, 1], "y": y, "p10": np.quantile(ens, 0.1, 0), "p50": np.median(ens, 0),
                       "p90": np.quantile(ens, 0.9, 0), "idw": p_idw, "x": held[0, 0]}
        per_bh.append({"borehole": f"P{k}", "x": held[0, 0], "n": len(y), "n_real": R.shape[0],
                       "rmse_muse": np.sqrt(np.mean((ens.mean(0) - y) ** 2)),
                       "rmse_idw": np.sqrt(np.mean((p_idw - y) ** 2)),
                       "cov80": np.mean(pooled["in80"][-1]), "cov95": np.mean(pooled["in95"][-1]),
                       "crps": np.mean(pooled["crps"][-1])})
        print(f"P{k}: {len(y)} samples, {R.shape[0]} realizations, RMSE MUSE {per_bh[-1]['rmse_muse']:.3f} "
              f"IDW {per_bh[-1]['rmse_idw']:.3f}, coverage 80/95 {per_bh[-1]['cov80']:.2f}/{per_bh[-1]['cov95']:.2f}")

    P = {k: np.concatenate(a) for k, a in pooled.items()}
    y = P["y"]
    lo_c = np.array([cls_int[ci][0] for ci in P["cls"]])
    hi_c = np.array([cls_int[ci][1] for ci in P["cls"]])

    def det(pred):
        e = pred - y
        return {"RMSE": np.sqrt(np.mean(e ** 2)), "MAE": np.mean(np.abs(e)), "Bias": np.mean(e),
                "In class": np.mean((pred >= lo_c) & (pred <= hi_c))}

    rows = []
    for name, key in [("MUSE sGs (ensemble mean)", "muse"), ("Anisotropic IDW", "idw"), ("Nearest sample", "nn"),
                      ("Global mean", "gmean"), ("True-class midpoint", "oracle")]:
        r = {"Predictor": name, **det(P[key])}
        if key == "muse":
            r.update({"Cov. 80%": P["in80"].mean(), "Cov. 95%": P["in95"].mean(), "CRPS": P["crps"].mean(),
                      "Real. in class": P["real_in_class"].mean()})
        else:
            # CRPS of a point forecast = MAE
            r.update({"Cov. 80%": np.nan, "Cov. 95%": np.nan, "CRPS": r["MAE"], "Real. in class": np.nan})
        rows.append(r)
    irreducible = np.sqrt(np.mean(((hi_c - lo_c) / np.sqrt(12)) ** 2))

    with open(base / "T8_metrics.csv", "w", newline="") as fcsv:
        w = csv.DictWriter(fcsv, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
    with open(base / "T8_per_borehole.csv", "w", newline="") as fcsv:
        w = csv.DictWriter(fcsv, fieldnames=per_bh[0])
        w.writeheader()
        w.writerows(per_bh)

    def f3(x):
        return "-" if np.isnan(x) else f"{x:.3f}"

    L = ["\\begin{tabular}{lrrrrrrr}", "\\hline",
         "Predictor & RMSE & MAE & Bias & Cov. 80\\% & Cov. 95\\% & CRPS & Mean in class \\\\", "\\hline"]
    for r in rows:
        L.append(f"{r['Predictor']} & {f3(r['RMSE'])} & {f3(r['MAE'])} & {r['Bias']:+.3f} & {f3(r['Cov. 80%'])} & "
                 f"{f3(r['Cov. 95%'])} & {f3(r['CRPS'])} & {f3(r['In class'])} \\\\")
    L += ["\\hline", "\\end{tabular}"]
    (base / "T8_table.tex").write_text("\n".join(L) + "\n")

    print(f"\n{len(y)} held-out samples, {len(per_bh)} folds; irreducible RMSE (uniform within class): {irreducible:.3f}")
    print(f"{'Predictor':<26}{'RMSE':>8}{'MAE':>8}{'Bias':>8}{'Cov80':>8}{'Cov95':>8}{'CRPS':>8}{'InClass':>9}{'RealIn':>8}")
    for r in rows:
        print(f"{r['Predictor']:<26}{r['RMSE']:8.3f}{r['MAE']:8.3f}{r['Bias']:+8.3f}{r['Cov. 80%']:8.3f}"
              f"{r['Cov. 95%']:8.3f}{r['CRPS']:8.3f}{r['In class']:9.3f}{r['Real. in class']:8.3f}")
    json.dump({"n_heldout": int(len(y)), "irreducible_rmse": irreducible,
               "metrics": [{k: (None if isinstance(x, float) and np.isnan(x) else x) for k, x in r.items()} for r in rows]},
              open(base / "T8_summary.json", "w"), indent=2, default=float)

    plot_profiles(profiles, base / "T8_profiles")


def plot_profiles(profiles, out_base, show=(2, 6, 10)):
    plt.rcParams.update({"mathtext.fontset": "stix", "font.family": "serif", "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
                         "font.size": 7.5, "axes.titlesize": 8, "axes.labelsize": 7.5, "xtick.labelsize": 7,
                         "ytick.labelsize": 7, "axes.linewidth": 0.6, "xtick.direction": "in", "ytick.direction": "in",
                         "legend.frameon": False, "pdf.fonttype": 42})
    show = [k for k in show if k in profiles]
    fig, axs = plt.subplots(1, len(show), figsize=(6.85, 3.2), sharey=True)
    for ax, k in zip(np.atleast_1d(axs), show):
        p = profiles[k]
        o = np.argsort(p["v"])
        ax.fill_betweenx(p["v"][o], p["p10"][o], p["p90"][o], color="#2a78d6", alpha=0.22, lw=0,
                         label="MUSE P10-P90")
        ax.plot(p["p50"][o], p["v"][o], color="#2a78d6", lw=1.0, label="MUSE median")
        ax.plot(p["idw"][o], p["v"][o], color="#eb6834", lw=0.9, label="Anisotropic IDW")
        ax.scatter(p["y"], p["v"], s=2, color="#1a1a19", label="Held-out samples", zorder=3)
        ax.set_title(f"P$_{{{k}}}$", pad=3)
        ax.set_xlabel(r"$\phi$ [–]")
        ax.set_xlim(0, 0.85)
    np.atleast_1d(axs)[0].set_ylabel(r"$Z_{\mathrm{rel}}$ [m]")
    h, l = np.atleast_1d(axs)[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=4, fontsize=7, handlelength=1.4, bbox_to_anchor=(0.5, -0.06))
    fig.savefig(out_base.with_suffix(".pdf"), bbox_inches="tight", pad_inches=0.02)
    fig.savefig(out_base.with_suffix(".png"), dpi=300, bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)


if __name__ == "__main__":
    main()
