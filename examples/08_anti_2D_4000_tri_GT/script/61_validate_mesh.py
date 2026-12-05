#!/usr/bin/env python3
"""
Sensitivity of the categorical reconstruction to the mesh discretization (after 60_run_mesh.sh).

The results of the three meshes are compared on a COMMON raster of the unfolded section (0.1 m x 0.03 m, the
grid of the body statistics of the paper), independent of the meshes: each raster cell takes the value of the
triangle containing its centre, and the reference is the class of the reference image at the same cell, i.e. the
same reference for the three meshes. Classification and probabilistic metrics use the cells inside all the meshes
and at least 0.5 m from the samples (distance from the samples, not from the centroids); body statistics use all
the cells inside all the meshes.

Metrics per mesh: n. of cells, SIS time, accuracy and kappa of the most probable class, Brier skill score
(reference: class proportions of the reference on the evaluated cells), mean accuracy of single realizations,
length-weighted mean body length along the layers and thickness across them, sum(L^2)/sum(L), and connectivity Gamma (4-connected components,
Gamma = sum(size^2) / (sum size)^2) of the internal classes, as ratios to the reference.

Usage: python3 61_validate_mesh.py [working directory, default ../../MUSE_test/08_anti_2D_4000_tri_GT_mesh]
Output (in the working directory): mesh_metrics.csv, mesh_classes.csv, mesh_table.tex, fig_mesh.pdf/png
"""
import csv
import glob
import importlib.util
import json
import re
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import LineCollection, PolyCollection
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch, Rectangle
from scipy import ndimage
from scipy.spatial import cKDTree

SCRIPT_DIR = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("validate", SCRIPT_DIR / "30_validate_truth.py")
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)

CFG = json.load(open(SCRIPT_DIR / "truth_validation.json"))
CATS = CFG["categories"]
K = len(CATS)
NAMES = {1: "S", 2: "SiS", 3: "G", 4: "CS", 5: "St", 6: "CC", 7: "SaS", 8: "R"}
INNER = [CATS.index(c) for c in CATS if c not in (1, 8)]       # bodies inside the section (not cover/substrate)
MESHES = [("verycoarse", "Very coarse"), ("coarse", "Coarse"), ("reference", "Reference"), ("fine", "Fine")]
DH, DV = 0.1, 0.03
EXCLUDE = CFG["evaluation"]["exclude_distance"]
ZOOM = (30.0, 58.0, 22.0, 38.0)                                  # x0, x1, z0, z1 of the detail window (folded section)
COMP = "class_anti_DIR2D_geom_anti"


def gamma_conn(mask):
    lab, n = ndimage.label(mask)
    if n == 0:
        return np.nan
    sz = np.bincount(lab.ravel())[1:].astype(float)
    return (sz ** 2).sum() / sz.sum() ** 2


def weighted_run_lengths(G, axis, step):
    """Length-weighted mean run length of each class along axis, sum(L^2) / sum(L): the length of the run that
    contains a random cell of the class. Unlike the plain mean run length, it is not dominated by the short
    fragments that the staircase boundaries of the triangles create on the raster, so it compares meshes of
    different resolution and the smooth reference image on the same footing."""
    s1, s2 = np.zeros(K), np.zeros(K)
    lines = G if axis == 1 else G.T
    for line in lines:
        change = np.flatnonzero(np.diff(line)) + 1
        starts, ends = np.r_[0, change], np.r_[change, len(line)]
        c = line[starts]
        ok = c >= 0
        L = (ends - starts)[ok] * step
        np.add.at(s1, c[ok], L)
        np.add.at(s2, c[ok], L ** 2)
    with np.errstate(invalid="ignore"):
        return s2 / s1


def bodies(G):
    run_h = weighted_run_lengths(G, 1, DH)
    run_v = weighted_run_lengths(G, 0, DV)
    gam = np.array([gamma_conn(G == k) for k in range(K)])
    return run_h, run_v, gam


