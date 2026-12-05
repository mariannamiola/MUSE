#!/bin/bash
# Run the external benchmark (GSLIB sgsim + R gstat) on the inputs exported from MUSE
# (script/40_export_benchmark_inputs.py). Two seeds per tool, timing of each run.
#
# Usage: ./run_benchmark.sh [path to the sgsim executable, default ~/muse_bench/bin/sgsim]
# Output: results/ (realizations, timings.csv, system.txt) and results.tar.gz

set -e
export LC_ALL=C     # decimal point in the timings, whatever the system locale

SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
SGSIM=${1:-$HOME/muse_bench/bin/sgsim}
INPUTS=${SCRIPT_DIR}/inputs
RES=${SCRIPT_DIR}/results

[[ -x ${SGSIM} ]] || { echo "sgsim not found: ${SGSIM}"; exit 1; }

SEEDS=$(python3 -c "import json;print(' '.join(map(str,json.load(open('${INPUTS}/params.json'))['seeds'])))" 2>/dev/null \
        || Rscript -e "cat(jsonlite::fromJSON('${INPUTS}/params.json')\$seeds)")

rm -rf ${RES} && mkdir -p ${RES}
cp ${INPUTS}/cluster_w.dat ${INPUTS}/sgsim_*.par ${RES}/
cd ${RES}

echo "tool,seed,seconds" > timings.csv
TIMEFORMAT=%R

for seed in ${SEEDS}; do
    echo "=== GSLIB sgsim, seed ${seed}"
    t=$( { time echo sgsim_${seed}.par | ${SGSIM} > sgsim_${seed}.log 2>&1 ; } 2>&1 )
    echo "gslib,${seed},${t}" >> timings.csv

    echo "=== R gstat, seed ${seed}"
    t=$( { time Rscript ${SCRIPT_DIR}/gstat_sgs.R ${seed} ${INPUTS} > gstat_${seed}.log 2>&1 ; } 2>&1 )
    echo "gstat,${seed},${t}" >> timings.csv
done

{
    echo "date: $(date -Iseconds)"
    echo "os: $( (lsb_release -d 2>/dev/null || grep PRETTY_NAME /etc/os-release) | tr -s ' \t' ' ')"
    echo "cpu: $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2 | xargs)"
    echo "cores: $(nproc)"
    echo "gfortran: $(gfortran --version | head -1)"
    echo "R: $(R --version | head -1)"
    echo "gstat: $(Rscript -e 'cat(as.character(packageVersion("gstat")))')"
} > system.txt

cat timings.csv
cat system.txt
for f in sgsim_*.out gstat_*.out; do
    awk -v f=$f 'NR>3{n++;s+=$1+0}END{printf "%s: %d values, mean %.3f\n", f, n, s/n}' $f
done

cd ${SCRIPT_DIR}
tar czf results.tar.gz results
echo "Done: ${SCRIPT_DIR}/results.tar.gz"
