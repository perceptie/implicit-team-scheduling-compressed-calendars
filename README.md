# Implicit Team Scheduling on Compressed Calendars

Companion code, frozen synthetic benchmarks, replayable optimization certificates, physical failure witnesses, figure generation scripts, and technical supplement for:

> **Implicit Team Scheduling on Compressed Calendars: Structural Decomposition, Branch-Price-and-Cut, and Resilient Fleet Operations**  
> Zixi Wang, Weimin Wu  
> *The State Key Laboratory of Industrial Control Technology, Institute of Cyber-Systems and Control, Zhejiang University, Hangzhou 310027, China*

---

## Repository Structure

```text
implicit-team-scheduling-compressed-calendars/
├── benchmarks/
│   ├── core_ae/          # Suites A–F, Suite E root diagnostics, C++20 RF-ITS, Holm statistics (2,199 verified files)
│   ├── bp_eg/            # Suites G1–G5, Suite E, K4, 3^q, RMP, C++20 RF-B&P(1)+CC v2 & rational certificates (1,576 verified files)
│   └── robust_r/         # Suite R (Full, Horizon, Scale) & Managerial Cohorts M1–M2, C++20 robust_rf & 1,692 witnesses (2,229 verified files)
├── figures/
│   ├── build_data_figures.py       # Reproduces Figs. 4–7 from benchmarks/
│   ├── build_pptx_figures.py       # Reproduces Figs. 1–3 native PowerPoint sources & PDFs
│   ├── render_fig1a_blender.py     # Blender 5.2.2 LTS orthographic 3D scene renderer (Fig. 1a)
│   ├── fig1a_scene.png             # Rendered 3D scene composite asset
│   ├── fig{1_scenario,2_architecture,3_resilience}.pptx
│   └── pdf/                        # Publication-ready vector PDFs (Figs. 1–7)
├── supplement/
│   └── Technical_Supplement.pdf    # Technical Supplement (Sections S1–S7, Tables S1–S7)
├── LICENSE
└── README.md
```

---

## Quick-Start Read-Only Verification

All 6,004 benchmark files are indexed by per-suite `SHA256SUMS` manifests. No compilation or disk mutation is required for integrity checking and archived witness replay:

### 1. Checksum Verification
Inside each of `benchmarks/core_ae/`, `benchmarks/bp_eg/`, and `benchmarks/robust_r/`:
```bash
shasum -a 256 -c SHA256SUMS        # macOS / BSD
# or: sha256sum -c SHA256SUMS      # Linux
```
The three manifests themselves are not self-listed; their leading 32-hex digests match Table S7 of `supplement/Technical_Supplement.pdf` and can be checked via:
```bash
shasum -a 256 benchmarks/*/SHA256SUMS
```

### 2. Read-Only Suite R & Managerial Cohorts M1–M2 Audit (1,692 Physical Witnesses)
```bash
cd benchmarks/robust_r
python3 -B protocol/verify.py
```
This checks all preregistration hashes, regression gates, CSV row counts, treatment-isolation invariants, and replays all 1,692 serialized slot-by-slot surviving-copy replacement witnesses in memory without modifying disk state.

---

## Fresh Linux Re-Execution (Clean Writable Copy)

Full benchmark re-runs target Linux with GCC 13.3.0 (`-O3 -std=c++20`), `libboost_json`, `taskset`, Python 3.12, PuLP 3.3.2, CBC 2.10.3, and single-thread numerical settings (`OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1`). Always run fresh experiments in a separate writable copy of each benchmark directory:

### Core Benchmarks (Suites A–F & Suite E Root Diagnostics: `benchmarks/core_ae/`)
1. In a writable copy, restore only the six files patched by `campaign/prepare.py` (`python/baselines.py`, `verify_suite_f.py`, `h1/diagnostics/root_lp.py`, `h1/diagnostics/dual.py`, `h1/diagnostics/branch.py`, and `results/scripts/benchmark.py`) from `campaign/original/`, keeping the working tree's `--fresh`-enabled `python/analyze_results.py`.
2. Remove `campaign/original/`, `build/`, `tmp/`, `h1/diagnostics/h1_engine`, `campaign/core_jobs.jsonl`, `campaign/h1_jobs.jsonl`, `campaign/started.txt`, `campaign/core_finished.txt`, `campaign/analysis_finished.txt`, the three root-LP caches (`campaign/root_lp_parallel/`, `campaign/root_lp_serial_65/`, `campaign/root_lp_diagnostic_180/`), prior Suite E diagnostic JSON/CSV outputs in `h1/diagnostics/`, and derived outputs under `results/` while retaining frozen `results/inputs/`, `results/benchmark_manifest.json`, and `results/scripts/`.
3. Execute in order:
   ```bash
   bash campaign/launch.sh        # validates frozen inputs, compiles C++20 engines, runs Suite F & Suites A–E
   bash campaign/finalize.sh      # primary analysis (--fresh), Suite E certificates & 65 s parallel root LPs
   bash campaign/repeat_root.sh   # 65 s serial root-LP repeat
   bash campaign/extended.sh      # 180 s diagnostic root-LP batch (--diagnostic-180)
   ```
   *Note:* In the two intermediate 65 s stages (`finalize.sh` and `repeat_root.sh`), `campaign/audit_pairs.py` writes all audit tables and then exits with code `1` on its final censored-root assertion whenever any 65 s root LP hits `WALL_LIMIT`. After confirming that the audit tables were written and missing gaps are solely timeouts, proceed to the next stage; the final `extended.sh` stage must exit with code `0`.

### Branch-Price-and-Cut & Polyhedral Benchmarks (`benchmarks/bp_eg/`)
In a writable copy with empty `results/`, `wall_results/`, `wall_verified/`, `wall_recovery/`, `wall_target/`, `wall_raw_witness/`, and `audits/`:
```bash
bash build.sh rf && bash build.sh replay && bash build.sh h1 && bash build.sh regression && bash build.sh rmp
python3 -B batch.py base 16 31
python3 -B batch.py rf 16 31
python3 -B batch.py extra 16 31
python3 -B wall_batch.py main
python3 -B wall_batch.py recovery
python3 -B recover_wall.py
python3 -B verify_wall.py
./rmp_bench > rmp_bench.csv
./rmp_bench congested > rmp_congested.csv
python3 -B audit_batch.py replay 16 31
python3 -B audit_batch.py baseline 16 31
python3 -B diagnose.py
python3 -B summarize.py
```
*(The trailing two integers passed to `batch.py` and `audit_batch.py` specify the inclusive pinned CPU range.)*

### Proactive Robust Optimization & Managerial Cohorts (`benchmarks/robust_r/`)
In a writable copy where `managerial_inputs/`, `tmp/`, and prior result directories do not yet exist:
```bash
make -C src/engine
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export TMPDIR="$PWD/tmp"
taskset -c 32-47 python3 -B protocol/freeze_managerial.py
taskset -c 32-47 python3 -B protocol/run_suite.py
python3 -B protocol/physical_review.py
python3 -B protocol/analyze.py
python3 -B protocol/verify.py
```

---

## Reproducing Publication Figures

```bash
# Data figures (Figs. 4–7; requires matplotlib, numpy, and pandas)
ITS_DATA_ROOT="$PWD/benchmarks" python3 figures/build_data_figures.py

# Schematic figures (Figs. 1–3; requires python-pptx and LibreOffice Impress; optional Blender 5.2.2 LTS for Fig. 1a)
python3 figures/build_pptx_figures.py
```

---

## License

Released under the [MIT License](LICENSE).