def main():
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else SCRIPT_DIR.parents[1] / "MUSE_test" / "08_anti_2D_4000_tri_GT_mesh"
    fold = CFG["fold"]
    idx = {c: i for i, c in enumerate(CATS)}

    _, data = v.read_muse_csv(str(SCRIPT_DIR.parent / "data" / CFG["samples"]))
    s_u = np.column_stack([data[:, 0], v.unfold_v(data[:, 0], data[:, 2], fold)])
    s_idx = np.array([idx[int(c)] for c in data[:, 4]])
    truth, _ = v.load_truth(dict(CFG["truth"], register=False), str(SCRIPT_DIR / CFG["truth"]["file"]), CATS, s_u, s_idx)

    grid = {"dh": DH, "dv": DV, "h": np.arange(truth.hmin + DH / 2, truth.hmax, DH),
            "v": np.arange(truth.vmax - DV / 2, truth.vmin, -DV)}
    HH, VV = np.meshgrid(grid["h"], grid["v"])
    T = truth.lookup(HH.ravel(), VV.ravel()).reshape(HH.shape)
    dist = cKDTree(s_u).query(np.column_stack([HH.ravel(), VV.ravel()]))[0].reshape(HH.shape)

    res = {}
    for m, _ in MESHES:
        proj = base / "work" / f"mesh_{m}"
        if not (proj / "out" / "compute" / COMP).exists():
            print(f"{m}: missing")
            continue
        V, F = v.read_obj(str(proj / "out" / "geometry" / "surf" / "anti.obj"))
        F = np.array(F)
        tri_f = V[F][:, :, [0, 2]].copy()                          # real (folded) geometry, for the figure
        tri = tri_f.copy()
        tri[:, :, 1] = v.unfold_v(tri[:, :, 0], tri[:, :, 1], fold)
        pix = v.rasterize(tri, np.arange(len(F)), np.arange(len(F)), grid, -1)
        comp = proj / "out" / "compute" / COMP
        best = np.array([idx.get(int(round(float(x))), -1) for x in open(comp / "_stats" / "class_best.csv")])
        P = np.column_stack([np.loadtxt(comp / f"class_{c}_pdf.csv") for c in CATS])
        P /= np.maximum(P.sum(1, keepdims=True), 1e-12)
        files = sorted(glob.glob(str(comp / "class_real_*.csv")), key=lambda f: int(re.findall(r"(\d+)", Path(f).name)[-1]))
        R = np.array([[idx.get(int(round(float(x))), -1) for x in open(f)] for f in files])
        log = (base / "runs" / m / "log.txt").read_text()
        t_sis = float(re.findall(r"SISIM_simulation\s+([\d.]+)", log)[-1])
        res[m] = {"pix": pix, "best": best, "P": P, "R": R, "n_cells": len(F), "t_sis": t_sis, "tri": tri, "tri_f": tri_f, "F": F, "Vf": V[:, [0, 2]]}
        print(f"{m}: {len(F)} cells, {len(R)} realizations, SIS {t_sis:.0f} s")

    inside = (T >= 0) & np.all([r["pix"] >= 0 for r in res.values()], axis=0)
    evalm = inside & (dist >= EXCLUDE)
    t = T[evalm]
    prior = np.bincount(t, minlength=K) / t.size
    O = np.eye(K)[t]
    brier_ref = np.mean(((prior[None, :] - O) ** 2).sum(1))
    Tg = np.where(inside, T, -1)
    ref_h, ref_v, ref_g = bodies(Tg)
    print(f"common raster: {inside.sum()} cells inside all meshes, {evalm.sum()} evaluated")

    rows, cls_rows = [], []
    for m, lab in MESHES:
        if m not in res:
            continue
        r = res[m]
        pe = r["pix"][evalm]
        cm = v.classification_metrics(v.confusion(t, r["best"][pe], K))
        Pp = r["P"][pe]
        bss = 1 - np.mean(((Pp - O) ** 2).sum(1)) / brier_ref
        acc_r = np.array([np.mean(x[pe] == t) for x in r["R"]])
        st = [bodies(np.where(inside, x[r["pix"]], -1)) for x in r["R"]]
        L_h = np.nanmean([s[0] for s in st], axis=0)
        L_v = np.nanmean([s[1] for s in st], axis=0)
        Gm = np.nanmean([s[2] for s in st], axis=0)
        rows.append({"mesh": lab, "cells": r["n_cells"], "sis_time_s": round(r["t_sis"], 1),
                     "accuracy": cm["overall_accuracy"], "kappa": cm["kappa"], "brier_skill": bss,
                     "real_accuracy": acc_r.mean(), "real_accuracy_sd": acc_r.std(),
                     "length_ratio": float(np.nanmean(L_h[INNER] / ref_h[INNER])),
                     "thickness_ratio": float(np.nanmean(L_v[INNER] / ref_v[INNER])),
                     "gamma_ratio": float(np.nanmean(Gm[INNER] / ref_g[INNER]))})
        for k in INNER:
            cls_rows.append({"mesh": lab, "class": NAMES[CATS[k]], "length": L_h[k], "length_ref": ref_h[k],
                             "thickness": L_v[k], "thickness_ref": ref_v[k], "gamma": Gm[k], "gamma_ref": ref_g[k]})

    for name, rr in (("mesh_metrics.csv", rows), ("mesh_classes.csv", cls_rows)):
        with open(base / name, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=rr[0])
            w.writeheader()
            w.writerows(rr)
    L = ["\\begin{tabular}{lrrrrrrrrr}", "\\hline",
         "Mesh & Cells & SIS time [s] & Accuracy & $\\kappa$ & Brier skill & Accuracy (real.) & Length & Thickness & $\\Gamma$ \\\\",
         "\\hline"]
    for r in rows:
        L.append(f"{r['mesh']} & {r['cells']:,} & {r['sis_time_s']:.0f} & {r['accuracy']:.3f} & {r['kappa']:.3f} & "
                 f"{r['brier_skill']:.3f} & {r['real_accuracy']:.3f} & {r['length_ratio']:.2f} & "
                 f"{r['thickness_ratio']:.2f} & {r['gamma_ratio']:.2f} \\\\")
    L += ["\\hline", "\\end{tabular}"]
    (base / "mesh_table.tex").write_text("\n".join(L) + "\n")
    print(f"\n{'mesh':<10}{'cells':>8}{'SIS s':>8}{'acc':>7}{'kappa':>7}{'BSS':>7}{'acc_r':>7}{'L':>6}{'Th':>6}{'Gam':>6}")
    for r in rows:
        print(f"{r['mesh']:<10}{r['cells']:>8}{r['sis_time_s']:>8.0f}{r['accuracy']:>7.3f}{r['kappa']:>7.3f}"
              f"{r['brier_skill']:>7.3f}{r['real_accuracy']:>7.3f}{r['length_ratio']:>6.2f}{r['thickness_ratio']:>6.2f}"
              f"{r['gamma_ratio']:>6.2f}")

    figure(base, res, rows, truth, fold)


