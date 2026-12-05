# 07_sec_anti_2D_4000_md_tri_uncorrect — Multiple domains without stratigraphic transformation

Same data, domains and mesh of [`07_sec_anti_2D_4000_md_tri`](../07_sec_anti_2D_4000_md_tri): four stacked
domains `D_01`–`D_04`, 15,702 porosity samples, 78,151 cells. Here every domain is modelled in the
original coordinates, without stratigraphic transformation, for comparison: the simulated structures stay
horizontal and cut the folded boundaries of the domains.

Results of the paper: Fig. SM16 (a). Panel (b) is example `07_sec_anti_2D_4000_md_tri`.

## Requirements

- MUSE built (the scripts add `../../../bin` to the `PATH`)
- macOS: GNU `getopt` and `gsed` (`brew install gnu-getopt gnu-sed`), with GNU `getopt` first in the `PATH`
- optional: ParaView (`pvpython`) for the visualization

## How to run

```bash
cd script

# 1. MUSE pipeline: project, data, meshes of the four domains, merge, variograms and sGs of each domain
#    in the original coordinates (the figure of the paper uses 100 realizations)
./10_test_MUSE_07_sec_anti_2D_4000_md_tri_uncorrect.sh -s 100 project

# 2. optional: map of the mean porosity on the merged mesh
pvpython 20_visual_2D.py
```

Options of the pipeline: `-s <n>` number of realizations (default 10), `-w <dir>` working directory
(default `../../MUSE_test`).

## Results

In `../../MUSE_test/07_sec_anti_2D_4000_md_tri_uncorrect/out/`:

| File | Content |
|---|---|
| `compute/phi_D_0<n>_DIR2D_*/` | realizations and statistics of each domain (`_varspace/_stats/phi_mean.csv`: mean porosity) |
| `compute/phi_D_merge.csv` | mean porosity of the four domains, in the cell order of `geometry/surf/D_merge.obj` |
| `vario/` | variograms of each domain |

## Data

The same files of `07_sec_anti_2D_4000_md_tri`:

| File | Content |
|---|---|
| `data/D_data.csv` | porosity samples `X;Y;Z;phi` (MUSE csv format) |
| `data/D_01.txt` … `data/D_04.txt` | boundaries of the four domains (polygons in the x–z plane) |

## Settings

The same of `07_sec_anti_2D_4000_md_tri`, without the `muse_manipulate` steps of the stratigraphic
transformation: variograms and simulations of all the domains in the original coordinates.
