#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1 TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
test -s campaign/core_finished.txt
taskset -c 0 python -B python/analyze_results.py --fresh
taskset -c 0 python -B campaign/design.py
taskset -c 0-15 python -B campaign/h1_jobs.py
taskset -c 0 python -B h1/diagnostics/audit.py
taskset -c 0 python -B campaign/audit_pairs.py
date -Is > campaign/analysis_finished.txt

