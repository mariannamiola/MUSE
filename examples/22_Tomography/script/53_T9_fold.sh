#!/bin/bash
#
# One line-to-line fold of test T9: the pipeline of 10_test_MUSE_22_Tomography.sh conditioned on one seismic
# line, with the variogram MODELS estimated from both lines (full project). A single, nearly straight line has
# no pairs across it, so the horizontal anisotropy cannot be estimated from it (muse_vario --dim 3Dxy fails):
# the models are taken from the full project (standard practice in cross-validation with a fixed model), while
# the normal-score transformation of the velocity uses the conditioning line only (muse_vario OMNI on the fold).
#
# Usage: 53_T9_fold.sh <fold folder> <project name> <n. simulations> <working directory> <full project>
# Run it inside the fold folder (muse_compute writes its temporary files in the current directory).

set -e

F=$1; PROJ=$2; NSIM=$3; WORK=$4; FULL=$5
SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
export PATH=${SCRIPT_DIR}/../../../bin:$PATH

VAR=S; VAR1=C; DIR=DIR; DIM=3Dxy; GMOD=boundary
WP=${WORK}/${PROJ}
OUTVOL=${WP}/out/geometry/volume

##########  PROJECT, DATA (conditioning line only)  ###########
muse_project -N -p ${WORK} --name ${PROJ} --overwrite
muse_data -N -p ${WP}
cp ${F}/cube.csv ${WP}/in/data/
muse_data -S -p ${WP} --setX 1 --setY 2 --setZ 3
muse_data -C -p ${WP}

##########  GEOMETRY (same mesh of the full project)  ###########
muse_geometry -N -p ${WP}
cp -R ${FULL}/in/geometry/. ${WP}/in/geometry/
cp -R ${FULL}/out/geometry/. ${WP}/out/geometry/

##########  VARIO: models of the full project, normal scores of the fold  ###########
muse_vario -V -p ${WP} -v ${VAR} --nscore YES --vario MODEL --dir OMNI --dim 3D --lagspac CONSTANT
mkdir -p ${WP}/out/vario
for d in ${VAR}_${DIR}${DIM} ${VAR}_${DIR}3Dz ${VAR1}_${DIR}${DIM} ${VAR1}_${DIR}3Dz; do
  cp -R ${FULL}/out/vario/${d} ${WP}/out/vario/
  cp ${FULL}/out/vario/${d}_multiframe.json ${WP}/out/vario/ 2>/dev/null || true
done
for d in ${VAR}_${DIR}${DIM} ${VAR}_${DIR}3Dz; do
  cp ${WP}/out/vario/${VAR}_OMNI3D/${VAR}_nscore.dat ${WP}/out/vario/${d}/${VAR}_nscore.dat
  cp ${WP}/out/vario/${VAR}_OMNI3D/${VAR}_convval.dat ${WP}/out/vario/${d}/${VAR}_convval.dat
done

##########  SGS (as in 10_test_MUSE_22_Tomography.sh)  ###########
muse_compute -C -p ${WP} -v ${VAR} -m ${OUTVOL}/${GMOD}.vtk --nsim ${NSIM} --out VECSIM --dir ${DIR} --dim ${DIM} --zrange 3.0
muse_compute -S -p ${WP} -v ${VAR} -m ${OUTVOL}/${GMOD}.vtk --csv --dir ${DIR} --dim ${DIM}
muse_compute -B -p ${WP} -v ${VAR} -m ${OUTVOL}/${GMOD}.vtk --extr None --csv --dir ${DIR} --dim ${DIM}
muse_compute -S -p ${WP} -v ${VAR} -m ${OUTVOL}/${GMOD}.vtk --space VAR --csv --dir ${DIR} --dim ${DIM}
for (( id=0; id<${NSIM}; id++ )); do rm -f sgs_output_${id}.dat output${id}.dat; done
rm -f sgs_output_data

##########  SIS (indicator models of the full project)  ###########
muse_compute -C -p ${WP} -v ${VAR1} -m ${OUTVOL}/${GMOD}.vtk --nsim ${NSIM} --dir ${DIR} --dim ${DIM} --zrange 3.0 --crit SISIM
OUTCOMP=${WP}/out/compute/${VAR}_${DIR}${DIM}_${GMOD}
for i in 1 2 3; do
  cp pdf_cat_${i}.txt ${OUTCOMP}/pdf_cat_${i}.csv && rm -f pdf_cat_${i}.txt
done
