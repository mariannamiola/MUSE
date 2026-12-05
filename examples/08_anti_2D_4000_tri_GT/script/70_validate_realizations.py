#!/usr/bin/env python3
"""
Validation of the single SIS realizations of MUSE against the reference section.

Usage: python 70_validate_realizations.py [-c truth_validation.json] [-w <work dir>] [-o <output dir>]
                                         [--max-real N]

Requires the realizations exported by muse_compute (--crit SISIM --realizations: <compute>/class_real_<n>.csv,
"realizations" pattern in truth_validation.json). The checks follow the minimum acceptance criteria for
geostatistical realizations (Leuangthong, McLennan and Deutsch, 2004, Natural Resources Research 13(3))
plus the comparison with the reference section, possible in a synthetic case:
  1. data reproduction: class of the realizations in the triangles containing the samples, compared with the
     reference on the same triangle support (a triangle of about 0.45 m contains several 3 cm samples);
  2. proportion reproduction: class proportions of each realization vs samples and reference;
  3. variogram reproduction: indicator variograms of each realization along the layers and across them vs
     the input variogram model of MUSE and the reference (on the same triangle support);
  4. geometry of the bodies: mean length and thickness of the runs of each class (lens size);
  5. accuracy and uncertainty: accuracy and kappa of each realization vs the most probable class and the
     nearest sample; calibration of the class frequencies among the realizations (reliability, ECE) and
     fraction of nodes where the reference class appears in at least one realization.
With a "fold" block in the config the analysis is made on the unfolded section and the maps are drawn in
the real geometry. Outputs: realizations_validation.png, realizations_summary.md / .json in the
_validation folder. Requires numpy, Pillow and matplotlib.
"""
import argparse
import glob
import importlib.util
import json
import os
import re

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection

script_dir = os.path.dirname(os.path.realpath(__file__))
spec = importlib.util.spec_from_file_location("validate", os.path.join(script_dir, "30_validate_truth.py"))
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)

ap = argparse.ArgumentParser()
ap.add_argument("-c", "--config", default=os.path.join(script_dir, "truth_validation.json"))
ap.add_argument("-w", "--work", help="working directory (default: examples/<work_folder>)")
ap.add_argument("-o", "--out", help="output directory (default: <project>/out/validation/_validation)")
ap.add_argument("--max-real", type=int, default=0, help="use at most N realizations (0 = all)")
args = ap.parse_args()

cfg = json.load(open(args.config))
cats, K, ev = cfg["categories"], len(cfg["categories"]), cfg["evaluation"]
fold = cfg.get("fold")
NAMES = {1: "S", 2: "SiS", 3: "G", 4: "CS", 5: "St", 6: "CC", 7: "SaS", 8: "R"}
work = args.work or os.path.join(script_dir, "..", "..", cfg["work_folder"])
project = os.path.join(work, cfg["project_name"])
comp = os.path.join(project, "out", "compute", cfg["compute"]["folder"])
out_dir = args.out or os.path.join(project, "out", "validation", cfg["output"]["dir"])
os.makedirs(out_dir, exist_ok=True)


def shift(x):
    return v.unfold_shift(x, fold) if fold else 0.0 * np.asarray(x)


# ---------------------------------------------------------------- inputs
pattern = cfg["compute"].get("realizations") or f"{cfg['varname']}_real_*.csv"
files = sorted(glob.glob(os.path.join(comp, pattern)), key=lambda f: int(re.findall(r"(\d+)", os.path.basename(f))[-1]))
if not files:
    raise SystemExit(f"No realizations {pattern} in {comp}: run muse_compute --crit SISIM --realizations")
if args.max_real:
    files = files[:args.max_real]
idx_of = {c: i for i, c in enumerate(cats)}
R = np.array([[idx_of.get(int(round(float(x))), -1) for x in open(f)] for f in files])
NR = len(R)

