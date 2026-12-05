#!/usr/bin/env python3
"""
Validation of the SIS results of examples 06 and 08 (folded section) against the synthetic ground truth.

Usage:
    python 30_validate_truth.py [-c truth_validation.json] [-w <work dir>] [-t <truth file>]

The synthetic "reality" (an image of the x-z section, or a numeric grid of class labels)
is sampled at the centroids of the triangles of the MUSE mesh, i.e. at the same nodes
where muse_compute simulates. The MUSE outputs used are:
    <compute>/_stats/class_best.csv    most probable class per node (MAP over realizations)
    <compute>/class_<k>_pdf.csv        mean conditional probability of class k per node
    <compute>/<realizations pattern>   (optional) one file per realization, one class per line

Metrics (nodes closer than `exclude_distance` to a sample are excluded, since they are
honoured by construction):
    - consistency check: truth vs sample classes at the borehole locations
    - classification of the MAP map: confusion matrix, overall accuracy, Cohen's kappa,
      balanced accuracy, per-class precision / recall / F1, macro and weighted F1
    - probabilistic scores of the class probabilities: Brier score, log-loss and their
      skill scores w.r.t. the global class proportions, reliability (calibration) and ECE
    - uncertainty: normalized Shannon entropy, error rate vs entropy, AUC of entropy as
      a predictor of errors
    - accuracy as a function of the distance from the nearest sample
    - structure (truth on the triangle support by default, `structure_truth`): indicator variograms and mean run lengths (lens thickness / lateral
      extent) of truth vs MUSE along the horizontal and vertical directions
    - baseline: nearest-sample classification, evaluated with the same metrics
    - optional MAPS cleaning (`maps.enabled`): soft version of the maximum a-posteriori
      selection of Deutsch (1998, Computers & Geosciences 24(6)) applied to the class
      probabilities; the cleaned map is evaluated with the same metrics (see maps_clean)

Truth formats:
    - raster image (png, jpg, tif, ...; requires Pillow): pixel colors are mapped to classes
      by nearest color of `palette` (class -> [r, g, b]); if `palette` is null it is
      inferred from the image colors at the sample locations. Drawn lines are removed and
      filled with the neighbouring classes: `line_colors` are always lines, `thin_line_colors`
      are lines only where thinner than `thin_line_px` pixels (e.g. contours drawn with the
      same color of a class)
    - numeric grid (npy, csv, txt, asc, dat): 2D array of class labels, first row = top
      of the section; labels not in `categories` are treated as no-data
    The truth `extent` gives the section coordinates covered by the image/grid. With
    `register: true` the extent is re-estimated by matching the image with the vertical
    boreholes (best image column of each borehole log, robust linear fit, then local search
    of the four extent values maximizing the agreement); boreholes that do not match the
    image are reported and left out of the fit.

Folded sections (`fold` in the config, e.g. example 08_anti_2D_4000_tri_GT): the section is the
flat reference folded by a vertical shift top(h) = amplitude * sin(pi * h / wavelength). The mesh
vertices and the samples are moved back to the flat section (v - top(h)) before any computation, so
the truth, the distances, the MAPS window and the structural metrics refer to the unfolded layers;
the figures are drawn in unfolded coordinates.

Requires numpy; Pillow for image truths; matplotlib (optional) for the figures.
"""
import argparse
import csv
import glob
import json
import math
import os
import sys

import numpy as np

AXES = {"X": 0, "Y": 1, "Z": 2}

# Plot colors (validated reference palette): MUSE, nearest-sample baseline, MUSE + MAPS
C_MUSE = "#2a78d6"
C_BASE = "#eb6834"
C_MAPS = "#1baf7a"
C_ERROR = "#d03b3b"
C_OK = "#e4e3df"
C_TEXT = "#52514e"
CLASS_FALLBACK = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100",
                  "#e87ba4", "#008300", "#4a3aa7", "#e34948"]


# ----------------------------------------------------------------
# input
# ----------------------------------------------------------------

def read_muse_csv(path):
    """MUSE csv layout: first line = column names, then metadata lines, then data (';')."""
    with open(path) as f:
        lines = f.read().splitlines()
    names = [n.strip() for n in lines[0].split(";")]
    rows = []
    for line in lines[1:]:
        fields = line.split(";")
        try:
            rows.append([float(v) for v in fields[:len(names)]])
        except ValueError:
            continue  # metadata or empty line
    return names, np.array(rows)


def read_obj(path):
    """Vertices and faces of an OBJ file (faces as lists of 0-based vertex ids)."""
    verts, faces = [], []
    with open(path) as f:
        for line in f:
            tok = line.split()
            if not tok:
                continue
            if tok[0] == "v":
                verts.append([float(t) for t in tok[1:4]])
            elif tok[0] == "f":
                ids = [int(t.split("/")[0]) for t in tok[1:]]
                faces.append([i - 1 if i > 0 else len(verts) + i for i in ids])
    return np.array(verts), faces


def read_column(path):
    return np.loadtxt(path, ndmin=1)


class Truth:
    """Class labels on a regular grid covering `extent` (row 0 = top)."""

    def __init__(self, labels, extent, colors=None):
        self.labels = labels  # class index (0..K-1), -1 = no data
        self.hmin, self.hmax = extent["hmin"], extent["hmax"]
        self.vmin, self.vmax = extent["vmin"], extent["vmax"]
        self.colors = colors  # class index -> hex color (from the image), or None

    def lookup(self, h, v):
        nrow, ncol = self.labels.shape
        col = np.floor((h - self.hmin) / (self.hmax - self.hmin) * ncol).astype(int)
        row = np.floor((self.vmax - v) / (self.vmax - self.vmin) * nrow).astype(int)
        # points lying exactly on the far edges belong to the last pixel
        col[np.isclose(h, self.hmax)] = ncol - 1
        row[np.isclose(v, self.vmin)] = nrow - 1
        inside = (col >= 0) & (col < ncol) & (row >= 0) & (row < nrow)
        out = np.full(h.shape, -1, dtype=int)
        out[inside] = self.labels[row[inside], col[inside]]
        return out


