# 07_sec_anti_2D_4000_md_tri — Multiple stratigraphic domains

Folded section made of four stacked domains `D_01`–`D_04` (from top to bottom), sampled by 11 boreholes
(15,702 porosity samples). MUSE builds a triangulated mesh of each domain, merges them (78,151 cells) and
models each domain in its own stratigraphic coordinates: variography and simulation of the porosity
`phi` (sGs) domain by domain.

Results of the paper: Fig. SM16 (b). Panel (a), the same domains without stratigraphic transformation,
is example [`07_sec_anti_2D_4000_md_tri_uncorrect`](../07_sec_anti_2D_4000_md_tri_uncorrect).

## Requirements

- MUSE built (the scripts add `../../../bin` to the `PATH`)
- macOS: GNU `getopt` and `gsed` (`brew install gnu-getopt gnu-sed`), with GNU `getopt` first in the `PATH`
- optional: ParaView (`pvpython`) for the visualization

## How to run

```bash
cd script

# 1. MUSE pipeline: project, data, meshes of the four domains, merge, stratigraphic transformations,
#    variograms and sGs of each domain (the figure of the paper uses 100 realizations)
./10_test_MUSE_07_sec_anti_2D_4000_md_tri.sh -s 100 project

# 2. optional: map of the mean porosity on the merged mesh
pvpython 20_visual_2D.py
```

Options of the pipeline: `-s <n>` number of realizations (default 10), `-w <dir>` working directory
(default `../../MUSE_test`).

## Results

In `../../MUSE_test/07_sec_anti_2D_4000_md_tri/out/`:

| File | Content |
|---|---|
| `compute/phi_D_0<n>_DIR2D_*/` | realizations and statistics of each domain (`_varspace/_stats/phi_mean.csv`: mean porosity) |
| `compute/phi_D_merge.csv` | mean porosity of the four domains, in the cell order of `geometry/surf/D_merge.obj` |
| `vario/` | variograms of each domain |

## Data

| File | Content |
|---|---|
| `data/D_data.csv` | porosity samples `X;Y;Z;phi` (MUSE csv format) |
| `data/D_01.txt` … `data/D_04.txt` | boundaries of the four domains (polygons in the x–z plane) |

## Settings

- Stratigraphic coordinates of each domain: `D_01` ONLAP, `D_02` and `D_03` PROPORTIONAL; `D_04`, the flat
  bottom domain, is modelled in the original coordinates.
- Variogram of `phi` in each domain: normal scores, directions 0, 70, 80, 90, 110°, tolerance 15°.
- Simulation: octant search, search radius 1.5 × range, 10 samples and 6 simulated nodes per octant.