_, data = v.read_muse_csv(os.path.join(script_dir, "..", "data", cfg["samples"]))
s_u = data[:, [0, 2]].copy()
s_u[:, 1] = v.unfold_v(s_u[:, 0], s_u[:, 1], fold) if fold else s_u[:, 1]
s_idx = np.array([idx_of[int(c)] for c in data[:, 4]])
truth, _ = v.load_truth(dict(cfg["truth"], register=False), os.path.join(script_dir, cfg["truth"]["file"]), cats, s_u, s_idx)
V, F = v.read_obj(os.path.join(project, "out", "geometry", "surf", f"{cfg['geometry']['name']}.{cfg['geometry']['ext']}"))
F = np.array(F)
tri_f = V[F][:, :, [0, 2]]
tri_u = tri_f.copy()
tri_u[:, :, 1] = v.unfold_v(tri_u[:, :, 0], tri_u[:, :, 1], fold) if fold else tri_u[:, :, 1]
C_u = tri_u.mean(axis=1)
assert R.shape[1] == len(F), f"{R.shape[1]} values per realization vs {len(F)} mesh triangles"
t_c = truth.lookup(C_u[:, 0], C_u[:, 1])
best = np.array([idx_of[int(round(float(x)))] for x in open(os.path.join(comp, cfg["compute"]["best"]))])
dist, nn_idx = v.nearest(C_u, s_u)
nn = s_idx[nn_idx]
evaluated = (t_c >= 0) & (dist >= ev["exclude_distance"])

# raster of the triangle ids on the unfolded section (all the structural statistics on the triangle support)
ext = cfg["truth"]["extent"]
dh, dv = 0.1, 0.03
h0, h1 = max(ext["hmin"], tri_u[:, :, 0].min()), min(ext["hmax"], tri_u[:, :, 0].max())
v1, v0 = min(ext["vmax"], tri_u[:, :, 1].max()), max(ext["vmin"], tri_u[:, :, 1].min())
grid = {"dh": dh, "dv": dv, "h": np.arange(h0 + dh / 2, h1, dh), "v": np.arange(v1 - dv / 2, v0, -dv)}
tid = v.rasterize(tri_u, np.arange(len(F)), np.arange(len(F)), grid, -1)
inside = tid >= 0
inside[inside] = t_c[tid[inside]] >= 0                   # same support for reference and realizations


def to_grid(vals):
    G = np.full(tid.shape, -1, dtype=int)
    G[inside] = vals[tid[inside]]
    return G


lags_h = np.unique(np.r_[np.arange(1, 10), np.arange(10, int(20 / dh) + 1, 5)])
lags_v = np.arange(1, int(2.4 / dv) + 1)


def stats(G):
    return {"vh": np.array([v.indicator_variogram(G, k, lags_h, 1) for k in range(K)]),
            "vv": np.array([v.indicator_variogram(G, k, lags_v, 0) for k in range(K)]),
            "run_h": v.mean_run_lengths(G, K, 1, dh), "run_v": v.mean_run_lengths(G, K, 0, dv),
            "prop": np.bincount(G[G >= 0], minlength=K) / max((G >= 0).sum(), 1)}


st_ref, st_best, st_nn = stats(to_grid(t_c)), stats(to_grid(best)), stats(to_grid(nn))
st_r = [stats(to_grid(r)) for r in R]
stack = {key: np.array([s[key] for s in st_r]) for key in st_ref}

# input variogram models (directions 90 = along the layers, 0 = across), MUSE convention for the ranges
model = {}
vdir = glob.glob(os.path.join(project, "out", "vario", f"{cfg['varname']}*DIR2D"))[0]
for c in cats:
    fj = [f for f in glob.glob(os.path.join(vdir, f"{cfg['varname']}{c}*.json"))
          if re.fullmatch(rf"{cfg['varname']}{c}(_.*)?\.json", os.path.basename(f))][0]
    fits = {int(round(f["degree_direction"])) % 180: f for f in json.load(open(fj))["fit_experimental_vario"]}
    model[c] = {"h": fits.get(90), "v": fits.get(0)}


def gamma_model(f, h):
    if f is None:
        return np.full(len(h), np.nan)
    c0, c, r = f["nugget"], f["sill"] - f["nugget"], max(f["range"], 1e-9)
    if f["type"].lower().startswith("sph"):
        g = np.where(h < r, c * (1.5 * h / r - 0.5 * (h / r) ** 3), c)
    elif f["type"].lower().startswith("gau"):
        g = c * (1 - np.exp(-(h / (r / np.sqrt(3))) ** 2))
    else:                                                  # exponential, practical range r
        g = c * (1 - np.exp(-3 * h / r))
    return g + c0


