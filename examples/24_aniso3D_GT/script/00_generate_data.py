#!/usr/bin/env python3
"""
Generate a synthetic 3D dataset with a KNOWN anisotropic variogram (ground truth),
to validate the muse_vario FULL 3D ellipsoid workflow (--dim 3D --dir DIR --vario MODEL).

The field is an exact Gaussian Random Field, sampled at scattered points, built by
Cholesky factorization of the anisotropic exponential covariance:

    C(h) = sill * exp(-3 * h' / range_max) + nugget * delta(h)

where h' is the anisotropic distance computed with the GSLIB setrot() convention
(the same convention used by geostatslib and by the MUSE fitted "range", which is
the EFFECTIVE range: gamma(h) = c0 + c*(1 - exp(-3h/r)) ).

Other covariance families (r = h' / range_max, same effective-range convention of the MUSE fit):
    spherical:   C = sill * (1 - 1.5 r + 0.5 r^3) for r < 1, 0 otherwise
    gaussian:    C = sill * exp(-3 r^2)

Outputs (in ../data, or in the folder given by --out):
    data.csv          - MUSE csv input (X;Y;Z;phi), same layout of the other examples
    ground_truth.json - the exact variogram parameters used for the generation

Usage (no arguments: the reference dataset of the example):
    python3 00_generate_data.py [--out DIR] [--n N] [--model exp|sph|gau] [--ranges MAX,MIN,Z]
                                [--angles AZ,ROLL,PITCH] [--nugget C0] [--clustered] [--seed S]
"""
import argparse
import json
import os
import numpy as np

# =============================== GROUND TRUTH =================================
RANGE_MAX = 60.0   # effective range along the major axis
RANGE_MIN = 30.0   # effective range along the in-plane minor axis
RANGE_Z   = 12.0   # effective range along the third (sub-vertical) axis
AZIMUTH   = 30.0   # setrot ang1: azimuth of the major axis (degree, clockwise from North)
ROLL      = 15.0   # setrot ang2: dip of the major axis above the horizontal (degree)
PITCH     = 0.0    # setrot ang3: rotation around the major axis (degree)
NUGGET    = 0.10   # nugget variance (iid noise added to the field)
SILL      = 0.90   # structured sill (total variance = SILL + NUGGET = 1)

N_POINTS  = 3000                    # number of scattered samples
BOX       = (150.0, 150.0, 50.0)    # domain extents: X, Y and vertical thickness
SEED      = 42                      # random seed for full reproducibility
# ==============================================================================


def setrot_rows(ang1, ang2, ang3, anis1, anis2):
    """GSLIB setrot(): rows of the anisotropy-scaled rotation matrix."""
    alpha = np.radians(90.0 - ang1)
    beta = np.radians(-ang2)
    theta = np.radians(ang3)
    sina, cosa = np.sin(alpha), np.cos(alpha)
    sinb, cosb = np.sin(beta), np.cos(beta)
    sint, cost = np.sin(theta), np.cos(theta)
    afac1, afac2 = 1.0 / max(anis1, 1e-20), 1.0 / max(anis2, 1e-20)
    return np.array([
        [cosb * cosa, cosb * sina, -sinb],
        [afac1 * (-cost * sina + sint * sinb * cosa),
         afac1 * (cost * cosa + sint * sinb * sina),
         afac1 * (sint * cosb)],
        [afac2 * (sint * sina + cost * sinb * cosa),
         afac2 * (-sint * cosa + cost * sinb * sina),
         afac2 * (cost * cosb)],
    ])


MODELS = {"exp": "EXPONENTIAL", "sph": "SPHERICAL", "gau": "GAUSSIAN"}


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"),
                    help="output folder (default: ../data)")
    ap.add_argument("--n", type=int, default=N_POINTS, help="number of samples")
    ap.add_argument("--model", choices=MODELS, default="exp", help="covariance family")
    ap.add_argument("--ranges", default=f"{RANGE_MAX:g},{RANGE_MIN:g},{RANGE_Z:g}",
                    help="effective ranges: major,minor,third axis")
    ap.add_argument("--angles", default=f"{AZIMUTH:g},{ROLL:g},{PITCH:g}", help="setrot angles: azimuth,roll,pitch")
    ap.add_argument("--nugget", type=float, default=NUGGET, help="nugget (structured sill = 1 - nugget)")
    ap.add_argument("--clustered", action="store_true",
                    help="70%% of the samples in 5 gaussian clusters (std 10), the rest uniform")
    ap.add_argument("--seed", type=int, default=SEED, help="random seed")
    return ap.parse_args()


