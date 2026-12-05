#!/bin/bash
#
# Variants of the porosity variography of example 06_sec_2D_4000_tri_GT for the supplementary figures (lag spacing and supervised
# fitting): muse_vario is re-run on temporary copies of the project, which is left unchanged.
#   phi_lagconstant.json   same settings of 10_test_MUSE_06_sec_2D_4000_tri_GT.sh, with --lagspac CONSTANT
#   phi_autonugget.json    same settings, without --nugget 0.18 (fully automatic fit)
# The variable-spacing, supervised run is the project itself (out/vario/phi_DIR2D/phi.json).
#
# Usage: ./41_vario_variants.sh [project, default ../../MUSE_test/06_sec_2D_4000_tri_GT]
# Output: <project>/out/validation/phi_lagconstant.json, phi_autonugget.json

set -e

SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
export PATH=${SCRIPT_DIR}/../../../bin:$PATH
WP=$( cd -- "${1:-${SCRIPT_DIR}/../../MUSE_test/06_sec_2D_4000_tri_GT}" && pwd )
OUT=${WP}/out/validation
mkdir -p ${OUT}
TMP=$(mktemp -d)
trap 'rm -rf "${TMP}"' EXIT

COMMON="-v phi --nscore YES --dir DIR --dim 2D --vario MODEL --dirs 0,70,80,90,110 --degtol 5 --vclean 5 --weight --eps 5.0 --maxrange 86"

PROJ=$(basename ${WP})

run_variant()
{
  # the copy keeps the project folder name (the project metadata are named after it)
  local name=$1; shift
  mkdir -p ${TMP}/${name}
  cp -R ${WP} ${TMP}/${name}/
  local P=${TMP}/${name}/${PROJ}
  if ! ( cd ${TMP}/${name} && muse_vario -V -p ${P} ${COMMON} "$@" > ${TMP}/${name}.log 2>&1 ); then
    tail -20 ${TMP}/${name}.log
    echo "muse_vario failed for variant ${name}" >&2
    exit 1
  fi
  cp ${P}/out/vario/phi_DIR2D/phi.json ${OUT}/phi_${name}.json
  echo "${OUT}/phi_${name}.json"
}

run_variant lagconstant --nugget 0.18 --lagspac CONSTANT
run_variant autonugget