# ---------------------------------------------------------------- checks
# 1. data reproduction (triangle containing each sample)
H, Vv = grid["h"], grid["v"]
jc = np.floor((s_u[:, 0] - (H[0] - dh / 2)) / dh).astype(int)
ic = np.floor(((Vv[0] + dv / 2) - s_u[:, 1]) / dv).astype(int)
ok = (jc >= 0) & (jc < tid.shape[1]) & (ic >= 0) & (ic < tid.shape[0])
s_tri = np.full(len(s_u), -1)
s_tri[ok] = tid[ic[ok], jc[ok]]
has = s_tri >= 0
data_repr_real = (R[:, s_tri[has]] == s_idx[has][None, :]).mean()
data_repr_ref = (t_c[s_tri[has]] == s_idx[has]).mean()

# 5. accuracy of the single realizations, calibration of the ensemble
t = t_c[evaluated]
acc_r = np.array([(r[evaluated] == t).mean() for r in R])
kap_r = np.array([v.classification_metrics(v.confusion(t, r[evaluated], K))["kappa"] for r in R])
acc_best = (best[evaluated] == t).mean()
kap_best = v.classification_metrics(v.confusion(t, best[evaluated], K))["kappa"]
acc_nn = (nn[evaluated] == t).mean()
kap_nn = v.classification_metrics(v.confusion(t, nn[evaluated], K))["kappa"]
freq = np.stack([(R[:, evaluated] == k).mean(axis=0) for k in range(K)], axis=1)       # nodes x classes
O = np.eye(K)[t]
nb = 10
b = np.clip((freq.ravel() * nb).astype(int), 0, nb - 1)
cnt = np.bincount(b, minlength=nb)
with np.errstate(invalid="ignore"):
    mean_f = np.bincount(b, weights=freq.ravel(), minlength=nb) / cnt
    obs_f = np.bincount(b, weights=O.ravel(), minlength=nb) / cnt
ece = float(np.nansum(cnt / cnt.sum() * np.abs(obs_f - mean_f)))
coverage = float((freq[np.arange(len(t)), t] > 0).mean())
p_true = float(freq[np.arange(len(t)), t].mean())

summary = {
    "n_realizations": NR, "evaluated_nodes": int(evaluated.sum()),
    "data_reproduction": {"realizations": float(data_repr_real), "reference_same_support": float(data_repr_ref),
                          "n_samples_in_mesh": int(has.sum())},
    "proportions": {NAMES[c]: {"samples": float(np.mean(s_idx == k)), "reference": float(st_ref["prop"][k]),
                               "realizations_mean": float(stack["prop"][:, k].mean()),
                               "realizations_std": float(stack["prop"][:, k].std()),
                               "most_probable": float(st_best["prop"][k])} for k, c in enumerate(cats)},
    "variogram_rmse": {NAMES[c]: {"realizations_h": float(np.sqrt(np.nanmean((np.nanmedian(stack["vh"][:, k], 0) - st_ref["vh"][k]) ** 2))),
                                  "most_probable_h": float(np.sqrt(np.nanmean((st_best["vh"][k] - st_ref["vh"][k]) ** 2))),
                                  "realizations_v": float(np.sqrt(np.nanmean((np.nanmedian(stack["vv"][:, k], 0) - st_ref["vv"][k]) ** 2))),
                                  "most_probable_v": float(np.sqrt(np.nanmean((st_best["vv"][k] - st_ref["vv"][k]) ** 2)))}
                       for k, c in enumerate(cats)},
    "run_lengths_m": {NAMES[c]: {"reference_h": float(st_ref["run_h"][k]), "realizations_h": float(np.nanmean(stack["run_h"][:, k])),
                                 "most_probable_h": float(st_best["run_h"][k]), "reference_v": float(st_ref["run_v"][k]),
                                 "realizations_v": float(np.nanmean(stack["run_v"][:, k])),
                                 "most_probable_v": float(st_best["run_v"][k])} for k, c in enumerate(cats)},
    "accuracy": {"realizations_mean": float(acc_r.mean()), "realizations_std": float(acc_r.std()),
                 "kappa_realizations_mean": float(kap_r.mean()), "kappa_realizations_std": float(kap_r.std()),
                 "most_probable": float(acc_best), "kappa_most_probable": float(kap_best),
                 "nearest_sample": float(acc_nn), "kappa_nearest_sample": float(kap_nn)},
    "ensemble": {"ece_class_frequencies": ece, "coverage_reference_class": coverage,
                 "mean_frequency_of_reference_class": p_true},
}
json.dump(summary, open(os.path.join(out_dir, "realizations_summary.json"), "w"), indent=2)

