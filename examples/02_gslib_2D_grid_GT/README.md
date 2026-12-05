# 02_gslib_2D_grid_GT — MUSE versus GSLIB and gstat

Sequential Gaussian simulation (sGs) of MUSE compared with GSLIB `sgsim` and R `gstat` on the GSLIB
dataset `cluster.dat` (140 clustered samples), for which the exhaustive reference field is known.
All the tools receive the same inputs: MUSE declustering weights, normal-score variogram fitted by MUSE,
ordinary kriging with octant search, the same 50 × 50 grid and the same tails of the back transformation.

## Requirements

- MUSE built (the scripts add `../../../bin` to the `PATH`)
- macOS: GNU `getopt` and `gsed` (`brew install gnu-getopt gnu-sed`), with GNU `getopt` first in the `PATH`
- Python 3 with `../requirements.txt` (numpy, scipy, matplotlib)
- optional, only to run GSLIB and gstat again: GSLIB `sgsim` (gfortran) and R with `gstat` and `jsonlite`

## How to run

```bash
cd script

# 1. MUSE pipeline: project, data, grid, variogram, 200 sGs realizations, back transformation,
#    inputs of GSLIB and gstat (benchmark/inputs)
./10_test_MUSE_02_gslib_2D_grid_GT.sh project

# 2. GSLIB and gstat realizations: use the archived ones of the paper...
tar xzf ../benchmark/results.tar.gz -C ../benchmark
#    ...or run the tools again (Linux):  cd ../benchmark && ./run_benchmark.sh <path to sgsim>

# 3. comparison of the three tools
python3 50_compare_tools.py
```

## Results

In `../../MUSE_test/02_gslib_2D_grid_GT/out/validation/_paper/`:

| File | Content |
|---|---|
| `table_runs.csv/.tex` | metrics of each tool against the reference field (E-type, conditional std, accuracy plot) |
| `table_pairs.csv/.tex` | differences between independent ensembles of the same tool and between tools |
| `table_realizations.csv/.tex` | statistics of the single realizations |
| `fig_muse_gslib_gstat.pdf` | maps of E-type and conditional std, variogram and distribution reproduction, accuracy plot |

MUSE is run once with 200 realizations, split into two independent sets of 100; GSLIB and gstat with two
seeds each. The MUSE realizations are reproducible only statistically: the values that depend on them
may differ from the paper in the second decimal.

## Data

| File | Content |
|---|---|
| `data/cluster.csv` | the 140 samples in the MUSE csv format (input of MUSE) |
| `data/cluster.dat` | the same samples in the GSLIB format (input of GSLIB and gstat) |
| `data/true.dat` | exhaustive reference field, 50 × 50 nodes |
| `data/area.xyz` | 50 × 50 m domain |
| `benchmark/inputs/` | inputs of GSLIB and gstat written by step 1 (weights, `sgsim` parameter files, settings) |
| `benchmark/results.tar.gz` | GSLIB and gstat realizations used in the paper (Ubuntu 24.04, gfortran 13.3, R 4.6.1, gstat 2.1.1) |

Source of `cluster.dat` and `true.dat`: GSLIB 77 distribution (Deutsch and Journel, 1998).

## Scripts

| Script | Role |
|---|---|
| `script/10_test_MUSE_02_gslib_2D_grid_GT.sh` | MUSE pipeline (calls `40_export_benchmark_inputs.py`) |
| `script/40_export_benchmark_inputs.py` | writes the MUSE weights and variogram in the formats of GSLIB and gstat |
| `benchmark/run_benchmark.sh`, `benchmark/gstat_sgs.R` | GSLIB `sgsim` and `gstat` runs, two seeds each |
| `script/50_compare_tools.py` | metrics, tables and figure of the comparison |