def load_truth(tcfg, path, categories, samples_hv, samples_idx):
    ext = os.path.splitext(path)[1].lower()
    cat_to_idx = {c: i for i, c in enumerate(categories)}

    if ext in (".npy", ".csv", ".txt", ".asc", ".dat"):
        if ext == ".npy":
            grid = np.load(path)
        else:
            with open(path) as f:
                sample = f.readline()
            delim = ";" if ";" in sample else ("," if "," in sample else None)
            grid = np.loadtxt(path, delimiter=delim)
        labels = np.full(grid.shape, -1, dtype=int)
        for c, i in cat_to_idx.items():
            labels[grid == c] = i
        info = {"type": "grid", "shape": list(grid.shape)}
        return Truth(labels, tcfg["extent"]), info

    try:
        from PIL import Image
    except ImportError:
        sys.exit("Pillow is required to read image truths: pip install pillow")
    rgb = np.asarray(Image.open(path).convert("RGB"), dtype=float)
    nrow, ncol, _ = rgb.shape

    nodata = np.zeros((nrow, ncol), dtype=bool)
    if tcfg.get("nodata_color"):
        nodata = np.all(np.abs(rgb - np.array(tcfg["nodata_color"], dtype=float)) < 10, axis=2)

    if tcfg.get("palette"):
        palette = np.array([tcfg["palette"][str(c)] for c in categories], dtype=float)
        inferred = False
    else:
        # Median color of the image at the samples of each class
        probe = Truth(np.arange(nrow * ncol).reshape(nrow, ncol), tcfg["extent"])
        pix = probe.lookup(samples_hv[:, 0], samples_hv[:, 1])
        palette = np.zeros((len(categories), 3))
        for i, c in enumerate(categories):
            sel = pix[(samples_idx == i) & (pix >= 0)]
            sel = sel[~nodata.ravel()[sel]]
            if sel.size == 0:
                sys.exit(f"Cannot infer the color of class {c}: no sample of it falls on the "
                         f"image. Set truth.palette in the config.")
            palette[i] = np.median(rgb.reshape(-1, 3)[sel], axis=0)
        inferred = True

    flat = rgb.reshape(-1, 3)
    d2 = ((flat[:, None, :] - palette[None, :, :]) ** 2).sum(axis=2)
    labels = np.argmin(d2, axis=1)
    far = np.sqrt(d2[np.arange(len(flat)), labels]) > tcfg.get("max_color_distance", 60.0)
    labels[far] = -1
    labels = labels.reshape(nrow, ncol)

    # drawn lines (and unclassified pixels) are filled with the neighbouring classes
    lines = np.zeros((nrow, ncol), dtype=bool)
    for c in tcfg.get("line_colors") or []:
        lines |= color_mask(rgb, c)
    thin_px = tcfg.get("thin_line_px", 0)
    for c in tcfg.get("thin_line_colors") or []:
        m = color_mask(rgb, c)
        lines |= m & ((run_length_map(m, 0) <= thin_px) | (run_length_map(m, 1) <= thin_px))
    to_fill = (lines | far.reshape(nrow, ncol)) & ~nodata
    labels[to_fill] = -1
    labels = fill_from_neighbours(labels, to_fill)
    labels[nodata] = -1

    colors = ["#%02x%02x%02x" % tuple(int(round(v)) for v in p) for p in palette]
    info = {"type": "image", "shape": [nrow, ncol],
            "palette_inferred_from_samples": inferred,
            "palette": {str(c): [int(round(v)) for v in palette[i]] for i, c in enumerate(categories)},
            "line_pixels_fraction": float(lines.mean()),
            "unclassified_pixels_fraction": float(far.mean()),
            "nodata_pixels_fraction": float(nodata.mean())}
    return Truth(labels, dict(tcfg["extent"]), colors), info


def color_mask(rgb, color, tol=10):
    return np.all(np.abs(rgb - np.array(color, dtype=float)) < tol, axis=2)


def run_length_map(mask, axis):
    """Length of the run of True cells (along axis) containing each cell, 0 where False."""
    out = np.zeros(mask.shape, dtype=int)
    lines = mask if axis == 1 else mask.T
    res = out if axis == 1 else out.T
    for i, line in enumerate(lines):
        change = np.flatnonzero(np.diff(line.astype(np.int8))) + 1
        for s, e in zip(np.r_[0, change], np.r_[change, len(line)]):
            if line[s]:
                res[i, s:e] = e - s
    return out


def fill_from_neighbours(labels, to_fill, max_iter=50):
    """Fill the cells to_fill with the label of a 4-neighbour, growing from both sides."""
    labels = labels.copy()
    todo = to_fill & (labels < 0)
    for _ in range(max_iter):
        if not todo.any():
            break
        new = labels.copy()
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            src = np.full(labels.shape, -1)
            rs = slice(max(dr, 0), labels.shape[0] + min(dr, 0))
            rd = slice(max(-dr, 0), labels.shape[0] + min(-dr, 0))
            cs = slice(max(dc, 0), labels.shape[1] + min(dc, 0))
            cd = slice(max(-dc, 0), labels.shape[1] + min(-dc, 0))
            src[rd, cd] = labels[rs, cs]
            take = todo & (new < 0) & (src >= 0)
            new[take] = src[take]
        todo &= new < 0
        labels = new
    return labels


def agreement(truth, s_hv, s_idx):
    t = truth.lookup(s_hv[:, 0], s_hv[:, 1])
    ok = t >= 0
    return float((t[ok] == s_idx[ok]).mean()) if ok.any() else 0.0


def register_truth(truth, s_hv, s_idx, max_residual=1.0):
    """Re-estimate the truth extent from the vertical boreholes (see module docstring)."""
    nrow, ncol = truth.labels.shape
    v_span = truth.vmax - truth.vmin
    keys = np.round(s_hv[:, 0], 2)
    bh = []
    for h in np.unique(keys):
        s = keys == h
        if s.sum() < 20:
            continue
        rows = np.clip(np.floor((truth.vmax - s_hv[s, 1]) / v_span * nrow).astype(int), 0, nrow - 1)
        L = truth.labels[rows, :]  # samples x columns
        valid = L >= 0
        score = ((L == s_idx[s][:, None]) & valid).sum(axis=0) / np.maximum(valid.sum(axis=0), 1)
        bh.append((h, int(np.argmax(score)) + 0.5, float(score.max())))
    if len(bh) < 2:
        return {"registered": False, "reason": "less than two vertical boreholes"}

    h_arr = np.array([b[0] for b in bh])
    c_arr = np.array([b[1] for b in bh])
    used = np.ones(len(bh), dtype=bool)
    while True:
        a, b = np.polyfit(c_arr[used], h_arr[used], 1)
        res = np.abs(h_arr - (a * c_arr + b))
        worst = np.argmax(np.where(used, res, -1))
        if res[worst] <= max_residual or used.sum() <= 2:
            break
        used[worst] = False

    keep = np.isin(keys, h_arr[used])
    truth.hmin, truth.hmax = b, a * ncol + b
    params = ["hmin", "hmax", "vmin", "vmax"]
    best = agreement(truth, s_hv[keep], s_idx[keep])
    for step in (0.2, 0.05, 0.01):
        improved = True
        while improved:
            improved = False
            for p in params:
                for sgn in (-1, 1):
                    old = getattr(truth, p)
                    setattr(truth, p, old + sgn * step)
                    a_new = agreement(truth, s_hv[keep], s_idx[keep])
                    if a_new > best + 1e-9:
                        best, improved = a_new, True
                    else:
                        setattr(truth, p, old)

    per_bh = {f"{h:g}": round(agreement(truth, s_hv[keys == h], s_idx[keys == h]), 4) for h in h_arr}
    return {"registered": True,
            "extent": {p: round(getattr(truth, p), 4) for p in params},
            "agreement_used_boreholes": round(best, 4),
            "excluded_boreholes": [f"{h:g}" for h in h_arr[~used]],
            "agreement_per_borehole": per_bh}


# ----------------------------------------------------------------
# geometry helpers
# ----------------------------------------------------------------