def main():
    a = parse_args()
    range_max, range_min, range_z = (float(v) for v in a.ranges.split(","))
    azimuth, roll, pitch = (float(v) for v in a.angles.split(","))
    nugget, sill, n = a.nugget, 1.0 - a.nugget, a.n
    rng = np.random.default_rng(a.seed)

    # Scattered sample locations: uniform in the box, Z expressed as depth (negative)
    x = rng.uniform(0.0, BOX[0], n)
    y = rng.uniform(0.0, BOX[1], n)
    z = rng.uniform(-BOX[2], 0.0, n)
    if a.clustered:
        # 70% of the samples around 5 centres drawn uniformly in the box (clipped to the box)
        n_cl = int(round(0.7 * n))
        centres = np.column_stack([rng.uniform(0.0, BOX[0], 5), rng.uniform(0.0, BOX[1], 5),
                                   rng.uniform(-BOX[2], 0.0, 5)])
        k = rng.integers(0, 5, n_cl)
        cl = centres[k] + rng.normal(0.0, 10.0, (n_cl, 3))
        x[:n_cl] = np.clip(cl[:, 0], 0.0, BOX[0])
        y[:n_cl] = np.clip(cl[:, 1], 0.0, BOX[1])
        z[:n_cl] = np.clip(cl[:, 2], -BOX[2], 0.0)
    pts = np.column_stack([x, y, z])

    # Anisotropic distance: transform once with the scaled rotation, then plain euclidean
    R = setrot_rows(azimuth, roll, pitch, range_min / range_max, range_z / range_max)
    q = pts @ R.T
    diff = q[:, None, :] - q[None, :, :]
    dist = np.sqrt(np.sum(diff * diff, axis=2))

    # Exact anisotropic covariance (effective-range convention of the MUSE fit)
    r = dist / range_max
    if a.model == "exp":
        cov = sill * np.exp(-3.0 * r)
    elif a.model == "sph":
        cov = np.where(r < 1.0, sill * (1.0 - 1.5 * r + 0.5 * r ** 3), 0.0)
    else:
        cov = sill * np.exp(-3.0 * r ** 2)
    cov[np.diag_indices_from(cov)] += 1e-8  # jitter for numerical stability

    # Exact GRF by Cholesky factorization + independent nugget noise
    L = np.linalg.cholesky(cov)
    phi = L @ rng.standard_normal(n) + np.sqrt(nugget) * rng.standard_normal(n)

    # Write the MUSE csv (same 6-line header layout of the other examples)
    out_dir = a.out
    os.makedirs(out_dir, exist_ok=True)
    csv_path = os.path.join(out_dir, "data.csv")
    with open(csv_path, "w") as f:
        f.write("X;Y;Z;phi\n")
        f.write("m;m;m; \n")
        f.write("R+;R+;D;R\n")
        f.write(";;; \n")
        f.write("X;Y;depth;synthetic gaussian\n")
        f.write(";;; \n")
        for i in range(n):
            f.write(f"{x[i]:.2f};{y[i]:.2f};{z[i]:.2f};{phi[i]:.4f}\n")

    # Write the ground truth parameters next to the data
    gt = {
        "model": MODELS[a.model],
        "range_max": range_max, "range_min": range_min, "range_z": range_z,
        "azimuth": azimuth, "roll": roll, "pitch": pitch,
        "nugget": nugget, "sill": sill,
        "n_points": n, "box": BOX, "seed": a.seed, "clustered": a.clustered,
        "note": "ranges are EFFECTIVE ranges; angles follow the GSLIB setrot() convention "
                "(ang1=azimuth, ang2=roll, ang3=pitch), the same used by MUSE EllipsoidParameter",
    }
    gt_path = os.path.join(out_dir, "ground_truth.json")
    with open(gt_path, "w") as f:
        json.dump(gt, f, indent=2)

    print(f"Generated {n} samples -> {csv_path}")
    print(f"Ground truth -> {gt_path}")
    print(f"sample variance = {np.var(phi):.3f} (expected ~ {sill + nugget})")


if __name__ == "__main__":
    main()
