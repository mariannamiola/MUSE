# 22_Tomography — Seismic tomography

Two parallel seismic lines with inverted P-wave velocities (4,968 samples), in a subsurface domain
discretized into 220,820 hexahedral cells (0.5 m). MUSE computes the directional variograms (horizontal
and vertical) and simulates the velocity `S` (sGs) and three velocity classes `C` (sIs: topsoil,
weathered material, bedrock) on the same mesh.

Results of the paper: Sect. 4.3, Table 5 (line-to-line prediction, test T9).

## Requirements

- MUSE built (the scripts add `../../../bin` to the `PATH`)
- macOS: GNU `getopt` and `gsed` (`brew install gnu-getopt gnu-sed`), with GNU `getopt` first in the `PATH`
- Python 3 with `../requirements.txt` (numpy, scipy, gstools)
- optional: ParaView (`pvpython`) for the visualization

## How to run

```bash
cd script

# 1. MUSE pipeline with both lines: project, data, hexahedral mesh, variograms, sGs of S and sIs of C
./10_test_MUSE_22_Tomography.sh -s 10 project

# 2. optional: 3D maps of the results (asks which config_*.json to use)
pvpython 20_visual_3D.py

# 3. line-to-line test (T9): full run, then simulation conditioned on one line and validation
#    at the other one, in both directions, against ordinary kriging and IDW (about 20 min)
./51_run_T9.sh
```

Options of the pipeline: `-s <n>` number of realizations (default 8), `-w <dir>` working directory
(default `../../MUSE_test`).

## Results

In `../../MUSE_test/22_Tomography_T9/`:

| File | Paper |
|---|---|
| `T9_table.tex`, `T9_metrics.csv` | Table 5: RMSE, bias, coverage and CRPS of the velocity; accuracy, κ and Brier skill of the classes |
| `T9_summary.json` | variogram model, thresholds of the classes, samples of each line |
| `work/t9_full/` | full run with both lines: velocity, class probabilities and most probable class on the mesh |

The simulations are reproducible only statistically: values that depend on the realizations may differ
from the paper in the second or third decimal.

## Data

| File | Content |
|---|---|
| `data/cube.csv` | samples of the two lines `X;Y;Z;S;A;Q;C` (MUSE csv format): velocity `S` (m/s), class `C` (1 topsoil, 2 weathered, 3 bedrock) |
| `data/boundary.csv` | boundary of the domain (polygon in the x–y plane) |

## Scripts

| Script | Role |
|---|---|
| `10_test_MUSE_22_Tomography.sh` | full MUSE pipeline |
| `50_T9_split_lines.py` | splits the samples into the two lines |
| `53_T9_fold.sh` | simulation conditioned on one line, with the variogram models of the full run |
| `52_validate_T9.py` | validation at the held-out line, with ordinary kriging and IDW as baselines |
| `51_run_T9.sh` | runs the whole test T9 |

## Settings

- Mesh: hexahedra of 0.5 × 0.5 × 0.5 m, 10 m below the top surface.
- Variograms: horizontal directions 0, 45, 67.5, 90°, tolerance 45°, maximum distance 70 m; vertical
  variogram with constant lag spacing; vertical range of the simulation 3 m.
- The classes are thresholds of the inverted velocity: the class metrics measure the consistency with the
  inversion, not with an independent ground truth.