def nearest(query, ref, chunk=512):
    """Distance to, and index of, the nearest point of `ref` for each point of `query`."""
    rr = (ref ** 2).sum(axis=1)
    dist = np.empty(len(query))
    idx = np.empty(len(query), dtype=int)
    for s in range(0, len(query), chunk):
        q = query[s:s + chunk]
        d2 = (q ** 2).sum(axis=1)[:, None] + rr[None, :] - 2.0 * q @ ref.T
        i = np.argmin(d2, axis=1)
        idx[s:s + chunk] = i
        dist[s:s + chunk] = np.sqrt(np.maximum(d2[np.arange(len(q)), i], 0.0))
    return dist, idx


def neighbours_ellipse(query, ref, rh, rv, angle_deg, chunk=256):
    """Pairs (i, j, d) with anisotropic distance d < 1 between query[i] and ref[j].

    The ellipse has semi-axes rh (along the direction rotated by angle_deg counterclockwise
    from the horizontal axis) and rv (orthogonal to it).
    """
    a = math.radians(angle_deg)
    c, s = math.cos(a), math.sin(a)

    def scale(p):
        return np.column_stack([(p[:, 0] * c + p[:, 1] * s) / rh, (-p[:, 0] * s + p[:, 1] * c) / rv])

    Q, R = scale(query), scale(ref)
    rr = (R ** 2).sum(axis=1)
    I, J, D = [], [], []
    for s0 in range(0, len(Q), chunk):
        q = Q[s0:s0 + chunk]
        d2 = (q ** 2).sum(axis=1)[:, None] + rr[None, :] - 2.0 * q @ R.T
        ii, jj = np.nonzero(d2 < 1.0)
        I.append(ii + s0)
        J.append(jj)
        D.append(np.sqrt(np.maximum(d2[ii, jj], 0.0)))
    return np.concatenate(I), np.concatenate(J), np.concatenate(D)


def maps_clean(P, nodes, s_hv, s_idx, target, mcfg):
    """Soft MAPS cleaning (Deutsch, 1998) of the class probabilities P (nodes x classes).

    For each node and class k the score is the sum, over an anisotropic window, of the
    class-k probabilities of the neighbouring nodes weighted by (1 - d), d being the
    normalized elliptical distance, plus the indicators of the samples falling in the
    window weighted by data_weight * (1 - d), so that the conditioning data are honoured.
    The scores are multiplied by per-class factors adjusted so that the proportions of the
    cleaned map match `target` (proportion correction of MAPS): by default the proportions
    of the most probable class before cleaning ("target_proportions": "muse"), or the sample
    proportions ("samples"), which are biased when the samples do not cover the domain
    uniformly. Returns the cleaned class and the cleaned, normalized probabilities.
    """
    K = P.shape[1]
    rh, rv, ang = mcfg["radius_h"], mcfg["radius_v"], mcfg.get("angle", 0.0)
    I, J, D = neighbours_ellipse(nodes, nodes, rh, rv, ang)
    Id, Jd, Dd = neighbours_ellipse(nodes, s_hv, rh, rv, ang)
    data_w = mcfg.get("data_weight", 5.0)

    F = P.copy()
    for _ in range(mcfg.get("iterations", 1)):
        G = np.zeros_like(F)
        np.add.at(G, I, (1.0 - D)[:, None] * F[J])
        np.add.at(G, (Id, s_idx[Jd]), data_w * (1.0 - Dd))
        F = G / G.sum(axis=1, keepdims=True)

    g = np.ones(K)
    if mcfg.get("match_proportions", True):
        for _ in range(50):
            lab = np.argmax(F * g, axis=1)
            cur = np.bincount(lab, minlength=K) / len(lab)
            if np.max(np.abs(cur - target)) < 0.002:
                break
            g *= np.sqrt(np.maximum(target, 1e-6) / np.maximum(cur, 1e-6))
    Pc = F * g
    Pc /= Pc.sum(axis=1, keepdims=True)
    return np.argmax(Pc, axis=1), Pc, {"factors": g, "neighbours_per_node": len(I) / len(nodes),
                                        "samples_per_node": len(Id) / len(nodes)}


def rasterize(tri_hv, tri_poly, values, grid, fill):
    """Value of the mesh polygon containing each grid cell center (fill if none)."""
    hs, vs = grid["h"], grid["v"]
    dh, dv = grid["dh"], grid["dv"]
    out = np.full((len(vs), len(hs)), fill, dtype=np.asarray(values).dtype)
    eps = 1e-9
    for t, (a, b, c) in enumerate(tri_hv):
        c0 = max(0, math.ceil((min(a[0], b[0], c[0]) - hs[0]) / dh - eps))
        c1 = min(len(hs) - 1, math.floor((max(a[0], b[0], c[0]) - hs[0]) / dh + eps))
        r0 = max(0, math.ceil((vs[0] - max(a[1], b[1], c[1])) / dv - eps))
        r1 = min(len(vs) - 1, math.floor((vs[0] - min(a[1], b[1], c[1])) / dv + eps))
        if c1 < c0 or r1 < r0:
            continue
        H, V = np.meshgrid(hs[c0:c1 + 1], vs[r0:r1 + 1])
        det = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(det) < 1e-15:
            continue
        l1 = ((b[1] - c[1]) * (H - c[0]) + (c[0] - b[0]) * (V - c[1])) / det
        l2 = ((c[1] - a[1]) * (H - c[0]) + (a[0] - c[0]) * (V - c[1])) / det
        inside = (l1 >= -eps) & (l2 >= -eps) & (1 - l1 - l2 >= -eps)
        block = out[r0:r1 + 1, c0:c1 + 1]
        block[inside] = values[tri_poly[t]]
    return out


# ----------------------------------------------------------------
# metrics
# ----------------------------------------------------------------

def confusion(t, p, K):
    return np.bincount(t * K + p, minlength=K * K).reshape(K, K)


def classification_metrics(cm):
    n = cm.sum()
    tp = np.diag(cm).astype(float)
    support = cm.sum(axis=1).astype(float)
    predicted = cm.sum(axis=0).astype(float)
    with np.errstate(divide="ignore", invalid="ignore"):
        precision = np.where(predicted > 0, tp / predicted, 0.0)
        recall = np.where(support > 0, tp / support, 0.0)
        f1 = np.where(precision + recall > 0, 2 * precision * recall / (precision + recall), 0.0)
    present = support > 0
    oa = tp.sum() / n
    pe = (support * predicted).sum() / n ** 2
    return {
        "n": int(n),
        "overall_accuracy": float(oa),
        "kappa": float((oa - pe) / (1 - pe)) if pe < 1 else float("nan"),
        "balanced_accuracy": float(recall[present].mean()),
        "macro_f1": float(f1[present].mean()),
        "weighted_f1": float((f1 * support).sum() / n),
        "per_class": {"precision": precision, "recall": recall, "f1": f1,
                      "support": support, "predicted": predicted},
    }


def rankdata(a):
    """Ranks (1-based) with ties averaged."""
    order = np.argsort(a, kind="mergesort")
    ranks = np.empty(len(a))
    ranks[order] = np.arange(1, len(a) + 1)
    _, inv, counts = np.unique(a, return_inverse=True, return_counts=True)
    return (np.bincount(inv, weights=ranks) / counts)[inv]