L = [f"Realizations: {NR}; evaluated nodes: {evaluated.sum()} (>= {ev['exclude_distance']} m from the samples).", "",
     "| Check | Result |", "|---|---|",
     f"| Data reproduction (class of the triangle containing each sample) | realizations {data_repr_real:.3f}; reference on the same support {data_repr_ref:.3f} |",
     f"| Accuracy single realizations (mean +- std) | {acc_r.mean():.3f} +- {acc_r.std():.3f} (kappa {kap_r.mean():.3f} +- {kap_r.std():.3f}) |",
     f"| Accuracy most probable class / nearest sample | {acc_best:.3f} / {acc_nn:.3f} (kappa {kap_best:.3f} / {kap_nn:.3f}) |",
     f"| Ensemble: ECE of the class frequencies | {ece:.3f} |",
     f"| Ensemble: reference class present in >= 1 realization | {coverage:.3f} of the nodes |", "",
     "| Class | Proportion samples | reference | realizations (mean +- std) | most probable | Run length along / across (m): reference | realizations | most probable | Variogram RMSE along: realizations | most probable |",
     "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
for k, c in enumerate(cats):
    p, rl, vr = summary["proportions"][NAMES[c]], summary["run_lengths_m"][NAMES[c]], summary["variogram_rmse"][NAMES[c]]
    L.append(f"| {NAMES[c]} | {p['samples']:.3f} | {p['reference']:.3f} | {p['realizations_mean']:.3f} +- {p['realizations_std']:.3f} | "
             f"{p['most_probable']:.3f} | {rl['reference_h']:.2f} / {rl['reference_v']:.2f} | {rl['realizations_h']:.2f} / {rl['realizations_v']:.2f} | "
             f"{rl['most_probable_h']:.2f} / {rl['most_probable_v']:.2f} | {vr['realizations_h']:.4f} | {vr['most_probable_h']:.4f} |")
open(os.path.join(out_dir, "realizations_summary.md"), "w").write("\n".join(L) + "\n")
print("\n".join(L))

# ---------------------------------------------------------------- figure
colors = ["#%02x%02x%02x" % tuple(cfg["truth"]["palette"][str(c)]) for c in cats]
INK, MUTED, GREY = "#0b0b0b", "#52514e", "#e4e3df"
C_REAL, C_BEST, C_NN, C_MODEL = "#2a78d6", "#1baf7a", "#eb6834", "#8a8984"
plt.rcParams.update({"font.size": 8, "axes.edgecolor": "#b5b4ae", "xtick.color": MUTED, "ytick.color": MUTED,
                     "axes.labelcolor": MUTED, "axes.spines.top": False, "axes.spines.right": False})
show = [c for c in cats if c not in (1, 8)]              # classes inside the section (not cover / substrate)
fig = plt.figure(figsize=(15, 22), constrained_layout=True)
gs = fig.add_gridspec(6, 6, height_ratios=[1, 1, 1.05, 0.9, 0.9, 1.05])


def section(ax, vals, title):
    fc = [colors[x] if x >= 0 else GREY for x in vals]
    ax.add_collection(PolyCollection(tri_f, facecolors=fc, edgecolors="face", linewidths=0.1))
    ax.autoscale()
    ax.set_aspect("equal")
    ax.set_title(title, loc="left", fontsize=8.5)
    ax.tick_params(labelsize=7)


for j, (vals, title) in enumerate(((t_c, "(a) Reference"), (best, "(b) MUSE most probable class"),
                                   (R[0], "(c) MUSE realization 1"), (R[min(1, NR - 1)], "(d) MUSE realization 2"))):
    section(fig.add_subplot(gs[j // 2, 3 * (j % 2):3 * (j % 2) + 3]), vals, title)

# (e) proportions
ax = fig.add_subplot(gs[2, :3])
pos = np.arange(K)
ax.boxplot([stack["prop"][:, k] for k in range(K)], positions=pos, widths=0.5, showfliers=False,
           medianprops={"color": C_REAL}, boxprops={"color": C_REAL}, whiskerprops={"color": C_REAL}, capprops={"color": C_REAL})
ax.plot(pos, st_ref["prop"], "o", color=INK, ms=5, label="reference")
ax.plot(pos, [np.mean(s_idx == k) for k in range(K)], "s", mfc="none", mec=C_NN, ms=6, label="samples")
ax.plot(pos, st_best["prop"], "^", color=C_BEST, ms=5, label="most probable class")
ax.set_xticks(pos, [NAMES[c] for c in cats])
ax.set_ylabel("proportion")
ax.legend(frameon=False, fontsize=7)
ax.set_title(f"(e) Proportions: {NR} realizations (boxes) vs reference, samples and most probable class", loc="left", fontsize=8.5)

# (f) accuracy of the realizations
ax = fig.add_subplot(gs[2, 3:])
ax.hist(acc_r, bins=min(20, max(5, NR // 3)), color=C_REAL, alpha=0.8, label="single realizations")
for val, lab, col in ((acc_best, "most probable class", C_BEST), (acc_nn, "nearest sample", C_NN)):
    ax.axvline(val, color=col, lw=2, label=f"{lab} ({val:.3f})")
ax.set_xlabel("accuracy vs reference")
ax.set_ylabel("number of realizations")
ax.legend(frameon=False, fontsize=7)
ax.set_title(f"(f) Accuracy of the single realizations: {acc_r.mean():.3f} +- {acc_r.std():.3f}", loc="left", fontsize=8.5)

# (g, h) indicator variograms
for row, (key, lags, step, mkey, lab) in enumerate((("vh", lags_h, dh, "h", "along the layers"),
                                                     ("vv", lags_v, dv, "v", "across the layers"))):
    for j, c in enumerate(show):
        k = cats.index(c)
        ax = fig.add_subplot(gs[3 + row, j])
        x = lags * step
        q10, q50, q90 = np.nanpercentile(stack[key][:, k], [10, 50, 90], axis=0)
        ax.fill_between(x, q10, q90, color=C_REAL, alpha=0.25, lw=0, label="realizations P10-P90")
        ax.plot(x, q50, color=C_REAL, lw=1.4, label="realizations median")
        ax.plot(x, st_ref[key][k], color=INK, lw=1.6, label="reference")
        ax.plot(x, st_best[key][k], color=C_BEST, lw=1.0, ls=":", label="most probable class")
        ax.plot(x, gamma_model(model[c][mkey], x), color=C_MODEL, lw=1.2, ls="--", label="input model")
        ax.set_title(f"{'(g)' if row == 0 else '(h)'} {NAMES[c]}, {lab}" if j == 0 else f"{NAMES[c]}", loc="left", fontsize=8.5)
        ax.set_xlabel("lag (m)", fontsize=7)
        ax.tick_params(labelsize=6.5)
        if j == 0 and row == 0:
            ax.legend(frameon=False, fontsize=6)

# (i) run lengths along the layers
ax = fig.add_subplot(gs[5, :3])
pos = np.arange(len(show))
ks = [cats.index(c) for c in show]
ax.boxplot([stack["run_h"][:, k] for k in ks], positions=pos, widths=0.5, showfliers=False,
           medianprops={"color": C_REAL}, boxprops={"color": C_REAL}, whiskerprops={"color": C_REAL}, capprops={"color": C_REAL})
ax.plot(pos, st_ref["run_h"][ks], "o", color=INK, ms=5, label="reference")
ax.plot(pos, st_best["run_h"][ks], "^", color=C_BEST, ms=5, label="most probable class")
ax.plot(pos, st_nn["run_h"][ks], "s", mfc="none", mec=C_NN, ms=6, label="nearest sample")
ax.set_xticks(pos, [NAMES[c] for c in show])
ax.set_ylabel("mean length of the bodies along the layers (m)")
ax.legend(frameon=False, fontsize=7)
ax.set_title("(i) Geometry of the bodies: realizations (boxes) vs reference and smooth estimates", loc="left", fontsize=8.5)

# (j) calibration of the ensemble
ax = fig.add_subplot(gs[5, 3:])
ax.plot([0, 1], [0, 1], color="#b5b4ae", lw=1)
okb = cnt > 0
ax.plot(mean_f[okb], obs_f[okb], "o-", color=C_REAL, lw=1.5)
ax.set_xlabel("frequency of the class among the realizations")
ax.set_ylabel("observed frequency in the reference")
ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.set_aspect("equal")
ax.set_title(f"(j) Calibration of the ensemble (ECE {ece:.3f});\nreference class in >= 1 realization: "
             f"{100 * coverage:.1f} % of the nodes", loc="left", fontsize=8.5)

fig.savefig(os.path.join(out_dir, "realizations_validation.png"), dpi=140)
print(os.path.join(out_dir, "realizations_validation.png"))
