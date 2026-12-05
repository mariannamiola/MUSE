# 06_sec_2D_4000_tri_GT — Flat section

Vertical section (100 × 15 m) sampled by 11 boreholes (4,655 samples, 8 lithological classes).
MUSE builds a triangulated mesh of the section, computes the directional variograms and simulates the
porosity `phi` (sGs) and the lithological class `class` (sIs).

Results of the paper: 2D directional variography of the porosity (Fig. 2) and its variants on lag
spacing and supervised fitting (Figs. SM4–SM5).

## Requirements

- MUSE built (the scripts add `../../../bin` to the `PATH`)
- macOS: GNU `getopt` and `gsed` (`brew install gnu-getopt gnu-sed`), with GNU `getopt` first in the `PATH`
- optional: ParaView (`pvpython`) for the visualization

## How to run

```bash
cd script

# 1. MUSE pipeline: project, data, mesh, variograms, simulations
./10_test_MUSE_06_sec_2D_4000_tri_GT.sh -s 10 project

# 2. optional: maps of the results (asks which config_*.json to use)
pvpython 20_visual_2D.py

# 3. variants of the variography for Figs. SM4-SM5
./41_vario_variants.sh
```

Options of the pipeline: `-s <n>` number of realizations (default 10), `-w <dir>` working directory
(default `../../MUSE_test`).

## Results

In `../../MUSE_test/06_sec_2D_4000_tri_GT/out/`:

| File | Paper |
|---|---|
| `vario/phi_DIR2D/phi.json` | Fig. 2: directional variograms of `phi`, fitted models and anisotropy ellipse |
| `validation/phi_lagconstant.json` | Fig. SM4: variogram with constant lag spacing |
| `validation/phi_autonugget.json` | Fig. SM5: fully automatic fit (free nugget) |
| `compute/` | realizations and statistics of `phi` and `class` |

## Data

| File | Content |
|---|---|
| `data/AMGA_GT.csv` | borehole samples `X;Y;Z;phi;class` (MUSE csv format); classes 1 S, 2 SiS, 3 G, 4 CS, 5 St, 6 CC, 7 SaS, 8 R |
| `data/sec_xz.xyz` | section domain, x = 0–100 m, z = −15–0 m |

## Settings

- Variogram of `phi`: normal scores, directions 0, 70, 80, 90, 110°, tolerance 5°, nugget fixed to 0.18,
  maximum range 86 m (largest distance between the boreholes).
- Indicator variograms of `class`: directions 0 and 90°, tolerance 5°, maximum range 86 m.
- Simulation: octant search, search radius 1.5 × range; sIs with `--neighfilter 0.15 --input 4`.
