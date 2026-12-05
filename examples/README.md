# MUSE — Worked examples

This folder collects the reproducible end-to-end examples that accompany the MUSE
paper. Each example builds a MUSE project from scratch (data import → geometry →
variogram → simulation) using only the MUSE command-line tools, and can be run
without any manual step.

## How to run

Every example is self-contained in its own folder with the same layout:

```
<example>/
├── data/                     input data (samples in MUSE csv layout, boundaries, ...)
└── script/
    ├── 10_test_MUSE_<name>.sh   end-to-end pipeline (project → data → geometry → vario → compute)
    ├── 20_visual_2D.py|3D.py    visualization of the results
    └── config_*.json            plotting/analysis configurations
```

**Prerequisite:** build MUSE first (see the repository [README](../README.md)). Each
`10_test_*` script automatically adds the build output directory `../../../bin` to the
`PATH`, so the MUSE executables are found without any manual setup.

To run an example:

```bash
cd <example>/script
./10_test_MUSE_<name>.sh          # optional: -w <dir> working dir, -s <n> n. simulations, -h help
python 20_visual_2D.py            # or 20_visual_3D.py
```

By default the pipeline creates the MUSE project under `examples/MUSE_test/<project>`
(this shared working/output directory is created next to the examples, not inside the
input `data/` folder). Use `-w <dir>` to write the output elsewhere.

The examples that give the results of the paper (`02_gslib_2D_grid_GT`, `06_sec_2D_4000_tri_GT`,
`07_sec_anti_2D_4000_md_tri*`, `08_anti_2D_4000_tri_GT`, `22_Tomography`, `24_aniso3D_GT`) have a `README.md`
listing the scripts to run, in order, and the table or figure of the paper produced by each output.

## Summary of the examples

Click the example name to open its folder on GitHub; the pipeline is in
`<example>/script/10_test_MUSE_<name>.sh`.

