#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1
export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
mkdir -p build tmp h1/diagnostics/tmp
date -Is > campaign/started.txt
taskset -c 0 python -B campaign/prepare.py
taskset -c 0 python -B results/scripts/prepare_counter.py
mv tmp/w4_counters/cpp build/core_source
taskset -c 0 /usr/bin/g++ -O3 -std=c++20 build/core_source/rf_its.cpp -lboost_json -o build/rf_its &
corebuild=$!
taskset -c 1 /usr/bin/g++ -O3 -std=c++20 -Icpp h1/diagnostics/h1_engine.cpp -lboost_json -o h1/diagnostics/h1_engine &
hbuild=$!
wait "$corebuild"
wait "$hbuild"
sha256sum build/rf_its h1/diagnostics/h1_engine > campaign/binary_SHA256SUMS
taskset -c 0 python -B verify_suite_f.py
taskset -c 0 python -B -c 'import json; f=json.load(open("suite_f_verification.json")); assert f["passed"] and len(f["sections"])==5'
taskset -c 0-15 python -B campaign/core.py
date -Is > campaign/core_finished.txt

