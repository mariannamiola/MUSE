#!/bin/bash
#
# Sensitivity of the categorical reconstruction to the mesh discretization.
# The SIS pipeline (12_strat_sis.sh: same samples, PROPORTIONAL stratigraphic transformation, indicator variogram
# models and search parameters, seed 12345) is run on four triangular meshes of the same domain, changing only
# the maximum triangle area of Triangle (very coarse a1.0, coarse a0.4, reference a0.1 as in the paper, fine a0.04).
# The results are then compared on a common raster, independent of the meshes (61_validate_mesh.py).
#
# Usage: ./60_run_mesh.sh [working directory, default ../../MUSE_test/08_anti_2D_4000_tri_GT_mesh] [n. simulations, default 100] [mesh ...]

set -e

SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
B=${1:-${SCRIPT_DIR}/../../MUSE_test/08_anti_2D_4000_tri_GT_mesh}
NSIM=${2:-100}
shift 2 || true
PYTHON=${PYTHON:-python3}
mkdir -p ${B}
B=$( cd -- "${B}" && pwd )
DATA=$( cd -- "${SCRIPT_DIR}/../data" && pwd )

mesh_opt()
{
  case "$1" in
    verycoarse) echo "a1.0" ;;
    coarse)    echo "a0.4" ;;
    reference) echo "a0.1" ;;
    fine)      echo "a0.04" ;;
    *)         echo "unknown mesh: $1" >&2; exit 1 ;;
  esac
}

MESHES=${@:-verycoarse coarse reference fine}
for m in ${MESHES}; do
  R=${B}/runs/${m}
  mkdir -p ${R}
  start=$(date +%s)
  # run inside its own folder: muse_compute writes its temporary files in the current directory
  ( cd ${R} && OPT=$(mesh_opt ${m}) ${SCRIPT_DIR}/12_strat_sis.sh -D ${DATA} -p mesh_${m} -s ${NSIM} -w ${B}/work > ${R}/log.txt 2>&1 )
  echo "${m} ($(mesh_opt ${m})): $(( $(date +%s) - start )) s, SIS $(grep 'SISIM_simulation' ${R}/log.txt | awk '{print $2}') s"
done

${PYTHON} ${SCRIPT_DIR}/61_validate_mesh.py ${B}
