#!/bin/bash
#
# Computational cost of the sGs of porosity in the folded case (Table SM9 of the paper).
#
# The continuous pipeline of 11_lobo_sgs.sh (project, geometry, PROPORTIONAL stratigraphic transformation,
# variogram and sGs of phi, same options of 10_test_MUSE_08_anti_2D_4000_tri_GT.sh) is built once for each
# combination of
#   - dataset: the corrected dataset of Sect. 4.2 (AMGA_GT_anti.csv, 4,655 samples) and a subset of 400 samples
#              taken at regular intervals along the file (all 11 boreholes are kept);
#   - mesh:    maximum triangle area a1.0, a0.1 (the mesh of Sect. 4.2, 23,414 cells) and a0.01 (~10x finer);
# then only the simulation step is repeated for each number of realizations. The time reported is the phase
# 'SGS_simulation' printed by muse_compute (wall-clock time of the simulation only: no I/O, no preprocessing).
#
# Usage: ./62_run_timing.sh [working directory, default ../../MUSE_test/08_anti_2D_4000_tri_GT_timing]
# Environment variables:
#   NSIMS            numbers of realizations (default "2 5 10 20 50 100 200")
#   MESHES           Triangle area options (default "a1.0 a0.1 a0.01")
#   DATASETS         "full", "n400" or both (default "n400 full")
#   OMP_NUM_THREADS  threads of muse_compute (default: all; recorded in the output)
#   PYTHON           python interpreter (default python3; only numpy-free standard library is used)
# Output (in the working directory):
#   timing.csv       dataset, n_in, mesh option, cells, nsim, SGS_simulation time [s]
#   timing_table.tex the table in the layout of Table SM9
#   machine.txt      CPU, cores, threads, OMP_NUM_THREADS, MUSE commit, date
#   runs/<dataset>_<mesh>/  logs of every run
#
# On Linux the scripts need GNU getopt and sed (standard); on macOS gnu-getopt and gsed (Homebrew).

set -e
SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
B=${1:-${SCRIPT_DIR}/../../MUSE_test/08_anti_2D_4000_tri_GT_timing}
NSIMS=${NSIMS:-"2 5 10 20 50 100 200"}
MESHES=${MESHES:-"a1.0 a0.1 a0.01"}
DATASETS=${DATASETS:-"n400 full"}
PYTHON=${PYTHON:-python3}
mkdir -p ${B}
B=$( cd -- "${B}" && pwd )
DATA=$( cd -- "${SCRIPT_DIR}/../data" && pwd )
[[ $OSTYPE == 'darwin'* ]] && export PATH=/opt/homebrew/opt/gnu-getopt/bin:$PATH

# ------------------------------------------------------------------ machine
{
  echo "date: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "host: $(hostname)"
  if command -v lscpu > /dev/null; then
    lscpu | grep -E "Model name|^CPU\(s\)|Thread\(s\) per core|Core\(s\) per socket|Socket\(s\)"
  else
    echo "cpu: $(sysctl -n machdep.cpu.brand_string 2>/dev/null)"
    echo "physical cores: $(sysctl -n hw.physicalcpu 2>/dev/null)  logical: $(sysctl -n hw.logicalcpu 2>/dev/null)"
  fi
  echo "OMP_NUM_THREADS: ${OMP_NUM_THREADS:-not set}"
  echo "muse: $(git -C ${SCRIPT_DIR} describe --always --dirty 2>/dev/null)"
} > ${B}/machine.txt
cat ${B}/machine.txt

# ------------------------------------------------------------------ datasets
mkdir -p ${B}/data/full ${B}/data/n400
cp ${DATA}/AMGA_GT_anti.csv ${DATA}/anti.txt ${B}/data/full/
cp ${DATA}/anti.txt ${B}/data/n400/
${PYTHON} - "${DATA}/AMGA_GT_anti.csv" "${B}/data/n400/AMGA_GT_anti.csv" 400 <<'EOF'
import sys
src, dst, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
lines = open(src).read().splitlines()
head, rows = lines[:6], [l for l in lines[6:] if l.strip(" ;")]
idx = sorted({round(i * (len(rows) - 1) / (n - 1)) for i in range(n)})
open(dst, "w").write("\n".join(head + [rows[i] for i in idx]) + "\n")
print(f"subset: {len(idx)} of {len(rows)} samples -> {dst}")
EOF