def auc(score, positive):
    """Probability that a positive has a higher score than a negative (Mann-Whitney)."""
    n1, n0 = positive.sum(), (~positive).sum()
    if n1 == 0 or n0 == 0:
        return float("nan")
    r = rankdata(score)
    return float((r[positive].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def probabilistic_metrics(P, t, prior, pred, n_bins):
    N, K = P.shape
    O = np.zeros_like(P)
    O[np.arange(N), t] = 1.0
    brier = ((P - O) ** 2).sum(axis=1).mean()
    brier_ref = ((prior[None, :] - O) ** 2).sum(axis=1).mean()
    logloss = -np.log(np.clip(P[np.arange(N), t], 1e-12, 1.0)).mean()
    logloss_ref = -np.log(np.clip(prior[t], 1e-12, 1.0)).mean()

    edges = np.linspace(0.0, 1.0, n_bins + 1)

    def reliability(prob, hit):
        b = np.clip(np.digitize(prob, edges) - 1, 0, n_bins - 1)
        cnt = np.bincount(b, minlength=n_bins)
        with np.errstate(invalid="ignore"):
            mean_p = np.bincount(b, weights=prob, minlength=n_bins) / cnt
            freq = np.bincount(b, weights=hit, minlength=n_bins) / cnt
        ece = np.nansum(cnt / cnt.sum() * np.abs(freq - mean_p))
        return {"count": cnt, "mean_prob": mean_p, "observed_freq": freq}, float(ece)

    # top label: probability assigned to the predicted (MAP) class vs its accuracy
    conf = P[np.arange(N), pred]
    top, ece_top = reliability(conf, (pred == t).astype(float))
    # pooled: every (node, class) pair
    pooled, ece_pooled = reliability(P.ravel(), O.ravel())

    return {
        "brier": float(brier), "brier_reference": float(brier_ref),
        "brier_skill_score": float(1 - brier / brier_ref),
        "log_loss": float(logloss), "log_loss_reference": float(logloss_ref),
        "log_loss_skill_score": float(1 - logloss / logloss_ref),
        "ece_top_label": ece_top, "ece_pooled": ece_pooled,
        "reliability_top_label": top, "reliability_pooled": pooled,
    }


def entropy(P):
    K = P.shape[1]
    Pc = np.clip(P, 1e-12, 1.0)
    return -(P * np.log(Pc)).sum(axis=1) / math.log(K)


def indicator_variogram(G, k, lags, axis):
    """Indicator semivariogram of class k on grid G (-1 = no data) along axis (1=h, 0=v)."""
    gam = np.full(len(lags), np.nan)
    for j, l in enumerate(lags):
        if axis == 1:
            a, b = G[:, :-l], G[:, l:]
        else:
            a, b = G[:-l, :], G[l:, :]
        valid = (a >= 0) & (b >= 0)
        if valid.any():
            gam[j] = 0.5 * np.mean(((a == k) != (b == k))[valid])
    return gam


def mean_run_lengths(G, K, axis, step):
    """Mean length of the runs of consecutive cells of each class along axis."""
    tot = np.zeros(K)
    cnt = np.zeros(K)
    lines = G if axis == 1 else G.T
    for line in lines:
        change = np.flatnonzero(np.diff(line)) + 1
        starts = np.r_[0, change]
        ends = np.r_[change, len(line)]
        for s, e in zip(starts, ends):
            c = line[s]
            if c >= 0:
                tot[c] += (e - s) * step
                cnt[c] += 1
    with np.errstate(invalid="ignore"):
        return tot / cnt


def structure(G, K, grid, lags_h, lags_v):
    return {
        "vario_h": np.array([indicator_variogram(G, k, lags_h, 1) for k in range(K)]),
        "vario_v": np.array([indicator_variogram(G, k, lags_v, 0) for k in range(K)]),
        "run_h": mean_run_lengths(G, K, 1, grid["dh"]),
        "run_v": mean_run_lengths(G, K, 0, grid["dv"]),
        "proportions": np.bincount(G[G >= 0], minlength=K) / max((G >= 0).sum(), 1),
    }


# ----------------------------------------------------------------
# output helpers
# ----------------------------------------------------------------

def to_jsonable(obj):
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return to_jsonable(obj.tolist())
    if isinstance(obj, (np.floating, float)):
        return None if not np.isfinite(obj) else float(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    return obj


def write_csv(path, header, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def fmt(v, nd=3):
    return "-" if v is None or not np.isfinite(v) else f"{v:.{nd}f}"


# ----------------------------------------------------------------
# figures
# ----------------------------------------------------------------

def make_figures(out_dir, ext, categories, colors, grid, grids, est, ent_grid, cm_best, prob, ent_tab,
                 dist_tab, struct, lags_h, lags_v, eval_mask_grid):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.colors import ListedColormap, BoundaryNorm
    except ImportError:
        print("matplotlib not available: figures skipped (pip install matplotlib)")
        return

    plt.rcParams.update({
        "font.size": 9, "axes.edgecolor": "#b5b4ae", "axes.labelcolor": C_TEXT,
        "xtick.color": C_TEXT, "ytick.color": C_TEXT, "axes.grid": True,
        "grid.color": "#e4e3df", "grid.linewidth": 0.6, "axes.spines.top": False,
        "axes.spines.right": False, "legend.frameon": False, "lines.linewidth": 1.5,
    })
    K = len(categories)
    extent = [grid["h"][0] - grid["dh"] / 2, grid["h"][-1] + grid["dh"] / 2,
              grid["v"][-1] - grid["dv"] / 2, grid["v"][0] + grid["dv"] / 2]
    sim = [k for k in est if est[k]["P"] is not None]  # MUSE estimates (with probabilities)

    # --- maps: truth, each estimate, error map of each MUSE estimate, entropy ---
    cmap = ListedColormap(colors)
    cmap.set_bad("white")
    norm = BoundaryNorm(np.arange(-0.5, K + 0.5), K)
    panels = [("Ground truth", grids["truth"])] + [(est[k]["label"], grids[k]) for k in est]
    n_pan = len(panels) + len(sim) + 1
    fig, axes = plt.subplots(n_pan, 1, figsize=(10, 2.0 * n_pan), constrained_layout=True)
    for ax, (title, G) in zip(axes, panels):
        im = ax.imshow(np.ma.masked_less(G, 0), cmap=cmap, norm=norm, extent=extent,
                       aspect="auto", interpolation="nearest")
        ax.set_title(title, loc="left", fontsize=9)
        ax.grid(False)
    cb = fig.colorbar(im, ax=axes[:len(panels)], ticks=range(K), shrink=0.8)
    cb.ax.set_yticklabels([str(c) for c in categories])
    cb.set_label("class")

    for i, k in enumerate(sim):
        err = np.full(grids["truth"].shape, np.nan)
        valid = (grids["truth"] >= 0) & (grids[k] >= 0) & eval_mask_grid
        err[valid] = (grids["truth"][valid] != grids[k][valid]).astype(float)
        ax = axes[len(panels) + i]
        ax.imshow(np.ma.masked_invalid(err), cmap=ListedColormap([C_OK, C_ERROR]), vmin=0, vmax=1,
                  extent=extent, aspect="auto", interpolation="nearest")
        ax.set_title(f"{est[k]['label']}: errors (red = misclassified; white = excluded near samples / "
                     f"no data)", loc="left", fontsize=9)
        ax.grid(False)
    ax = axes[-1]
    im = ax.imshow(np.ma.masked_invalid(ent_grid), cmap="Blues", vmin=0, vmax=1,
                   extent=extent, aspect="auto", interpolation="nearest")
    ax.set_title(f"{est['best']['label']}: normalized Shannon entropy of the class probabilities",
                 loc="left", fontsize=9)
    ax.grid(False)
    fig.colorbar(im, ax=ax, shrink=0.8, label="entropy (-)")
    for ax in axes:
        ax.set_ylabel("z (m)")
    axes[-1].set_xlabel("x (m)")
    fig.savefig(os.path.join(out_dir, f"maps.{ext}"), dpi=200)
    plt.close(fig)

    # --- confusion matrix of the MUSE most probable class (row-normalized = recall) ---
    with np.errstate(invalid="ignore"):
        cmn = cm_best / cm_best.sum(axis=1, keepdims=True)
    fig, ax = plt.subplots(figsize=(5.2, 4.4), constrained_layout=True)
    im = ax.imshow(cmn, cmap="Blues", vmin=0, vmax=1)
    for i in range(K):
        for j in range(K):
            if np.isfinite(cmn[i, j]) and cm_best[i, j] > 0:
                ax.text(j, i, f"{cmn[i, j]:.2f}", ha="center", va="center", fontsize=7,
                        color="white" if cmn[i, j] > 0.6 else "#0b0b0b")
    ax.set_xticks(range(K), [str(c) for c in categories])
    ax.set_yticks(range(K), [str(c) for c in categories])
    ax.set_xlabel("predicted class (MUSE)")
    ax.set_ylabel("true class")
    ax.grid(False)
    fig.colorbar(im, ax=ax, label="fraction of true class")
    fig.savefig(os.path.join(out_dir, f"confusion_matrix.{ext}"), dpi=200)
    plt.close(fig)

    # --- reliability of the probability of the predicted class ---
    fig, ax = plt.subplots(figsize=(4.6, 4.2), constrained_layout=True)
    ax.plot([0, 1], [0, 1], color="#b5b4ae", lw=1, ls="--", label="perfect calibration")
    for k in sim:
        r = prob[k]["reliability_top_label"]
        ok = r["count"] > 0
        ax.plot(r["mean_prob"][ok], r["observed_freq"][ok], marker="o", ms=4, color=est[k]["color"],
                label=f"{est[k]['label']} (ECE {prob[k]['ece_top_label']:.3f})")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_xlabel("probability of the predicted class")
    ax.set_ylabel("observed frequency of correct prediction")
    ax.legend(loc="upper left", fontsize=8)
    fig.savefig(os.path.join(out_dir, f"reliability.{ext}"), dpi=200)
    plt.close(fig)

    # --- accuracy vs distance ---
    fig, ax = plt.subplots(figsize=(5.6, 3.6), constrained_layout=True)
    d = np.array([(r["d_min"] + r["d_max"]) / 2 for r in dist_tab])
    for k in est:
        y = np.array([r[f"oa_{k}"] if r[f"oa_{k}"] is not None else np.nan for r in dist_tab], dtype=float)
        ax.plot(d, y, marker="o", ms=4, color=est[k]["color"], label=est[k]["label"])
    ax.set_ylim(0, 1)
    ax.set_xlabel("distance from the nearest sample (m)")
    ax.set_ylabel("overall accuracy")
    ax.legend(fontsize=8)
    fig.savefig(os.path.join(out_dir, f"accuracy_vs_distance.{ext}"), dpi=200)
    plt.close(fig)

    # --- error rate vs entropy (MUSE most probable class) ---
    fig, ax = plt.subplots(figsize=(5.6, 3.6), constrained_layout=True)
    centers = np.array([(r["h_min"] + r["h_max"]) / 2 for r in ent_tab])
    rate = np.array([r["error_rate"] if r["error_rate"] is not None else np.nan for r in ent_tab],
                    dtype=float)
    width = ent_tab[0]["h_max"] - ent_tab[0]["h_min"]
    ax.bar(centers, rate, width=width * 0.9, color=C_MUSE)
    ax.set_ylim(0, 1)
    ax.set_xlabel("normalized entropy")
    ax.set_ylabel("error rate of the most probable class")
    ax.grid(axis="x", visible=False)
    fig.savefig(os.path.join(out_dir, f"error_vs_entropy.{ext}"), dpi=200)
    plt.close(fig)

    # --- indicator variograms ---
    fig, axes = plt.subplots(2, K, figsize=(2.0 * K, 4.6), sharey="row", constrained_layout=True)
    series = [("truth", "truth", "#0b0b0b")] + [(k, est[k]["label"], est[k]["color"]) for k in est]
    for k in range(K):
        for row, (key, lags, step, label) in enumerate((("vario_h", lags_h, grid["dh"], "horizontal"),
                                                         ("vario_v", lags_v, grid["dv"], "vertical"))):
            ax = axes[row, k]
            for name, lab, color in series:
                ax.plot(lags * step, struct[name][key][k], color=color, label=lab)
            if "realizations" in struct:
                vs = struct["realizations"][key][:, k, :]
                ax.fill_between(lags * step, np.nanpercentile(vs, 10, axis=0),
                                np.nanpercentile(vs, 90, axis=0), color=C_MUSE, alpha=0.2,
                                lw=0, label="MUSE realizations P10-P90")
            if row == 0:
                ax.set_title(f"class {categories[k]}", fontsize=9)
            ax.set_xlabel(f"{label} lag (m)", fontsize=8)
    axes[0, 0].set_ylabel("indicator semivariogram")
    axes[1, 0].set_ylabel("indicator semivariogram")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside upper center", ncol=len(labels))
    fig.savefig(os.path.join(out_dir, f"indicator_variograms.{ext}"), dpi=200)
    plt.close(fig)

# ----------------------------------------------------------------
# main
# ----------------------------------------------------------------

def unfold_shift(h, fold):
    """Vertical shift of the folded section at abscissa h: v_folded = v_flat + shift."""
    return fold["amplitude"] * np.sin(np.pi * np.asarray(h) / fold["wavelength"])


def unfold_v(h, v, fold):
    """Flat vertical coordinate of the folded points (h, v).

    Without "disharmonic" in the fold block: v_flat = v - shift(h). With "disharmonic": C (and the flat box
    "z_bot", "z_top", default -15 and 0, test T10) the fold has an internal disharmonic component, zero on the
    top and on the bottom of the box:
        v = z + shift(h) + C * 4 (z - z_bot)(z_top - z) / H^2 * sin(2 pi h / wavelength),   H = z_top - z_bot
    which is quadratic in the flat coordinate z and is inverted analytically (monotone in z for |C| < H/4)."""
    h, v = np.asarray(h, dtype=float), np.asarray(v, dtype=float)
    C = fold.get("disharmonic", 0.0)
    w = v - unfold_shift(h, fold)
    if C == 0.0:
        return w
    zb, zt = fold.get("z_bot", -15.0), fold.get("z_top", 0.0)
    H = zt - zb
    k = 4.0 * C * np.sin(2.0 * np.pi * h / fold["wavelength"]) / H ** 2
    # w = z + k (z - zb)(zt - z)  ->  -k z^2 + (1 + k (zb + zt)) z - (k zb zt + w) = 0
    a, b, c = -k, 1.0 + k * (zb + zt), -(k * zb * zt + w)
    lin = np.abs(a) < 1e-12
    disc = np.sqrt(np.maximum(b * b - 4.0 * a * c, 0.0))
    with np.errstate(divide="ignore", invalid="ignore"):
        z = np.where(lin, -c / np.where(lin, b, 1.0), (-b + disc) / (2.0 * np.where(lin, 1.0, a)))
        z2 = (-b - disc) / (2.0 * np.where(lin, 1.0, a))
    # keep the root of the monotone branch (closest to the harmonic estimate w)
    return np.where(lin | (np.abs(z - w) <= np.abs(z2 - w)), z, z2)


def main():
    script_dir = os.path.dirname(os.path.realpath(__file__))
    ap = argparse.ArgumentParser(description="Validate MUSE SIS results against a synthetic truth.")
    ap.add_argument("-c", "--config", default=os.path.join(script_dir, "truth_validation.json"))
    ap.add_argument("-w", "--work", help="working directory (default: examples/<work_folder>)")
    ap.add_argument("-t", "--truth", help="truth image or grid (overrides the config)")
    ap.add_argument("-o", "--out", help="output directory (overrides the config)")
    args = ap.parse_args()

    with open(args.config) as f:
        cfg = json.load(f)
    cfg_dir = os.path.dirname(os.path.realpath(args.config))
    categories = cfg["categories"]
    K = len(categories)
    cat_to_idx = {c: i for i, c in enumerate(categories)}
    ev = cfg["evaluation"]

    work = args.work or os.path.join(script_dir, "..", "..", cfg["work_folder"])
    project = os.path.join(work, cfg["project_name"])
    obj_file = os.path.join(project, "out", "geometry", "surf",
                            f"{cfg['geometry']['name']}.{cfg['geometry']['ext']}")
    comp_dir = os.path.join(project, "out", "compute", cfg["compute"]["folder"])
    samples_file = os.path.join(script_dir, "..", "data", cfg["samples"])
    truth_file = args.truth or os.path.join(cfg_dir, cfg["truth"]["file"])
    out_dir = args.out or os.path.join(project, "out", "validation", cfg["output"]["dir"])
    os.makedirs(out_dir, exist_ok=True)

    for p in (obj_file, comp_dir, samples_file, truth_file):
        if not os.path.exists(p):
            sys.exit(f"Not found: {p}")
    ih, iv = (AXES[a.upper()] for a in cfg["geometry"]["axes"])

    # --- samples ---
    names, data = read_muse_csv(samples_file)
    col = {n: i for i, n in enumerate(names)}
    s_hv = data[:, [ih, iv]]
    fold = cfg.get("fold")
    if fold:
        s_hv[:, 1] = unfold_v(s_hv[:, 0], s_hv[:, 1], fold)
    s_cat = data[:, col[cfg["varname"]]].astype(int)
    keep = np.isin(s_cat, categories)
    s_hv, s_cat = s_hv[keep], s_cat[keep]
    s_idx = np.array([cat_to_idx[c] for c in s_cat])
    prior = np.bincount(s_idx, minlength=K) / len(s_idx)

    # --- mesh nodes (polygon centroids, same order as the muse_compute outputs) ---
    V, faces = read_obj(obj_file)
    if fold:
        V = V.copy()
        V[:, iv] = unfold_v(V[:, ih], V[:, iv], fold)
    nodes = np.array([V[f].mean(axis=0) for f in faces])[:, [ih, iv]]
    tri_hv, tri_poly = [], []
    for pid, f in enumerate(faces):
        for j in range(1, len(f) - 1):
            tri_hv.append(V[[f[0], f[j], f[j + 1]]][:, [ih, iv]])
            tri_poly.append(pid)
    tri_hv = np.array(tri_hv)

    # --- MUSE outputs ---
    best_vals = read_column(os.path.join(comp_dir, cfg["compute"]["best"])).round().astype(int)
    if len(best_vals) != len(nodes):
        sys.exit(f"{len(best_vals)} values in class_best vs {len(nodes)} mesh polygons")
    best = np.array([cat_to_idx.get(c, -1) for c in best_vals])
    P = np.column_stack([read_column(os.path.join(comp_dir, cfg["compute"]["pdf"].format(cat=c)))
                         for c in categories])
    P = P / P.sum(axis=1, keepdims=True)

    real_files = []
    if cfg["compute"].get("realizations"):
        real_files = sorted(glob.glob(os.path.join(comp_dir, cfg["compute"]["realizations"])))
    reals = [np.array([cat_to_idx.get(c, -1) for c in read_column(f).round().astype(int)])
             for f in real_files]

    # --- truth ---
    truth, truth_info = load_truth(cfg["truth"], truth_file, categories, s_hv, s_idx)
    if cfg["truth"].get("register"):
        truth_info["registration"] = register_truth(truth, s_hv, s_idx)
        reg = truth_info["registration"]
        if reg["registered"]:
            print(f"Registered truth extent: {reg['extent']} (agreement {reg['agreement_used_boreholes']:.3f}, "
                  f"boreholes excluded from the fit: {reg['excluded_boreholes'] or 'none'})")
    truth_info["extent_used"] = {"hmin": truth.hmin, "hmax": truth.hmax, "vmin": truth.vmin, "vmax": truth.vmax}
    t_nodes = truth.lookup(nodes[:, 0], nodes[:, 1])
    t_samples = truth.lookup(s_hv[:, 0], s_hv[:, 1])
    colors = truth.colors or CLASS_FALLBACK[:K]

    # consistency of the truth with the borehole data
    ok = t_samples >= 0
    cm_samples = confusion(s_idx[ok], t_samples[ok], K)
    consistency = {"n_samples": int(len(s_idx)), "n_on_truth": int(ok.sum()),
                   "agreement": float((s_idx[ok] == t_samples[ok]).mean())}

    # --- evaluation mask ---
    dist, nn_idx = nearest(nodes, s_hv)
    nn = s_idx[nn_idx]
    valid = (t_nodes >= 0) & (best >= 0)
    evalm = valid & (dist >= ev["exclude_distance"])
    t, b, n_ = t_nodes[evalm], best[evalm], nn[evalm]

    # --- estimates to evaluate: MUSE, optional MUSE + MAPS, nearest-sample baseline ---
    est = {"best": {"label": "MUSE SIS (most probable)", "cls": best, "P": P, "color": C_MUSE}}
    mcfg = cfg.get("maps", {})
    maps_info = None
    if mcfg.get("enabled"):
        if mcfg.get("target_proportions", "muse") == "samples":
            target = prior
        else:
            target = np.bincount(best[best >= 0], minlength=K) / (best >= 0).sum()
        mcls, Pm, maps_info = maps_clean(P, nodes, s_hv, s_idx, target, mcfg)
        maps_info.update({k: v for k, v in mcfg.items() if k != "enabled"})
        est["maps"] = {"label": "MUSE SIS + MAPS", "cls": mcls, "P": Pm, "color": C_MAPS}
    est["nn"] = {"label": "Nearest sample", "cls": nn, "P": None, "color": C_BASE}
    sim = [k for k in est if est[k]["P"] is not None]

    cm_best = confusion(t, b, K)
    metrics = {k: classification_metrics(confusion(t, e["cls"][evalm], K)) for k, e in est.items()}
    prob = {k: probabilistic_metrics(est[k]["P"][evalm], t, prior, est[k]["cls"][evalm],
                                     ev["n_reliability_bins"]) for k in sim}
    Hs = {k: entropy(est[k]["P"]) for k in sim}
    H = Hs["best"]

    # error vs entropy
    edges = np.linspace(0, 1, ev["n_entropy_bins"] + 1)
    unc = {}
    for k in sim:
        err = est[k]["cls"][evalm] != t
        He = Hs[k][evalm]
        unc[k] = {"mean_entropy": float(He.mean()),
                  "mean_entropy_correct": float(He[~err].mean()) if (~err).any() else None,
                  "mean_entropy_wrong": float(He[err].mean()) if err.any() else None,
                  "auc_entropy_vs_error": auc(He, err)}
        if k == "best":
            hb = np.clip(np.digitize(He, edges) - 1, 0, len(edges) - 2)
            ent_tab = []
            for j in range(len(edges) - 1):
                s = hb == j
                ent_tab.append({"h_min": edges[j], "h_max": edges[j + 1], "n": int(s.sum()),
                                "error_rate": float(err[s].mean()) if s.any() else None})

    # metrics by distance (all valid nodes, including those near samples)
    dist_tab = []
    de = ev["distance_bins"]
    for d0, d1 in zip(de[:-1], de[1:]):
        s = valid & (dist >= d0) & (dist < d1)
        row = {"d_min": d0, "d_max": d1, "n": int(s.sum())}
        for k in est:
            row[f"oa_{k}"] = float((est[k]["cls"][s] == t_nodes[s]).mean()) if s.any() else None
        for k in sim:
            row[f"kappa_{k}"] = (classification_metrics(confusion(t_nodes[s], est[k]["cls"][s], K))["kappa"]
                                 if s.any() else None)
            row[f"brier_{k}"] = (probabilistic_metrics(est[k]["P"][s], t_nodes[s], prior, est[k]["cls"][s], 2)
                                 ["brier"] if s.any() else None)
            row[f"entropy_{k}"] = float(Hs[k][s].mean()) if s.any() else None
        dist_tab.append(row)

    # per-realization metrics
    real_summary = None
    if reals:
        rm = [classification_metrics(confusion(t, r[evalm], K)) for r in reals]
        real_summary = {key: {"mean": float(np.mean([m[key] for m in rm])),
                              "std": float(np.std([m[key] for m in rm]))}
                        for key in ("overall_accuracy", "kappa", "balanced_accuracy", "macro_f1")}
        real_summary["n_realizations"] = len(reals)

    # --- structure on a regular grid ---
    dh, dv = ev["grid_resolution"]
    grid = {"dh": dh, "dv": dv,
            "h": np.arange(truth.hmin + dh / 2, truth.hmax, dh),
            "v": np.arange(truth.vmax - dv / 2, truth.vmin, -dv)}
    HH, VV = np.meshgrid(grid["h"], grid["v"])
    # truth on the same support of the estimates (value at the centroid over the whole triangle), so
    # that the structural metrics are not biased by the mesh discretization; "pixels" uses the image
    if ev.get("structure_truth", "triangles") == "pixels":
        grids = {"truth": truth.lookup(HH.ravel(), VV.ravel()).reshape(HH.shape)}
    else:
        grids = {"truth": rasterize(tri_hv, tri_poly, t_nodes, grid, -1)}
    for k in est:
        grids[k] = rasterize(tri_hv, tri_poly, est[k]["cls"], grid, -1)
    outside = grids["best"] < 0
    grids["truth"][outside] = -1
    ent_grid = rasterize(tri_hv, tri_poly, H, grid, np.nan)
    gdist = rasterize(tri_hv, tri_poly, dist, grid, np.nan)
    eval_mask_grid = np.nan_to_num(gdist, nan=-1) >= ev["exclude_distance"]

    lags_h = np.arange(1, max(2, int(round(ev["max_lag"][0] / dh))) + 1)
    lags_v = np.arange(1, max(2, int(round(ev["max_lag"][1] / dv))) + 1)
    struct = {name: structure(G, K, grid, lags_h, lags_v) for name, G in grids.items()}
    if reals:
        rs = [structure(rasterize(tri_hv, tri_poly, r, grid, -1), K, grid, lags_h, lags_v) for r in reals]
        struct["realizations"] = {key: np.array([s[key] for s in rs])
                                  for key in ("vario_h", "vario_v", "run_h", "run_v", "proportions")}

    def vario_rmse(name, key):
        d = struct[name][key] - struct["truth"][key]
        return float(np.sqrt(np.nanmean(d ** 2)))

    struct_summary = {k: {"vario_rmse_h": vario_rmse(k, "vario_h"), "vario_rmse_v": vario_rmse(k, "vario_v")}
                      for k in est}

    # ----------------------------------------------------------------
    # reporting
    # ----------------------------------------------------------------
    n_valid, n_eval = int(valid.sum()), int(evalm.sum())
    summary = {
        "inputs": {"mesh": obj_file, "compute": comp_dir, "samples": samples_file, "truth": truth_file},
        "truth": truth_info,
        "consistency_samples_vs_truth": consistency,
        "nodes": {"total": int(len(nodes)), "with_truth": n_valid, "evaluated": n_eval,
                  "excluded_near_samples": n_valid - n_eval,
                  "exclude_distance": ev["exclude_distance"]},
        "maps": maps_info,
        "classification": {est[k]["label"]: {m: v for m, v in metrics[k].items() if m != "per_class"}
                           for k in est},
        "probabilistic": {est[k]["label"]: {m: v for m, v in prob[k].items() if not m.startswith("reliability")}
                          for k in sim},
        "uncertainty": {est[k]["label"]: unc[k] for k in sim},
        "muse_realizations": real_summary,
        "structure": {est[k]["label"]: struct_summary[k] for k in est},
    }
    with open(os.path.join(out_dir, "metrics_summary.json"), "w") as f:
        json.dump(to_jsonable(summary), f, indent=2)

    def cells(r):
        return [fmt(v, 4) if isinstance(v, float) else ("-" if v is None else v) for v in r.values()]

    for k in sim:
        cm = confusion(t, est[k]["cls"][evalm], K)
        write_csv(os.path.join(out_dir, f"confusion_matrix_{k}.csv"), ["true\\pred"] + categories,
                  [[categories[i]] + cm[i].tolist() for i in range(K)])
    write_csv(os.path.join(out_dir, "confusion_matrix_samples_vs_truth.csv"),
              ["sample\\truth"] + categories, [[categories[i]] + cm_samples[i].tolist() for i in range(K)])
    header = ["class", "support", "truth_proportion"]
    for k in est:
        header += [f"{k}_proportion", f"{k}_precision", f"{k}_recall", f"{k}_f1"]
    header += ["truth_run_h"] + [f"{k}_run_h" for k in est] + ["truth_run_v"] + [f"{k}_run_v" for k in est]
    rows_pc = []
    for i in range(K):
        n_tot = metrics["best"]["n"]
        row = [categories[i], int(metrics["best"]["per_class"]["support"][i]),
               fmt(metrics["best"]["per_class"]["support"][i] / n_tot, 4)]
        for k in est:
            pc = metrics[k]["per_class"]
            row += [fmt(pc["predicted"][i] / n_tot, 4), fmt(pc["precision"][i]), fmt(pc["recall"][i]),
                    fmt(pc["f1"][i])]
        row += [fmt(struct["truth"]["run_h"][i], 2)] + [fmt(struct[k]["run_h"][i], 2) for k in est]
        row += [fmt(struct["truth"]["run_v"][i], 2)] + [fmt(struct[k]["run_v"][i], 2) for k in est]
        rows_pc.append(row)
    write_csv(os.path.join(out_dir, "per_class.csv"), header, rows_pc)
    write_csv(os.path.join(out_dir, "metrics_by_distance.csv"), list(dist_tab[0].keys()),
              [cells(r) for r in dist_tab])
    write_csv(os.path.join(out_dir, "error_vs_entropy.csv"), list(ent_tab[0].keys()),
              [cells(r) for r in ent_tab])
    for k in sim:
        rel = prob[k]["reliability_top_label"]
        write_csv(os.path.join(out_dir, f"reliability_top_label_{k}.csv"), ["count", "mean_prob", "observed_freq"],
                  [[int(c), fmt(m, 4), fmt(o, 4)] for c, m, o in zip(rel["count"], rel["mean_prob"],
                                                                    rel["observed_freq"])])
    write_csv(os.path.join(out_dir, "nodes_validation.csv"),
              ["h", "v", "truth"] + [f"{k}_class" for k in est] + [f"{k}_p_truth" for k in sim]
              + [f"{k}_entropy" for k in sim] + ["dist", "evaluated"],
              [[f"{nodes[i, 0]:.4f}", f"{nodes[i, 1]:.4f}", categories[t_nodes[i]] if t_nodes[i] >= 0 else ""]
               + [categories[est[k]["cls"][i]] for k in est]
               + [f"{est[k]['P'][i, t_nodes[i]]:.4f}" if t_nodes[i] >= 0 else "" for k in sim]
               + [f"{Hs[k][i]:.4f}" for k in sim] + [f"{dist[i]:.4f}", int(evalm[i])]
               for i in range(len(nodes))])

    # summary table (Markdown + LaTeX) for the paper
    rows = [("Overall accuracy", "overall_accuracy"), ("Cohen's kappa", "kappa"),
            ("Balanced accuracy", "balanced_accuracy"), ("Macro F1", "macro_f1"),
            ("Weighted F1", "weighted_f1")]
    rows = [(name, [metrics[k][key] for k in est]) for name, key in rows]
    rows += [("Indicator variogram RMSE (horizontal)", [struct_summary[k]["vario_rmse_h"] for k in est]),
             ("Indicator variogram RMSE (vertical)", [struct_summary[k]["vario_rmse_v"] for k in est])]
    prow = [("Brier score", "brier"), ("Brier skill score", "brier_skill_score"), ("Log-loss", "log_loss"),
            ("Log-loss skill score", "log_loss_skill_score"), ("ECE (most probable class)", "ece_top_label")]
    prow = [(name, [prob[k][key] for k in sim]) for name, key in prow]
    prow += [("Mean normalized entropy", [unc[k]["mean_entropy"] for k in sim]),
             ("AUC entropy vs error", [unc[k]["auc_entropy_vs_error"] for k in sim])]
    labels = [est[k]["label"] for k in est]
    with open(os.path.join(out_dir, "summary_table.md"), "w") as f:
        f.write(f"Evaluated nodes: {n_eval} of {n_valid} (excluded within "
                f"{ev['exclude_distance']} m of a sample). Samples vs truth agreement: "
                f"{consistency['agreement']:.3f}.\n\n")
        f.write("| Metric | " + " | ".join(labels) + " |\n|---|" + "---:|" * len(labels) + "\n")
        for name, vals in rows:
            f.write(f"| {name} | " + " | ".join(fmt(v) for v in vals) + " |\n")
        f.write("\n| Probabilistic metric | " + " | ".join(est[k]["label"] for k in sim) + " |\n|---|"
                + "---:|" * len(sim) + "\n")
        for name, vals in prow:
            f.write(f"| {name} | " + " | ".join(fmt(v) for v in vals) + " |\n")
        if maps_info:
            f.write(f"\nMAPS: window {mcfg['radius_h']} x {mcfg['radius_v']} m, angle {mcfg.get('angle', 0.0)} deg, "
                    f"data weight {mcfg.get('data_weight', 5.0)}, iterations {mcfg.get('iterations', 1)}, "
                    f"proportion correction {mcfg.get('match_proportions', True)}; "
                    f"{maps_info['neighbours_per_node']:.1f} nodes and {maps_info['samples_per_node']:.1f} "
                    f"samples per window on average.\n")
        if real_summary:
            f.write(f"\n| Single realizations (n = {real_summary['n_realizations']}) | mean | std |\n"
                    "|---|---:|---:|\n")
            for key in ("overall_accuracy", "kappa", "balanced_accuracy", "macro_f1"):
                f.write(f"| {key} | {fmt(real_summary[key]['mean'])} | {fmt(real_summary[key]['std'])} |\n")
    with open(os.path.join(out_dir, "summary_table.tex"), "w") as f:
        f.write("\\begin{tabular}{l" + "r" * len(labels) + "}\n\\hline\n"
                "Metric & " + " & ".join(labels) + " \\\\\n\\hline\n")
        for name, vals in rows:
            f.write(f"{name} & " + " & ".join(fmt(v) for v in vals) + " \\\\\n")
        f.write("\\hline\n")
        for name, vals in prow:
            f.write(f"{name} & " + " & ".join(fmt(v) for v in vals) + " & --" * (len(labels) - len(sim))
                    + " \\\\\n")
        f.write("\\hline\n\\end{tabular}\n")

    if cfg["output"].get("figures", True):
        make_figures(out_dir, cfg["output"].get("format", "png"), categories, colors, grid, grids, est,
                     ent_grid, cm_best, prob, ent_tab, dist_tab, struct, lags_h, lags_v, eval_mask_grid)

    # console report
    print(f"Truth: {truth_file} ({truth_info['type']}, {truth_info['shape']})")
    print(f"Samples vs truth agreement: {consistency['agreement']:.3f} "
          f"({consistency['n_on_truth']} samples on the truth)")
    print(f"Nodes: {len(nodes)} total, {n_valid} with truth, {n_eval} evaluated "
          f"(>= {ev['exclude_distance']} m from samples)")
    short = {"best": "MUSE", "maps": "MUSE+MAPS", "nn": "NN"}
    print(f"{'metric':<40}" + "".join(f"{short[k]:>11}" for k in est))
    for name, vals in rows:
        print(f"{name:<40}" + "".join(f"{fmt(v):>11}" for v in vals))
    for name, vals in prow:
        print(f"{name:<40}" + "".join(f"{fmt(v):>11}" for v in vals))
    if not reals:
        print("No single realizations found: per-realization metrics skipped.")
    print(f"Results written to {out_dir}")


if __name__ == "__main__":
    main()
