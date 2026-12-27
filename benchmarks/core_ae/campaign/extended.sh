#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1 TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
taskset -c 0-3 python -B campaign/root_diagnostic.py
taskset -c 0 python -B h1/diagnostics/audit.py
taskset -c 0 python -B campaign/audit_pairs.py --diagnostic-180
date -Is > campaign/analysis_finished.txt

