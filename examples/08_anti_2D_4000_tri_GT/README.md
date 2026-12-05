# 08_anti_2D_4000_tri_GT — Folded section

Anticline (100 m wide, 15 m thick) sampled by 11 boreholes (4,655 samples, 8 lithological classes),
with its known reference section. MUSE builds a triangulated mesh, maps samples and mesh into
stratigraphic coordinates (PROPORTIONAL transformation), computes the directional variograms and
simulates the porosity `phi` (sGs) and the lithological class `class` (sIs).

## Requirements

- MUSE built (the scripts add `../../../bin` to the `PATH`)
- macOS: GNU `getopt` and `gsed` (`brew install gnu-getopt gnu-sed`), with GNU `getopt` first in the `PATH`
- Python 3 with `../requirements.txt` (numpy, scipy, matplotlib, pillow)
- optional: ParaView (`pvpython`) for the visualization

## How to run

```bash
cd script

# 1. MUSE pipeline: project, data, mesh, stratigraphic transformation, variograms,
#    100 sGs of phi and 100 sIs of class (about 15 min)
./10_test_MUSE_08_anti_2D_4000_tri_GT.sh -s 100 project

# 2. optional: maps of the results (asks which config_*.json to use)
pvpython 20_visual_2D.py

# 3. validation against the reference section (after step 1)
python 30_validate_truth.py
python 70_validate_realizations.py
python 80_paper_figures.py
python 48_phi_histogram.py

# 4. tests (independent of steps 1-3)
./42_run_T8.sh          # leave-one-borehole-out prediction of the porosity, 11 folds x 50 sGs (25-80 min)
./60_run_mesh.sh        # mesh sensitivity, 4 meshes x 100 sIs (about 25 min)
./62_run_timing.sh      # computational cost, depends on the machine (about 2 h)
```

Options of the pipeline: `-s <n>` number of realizations (default 10), `-w <dir>` working directory
(default `../../MUSE_test`).

## Results

| Step | Output (in `../../MUSE_test/`) | Content |
|---|---|---|
| 3 | `08_anti_2D_4000_tri_GT/out/validation/_paper/table_metrics.*`, `table_classes.*` | classification and probabilistic metrics; omission and commission errors by class |
| 3 | `08_anti_2D_4000_tri_GT/out/validation/_paper/fig*.pdf`, `bodies.json` | maps, probabilities, reliability, proportions, body geometry, confusion matrices, errors |
| 3 | `08_anti_2D_4000_tri_GT/out/validation/_validation/phi_histogram.json` | mean porosity of the realizations, of the reference and of the samples |
| 4 | `08_anti_2D_4000_tri_GT_T8/T8_table.tex`, `T8_profiles.pdf` | leave-one-borehole-out prediction of the porosity |
| 4 | `08_anti_2D_4000_tri_GT_mesh/mesh_table.tex`, `fig_mesh.pdf` | scores and body geometry on the four meshes |
| 4 | `08_anti_2D_4000_tri_GT_timing/timing_table.tex` | simulation time against cells, realizations and samples |

The simulations are reproducible only statistically: values that depend on the realizations may differ
from the paper in the second or third decimal.

## Data

| File | Content |
|---|---|
| `data/AMGA_GT_anti.csv` | borehole samples `X;Y;Z;phi;class` (MUSE csv format); classes 1 S, 2 SiS, 3 G, 4 CS, 5 St, 6 CC, 7 SaS, 8 R |
| `data/anti.txt` | anticline domain (polygon in the x–z plane) |
| `data/truth_section.png` | reference section, stored unfolded: the folded reference of each mesh cell is read at its unfolded position (the fold is the vertical shift z' = z + 40 sin(πx/100)); used only by the validation (step 3) |

## Scripts

| Script | Role |
|---|---|
| `10_test_MUSE_08_anti_2D_4000_tri_GT.sh` | full MUSE pipeline |
| `11_lobo_sgs.sh`, `12_strat_sis.sh` | parts of the pipeline (sGs only, sIs only) used by the tests |
| `30_validate_truth.py`, `truth_validation.json` | validation against the reference section and its settings |
| `70_validate_realizations.py`, `80_paper_figures.py`, `48_phi_histogram.py` | single realizations, validation tables and figures, porosity histogram |
| `40_lobo_folds.py`, `42_run_T8.sh`, `43_validate_lobo.py` | leave-one-borehole-out test |
| `60_run_mesh.sh`, `61_validate_mesh.py` | mesh sensitivity |
| `62_run_timing.sh` | computational cost |

## Settings

- Stratigraphic transformation: PROPORTIONAL, between the top and the bottom of the anticline.
- Variogram of `phi`: normal scores, directions 0, 70, 80, 90, 110°, tolerance 5°, nugget fixed to 0.18,
  maximum range 86 m.
- Indicator variograms of `class`: directions 0 and 90°, tolerance 5°, maximum range 86 m.
- Simulation: octant search, search radius 1.5 × range; sIs with `--neighfilter 0.15 --input 4`, seed 12345,
  single realizations saved.
- Validation: cell by cell on the folded mesh, against the folded reference section (the stored reference
  read at the unfolded position of each cell); cells within 0.5 m of a sample or outside the reference are
  not evaluated. Only the length and thickness of the bodies are measured in stratigraphic
  coordinates, along and across the layers.
