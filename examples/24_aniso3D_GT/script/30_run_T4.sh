#!/bin/bash
#
# Automatic 3D variography on several synthetic configurations (one factor at a time with respect
# to the reference case of the example), one fixed-seed realization each (seed 42).
# For each configuration: data generation (00_generate_data.py), MUSE pipeline (10_test_*.sh),
# then 31_collect_T4.py collects MUSE against the ground truth and the GSTools baselines.
#
# Usage: ./30_run_T4.sh [working directory, default ../../MUSE_test/24_aniso3D_GT_T4] [cfg ...]
# Note: the Gaussian family is generated with nugget 0.02, because muse_vario discards a Gaussian
#       fit whose nugget exceeds 5% of the sill.

set -e

SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
B=${1:-${SCRIPT_DIR}/../../MUSE_test/24_aniso3D_GT_T4}
shift || true
mkdir -p ${B}
B=$( cd -- "${B}" && pwd )

cfg_args()
{
  case "$1" in
    base)   echo "--n 3000 --model exp --ranges 60,30,12" ;;
    n1000)  echo "--n 1000 --model exp --ranges 60,30,12" ;;
    n500)   echo "--n 500 --model exp --ranges 60,30,12" ;;
    clust)  echo "--n 3000 --model exp --ranges 60,30,12 --clustered" ;;
    sph)    echo "--n 3000 --model sph --ranges 60,30,12" ;;
    gau)    echo "--n 3000 --model gau --ranges 60,30,12 --nugget 0.02" ;;
    weak)   echo "--n 3000 --model exp --ranges 60,50,40" ;;
    strong) echo "--n 3000 --model exp --ranges 80,20,5" ;;
    *)      echo "unknown configuration: $1" >&2; exit 1 ;;
  esac
}

CFGS=${@:-base n1000 n500 clust sph gau weak strong}
PYTHON=${PYTHON:-python3}

for c in ${CFGS}; do
  D=${B}/cfg_${c}
  mkdir -p ${D}/data
  echo "=== configuration ${c}: $(cfg_args ${c})"
  ${PYTHON} ${SCRIPT_DIR}/00_generate_data.py --out ${D}/data --angles 30,15,0 $(cfg_args ${c})
  start=$(date +%s)
  DATA_SOURCE=${D}/data ${SCRIPT_DIR}/10_test_MUSE_24_aniso3D_GT.sh -w ${D}/work > ${D}/log.txt 2>&1
  echo "    $(grep 'Number of analysis planes' ${D}/log.txt) | $(( $(date +%s) - start )) s"
done

${PYTHON} ${SCRIPT_DIR}/31_collect_T4.py ${B}
