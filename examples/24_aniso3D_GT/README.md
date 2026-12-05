# 24_aniso3D_GT — 3D anisotropy with known ellipsoid

Synthetic Gaussian random field with a known 3D anisotropy (3,000 samples in a 150 × 150 × 50 m box,
exponential model, ranges 60 / 30 / 12 m, azimuth 30°, roll 15°, nugget 0.1). MUSE estimates the
anisotropy ellipsoid automatically from directional variograms on 31 analysis planes; the result is
compared with the prescribed one.

Results of the paper: Figs. 3 and 5, Table SM5 (base configuration and test T4 on eight configurations).

## Requirements

- MUSE built (the scripts add `../../../bin` to the `PATH`)
- Python 3 with `../requirements.txt` (numpy, scipy, matplotlib, gstools)

## How to run

```bash
cd script

# 1. base configuration: MUSE project, automatic 3D variography, comparison with the prescribed ellipsoid
./10_test_MUSE_24_aniso3D_GT.sh

# 2. test T4: the eight configurations of the paper (sample size, clustering, covariance family,
#    anisotropy strength), each generated with seed 42, with GSTools fitted along the true axes as
#    a baseline (about 8 min)
./30_run_T4.sh
```

Option of step 1: `-w <dir>` working directory (default `../../MUSE_test`).

## Results

| Step | Output (in `../../MUSE_test/`) | Paper |
|---|---|---|
| 1 | `24_aniso3D_GT/out/vario/phi_DIR3D/phi.json` (ellipsoid, planes, directional variograms); comparison table printed on screen | Fig. 3 |
| 2 | `24_aniso3D_GT_T4/T4_runs.csv`, `T4_table.tex` | Fig. 5, Table SM5 |

The variography is deterministic: repeated runs give identical results.

## Data

| File | Content |
|---|---|
| `data/data.csv` | samples of the base configuration `X;Y;Z;phi` (MUSE csv format) |
| `data/ground_truth.json` | prescribed parameters of the base configuration |

## Scripts

| Script | Role |
|---|---|
| `10_test_MUSE_24_aniso3D_GT.sh` | MUSE pipeline and comparison with the prescribed ellipsoid |
| `00_generate_data.py` | synthetic field of a configuration (called by `10_test` if `data/` is empty, and by `30_run_T4.sh`) |
| `20_compare_ground_truth.py` | comparison of the fitted ellipsoid with the prescribed one |
| `30_run_T4.sh`, `31_collect_T4.py` | test T4 on the eight configurations, with the GSTools baseline |

## Settings

- Variography: normal scores, 31 analysis planes (dip and dip azimuth every 30°), 6 directions per plane
  (every 30°), tolerance 15°, variable lag spacing.
- Result of the base configuration (paper): ranges 53.1 / 26.1 / 12.7 m, azimuth 40.6°, roll 16.6°, pitch 3.8°.
