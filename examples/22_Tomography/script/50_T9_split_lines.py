#!/usr/bin/env python3
"""
Line-to-line folds for the validation of the seismic case (test T9).

The samples of cube.csv lie on two seismic lines (A: 84 surface positions every 0.5 m, B: 168 positions every
0.25 m, about 42 m long, nearly parallel), each sampled on the same depth levels. The lines are separated by
following the stored order of the surface positions (a gap of more than 2 m starts the second line).
For each direction writes <out>/<fold>/ with
  cube.csv      the samples of the conditioning line only (same header lines as the original file)
  boundary.csv  the domain boundary (copied)
  heldout.csv   the samples of the other line (X;Y;Z;S;A;Q;C, no header)
Folds: condA (condition on A, predict B) and condB (condition on B, predict A).

Usage: python3 50_T9_split_lines.py [output folder, default ../../MUSE_test/22_Tomography_T9/folds]
"""
import shutil
import sys
from pathlib import Path

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
DATA = SCRIPT_DIR.parent / "data"


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else SCRIPT_DIR.parents[1] / "MUSE_test" / "22_Tomography_T9" / "folds"
    header, rows, lines = [], [], []
    for line in (DATA / "cube.csv").read_text().splitlines():
        try:
            rows.append([float(v) for v in line.split(";")])
            lines.append(line)
        except ValueError:
            if rows:
                raise SystemExit(f"unexpected non-numeric line after the data: {line!r}")
            header.append(line)
    D = np.array(rows)
    xy = np.round(D[:, :2], 3)
    _, first = np.unique(xy, axis=0, return_index=True)
    seq = xy[np.sort(first)]
    gaps = np.where(np.linalg.norm(np.diff(seq, axis=0), axis=1) > 2.0)[0]
    if len(gaps) != 1:
        raise SystemExit(f"expected two lines, found {len(gaps) + 1}")
    line_a = {tuple(p) for p in seq[:gaps[0] + 1]}
    in_a = np.array([tuple(p) in line_a for p in xy])
    print(f"line A: {len(line_a)} positions, {in_a.sum()} samples; line B: {len(seq) - len(line_a)} positions, "
          f"{(~in_a).sum()} samples")

    for fold, cond in (("condA", in_a), ("condB", ~in_a)):
        d = out / fold
        d.mkdir(parents=True, exist_ok=True)
        (d / "cube.csv").write_text("\n".join(header + [l for l, c in zip(lines, cond) if c]) + "\n")
        (d / "heldout.csv").write_text("\n".join(l for l, c in zip(lines, cond) if not c) + "\n")
        shutil.copy(DATA / "boundary.csv", d / "boundary.csv")
        print(f"{fold}: {cond.sum()} conditioning samples, {(~cond).sum()} held out")


if __name__ == "__main__":
    main()