# ------------------------------------------------------------------ runs
echo "dataset,n_in,mesh,cells,nsim,sgs_time_s" > ${B}/timing.csv
for ds in ${DATASETS}; do
  n_in=$(( $(grep -cv '^\s*$' ${B}/data/${ds}/AMGA_GT_anti.csv) - 6 ))
  for m in ${MESHES}; do
    R=${B}/runs/${ds}_${m}
    P=t_${ds}_${m//./}
    mkdir -p ${R}
    first=1
    for ns in ${NSIMS}; do
      log=${R}/nsim_${ns}.log
      if [[ $first == 1 ]]; then
        # whole pipeline (project, mesh, transformation, variogram, simulation)
        ( cd ${R} && OPT=${m} ${SCRIPT_DIR}/11_lobo_sgs.sh -D ${B}/data/${ds} -p ${P} -s ${ns} -w ${B}/work > ${log} 2>&1 ) || true
        first=0
      else
        # simulation only, on the same project
        ( cd ${R} && OPT=${m} ${SCRIPT_DIR}/11_lobo_sgs.sh -D ${B}/data/${ds} -p ${P} -s ${ns} -w ${B}/work computesgs > ${log} 2>&1 ) || true
      fi
      t=$(grep -E "Phase 'SGS_simulation'" ${log} | tail -1 | sed -E "s/.*: ([0-9.]+) s.*/\1/")
      cells=$(cat ${B}/work/${P}/out/compute/*/_normspace/*.json 2>/dev/null | grep -oE '"n_elements": [0-9]+' | head -1 | grep -oE '[0-9]+' || true)
      if [[ -z "$t" ]]; then
        echo "ERROR: no SGS_simulation time in ${log}"; exit 1
      fi
      echo "${ds},${n_in},${m},${cells},${ns},${t}" >> ${B}/timing.csv
      echo "${ds} (n_in ${n_in})  mesh ${m} (${cells} cells)  nsim ${ns}: ${t} s"
    done
  done
done

# ------------------------------------------------------------------ table in the layout of Table SM9
${PYTHON} - "${B}/timing.csv" "${B}/timing_table.tex" <<'EOF'
import csv, sys
rows = list(csv.DictReader(open(sys.argv[1])))
ds = list(dict.fromkeys((r["dataset"], r["n_in"]) for r in rows))
meshes = list(dict.fromkeys(r["mesh"] for r in rows))
cells = {(r["dataset"], r["mesh"]): r["cells"] for r in rows}
nsims = sorted({int(r["nsim"]) for r in rows})
t = {(r["dataset"], r["mesh"], int(r["nsim"])): float(r["sgs_time_s"]) for r in rows}
cols = [(d, m) for d, _ in ds for m in meshes]
L = [r"\begin{tabular}{r" + "r" * len(cols) + "}", r"\hline",
     " & " + " & ".join(rf"\multicolumn{{{len(meshes)}}}{{c}}{{$n_\mathrm{{in}} = {n}$}}" for _, n in ds) + r" \\",
     r"$n_\mathrm{sim}$ & " + " & ".join(rf"$N = {int(cells[c]):,}$".replace(",", r"\,") for c in cols) + r" \\", r"\hline"]
for ns in nsims:
    L.append(f"{ns} & " + " & ".join(f"{t[(d, m, ns)]:.3f}" if (d, m, ns) in t else "-" for d, m in cols) + r" \\")
L += [r"\hline", r"\end{tabular}"]
open(sys.argv[2], "w").write("\n".join(L) + "\n")
print("\n".join(L))
EOF
echo "written ${B}/timing.csv and ${B}/timing_table.tex"
