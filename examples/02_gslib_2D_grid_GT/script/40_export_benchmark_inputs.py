#!/usr/bin/env python3
"""
Export the inputs of the external benchmark (GSLIB sgsim, R gstat) from a MUSE run.

All the tools receive exactly the same inputs, so that the comparison isolates the
simulation algorithm and not the choices of the operator:
  - conditioning data of cluster.dat with the MUSE declustering weights;
  - the variogram model fitted by muse_vario (normal score space);
  - comparable search settings (ordinary kriging, octant search, radius, n. of neighbours);
  - the same 50 x 50 grid of 1 m cells (cell centroids = MUSE quad mesh centroids);
  - the same tail extrapolation of the back transformation (zmin, zmax).

Usage:
  python3 40_export_benchmark_inputs.py [MUSE project dir, default ../../MUSE_test/02_gslib_2D_grid_GT]

Output (in ../benchmark/inputs):
  cluster_w.dat          GSLIB data file: X, Y, p_c, MUSE declustering weight
  sgsim_<seed>.par       GSLIB sgsim parameter files (one per seed)
  params.json            parameters read by gstat_sgs.R and by the analysis scripts
"""

import json
import sys
from pathlib import Path

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
EXAMPLE_DIR = SCRIPT_DIR.parent

VAR = "p_c"
NSIM = 100
SEEDS = [69069, 12345]          # two independent runs per tool (seed-to-seed baseline)

# grid (GSLIB convention: node = cell centroid)
NX, XMN, XSIZ = 50, 0.5, 1.0
NY, YMN, YSIZ = 50, 0.5, 1.0

# back transformation: linear tails up to zmin/zmax (as --extr in muse_compute)
ZMIN, ZMAX = 0.0, 60.0

# search settings, aligned with muse_compute --input 6 --simulated 12 --scaleradius 1.1
N_INPUT_PER_OCTANT = 6
N_SIMULATED = 12
SCALE_RADIUS = 1.1


def main():
    project = Path(sys.argv[1]) if len(sys.argv) > 1 else EXAMPLE_DIR.parent / "MUSE_test" / "02_gslib_2D_grid_GT"
    vario_dir = project / "out" / "vario" / f"{VAR}_OMNI3D"

    fit = json.loads((vario_dir / f"{VAR}.json").read_text())["fit_experimental_vario"][0]
    weights = np.loadtxt(vario_dir / f"{VAR}_weight.dat")
    values = np.loadtxt(vario_dir / f"{VAR}_convval.dat")

    data = np.loadtxt(EXAMPLE_DIR / "data" / "cluster.dat", skiprows=7)
    if len(data) != len(weights) or not np.allclose(data[:, 2], values):
        sys.exit("ERROR: MUSE samples and cluster.dat are not in the same order")

    model = {"Sph": (1, "Sph"), "Exp": (2, "Exp"), "Gau": (3, "Gau")}[fit["type"]]
    nugget = float(fit["nugget"])
    sill = float(fit["sill"])                       # MUSE stores the TOTAL sill
    cc = sill - nugget                              # GSLIB/gstat use the partial sill
    vrange = float(fit["range"])
    radius = SCALE_RADIUS * vrange
    ndmax = 4 * N_INPUT_PER_OCTANT                  # 2D: 4 quadrants

    out = EXAMPLE_DIR / "benchmark" / "inputs"
    out.mkdir(parents=True, exist_ok=True)

    with open(out / "cluster_w.dat", "w") as f:
        f.write("cluster.dat with MUSE declustering weights\n4\nX\nY\np_c\nweight\n")
        for (x, y, v), w in zip(data[:, :3], weights):
            f.write(f"{x:.2f} {y:.2f} {v:.4f} {w:.6f}\n")

    for seed in SEEDS:
        par = f"""                  Parameters for SGSIM
                  ********************

START OF PARAMETERS:
cluster_w.dat                 \\file with data
1  2  0  3  4  0              \\  columns for X,Y,Z,vr,wt,sec.var.
-1.0       1.0e21             \\  trimming limits
1                             \\transform the data (0=no, 1=yes)
sgsim_{seed}.trn              \\  file for output trans table
0                             \\  consider ref. dist (0=no, 1=yes)
histsmth.out                  \\  file with ref. dist distribution
1  2                          \\  columns for vr and wt
{ZMIN}    {ZMAX}                   \\  zmin,zmax(tail extrapolation)
1       {ZMIN}                   \\  lower tail option, parameter
1      {ZMAX}                   \\  upper tail option, parameter
0                             \\debugging level: 0,1,2,3
sgsim_{seed}.dbg              \\file for debugging output
sgsim_{seed}.out              \\file for simulation output
{NSIM}                           \\number of realizations to generate
{NX}    {XMN}    {XSIZ}              \\nx,xmn,xsiz
{NY}    {YMN}    {YSIZ}              \\ny,ymn,ysiz
1     0.5    1.0              \\nz,zmn,zsiz
{seed}                         \\random number seed
0     {ndmax}                      \\min and max original data for sim
{N_SIMULATED}                            \\number of simulated nodes to use
1                             \\assign data to nodes (0=no, 1=yes)
0     3                       \\multiple grid search (0=no, 1=yes),num
{N_INPUT_PER_OCTANT}                             \\maximum data per octant (0=not used)
{radius:.4f}  {radius:.4f}  {radius:.4f}     \\maximum search radii (hmax,hmin,vert)
 0.0   0.0   0.0              \\angles for search ellipsoid
1     0.60   1.0              \\ktype: 0=SK,1=OK,2=LVM,3=EXDR,4=COLC
none.dat                      \\  file with LVM, EXDR, or COLC variable
4                             \\  column for secondary variable
1    {nugget:.4f}                   \\nst, nugget effect
{model[0]}    {cc:.4f}  0.0   0.0   0.0     \\it,cc,ang1,ang2,ang3
         {vrange:.4f}  {vrange:.4f}  {vrange:.4f}     \\a_hmax, a_hmin, a_vert
"""
        (out / f"sgsim_{seed}.par").write_text(par)

    params = {
        "variable": VAR, "nsim": NSIM, "seeds": SEEDS,
        "grid": {"nx": NX, "xmn": XMN, "xsiz": XSIZ, "ny": NY, "ymn": YMN, "ysiz": YSIZ},
        "tails": {"zmin": ZMIN, "zmax": ZMAX},
        "vario": {"model": model[1], "nugget": nugget, "partial_sill": cc, "range": vrange},
        "search": {"ktype": "OK", "radius": radius, "ndmax": ndmax,
                   "max_per_octant": N_INPUT_PER_OCTANT, "nodmax": N_SIMULATED},
        "declustered_mean": float(np.average(values, weights=weights)),
    }
    (out / "params.json").write_text(json.dumps(params, indent=2))
    print(json.dumps(params, indent=2))
    print(f"Benchmark inputs written in {out}")


if __name__ == "__main__":
    main()
