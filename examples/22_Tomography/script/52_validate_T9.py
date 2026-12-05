#!/usr/bin/env python3
"""
Line-to-line validation of the seismic case (test T9), after 51_run_T9.sh.

For each direction (condA: conditioned on line A, predicting line B; condB: the opposite) the values of the
MUSE realizations in the hexahedral cells containing the held-out samples (nearest centroid) are compared with
the samples of the held-out line. Baselines, with the conditioning line only:
  OK    ordinary kriging (GSTools) of the normal scores with the SAME variogram model used by muse_compute
        (horizontal ellipse of muse_vario --dim 3Dxy: azimuth, max/min ranges; vertical range --zrange 3.0;
        nugget and family of the fit), back-transformed by sampling the gaussian predictive distribution
  IDW   inverse distance (16 nearest, power 2) in the anisotropic space of the same model
Velocity metrics: RMSE, MAE, bias, coverage of the central 80% and 95% intervals, CRPS.
Class metrics (3 classes): accuracy and kappa of the most probable class, Brier skill score against the class
proportions of the conditioning line. MUSE: sIs class probabilities (and the sGs realizations classified with the
velocity thresholds); OK: gaussian predictive probabilities of the threshold intervals; IDW: classified estimate.
The categories derive from the inversion (velocity thresholds): they are not an independent ground truth.

Usage: python3 52_validate_T9.py [T9 working directory, default ../../MUSE_test/22_Tomography_T9]
Output (in the working directory): T9_metrics.csv, T9_table.tex, T9_summary.json
Requires numpy, scipy, gstools.
"""
import csv
import glob
import json
import sys
from pathlib import Path

import gstools as gs
import numpy as np
from scipy.spatial import cKDTree
from scipy.stats import norm

SCRIPT_DIR = Path(__file__).resolve().parent
ZRANGE = 3.0                                    # --zrange of 10_test_MUSE_22_Tomography.sh
N_PRED = 400                                    # samples of the OK predictive distribution
GS_MODELS = {"Exp": (gs.Exponential, 3.0), "Sph": (gs.Spherical, 1.0), "Gau": (gs.Gaussian, 2.0 * np.sqrt(3.0 / np.pi))}
RNG = np.random.default_rng(1)


def read_csv(path):
    rows = []
    for line in Path(path).read_text().splitlines():
        try:
            rows.append([float(v) for v in line.split(";")])
        except ValueError:
            pass
    return np.array(rows)                       # X, Y, Z, S, A, Q, C


def read_vtk_centroids(path):
    with open(path) as f:
        lines = f.read().splitlines()
    i = next(k for k, l in enumerate(lines) if l.startswith("POINTS"))
    n = int(lines[i].split()[1])
    P = np.array([[float(t) for t in l.split()] for l in lines[i + 1:i + 1 + n]])
    j = next(k for k, l in enumerate(lines) if l.startswith("CELLS"))
    m = int(lines[j].split()[1])
    cells = [list(map(int, l.split()[1:])) for l in lines[j + 1:j + 1 + m]]
    return np.array([P[c].mean(axis=0) for c in cells])


def crps_ensemble(ens, y):
    ens = np.sort(ens, axis=0)
    m = ens.shape[0]
    i = np.arange(1, m + 1)[:, None]
    return np.mean(np.abs(ens - y[None, :]), axis=0) - np.sum((2 * i - m - 1) * ens, axis=0) / (m * m)


class NormalScore:
    def __init__(self, values):
        self.z = np.sort(values)
        self.y = norm.ppf((np.arange(values.size) + 0.5) / values.size)

    def forward(self, v):
        return np.interp(v, self.z, self.y)

    def back(self, y):
        return np.interp(y, self.y, self.z)     # no tail extrapolation (as --extr None)


def model_from_json(vario_json):
    d = json.load(open(vario_json))
    s, f0 = d["summary"], d["fit_experimental_vario"][0]
    cls, to_range = GS_MODELS[f0["type"]]
    rmax, rmin = s["max_semiaxis"], s["min_semiaxis"]
    model = cls(dim=3, var=f0["sill"] - f0["nugget"], nugget=f0["nugget"], len_scale=rmax / to_range,
                anis=[rmin / rmax, ZRANGE / rmax], angles=[np.radians(90.0 - s["max_direction"]), 0.0, 0.0])
    info = {"type": f0["type"], "nugget": f0["nugget"], "range_max": rmax, "range_min": rmin, "range_z": ZRANGE,
            "azimuth": s["max_direction"]}
    return model, info


