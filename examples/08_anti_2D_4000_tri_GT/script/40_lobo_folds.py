#!/usr/bin/env python3
"""
Leave-one-borehole-out folds for the porosity validation (test T8).

For each of the 11 boreholes P_k (distinct X), writes <out>/fold_P<k>/ with
  AMGA_GT_anti.csv   the dataset without P_k (same header lines as the original file)
  anti.txt           the domain boundary (copied)
  heldout.csv        the samples of P_k (X;Y;Z;phi;class, no header)

Usage: python3 40_lobo_folds.py [output folder, default ../../MUSE_test/08_anti_2D_4000_tri_GT_T8/folds]
"""
import shutil
import sys
from pathlib import Path

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
DATA = SCRIPT_DIR.parent / "data"


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else SCRIPT_DIR.parents[1] / "MUSE_test" / "08_anti_2D_4000_tri_GT_T8" / "folds"
    lines = (DATA / "AMGA_GT_anti.csv").read_text().splitlines()
    header, rows = [], []
    for line in lines:
        try:
            rows.append([float(v) for v in line.split(";")[:5]])
            rows[-1].append(line)
        except ValueError:
            if rows:
                raise SystemExit(f"unexpected non-numeric line after the data: {line!r}")
            header.append(line)
    xs = np.array([r[0] for r in rows])
    boreholes = np.unique(np.round(xs, 2))
    if len(boreholes) != 11:
        raise SystemExit(f"expected 11 boreholes, found {len(boreholes)}: {boreholes}")

    for k, xk in enumerate(boreholes, start=1):
        d = out / f"fold_P{k}"
        d.mkdir(parents=True, exist_ok=True)
        held = np.round(xs, 2) == xk
        with open(d / "AMGA_GT_anti.csv", "w") as f:
            f.write("\n".join(header + [r[5] for r, h in zip(rows, held) if not h]) + "\n")
        with open(d / "heldout.csv", "w") as f:
            f.write("\n".join(r[5] for r, h in zip(rows, held) if h) + "\n")
        shutil.copy(DATA / "anti.txt", d / "anti.txt")
        print(f"fold_P{k}: borehole x = {xk:g}, {held.sum()} samples held out, {(~held).sum()} kept")


if __name__ == "__main__":
    main()