| Example | Dim. | Samples | Variable(s) | Domain / geometry | MUSE workflow demonstrated |
|---------|------|--------:|-------------|-------------------|----------------------------|
| [`06_sec_2D_400_tri`](06_sec_2D_400_tri) | 2D section | ≈400 | `phi` (continuous), `class` (categorical) | single triangulated x–z section | Data import → surface triangulation → directional normal-score variogram → SGS (`phi`) and SIS (`class`). Reduced dataset (quick run). |
| [`02_gslib_2D_grid_GT`](02_gslib_2D_grid_GT) | 2D grid (validation) | 140 | `p_c` (continuous) | 50 × 50 regular grid, exhaustive reference field | **Benchmark** of the MUSE SGS against GSLIB `sgsim` and R `gstat` on the GSLIB `cluster.dat` dataset (see [`README.md`](02_gslib_2D_grid_GT/README.md)). |
| [`06_sec_2D_4000_tri_GT`](06_sec_2D_4000_tri_GT) | 2D section (validation) | 4 655 | `phi`, `class` | single triangulated x–z section (100 × 15 m) | Data import → triangulation → directional variogram → SGS (`phi`) and SIS (`class`), with the borehole dataset corrected to be consistent with a **reference section** (ground truth); source of the 2D variography of the paper (see [`README.md`](06_sec_2D_4000_tri_GT/README.md)). |
| [`07_sec_anti_2D_4000_md_tri`](07_sec_anti_2D_4000_md_tri) | 2D section (anticline, multi-domain) | ≈15 700 | `phi` | 4 stacked stratigraphic domains (`D_01`–`D_04`) built and merged, per-domain transform | **Multi-domain** workflow: build and merge four surfaces, apply a per-domain stratigraphic transformation, then variogram/SGS domain by domain. Fig. SM16 (b) of the paper (see [`README.md`](07_sec_anti_2D_4000_md_tri/README.md)). |
| [`07_sec_anti_2D_4000_md_tri_uncorrect`](07_sec_anti_2D_4000_md_tri_uncorrect) | 2D section (anticline, multi-domain) | ≈15 700 | `phi` | 4 domains, **no** transform | **Incorrect baseline** of the multi-domain case (no stratigraphic transformation) — for comparison against `07_sec_anti_2D_4000_md_tri`. Fig. SM16 (a) of the paper (see [`README.md`](07_sec_anti_2D_4000_md_tri_uncorrect/README.md)). |
| [`08_anti_2D_400_tri`](08_anti_2D_400_tri) | 2D section (anticline) | ≈400 | `phi` | single folded domain, `PROPORTIONAL` stratigraphic transform | Adds the **stratigraphic (unfolding) coordinate transformation** before variogram/SGS. Reduced dataset (quick run). |
| [`08_anti_2D_4000_tri_GT`](08_anti_2D_4000_tri_GT) | 2D section (anticline, validation) | 4 655 | `phi`, `class` | folded domain, `PROPORTIONAL` stratigraphic transform | The section of `06_sec_2D_4000_tri_GT` folded into an anticline: SGS and SIS in stratigraphic coordinates, **validation** against the folded reference, leave-one-borehole-out porosity, mesh sensitivity and computational cost (results of Sect. 4.2 of the paper; see [`README.md`](08_anti_2D_4000_tri_GT/README.md)). |
| [`08_anti_2D_4000_tri_uncorrect`](08_anti_2D_4000_tri_uncorrect) | 2D section (anticline) | ≈4 700 | `phi`, `class` | folded domain, **no** transform | **Incorrect baseline**: same data simulated in the raw geometric coordinates, i.e. ignoring the fold — for comparison with the transformed workflow of `08_anti_2D_4000_tri_GT`. |
| [`22_Tomography`](22_Tomography) | 3D volume | 4 968 | `S` (velocity, continuous), `C` (3 classes) | boundary → extruded **hexahedral** volume mesh | Full **3D volumetric** workflow: hex meshing, 3D directional variogram (horizontal `3Dxy` + vertical `3Dz`), SGS/SIS in 3D; line-to-line validation of the seismic case (see [`README.md`](22_Tomography/README.md)). |
| [`24_aniso3D_GT`](24_aniso3D_GT) | 3D (validation) | 3 000 (synthetic) | `phi` | 150×150×50 box, **known** anisotropy ellipsoid | **Validation** of the full 3D anisotropic (ellipsoid) variogram fitting against a ground-truth Gaussian random field (see [`24_aniso3D_GT/README.md`](24_aniso3D_GT/README.md)). |

### Reading the naming convention

- `sec` = vertical **sec**tion (x–z); `anti` = **anti**cline (folded) structure; `md` = **m**ulti-**d**omain.
- `2D` / `3D` = simulation domain; `tri` = triangulated surface; `400` / `4000` = nominal number of samples (reduced vs full dataset).
- `_uncorrect` = deliberately **incorrect** variant that skips the stratigraphic coordinate transformation, provided as a baseline to illustrate its effect.

### Notes

- The `400` variants of examples `06` and `08` are reduced-size copies meant for a quick smoke test.
- The `_uncorrect` variants differ from their correct counterpart only by removing the
  `muse_manipulate -T --sttype ...` stratigraphic transformation step (variogram and
  simulation are then run on the folded geometric coordinates).
- Example [`24_aniso3D_GT`](24_aniso3D_GT) is a quantitative validation: `00_generate_data.py` produces a
  synthetic dataset with known ellipsoid parameters and `20_compare_ground_truth.py`
  reports the fitted-vs-true comparison table.
- Examples [`06_sec_2D_4000_tri_GT`](06_sec_2D_4000_tri_GT) and [`08_anti_2D_4000_tri_GT`](08_anti_2D_4000_tri_GT)
  are validated against a synthetic reference section; each `README.md` lists the scripts to run, in order, for
  the MUSE pipeline, the (optional) ParaView visualization and the results of the paper.
