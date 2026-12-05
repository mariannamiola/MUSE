#!/bin/bash
#
# Test T8: leave-one-borehole-out validation of the porosity (sGs of phi).
# Creates the 11 folds (40_lobo_folds.py), runs the sGs-only pipeline (11_lobo_sgs.sh) on each of them
# and validates the predictions at the held-out boreholes (43_validate_lobo.py).
#
# Usage: ./42_run_T8.sh [working directory, default ../../MUSE_test/08_anti_2D_4000_tri_GT_T8] [n. simulations, default 50]

set -e

SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
B=${1:-${SCRIPT_DIR}/../../MUSE_test/08_anti_2D_4000_tri_GT_T8}
NSIM=${2:-50}
PYTHON=${PYTHON:-python3}
mkdir -p ${B}
B=$( cd -- "${B}" && pwd )

${PYTHON} ${SCRIPT_DIR}/40_lobo_folds.py ${B}/folds

for k in $(seq 1 11); do
  F=${B}/folds/fold_P${k}
  start=$(date +%s)
  # run inside the fold folder: muse_compute writes its temporary files in the current directory
  ( cd ${F} && ${SCRIPT_DIR}/11_lobo_sgs.sh -D ${F} -p lobo_P${k} -s ${NSIM} -w ${B}/work > ${F}/log.txt 2>&1 )
  echo "fold P${k}: $(( $(date +%s) - start )) s"
done

${PYTHON} ${SCRIPT_DIR}/43_validate_lobo.py ${B}