def in_window(tri, window):
    x0, x1, z0, z1 = window
    return (tri[:, :, 0].max(1) > x0) & (tri[:, :, 0].min(1) < x1) & (tri[:, :, 1].max(1) > z0) & (tri[:, :, 1].min(1) < z1)


def figure(base, res, rows, truth, fold):
    """Results drawn in the real (folded) geometry: triangles with their own coordinates, reference image mapped
    onto the fold. The metrics of the titles are those of the common raster of the unfolded section."""
    pal = ["#%02x%02x%02x" % tuple(CFG["truth"]["palette"][str(c)]) for c in CATS]
    cmap = ListedColormap(["#ffffff"] + pal)
    by = {r["mesh"]: r for r in rows}

    # reference on the fold: folded raster, flat coordinate of each cell = z - shift(x)
    dx, dz = 0.1, 0.03
    xs = np.arange(truth.hmin + dx / 2, truth.hmax, dx)
    zs = np.arange(41.0 - dz / 2, -15.5, -dz)
    XX, ZZ = np.meshgrid(xs, zs)
    Tf = truth.lookup(XX.ravel(), v.unfold_v(XX.ravel(), ZZ.ravel(), fold)).reshape(XX.shape)
    ext = (xs[0] - dx / 2, xs[-1] + dx / 2, zs[-1] - dz / 2, zs[0] + dz / 2)

    def show_ref(ax, window=None):
        ax.imshow(Tf + 1, cmap=cmap, vmin=0, vmax=K, extent=ext, interpolation="nearest", rasterized=True)
        if window:
            ax.set_xlim(window[0], window[1])
            ax.set_ylim(window[2], window[3])
        ax.set_aspect("equal")
        ax.tick_params(length=2, labelsize=6.5)

    def show_mesh(ax, r, vals, edges):
        sel = in_window(r["tri_f"], ZOOM)
        cols = np.array(pal + ["#ffffff"])[np.where(vals >= 0, vals, K)][sel]
        # fills rasterized (many triangles), mesh edges as vector lines, each edge drawn once
        ax.add_collection(PolyCollection(r["tri_f"][sel], facecolors=cols, edgecolors="face", linewidths=0.2,
                                         rasterized=True))
        if edges:
            Fs = r["F"][sel]
            e = np.unique(np.sort(np.concatenate([Fs[:, [0, 1]], Fs[:, [1, 2]], Fs[:, [2, 0]]]), axis=1), axis=0)
            ax.add_collection(LineCollection(r["Vf"][e], colors="#1a1a19", linewidths=0.1, alpha=0.3))
        ax.set_xlim(ZOOM[0], ZOOM[1])
        ax.set_ylim(ZOOM[2], ZOOM[3])
        ax.set_aspect("equal")
        ax.tick_params(length=2, labelsize=6.5)

    plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
                         "mathtext.fontset": "stix", "font.size": 8, "axes.linewidth": 0.6, "pdf.fonttype": 42,
                         "xtick.direction": "in", "ytick.direction": "in", "axes.edgecolor": "#5f5e5a"})
    fig = plt.figure(figsize=(6.85, 6.0))
    gsp = fig.add_gridspec(3, 3, height_ratios=[1.6, 1.0, 1.0], hspace=0.30, wspace=0.12,
                           left=0.07, right=0.99, top=0.96, bottom=0.05)
    ax = ax_a = fig.add_subplot(gsp[0, :])
    show_ref(ax)
    ax.set_xlim(0, 100)
    ax.set_ylim(-15.5, 41)
    ax.add_patch(Rectangle((ZOOM[0], ZOOM[2]), ZOOM[1] - ZOOM[0], ZOOM[3] - ZOOM[2], fill=False, ec="#1a1a19", lw=1.0))
    ax.set_title("(a)", pad=3)
    ax.set_xlabel("x [m]", labelpad=1)
    ax.set_ylabel("z [m]")

    # detail panels: reference and the meshes on a 2 x 3 grid; last cell: scores against the number of cells
    slots = [(1, 0), (1, 1), (1, 2), (2, 0), (2, 1)]
    letters = iter("bcdef")
    ax = fig.add_subplot(gsp[slots[0]])
    show_ref(ax, ZOOM)
    ax.set_title(f"({next(letters)})", pad=3, fontsize=7.5)
    ax.set_ylabel("z [m]")
    present = [(m, lab) for m, lab in MESHES if m in res]
    for (m, lab), (rr, cc) in zip(present, slots[1:]):
        r, st = res[m], by[lab]
        ax = fig.add_subplot(gsp[rr, cc])
        show_mesh(ax, r, r["best"], edges=True)
        ax.set_title(f"({next(letters)})", pad=3, fontsize=7.5)
        if cc == 0:
            ax.set_ylabel("z [m]")
        else:
            ax.set_yticklabels([])
        if rr == 2:
            ax.set_xlabel("x [m]", labelpad=1)

    ax = fig.add_subplot(gsp[2, 2])
    n = np.array([by[lab]["cells"] for _, lab in present])
    for key, lab, col, mk in (("kappa", "$\\kappa$", "#2a78d6", "o"), ("brier_skill", "BSS", "#e8582a", "s")):
        y = np.array([by[l][key] for _, l in present])
        ax.plot(n, y, color=col, marker=mk, ms=4, lw=1.2, label=lab)
    ax.set_xscale("log")
    ax.set_xlim(n.min() / 1.6, n.max() * 1.6)
    ax.set_xticks(n, [f"{x / 1000:.1f}k" if x < 10000 else f"{x / 1000:.0f}k" for x in n])
    ax.xaxis.set_minor_formatter(plt.NullFormatter())
    ax.tick_params(axis="x", which="minor", length=0)
    ax.set_xlabel("Number of cells", labelpad=1)
    ax.yaxis.tick_right()                         # keep the axis away from the map panel on the left
    ax.yaxis.set_label_position("right")
    ax.set_ylabel("Score", labelpad=2)
    ax.set_ylim(0.45, 0.85)
    ax.tick_params(length=2, labelsize=6.5)
    ax.grid(color="#e4e3df", lw=0.4)
    ax.legend(loc="lower right", fontsize=7, frameon=False)
    ax.set_title("(g)", pad=3, fontsize=7.5)

    # class legend on the right of the whole section (a), vertical, as in the maps of the categorical validation
    ax_a.legend(handles=[Patch(facecolor=pal[k], edgecolor="#b5b4ae", lw=0.4, label=NAMES[c]) for k, c in enumerate(CATS)],
                loc="center left", bbox_to_anchor=(1.04, 0.5), fontsize=7, frameon=False, handlelength=1.4,
                labelspacing=0.45, borderaxespad=0)
    out = base / "fig_mesh"
    fig.savefig(out.with_suffix(".pdf"), dpi=600, bbox_inches="tight", pad_inches=0.02)   # dpi of the raster parts
    fig.savefig(out.with_suffix(".png"), dpi=300, bbox_inches="tight", pad_inches=0.02)
    print(f"written {out}.pdf")


if __name__ == "__main__":
    main()
