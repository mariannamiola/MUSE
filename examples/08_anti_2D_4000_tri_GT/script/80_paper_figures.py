#!/usr/bin/env python3
"""
Publication figures for the validation of MUSE SIS against the reference section (examples
06_sec_2D_4000_tri_GT and 08_anti_2D_4000_tri_GT).

Usage: python 80_paper_figures.py [-c truth_validation.json] [-w <work dir>] [-o <output dir>] [--max-real N]

Requires the single realizations (muse_compute --crit SISIM --realizations) and the class probabilities of
MUSE. The comparisons are the ones usually shown for sequential indicator simulation:
  fig1_maps            reference on the whole section and, on a window of the hinge (config key fig1_zoom,
                       default x 48-66 m, z 19.5-40.5 m): reference, most probable class, nearest sample and
                       anisotropic IDW of the indicators (fig1_window.json: accuracy of each estimate in the
                       window and fraction of the errors shared by the three)
  figS1_maps_full      reference and the three estimates on the whole section, with their accuracy
  fig2_probabilities   conditional probability of each class P(k | data), normalized entropy and errors of the
                       most probable class
  fig3_reliability     reliability of the conditional probabilities, per class and pooled: MUSE vs IDW; the
                       nearest sample gives 0/1 probabilities (Gneiting and Raftery, 2007, proper scores)
  fig4_proportions     class proportions of the realizations vs reference, samples and estimates
                       (minimum acceptance criteria, Leuangthong et al., 2004)
  fig5_bodies          length-weighted length (along the layers) and thickness (across) of the bodies, sum(L^2)/sum(L),
                       in stratigraphic coordinates, and connectivity
                       Gamma, the probability that two cells of the same class are connected (Renard and
                       Allard, 2013): realizations as distributions, estimates as single values
  fig6_confusion       confusion matrices normalized by reference class (recall on the diagonal): most probable
                       class, single realizations (pooled), IDW, nearest sample
  fig7_errors          per class omission error (false negatives, 1 - recall) and commission error (false
                       positives, 1 - precision): realizations as distributions, estimates as single values
  fig8_fp_fn           maps of true positives, false positives and false negatives of each class for the most
                       probable class of MUSE
  table_metrics        .md and .tex: classification and probabilistic scores; position of the reference in the
                       distribution of the realizations for proportions and body statistics; per class
                       precision, recall, omission and commission errors (table_classes) and confusion
                       matrices (confusion_<method>.csv, counts: rows = reference, columns = estimate)
With a "fold" block in the config, statistics are computed on the unfolded section and maps are drawn in the
real geometry. Figures are saved as vector PDF and 300 dpi PNG (width 17 cm) in <project>/out/validation/_paper.
Requires numpy, Pillow and matplotlib.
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
from matplotlib.collections import PolyCollection, LineCollection
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Patch
from matplotlib.lines import Line2D

IDW_K, IDW_POWER = 32, 2.0
CM = 1 / 2.54

script_dir = os.path.dirname(os.path.realpath(__file__))
spec = importlib.util.spec_from_file_location("validate", os.path.join(script_dir, "30_validate_truth.py"))
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)

ap = argparse.ArgumentParser()
ap.add_argument("-c", "--config", default=os.path.join(script_dir, "truth_validation.json"))
ap.add_argument("-w", "--work", help="working directory (default: examples/<work_folder>)")
ap.add_argument("-o", "--out", help="output directory (default: <project>/out/validation/_paper)")
ap.add_argument("--max-real", type=int, default=0, help="use at most N realizations (0 = all)")
args = ap.parse_args()

cfg = json.load(open(args.config))
cats, K, ev = cfg["categories"], len(cfg["categories"]), cfg["evaluation"]
fold = cfg.get("fold")
NAMES = {1: "S", 2: "SiS", 3: "G", 4: "CS", 5: "St", 6: "CC", 7: "SaS", 8: "R"}
work = args.work or os.path.join(script_dir, "..", "..", cfg["work_folder"])
project = os.path.join(work, cfg["project_name"])
comp = os.path.join(project, "out", "compute", cfg["compute"]["folder"])
out_dir = args.out or os.path.join(project, "out", "validation", "_paper")
os.makedirs(out_dir, exist_ok=True)


def shift(x):
    return v.unfold_shift(x, fold) if fold else 0.0 * np.asarray(x)


# ================================================================ data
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
s_u[:, 1] -= shift(s_u[:, 0])
s_idx = np.array([idx_of[int(c)] for c in data[:, 4]])
prior = np.bincount(s_idx, minlength=K) / len(s_idx)
truth, _ = v.load_truth(dict(cfg["truth"], register=False), os.path.join(script_dir, cfg["truth"]["file"]), cats, s_u, s_idx)
V, F = v.read_obj(os.path.join(project, "out", "geometry", "surf", f"{cfg['geometry']['name']}.{cfg['geometry']['ext']}"))
F = np.array(F)
tri_f = V[F][:, :, [0, 2]]
tri_u = tri_f.copy()
tri_u[:, :, 1] -= shift(tri_u[:, :, 0])
C_u = tri_u.mean(axis=1)
t_c = truth.lookup(C_u[:, 0], C_u[:, 1])
P_muse = np.column_stack([np.loadtxt(os.path.join(comp, cfg["compute"]["pdf"].format(cat=c))) for c in cats])
P_muse /= P_muse.sum(axis=1, keepdims=True)
best = np.array([idx_of[int(round(float(x)))] for x in open(os.path.join(comp, cfg["compute"]["best"]))])
dist, nn_idx = v.nearest(C_u, s_u)
nn = s_idx[nn_idx]
P_nn = np.eye(K)[nn]

# anisotropic IDW of the indicators (anisotropy of the MUSE ellipse of the most frequent class)
vdir = glob.glob(os.path.join(project, "out", "vario", f"{cfg['varname']}*DIR2D"))[0]
k_main = cats[int(np.argmax(prior))]
fj = [f for f in glob.glob(os.path.join(vdir, f"{cfg['varname']}{k_main}*.json"))
      if re.fullmatch(rf"{cfg['varname']}{k_main}(_.*)?\.json", os.path.basename(f))][0]
ell = json.load(open(fj))["summary_local"]
a_h, a_v = ell["max_semiaxis"], ell["min_semiaxis"]
qs, ss = C_u / [a_h, a_v], s_u / [a_h, a_v]
P_idw = np.zeros((len(C_u), K))
for s0 in range(0, len(qs), 1024):
    d2 = ((qs[s0:s0 + 1024, None, :] - ss[None, :, :]) ** 2).sum(axis=2)
    nb = np.argpartition(d2, IDW_K, axis=1)[:, :IDW_K]
    dn = np.sqrt(np.take_along_axis(d2, nb, axis=1))
    w = 1.0 / np.maximum(dn, 1e-9) ** IDW_POWER
    for k in range(K):
        P_idw[s0:s0 + 1024, k] = (w * (s_idx[nb] == k)).sum(axis=1)
P_idw /= P_idw.sum(axis=1, keepdims=True)
idw = P_idw.argmax(axis=1)

evaluated = (t_c >= 0) & (dist >= ev["exclude_distance"])
t = t_c[evaluated]

# simulation parameters recorded by muse_compute (JSON "simulation" and "search" blocks, if present)
RUN_INFO = ""
for fj in glob.glob(os.path.join(comp, "*.json")):
    meta = json.load(open(fj))
    if "search" in meta:
        sim_, se = meta.get("simulation", {}), meta["search"]
        RUN_INFO = (f"SIS: {sim_.get('n_iterations')} simulations, seed {se['seed']}, input {se['n_input_data']}, "
                    f"simulated {se['n_simulated_data']}, octant {se['octant_search']}, scale radius {se['scale_radius']}, "
                    f"neighbour filter {se['neigh_filter']} ({os.path.basename(fj)}).")
        break

# raster of the triangle ids on the unfolded section: body statistics on the same (triangle) support
ext = cfg["truth"]["extent"]
dh, dv = 0.1, 0.03
h0, h1 = max(ext["hmin"], tri_u[:, :, 0].min()), min(ext["hmax"], tri_u[:, :, 0].max())
vt, vb = min(ext["vmax"], tri_u[:, :, 1].max()), max(ext["vmin"], tri_u[:, :, 1].min())
grid = {"dh": dh, "dv": dv, "h": np.arange(h0 + dh / 2, h1, dh), "v": np.arange(vt - dv / 2, vb, -dv)}
tid = v.rasterize(tri_u, np.arange(len(F)), np.arange(len(F)), grid, -1)
inside = tid >= 0
inside[inside] = t_c[tid[inside]] >= 0


def to_grid(vals):
    G = np.full(tid.shape, -1, dtype=int)
    G[inside] = vals[tid[inside]]
    return G


def component_sizes(mask):
    """Sizes of the 4-connected components of a boolean raster (run-based union-find, numpy only)."""
    runs_rows, starts, ends = [], [], []
    for i, row in enumerate(mask):
        d = np.diff(np.r_[0, row.astype(np.int8), 0])
        s, e = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
        runs_rows.append((len(starts), len(starts) + len(s)))
        starts.extend(s)
        ends.extend(e)
    n = len(starts)
    if n == 0:
        return np.zeros(0)
    starts, ends = np.array(starts), np.array(ends)
    parent = np.arange(n)

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for (a0, a1), (b0, b1) in zip(runs_rows[:-1], runs_rows[1:]):
        i, j = a0, b0
        while i < a1 and j < b1:
            if starts[i] < ends[j] and starts[j] < ends[i]:
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[max(ri, rj)] = min(ri, rj)
            if ends[i] < ends[j]:
                i += 1
            else:
                j += 1
    roots = np.array([find(a) for a in range(n)])
    return np.bincount(roots, weights=ends - starts)[np.unique(roots)]


def weighted_run_lengths(G, axis, step):
    """Length-weighted mean run length of each class along axis, sum(L^2) / sum(L): the length of the run that
    contains a random cell of the class. Unlike the plain mean run length, it is not dominated by the short
    fragments that the jagged contacts (triangle edges on the raster) create near the class boundaries."""
    s1, s2 = np.zeros(K), np.zeros(K)
    for line in (G if axis == 1 else G.T):
        change = np.flatnonzero(np.diff(line)) + 1
        starts, ends = np.r_[0, change], np.r_[change, len(line)]
        c = line[starts]
        ok = c >= 0
        L = (ends - starts)[ok] * step
        np.add.at(s1, c[ok], L)
        np.add.at(s2, c[ok], L ** 2)
    with np.errstate(invalid="ignore"):
        return s2 / s1


def body_stats(G):
    """length-weighted body length along the layers and thickness across them, connectivity Gamma per class
    (stratigraphic coordinates; the reference is the class at the same mesh cells, so all maps share the support)"""
    run_h = weighted_run_lengths(G, 1, dh)
    run_v = weighted_run_lengths(G, 0, dv)
    gamma = np.full(K, np.nan)
    for k in range(K):
        sz = component_sizes(G == k)
        if sz.sum() > 0:
            gamma[k] = (sz ** 2).sum() / sz.sum() ** 2
    prop = np.bincount(G[G >= 0], minlength=K) / max((G >= 0).sum(), 1)
    return {"prop": prop, "length": run_h, "thickness": run_v, "gamma": gamma}


st_ref = body_stats(to_grid(t_c))
st_est = {"most probable": body_stats(to_grid(best)), "nearest sample": body_stats(to_grid(nn)),
          "IDW": body_stats(to_grid(idw))}
st_r = [body_stats(to_grid(r)) for r in R]
stack = {key: np.array([s[key] for s in st_r]) for key in st_ref}

# body statistics (values quoted in the text): reference, single estimates, median and P5-P95 of the realizations
with open(os.path.join(out_dir, "bodies.json"), "w") as fo:
    json.dump({NAMES[c]: {key: {"reference": float(st_ref[key][k]),
                                **{e: float(st_est[e][key][k]) for e in st_est},
                                "realizations_median": float(np.nanmedian(stack[key][:, k])),
                                "realizations_p5": float(np.nanpercentile(stack[key][:, k], 5)),
                                "realizations_p95": float(np.nanpercentile(stack[key][:, k], 95))}
                          for key in st_ref}
               for k, c in enumerate(cats)}, fo, indent=1)

# ================================================================ style
COL = {"reference": "#1a1a19", "realizations": "#2a78d6", "most probable": "#1d4f91",
       "IDW": "#5f5e5a", "nearest sample": "#e8582a", "samples": "#8a8984"}      # palette of the paper figures
FILLED = ("most probable",)                                                     # filled markers (MUSE)
MARK = {"most probable": "^", "IDW": "D", "nearest sample": "s", "samples": "o"}
CLASS_COL = ["#%02x%02x%02x" % tuple(cfg["truth"]["palette"][str(c)]) for c in cats]
GREY = "#e4e3df"
INK = "#0b0b0b"
# probabilities: light (not white, so that the domain is visible) to dark, perceptually ordered
PROB_CMAP = LinearSegmentedColormap.from_list("prob", ["#f4f1e6", "#c7e3d4", "#6cb8b6", "#2f7fa8", "#23466f", "#14213d"])
ENT_CMAP = LinearSegmentedColormap.from_list("entropy", ["#f6f2ec", "#f1c9a8", "#e08d64", "#b4503d", "#6b2333"])
# outline of the domain: edges of the mesh shared by one triangle only
_e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1)
_u, _n = np.unique(_e, axis=0, return_counts=True)
OUTLINE = V[_u[_n == 1]][:, :, [0, 2]]
# style of the paper figures: serif, full frame, ticks inside, panel letters only (identifiers inside the panels)
plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
                     "mathtext.fontset": "stix", "font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8,
                     "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 7, "axes.linewidth": 0.6,
                     "axes.edgecolor": "#5f5e5a", "xtick.color": "#1a1a19", "ytick.color": "#1a1a19",
                     "axes.labelcolor": "#1a1a19", "axes.spines.top": False, "axes.spines.right": False,
                     "xtick.direction": "in", "ytick.direction": "in", "legend.frameon": False,
                     "pdf.fonttype": 42, "savefig.bbox": "tight", "savefig.pad_inches": 0.02})
inner = [c for c in cats if c not in (1, 8)]          # bodies inside the section (not cover / substrate)


def save(fig, name):
    for ext_ in ("pdf", "png"):
        fig.savefig(os.path.join(out_dir, f"{name}.{ext_}"), dpi=300)
    plt.close(fig)
    print(os.path.join(out_dir, name + ".pdf"))


def label(ax, letter, tag=None):
    """panel letter as title; optional short identifier inside the panel, top left"""
    ax.set_title(letter, pad=3)
    if tag:
        ax.text(0.02, 0.97, tag, transform=ax.transAxes, va="top", ha="left", fontsize=7, zorder=10,
                bbox=dict(facecolor="white", edgecolor="none", alpha=0.85, pad=0.8))


def section(ax, facecolors=None, values=None, cmap=None, clim=None):
    if values is not None:
        pc = PolyCollection(tri_f, array=values, cmap=cmap, edgecolors="face", linewidths=0.05)
        pc.set_clim(*clim)
    else:
        pc = PolyCollection(tri_f, facecolors=facecolors, edgecolors="face", linewidths=0.05)
    pc.set_rasterized(True)      # ~23,000 triangles per panel: raster maps (at the savefig dpi), vector text and axes
    ax.add_collection(pc)
    ax.add_collection(LineCollection(OUTLINE, colors=INK, linewidths=0.6, alpha=0.45))
    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.tick_params(length=2)
    return pc


def class_colors(vals):
    return [CLASS_COL[x] if x >= 0 else GREY for x in vals]


# style of the variography figures of the paper (figs 1 and 5) of the variography figures 
P_INK, P_INK2, P_GRID, P_BLUE, P_ORANGE = "#1a1a19", "#5f5e5a", "#c9c8c2", "#2a78d6", "#e8582a"
COL5 = {"reference": P_INK, "realizations": P_BLUE, "most probable": "#1d4f91", "nearest sample": P_ORANGE,
        "IDW": P_INK2}
PAPER_RC = {"font.family": "serif", "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
            "mathtext.fontset": "stix", "font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8,
            "axes.linewidth": 0.6, "axes.edgecolor": P_INK2, "axes.labelcolor": P_INK, "xtick.color": P_INK,
            "ytick.color": P_INK, "xtick.labelsize": 7, "ytick.labelsize": 7, "xtick.direction": "in",
            "ytick.direction": "in", "axes.spines.top": False, "axes.spines.right": False, "legend.fontsize": 7,
            "legend.frameon": False}


# ================================================================ fig 1: maps
# fig 1: (a) reference on the whole section, with the boreholes and the window of the hinge (between two boreholes);
# (b-e) on the window: reference, most probable class of MUSE, nearest sample, anisotropic IDW of the indicators.
# The three estimates err at the same places (lateral terminations of the lenses between the boreholes).
# figS1_maps_full: reference and the three estimates on the whole section, with their accuracy (supplementary).
# Single realizations are not shown: their geometry is summarized in fig 5 (bodies) and fig 7 (errors).
ZOOM = cfg.get("fig1_zoom", {"x": [48.0, 66.0], "z": [19.5, 40.5]})   # hinge, between two boreholes
acc = lambda e: (e[evaluated] == t).mean()
bh = []                                               # boreholes: (x, z top, z bottom) in the real geometry
for xb in np.unique(np.round(data[:, 0], 2)):
    zb = data[np.isclose(data[:, 0], xb, atol=0.01), 2]
    bh.append((xb, zb.max(), zb.min()))


def boreholes(ax, lw):
    for xb, zt, zb in bh:
        ax.plot([xb, xb], [zt, zb], color=P_INK, lw=lw, solid_capstyle="butt", zorder=5)


maps = [(t_c, "Reference", None), (best, "MUSE SIS, most probable class", acc(best)),
        (nn, "Nearest sample", acc(nn)), (idw, "Anisotropic IDW of the indicators", acc(idw))]
(x0, x1), (z0, z1) = ZOOM["x"], ZOOM["z"]
class_legend = ([Patch(fc=c, ec="#b5b4ae", lw=0.4) for c in CLASS_COL] + [Line2D([], [], color=P_INK, lw=1.0)],
                [NAMES[c] for c in cats] + ["boreholes"])

# accuracy of the estimates in the window and errors shared by the three (values quoted in the text)
C_f = tri_f.mean(axis=1)
win = evaluated & (C_f[:, 0] >= x0) & (C_f[:, 0] <= x1) & (C_f[:, 1] >= z0) & (C_f[:, 1] <= z1)
win_stats = {"window": ZOOM, "n_nodes": int(win.sum()),
             **{name: {"accuracy": float((e[win] == t_c[win]).mean())}
                for name, e in (("most probable", best), ("nearest sample", nn), ("IDW", idw))}}
allwrong = win & (best != t_c) & (nn != t_c) & (idw != t_c)
win_stats["errors_shared_by_the_three"] = float(allwrong.sum() / max((win & (best != t_c)).sum(), 1))
with open(os.path.join(out_dir, "fig1_window.json"), "w") as fo:
    json.dump(win_stats, fo, indent=1)
print("fig 1 window:", json.dumps(win_stats))

with plt.rc_context(PAPER_RC):
    fig = plt.figure(figsize=(17 * CM, 12.0 * CM), constrained_layout=True)
    gs = fig.add_gridspec(2, 1, height_ratios=[1.25, 1.0])
    gt = gs[0].subgridspec(1, 3, width_ratios=[2.0, 0.02, 0.55])
    gb = gs[1].subgridspec(1, 4)
    ax = fig.add_subplot(gt[0])
    section(ax, class_colors(t_c))
    boreholes(ax, 0.5)
    ax.add_patch(plt.Rectangle((x0, z0), x1 - x0, z1 - z0, fill=False, ec=P_INK, lw=0.8, zorder=6))
    ax.set_title("(a)", pad=3)
    ax.tick_params(direction="in", length=2)
    ax.set_xlabel("x [m]")
    ax.set_ylabel("z [m]")
    axl = fig.add_subplot(gt[2])
    axl.axis("off")
    axl.legend(*class_legend, loc="center left", handlelength=1.4, labelspacing=0.45, borderaxespad=0)
    axs = [fig.add_subplot(gb[c]) for c in range(4)]
    for k, (ax, (vals, _, _)) in enumerate(zip(axs, maps)):
        section(ax, class_colors(vals))
        boreholes(ax, 1.0)
        ax.set_xlim(x0, x1)
        ax.set_ylim(z0, z1)
        ax.yaxis.set_major_locator(plt.MultipleLocator(5))
        ax.xaxis.set_major_locator(plt.MultipleLocator(5))
        ax.set_title(f"({chr(98 + k)})", pad=3)
        ax.tick_params(direction="in", length=2)
        ax.set_xlabel("x [m]")
        if k:
            ax.tick_params(labelleft=False)
    axs[0].set_ylabel("z [m]")
    save(fig, "fig1_maps")

    # supplementary: reference and estimates on the whole section, with their accuracy
    fig, axs = plt.subplots(2, 2, figsize=(17 * CM, 10.6 * CM), constrained_layout=True, sharex=True, sharey=True)
    for k, (ax, (vals, name, a)) in enumerate(zip(axs.ravel(), maps)):
        section(ax, class_colors(vals))
        boreholes(ax, 0.5)
        ax.set_title(f"({chr(97 + k)}) {name}" + (f" (accuracy {a:.2f})" if a is not None else ""), pad=3)
        ax.tick_params(direction="in", length=2)
    for ax in axs[-1]:
        ax.set_xlabel("x [m]")
    for ax in axs[:, 0]:
        ax.set_ylabel("z [m]")
    fig.legend(*class_legend, loc="outside lower center", ncol=K + 1, handlelength=1.2, columnspacing=1.0)
    save(fig, "figS1_maps_full")

# ================================================================ fig 2: conditional probabilities
H = v.entropy(P_muse)
fig, axs = plt.subplots(5, 2, figsize=(17 * CM, 21 * CM), constrained_layout=True, sharex=True, sharey=True)
for j, c in enumerate(cats):
    ax = axs.ravel()[j]
    pc = section(ax, values=P_muse[:, j], cmap=PROB_CMAP, clim=(0, 1))
    label(ax, f"({chr(97 + j)})", f"P({NAMES[c]} | data)")
fig.colorbar(pc, ax=axs[:4, :], shrink=0.5, label="conditional probability", location="right")
ax = axs.ravel()[K]
pe = section(ax, values=H, cmap=ENT_CMAP, clim=(0, 1))
label(ax, f"({chr(97 + K)})")
fig.colorbar(pe, ax=ax, shrink=0.8, label="normalized entropy")
ax = axs.ravel()[K + 1]
state = np.where(t_c < 0, 0, np.where(~evaluated, 1, np.where(best == t_c, 2, 3)))
section(ax, np.array([GREY, "#f3c9a8", "#c9e4f6", "#d03b3b"])[state])
label(ax, f"({chr(98 + K)})")
ax.legend([Patch(fc=c) for c in ("#c9e4f6", "#d03b3b", "#f3c9a8")], ["correct", "wrong", "near a sample"],
          loc="lower center", ncol=3, frameon=False, bbox_to_anchor=(0.5, -0.02), fontsize=6.5)
for ax in axs[-1]:
    ax.set_xlabel("x [m]")
for ax in axs[:, 0]:
    ax.set_ylabel("z [m]")
save(fig, "fig2_probabilities")

# ================================================================ fig 3: reliability
NB = 10
edges = np.linspace(0, 1, NB + 1)


def reliability(p, o):
    b = np.clip(np.digitize(p, edges) - 1, 0, NB - 1)
    cnt = np.bincount(b, minlength=NB)
    with np.errstate(invalid="ignore"):
        mp = np.bincount(b, weights=p, minlength=NB) / cnt
        of = np.bincount(b, weights=o, minlength=NB) / cnt
    return mp, of, cnt


O = np.eye(K)[t]
fig, axs = plt.subplots(2, 5, figsize=(17 * CM, 7.6 * CM), constrained_layout=True, sharex=True, sharey=True)
pan = [(f"{NAMES[c]}", [j]) for j, c in enumerate(cats)] + [("all classes", list(range(K)))]
for ax, (name, ks) in zip(axs.ravel(), pan):
    ax.plot([0, 1], [0, 1], color="#c9c8c2", lw=0.7)
    for meth, P in (("realizations", P_muse), ("IDW", P_idw)):
        mp, of, cnt = reliability(P[evaluated][:, ks].ravel(), O[:, ks].ravel())
        ok = cnt >= 20
        ax.plot(mp[ok], of[ok], "-o", ms=2.2, lw=1.0, color=COL[meth])
    p1 = P_nn[evaluated][:, ks].ravel() > 0.5
    o = O[:, ks].ravel()
    for pv, sel in ((1.0, p1), (0.0, ~p1)):
        if sel.any():
            ax.plot(pv, o[sel].mean(), MARK["nearest sample"], ms=3.5, mfc="none", mec=COL["nearest sample"], mew=0.9)
    label(ax, f"({chr(97 + pan.index((name, ks)))})", name)
    ax.set_xlim(-0.03, 1.03)
    ax.set_ylim(-0.03, 1.03)
    ax.set_aspect("equal")
    ax.set_xticks([0, 0.5, 1])
    ax.set_yticks([0, 0.5, 1])
for ax in axs.ravel()[len(pan):]:
    ax.axis("off")
for ax in axs[-1]:
    ax.set_xlabel("predicted probability")
for ax in axs[:, 0]:
    ax.set_ylabel("observed frequency")
fig.legend([Line2D([], [], color=COL["realizations"], marker="o", ms=3), Line2D([], [], color=COL["IDW"], marker="o", ms=3),
            Line2D([], [], ls="", marker="s", mfc="none", mec=COL["nearest sample"], ms=4)],
           ["MUSE sIs (conditional probabilities)", "anisotropic IDW of the indicators", "nearest sample (0 / 1)"],
           loc="outside lower center", ncol=3, frameon=False)
save(fig, "fig3_reliability")

# ================================================================ fig 4 and 5: proportions and bodies


def distribution_panel(ax, key, classes, ylabel, logy=False, samples=None, col=COL, mark=MARK, filled=FILLED,
                       grid_c="#c9c8c2"):
    ks = [cats.index(c) for c in classes]
    x = np.arange(len(ks))
    data_ = [stack[key][:, k][np.isfinite(stack[key][:, k])] for k in ks]
    bp = ax.boxplot(data_, positions=x, widths=0.45, showfliers=False, patch_artist=True,
                    medianprops={"color": col["realizations"], "lw": 1.0},
                    boxprops={"facecolor": "#d5e5f7", "edgecolor": col["realizations"], "lw": 0.7},
                    whiskerprops={"color": col["realizations"], "lw": 0.7}, capprops={"color": col["realizations"], "lw": 0.7})
    off = {"nearest sample": -0.32, "IDW": 0.32, "most probable": 0.0}
    for name, st in st_est.items():
        ax.plot(x + off[name], st[key][ks], mark[name], ms=3.4, mfc=col[name] if name in filled else "white",
                mec=col[name], mew=0.9, ls="", zorder=4)
    if samples is not None:
        ax.plot(x, samples[ks], mark["samples"], ms=3.2, mfc="none", mec=col["samples"], mew=0.8, ls="")
    ax.plot(x, st_ref[key][ks], "_", ms=12, mew=1.8, color=col["reference"], ls="", zorder=3)
    ax.set_xticks(x, [NAMES[c] for c in classes])
    ax.set_ylabel(ylabel)
    if logy:
        ax.set_yscale("log")
    ax.grid(axis="y", color=grid_c, lw=0.5)


legend_items = ([Line2D([], [], color=COL["reference"], marker="_", ms=10, mew=1.8, ls=""), Patch(fc="#d5e5f7", ec=COL["realizations"])] +
                [Line2D([], [], marker=MARK[n], mfc=COL[n] if n in FILLED else "white", mec=COL[n], mew=0.9, ls="", ms=4)
                 for n in ("most probable", "nearest sample", "IDW")])
legend_text = ["reference", f"MUSE sIs realizations (n = {NR})", "MUSE sIs most probable class", "nearest sample",
               "anisotropic IDW"]

fig, ax = plt.subplots(figsize=(12 * CM, 6.5 * CM), constrained_layout=True)
distribution_panel(ax, "prop", cats, "proportion", logy=True, samples=prior)
ax.tick_params(axis="x", length=0)
fig.legend(legend_items + [Line2D([], [], marker="o", mfc="none", mec=COL["samples"], ls="", ms=4)],
           legend_text + ["samples"], loc="outside right center", frameon=False)
save(fig, "fig4_proportions")

# fig 5 in the style of the variography figures of the paper (PAPER_RC)
with plt.rc_context(PAPER_RC):
    fig, axs = plt.subplots(1, 3, figsize=(17 * CM, 6.2 * CM), constrained_layout=True)
    for ax, (key, lab, title) in zip(axs, (("length", "body length along the layers [m]", "(a)"),
                                          ("thickness", "body thickness across the layers [m]", "(b)"),
                                          ("gamma", r"connectivity $\Gamma$", "(c)"))):
        distribution_panel(ax, key, inner, lab, col=COL5, filled=("most probable",), grid_c=P_GRID)
        ax.set_title(title, pad=3)
        ax.tick_params(direction="in", top=False, right=False)
        ax.tick_params(axis="x", length=0)
    items5 = [Line2D([], [], color=P_INK, marker="_", ms=10, mew=1.8, ls=""),
              Patch(fc="#d5e5f7", ec=P_BLUE, lw=0.7)] + \
             [Line2D([], [], marker=MARK[n], mfc=COL5[n] if n == "most probable" else "white", mec=COL5[n],
                     mew=0.9, ls="", ms=4) for n in ("most probable", "nearest sample", "IDW")]
    fig.legend(items5, legend_text, loc="outside lower center", ncol=5, handlelength=1.6, columnspacing=1.4)
    save(fig, "fig5_bodies")

def fmt(x):
    return "-" if not np.isfinite(x) else f"{x:.3f}"


# ================================================================ fig 6: confusion matrices
NAMES_K = [NAMES[c] for c in cats]
CONF = {"most probable": v.confusion(t, best[evaluated], K),
        "realizations": sum(v.confusion(t, r[evaluated], K) for r in R),
        "IDW": v.confusion(t, idw[evaluated], K), "nearest sample": v.confusion(t, nn[evaluated], K)}
TITLES = {"most probable": "(a)", "realizations": "(b)", "IDW": "(c)", "nearest sample": "(d)"}
CONF_CMAP = LinearSegmentedColormap.from_list("conf", ["#ffffff", "#dceaf6", "#7fb0dd", "#2a78d6", "#123f75"])
fig, axs = plt.subplots(2, 2, figsize=(17 * CM, 16 * CM), constrained_layout=True)
for ax, (name, cm_) in zip(axs.ravel(), CONF.items()):
    rown = cm_ / np.maximum(cm_.sum(axis=1, keepdims=True), 1)
    im = ax.imshow(rown, cmap=CONF_CMAP, vmin=0, vmax=1)
    for i in range(K):
        for j in range(K):
            if rown[i, j] >= 0.005:
                ax.text(j, i, f"{100 * rown[i, j]:.0f}", ha="center", va="center", fontsize=6,
                        color="white" if rown[i, j] > 0.55 else INK)
    ax.set_xticks(range(K), NAMES_K)
    ax.set_yticks(range(K), NAMES_K)
    ax.set_xlabel("estimated class")
    ax.set_ylabel("reference class")
    ax.tick_params(length=0)
    for sp in ax.spines.values():                     # full box around each matrix
        sp.set_visible(True)
        sp.set_color("#5f5e5a")
        sp.set_linewidth(0.6)
    oa = np.trace(cm_) / cm_.sum()
    label(ax, TITLES[name])
cb = fig.colorbar(im, ax=axs, shrink=0.6, label="fraction of the reference class (row-normalized)")
cb.ax.tick_params(direction="in")
save(fig, "fig6_confusion")


# ================================================================ fig 7: omission / commission errors
def class_rates(cm_):
    tp = np.diag(cm_).astype(float)
    with np.errstate(invalid="ignore", divide="ignore"):
        recall = tp / cm_.sum(axis=1)
        precision = tp / cm_.sum(axis=0)
    return {"omission": 1 - recall, "commission": 1 - precision, "recall": recall, "precision": precision,
            "f1": 2 * precision * recall / (precision + recall)}


rates_r = [class_rates(v.confusion(t, r[evaluated], K)) for r in R]
rates_est = {"most probable": class_rates(CONF["most probable"]), "nearest sample": class_rates(CONF["nearest sample"]),
             "IDW": class_rates(CONF["IDW"])}
fig, axs = plt.subplots(1, 2, figsize=(17 * CM, 6.4 * CM), constrained_layout=True, sharey=True)
for ax, (key, title) in zip(axs, (("omission", "(a)"), ("commission", "(b)"))):
    x = np.arange(K)
    vals = [np.array([r[key][k] for r in rates_r]) for k in range(K)]
    ax.boxplot([vv[np.isfinite(vv)] for vv in vals], positions=x, widths=0.45, showfliers=False, patch_artist=True,
               medianprops={"color": COL["realizations"], "lw": 1.0},
               boxprops={"facecolor": "#d5e5f7", "edgecolor": COL["realizations"], "lw": 0.7},
               whiskerprops={"color": COL["realizations"], "lw": 0.7}, capprops={"color": COL["realizations"], "lw": 0.7})
    for name, off in (("nearest sample", -0.32), ("most probable", 0.0), ("IDW", 0.32)):
        ax.plot(x + off, rates_est[name][key], MARK[name], ms=3.4, mfc=COL[name] if name in FILLED else "white",
                mec=COL[name], mew=0.9, ls="", zorder=4)
    ax.set_xticks(x, NAMES_K)
    ax.tick_params(axis="x", length=0)
    ax.set_ylim(0, 1)
    ax.grid(axis="y", color="#c9c8c2", lw=0.5)
    label(ax, title)
axs[0].set_ylabel("omission error ($1-$recall)")
axs[1].set_ylabel("commission error ($1-$precision)")
fig.legend(legend_items[1:], legend_text[1:], loc="outside lower center", ncol=4, frameon=False)
save(fig, "fig7_errors")

# ================================================================ fig 8: false positives / negatives maps
C_TN, C_TP, C_FP, C_FN, C_NE = "#ecebe6", "#9a9994", "#d03b3b", "#2a78d6", "#ffffff"
fig, axs = plt.subplots(4, 2, figsize=(17 * CM, 17 * CM), constrained_layout=True, sharex=True, sharey=True)
for j, c in enumerate(cats):
    ax = axs.ravel()[j]
    ref_k, est_k = t_c == j, best == j
    state = np.where(~evaluated, 4, np.where(ref_k & est_k, 1, np.where(est_k, 2, np.where(ref_k, 3, 0))))
    section(ax, np.array([C_TN, C_TP, C_FP, C_FN, C_NE])[state])
    cm_ = CONF["most probable"]
    fp, fn, tp = cm_[:, j].sum() - cm_[j, j], cm_[j, :].sum() - cm_[j, j], cm_[j, j]
    label(ax, f"({chr(97 + j)})", NAMES[c])
for ax in axs[-1]:
    ax.set_xlabel("x [m]")
for ax in axs[:, 0]:
    ax.set_ylabel("z [m]")
fig.legend([Patch(fc=cc, ec="#b5b4ae", lw=0.4) for cc in (C_TP, C_FP, C_FN, C_TN, C_NE)],
           ["true positive", "false positive (estimated, not in the reference)", "false negative (in the reference, missed)",
            "true negative", "not evaluated (near a sample / no reference)"],
           loc="outside lower center", ncol=3, frameon=False)
save(fig, "fig8_fp_fn")

# ================================================================ tables
for name, cm_ in CONF.items():
    with open(os.path.join(out_dir, f"confusion_{name.replace(' ', '_')}.csv"), "w") as fo:
        fo.write("reference \\ estimate," + ",".join(NAMES_K) + "\n")
        for i in range(K):
            fo.write(NAMES_K[i] + "," + ",".join(str(int(x)) for x in cm_[i]) + "\n")
cls_md = ["| Class | " + " | ".join(f"{m} omission / commission" for m in ("MUSE most probable", "MUSE realizations (mean)", "IDW", "nearest sample")) + " |",
          "|---|---:|---:|---:|---:|"]
cls_tex = ["\\begin{tabular}{lrrrrrrrr}", "\\hline",
           "Class & \\multicolumn{2}{c}{MUSE most probable} & \\multicolumn{2}{c}{MUSE realizations} & "
           "\\multicolumn{2}{c}{IDW} & \\multicolumn{2}{c}{Nearest sample} \\\\",
           " & om. & com. & om. & com. & om. & com. & om. & com. \\\\", "\\hline"]
for k in range(K):
    vals = [(rates_est["most probable"]["omission"][k], rates_est["most probable"]["commission"][k]),
            (np.nanmean([r["omission"][k] for r in rates_r]), np.nanmean([r["commission"][k] for r in rates_r])),
            (rates_est["IDW"]["omission"][k], rates_est["IDW"]["commission"][k]),
            (rates_est["nearest sample"]["omission"][k], rates_est["nearest sample"]["commission"][k])]
    cls_md.append(f"| {NAMES_K[k]} | " + " | ".join(f"{fmt(a)} / {fmt(b)}" for a, b in vals) + " |")
    cls_tex.append(NAMES_K[k] + " & " + " & ".join(f"{fmt(a)} & {fmt(b)}" for a, b in vals) + " \\\\")
cls_tex += ["\\hline", "\\end{tabular}"]
open(os.path.join(out_dir, "table_classes.md"), "w").write("Omission error = 1 - recall (false negatives); commission error = "
                                                         "1 - precision (false positives); evaluated nodes only.\n\n" + "\n".join(cls_md) + "\n")
open(os.path.join(out_dir, "table_classes.tex"), "w").write("\n".join(cls_tex) + "\n")
print("\n".join(cls_md))

methods = {"MUSE SIS (most probable / probabilities)": (best, P_muse), "Anisotropic IDW": (idw, P_idw), "Nearest sample": (nn, P_nn)}
rows = []
for name, (cls, P) in methods.items():
    cm = v.classification_metrics(v.confusion(t, cls[evaluated], K))
    pm = v.probabilistic_metrics(P[evaluated], t, prior, cls[evaluated], NB)
    one_hot = name == "Nearest sample"
    rows.append([name, cm["overall_accuracy"], cm["kappa"], cm["balanced_accuracy"], pm["brier_skill_score"],
                 np.nan if one_hot else pm["log_loss_skill_score"], pm["ece_top_label"],
                 np.nan if one_hot else v.auc(v.entropy(P[evaluated]), cls[evaluated] != t)])
acc_r = np.array([(r[evaluated] == t).mean() for r in R])
kap_r = np.array([v.classification_metrics(v.confusion(t, r[evaluated], K))["kappa"] for r in R])
hdr = ["Method", "Accuracy", "Kappa", "Balanced acc.", "Brier skill", "Log-loss skill", "ECE", "AUC entropy-error"]


def rank(key, k):
    vals = stack[key][:, k]
    vals = vals[np.isfinite(vals)]
    r = st_ref[key][k]
    if not np.isfinite(r) or len(vals) == 0:
        return np.nan, False
    return 100.0 * (vals < r).mean(), vals.min() <= r <= vals.max()


md = [f"Evaluated nodes: {evaluated.sum()} (>= {ev['exclude_distance']} m from the samples); {NR} realizations.",
      RUN_INFO or "SIS parameters: not recorded in the compute JSON (run made before the search block existed).", "",
      "| " + " | ".join(hdr) + " |", "|---|" + "---:|" * (len(hdr) - 1)]
md += ["| " + r[0] + " | " + " | ".join(fmt(x) for x in r[1:]) + " |" for r in rows]
md += [f"| MUSE SIS single realizations (mean +- std) | {acc_r.mean():.3f} +- {acc_r.std():.3f} | "
       f"{kap_r.mean():.3f} +- {kap_r.std():.3f} | - | - | - | - | - |", ""]
md += ["Reference in the distribution of the realizations: percentile of the reference (in range = between the "
       "minimum and the maximum of the realizations).", "",
       "| Class | Proportion | Length | Thickness | Connectivity |", "|---|---|---|---|---|"]
for c in cats:
    k = cats.index(c)
    cellv = []
    for key in ("prop", "length", "thickness", "gamma"):
        p, inr = rank(key, k)
        cellv.append("-" if not np.isfinite(p) else f"{st_ref[key][k]:.3g} (P{p:.0f}{', in range' if inr else ''})")
    md.append(f"| {NAMES[c]} | " + " | ".join(cellv) + " |")
open(os.path.join(out_dir, "table_metrics.md"), "w").write("\n".join(md) + "\n")

tex = ["\\begin{tabular}{l" + "r" * (len(hdr) - 1) + "}", "\\hline", " & ".join(hdr) + " \\\\", "\\hline"]
tex += [" & ".join([r[0]] + [fmt(x) for x in r[1:]]) + " \\\\" for r in rows]
tex += [f"MUSE SIS single realizations & {acc_r.mean():.3f} $\\pm$ {acc_r.std():.3f} & {kap_r.mean():.3f} $\\pm$ "
        f"{kap_r.std():.3f} & - & - & - & - & - \\\\", "\\hline", "\\end{tabular}"]
open(os.path.join(out_dir, "table_metrics.tex"), "w").write("\n".join(tex) + "\n")
print("\n".join(md))
