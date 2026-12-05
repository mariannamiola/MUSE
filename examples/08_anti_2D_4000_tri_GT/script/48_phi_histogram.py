#!/usr/bin/env python3
"""
Histogram reproduction of the porosity in the folded case (test T8c), on the full run of the example.

Reference distribution: by Equation (2) the porosity is uniform within the interval of its class, so over the
reference section it is a mixture of uniform distributions U[phi_min_c, phi_max_c] weighted by the class
proportions of the reference section (realizations_summary.json of 70_validate_realizations.py). The intervals
come from the samples of each class. The CDF of each sGs realization (cells weighted by their area) is compared
with this mixture and with the samples (KS distance).

Usage: python3 48_phi_histogram.py [-w <work dir>]
Output (in <project>/out/validation/_validation): phi_histogram.json, phi_histogram.png
"""
import argparse
import glob
import importlib.util
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("validate", SCRIPT_DIR / "30_validate_truth.py")
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)
NAMES = {1: "S", 2: "SiS", 3: "G", 4: "CS", 5: "St", 6: "CC", 7: "SaS", 8: "R"}


def weighted_cdf(x, values, weights):
    o = np.argsort(values)
    cw = np.concatenate([[0.0], np.cumsum(weights[o]) / weights.sum()])
    return cw[np.searchsorted(values[o], x, side="right")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-w", "--work", default=str(SCRIPT_DIR.parents[1] / "MUSE_test"))
    args = ap.parse_args()
    cfg = json.load(open(SCRIPT_DIR / "truth_validation.json"))
    project = Path(args.work) / cfg["project_name"]
    out = project / "out" / "validation" / "_validation"

    _, data = v.read_muse_csv(str(SCRIPT_DIR.parent / "data" / cfg["samples"]))
    phi, cls = data[:, 3], data[:, 4].astype(int)
    ref_prop = {k: p["reference"] for k, p in json.load(open(out / "realizations_summary.json"))["proportions"].items()}
    intervals = {NAMES[c]: (phi[cls == c].min(), phi[cls == c].max()) for c in np.unique(cls)}

    V, faces = v.read_obj(str(project / "out" / "geometry" / "surf" / "anti.obj"))
    area = np.array([0.5 * np.linalg.norm(np.cross(V[f[1]] - V[f[0]], V[f[2]] - V[f[0]])) for f in faces])
    files = sorted(glob.glob(str(project / "out" / "compute" / "phi_anti_DIR2D_geom_anti" / "_varspace" / "phi_*.csv")))
    R = np.array([np.loadtxt(f) for f in files])

    x = np.linspace(0.0, 1.0, 2001)
    tot = sum(ref_prop.values())
    f_ref = sum(ref_prop[k] / tot * np.clip((x - lo) / max(hi - lo, 1e-9), 0, 1) for k, (lo, hi) in intervals.items())
    f_smp = np.searchsorted(np.sort(phi), x, side="right") / phi.size
    F = np.array([weighted_cdf(x, r, area) for r in R])
    ks_ref = np.abs(F - f_ref).max(1)
    ks_smp = np.abs(F - f_smp).max(1)
    wm = (R * area).sum(1) / area.sum()
    ref_mean = sum(ref_prop[k] / tot * 0.5 * (lo + hi) for k, (lo, hi) in intervals.items())

    res = {"n_realizations": len(R), "reference_mean": ref_mean, "samples_mean": float(phi.mean()),
           "realization_mean": [float(wm.mean()), float(wm.std(ddof=1))],
           "ks_vs_reference_mixture": {"median": float(np.median(ks_ref)), "p25": float(np.percentile(ks_ref, 25)),
                                       "p75": float(np.percentile(ks_ref, 75))},
           "ks_vs_samples": {"median": float(np.median(ks_smp)), "p25": float(np.percentile(ks_smp, 25)),
                             "p75": float(np.percentile(ks_smp, 75))},
           "ks_samples_vs_reference_mixture": float(np.abs(f_smp - f_ref).max())}
    json.dump(res, open(out / "phi_histogram.json", "w"), indent=2)
    print(json.dumps(res, indent=2))

    plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
                         "font.size": 8, "pdf.fonttype": 42})
    fig, ax = plt.subplots(figsize=(3.4, 2.6))
    lo, hi = np.percentile(F, [5, 95], axis=0)
    ax.fill_between(x, lo, hi, color="#2a78d6", alpha=0.3, lw=0, label="MUSE realizations (5-95%)")
    ax.plot(x, f_ref, color="#1a1a19", lw=1.2, label="Reference mixture")
    ax.plot(x, f_smp, color="#eb6834", lw=1.0, ls="--", label="Samples")
    ax.set_xlabel("Porosity [-]")
    ax.set_ylabel("F(phi)")
    ax.legend(frameon=False, fontsize=6.5)
    fig.savefig(out / "phi_histogram.png", dpi=300, bbox_inches="tight")


if __name__ == "__main__":
    main()
