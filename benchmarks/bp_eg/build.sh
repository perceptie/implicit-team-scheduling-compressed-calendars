#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p tmp results audits
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
case "$1" in
rf) exec taskset -c 28 g++ -O3 -std=c++20 -Ifrozen/cpp rf_bp.cpp -lboost_json -o rf_bp ;;
replay) exec taskset -c 29 g++ -O3 -std=c++20 -shared -fPIC -Ifrozen/cpp frozen/r2/pricing.cpp -lboost_json -o frozen/r2/libvl1.so ;;
h1) exec taskset -c 30 g++ -O3 -std=c++20 -Ifrozen/cpp frozen/h1/h1_engine.cpp -lboost_json -o frozen/h1/h1_engine ;;
regression) exec taskset -c 19 g++ -O3 -std=c++20 -Ifrozen/cpp node_regression.cpp -lboost_json -o node_regression ;;
rmp) exec taskset -c 31 g++ -O3 -std=c++20 rmp_bench.cpp -o rmp_bench ;;
esac
exit 2