def aniso_coords(pos, info):
    a = np.radians(90.0 - info["azimuth"])
    R = np.array([[np.cos(a), np.sin(a), 0.0], [-np.sin(a), np.cos(a), 0.0], [0.0, 0.0, 1.0]])
    q = pos @ R.T
    return q / np.array([info["range_max"], info["range_min"], info["range_z"]])


def class_metrics(P, t, K, prior):
    pred = P.argmax(1)
    cm = np.zeros((K, K))
    np.add.at(cm, (t, pred), 1)
    n = cm.sum()
    po = np.trace(cm) / n
    pe = (cm.sum(0) * cm.sum(1)).sum() / n ** 2
    O = np.eye(K)[t]
    brier = np.mean(((P - O) ** 2).sum(1))
    brier_ref = np.mean(((prior[None, :] - O) ** 2).sum(1))
    return {"accuracy": po, "kappa": (po - pe) / (1 - pe), "brier_skill": 1 - brier / brier_ref}


def main():
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else SCRIPT_DIR.parents[1] / "MUSE_test" / "22_Tomography_T9"
    all_rows, summary = [], {}
    for fold in ("condA", "condB"):
        F, proj = base / "folds" / fold, base / "work" / f"t9_{fold}"
        if not (proj / "out").exists():
            print(f"{fold}: missing")
            continue
        cond, held = read_csv(F / "cube.csv"), read_csv(F / "heldout.csv")
        o = cond[:, :2].mean(0)
        to_local = lambda D: np.column_stack([D[:, 0] - o[0], D[:, 1] - o[1], D[:, 2]])
        pc, ph = to_local(cond), to_local(held)
        y, cls_h = held[:, 3], held[:, 6].astype(int)

        # velocity thresholds between consecutive classes (from the conditioning line)
        classes = np.unique(cond[:, 6]).astype(int)
        K = len(classes)
        cidx = {c: i for i, c in enumerate(classes)}
        thr = [0.5 * (cond[cond[:, 6] == classes[k], 3].max() + cond[cond[:, 6] == classes[k + 1], 3].min())
               for k in range(K - 1)]
        overlap = [cond[cond[:, 6] == classes[k], 3].max() > cond[cond[:, 6] == classes[k + 1], 3].min()
                   for k in range(K - 1)]
        t = np.array([cidx[c] for c in cls_h])
        prior = np.bincount([cidx[c] for c in cond[:, 6].astype(int)], minlength=K) / len(cond)
        to_class = lambda s: np.digitize(s, thr)

        # MUSE: sGs realizations and sIs probabilities in the cells of the held-out samples
        cent = to_local(read_vtk_centroids(proj / "out" / "geometry" / "volume" / "boundary.vtk"))
        _, cell = cKDTree(cent).query(ph)
        comp = next(p for p in (proj / "out" / "compute").glob("S_*") if p.is_dir())
        files = sorted(glob.glob(str(comp / "_varspace" / "S_*.csv")))
        R = np.array([np.loadtxt(f) for f in files])
        ens = R[:, cell]
        pdf_files = [comp / f"pdf_cat_{i}.csv" for i in range(1, K + 1)]
        P_sis = np.column_stack([np.loadtxt(p)[cell] for p in pdf_files]) if all(p.exists() for p in pdf_files) else None

        # OK and IDW with the same model
        vario = next(p for p in (proj / "out" / "vario").glob("S_DIR3Dxy/S.json"))
        model, info = model_from_json(vario)
        ns = NormalScore(cond[:, 3])
        ok = gs.krige.Ordinary(model, pc.T, ns.forward(cond[:, 3]), exact=False)
        m_ok, v_ok = ok(ph.T, return_var=True, mesh_type="unstructured")
        g = m_ok[None, :] + np.sqrt(np.maximum(v_ok, 0))[None, :] * RNG.standard_normal((N_PRED, len(y)))
        ens_ok = ns.back(g)
        qc, qh = aniso_coords(pc, info), aniso_coords(ph, info)
        d, nn = cKDTree(qc).query(qh, k=16)
        w = 1.0 / np.maximum(d, 1e-9) ** 2
        idw = (w * cond[nn, 3]).sum(1) / w.sum(1)

        def vel(name, mean, ensemble=None):
            e = mean - y
            r = {"fold": fold, "predictor": name, "RMSE": np.sqrt(np.mean(e ** 2)), "MAE": np.mean(np.abs(e)),
                 "bias": np.mean(e)}
            if ensemble is not None:
                lo80, hi80 = np.quantile(ensemble, [0.1, 0.9], axis=0)
                lo95, hi95 = np.quantile(ensemble, [0.025, 0.975], axis=0)
                r.update({"cov80": np.mean((y >= lo80) & (y <= hi80)), "cov95": np.mean((y >= lo95) & (y <= hi95)),
                          "CRPS": np.mean(crps_ensemble(ensemble, y))})
            else:
                r.update({"cov80": np.nan, "cov95": np.nan, "CRPS": r["MAE"]})
            return r

        rows = [vel("MUSE sGs", ens.mean(0), ens), vel("Ordinary kriging", ens_ok.mean(0), ens_ok), vel("IDW", idw)]

        # classes: probabilities of the threshold intervals
        def interval_probs(E):
            c = to_class(E)
            return np.stack([(c == k).mean(0) for k in range(K)], axis=1)
        y_thr = ns.forward(np.array(thr))
        cdf = norm.cdf((y_thr[None, :] - m_ok[:, None]) / np.sqrt(np.maximum(v_ok, 1e-12))[:, None])
        P_ok = np.diff(np.column_stack([np.zeros(len(y)), cdf, np.ones(len(y))]), axis=1)
        cls_rows = {"MUSE sGs (thresholds)": class_metrics(interval_probs(ens), t, K, prior),
                    "Ordinary kriging": class_metrics(P_ok, t, K, prior),
                    "IDW": class_metrics(np.eye(K)[to_class(idw)], t, K, prior)}
        if P_sis is not None:
            Ps = P_sis / np.maximum(P_sis.sum(1, keepdims=True), 1e-12)
            cls_rows = {"MUSE sIs": class_metrics(Ps, t, K, prior), **cls_rows}
        for r in rows:
            c = cls_rows.get(r["predictor"] if r["predictor"] != "MUSE sGs" else "MUSE sGs (thresholds)", {})
            r.update({f"class_{k}": v for k, v in c.items()})
        if "MUSE sIs" in cls_rows:
            rows.insert(1, {"fold": fold, "predictor": "MUSE sIs",
                            **{f"class_{k}": v for k, v in cls_rows["MUSE sIs"].items()}})
        all_rows += rows
        summary[fold] = {"n_conditioning": int(len(cond)), "n_heldout": int(len(y)), "n_realizations": int(len(R)),
                         "model": info, "thresholds": thr, "class_overlap": overlap,
                         "prior": prior.tolist(), "heldout_class_freq": (np.bincount(t, minlength=K) / len(t)).tolist()}
        print(f"\n{fold}: {len(cond)} conditioning, {len(y)} held-out samples, {len(R)} realizations, model {info}")
        print(f"  thresholds {np.round(thr, 1)} (class ranges overlap: {overlap})")
        for r in rows:
            print("  " + "  ".join(f"{k}={v:.3f}" if isinstance(v, float) else f"{k}={v}" for k, v in r.items()))

    keys = sorted({k for r in all_rows for k in r}, key=lambda k: list(all_rows[0]).index(k) if k in all_rows[0] else 99)
    with open(base / "T9_metrics.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(all_rows)
    json.dump(summary, open(base / "T9_summary.json", "w"), indent=2, default=float)

    def f3(r, k, fmt="{:.3f}"):
        x = r.get(k, np.nan)
        return "-" if x is None or (isinstance(x, float) and np.isnan(x)) else fmt.format(x)

    L = ["\\begin{tabular}{llrrrrrrrr}", "\\hline",
         "Fold & Predictor & RMSE & Bias & Cov. 80\\% & Cov. 95\\% & CRPS & Accuracy & Kappa & Brier skill \\\\", "\\hline"]
    for r in all_rows:
        L.append(f"{r['fold']} & {r['predictor']} & {f3(r, 'RMSE', '{:.1f}')} & {f3(r, 'bias', '{:+.1f}')} & {f3(r, 'cov80')} & "
                 f"{f3(r, 'cov95')} & {f3(r, 'CRPS', '{:.1f}')} & {f3(r, 'class_accuracy')} & {f3(r, 'class_kappa')} & "
                 f"{f3(r, 'class_brier_skill')} \\\\")
    L += ["\\hline", "\\end{tabular}"]
    (base / "T9_table.tex").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
