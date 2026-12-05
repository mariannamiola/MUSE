#!/bin/bash
#
# Test T9: line-to-line validation of the seismic case.
#  1. full run of 10_test_MUSE_22_Tomography.sh with both lines (variogram models; figure of the case study);
#  2. split of the two seismic lines (50_T9_split_lines.py);
#  3. for each direction, simulation conditioned on one line with the variogram models of the full run
#     (53_T9_fold.sh: a single line cannot constrain the horizontal anisotropy);
#  4. validation at the other line against ordinary kriging and IDW with the same model (52_validate_T9.py).
#
# Usage: ./51_run_T9.sh [working directory, default ../../MUSE_test/22_Tomography_T9] [n. simulations, default 10] [fold ...]

set -e

SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
B=${1:-${SCRIPT_DIR}/../../MUSE_test/22_Tomography_T9}
NSIM=${2:-10}
shift 2 || true
PYTHON=${PYTHON:-python3}
mkdir -p ${B}
B=$( cd -- "${B}" && pwd )
FULL=${B}/work/t9_full

if [ ! -d ${FULL}/out/compute ]; then
  mkdir -p ${B}/full
  ( cd ${B}/full && ${SCRIPT_DIR}/10_test_MUSE_22_Tomography.sh -d cube.csv -p t9_full -s ${NSIM} -w ${B}/work project > ${B}/full/log.txt 2>&1 )
fi

${PYTHON} ${SCRIPT_DIR}/50_T9_split_lines.py ${B}/folds
FOLDS=${@:-condA condB}

for fold in ${FOLDS}; do
  F=${B}/folds/${fold}
  start=$(date +%s)
  ( cd ${F} && ${SCRIPT_DIR}/53_T9_fold.sh ${F} t9_${fold} ${NSIM} ${B}/work ${FULL} > ${F}/log.txt 2>&1 )
  echo "${fold}: $(( $(date +%s) - start )) s"
done

${PYTHON} ${SCRIPT_DIR}/52_validate_T9.py ${B}
