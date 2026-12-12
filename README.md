# Implicit team scheduling on compressed calendars with shared robots and persistent failures

[Zixi Wang](https://orcid.org/0009-0005-0050-1598) and [Weimin Wu](https://orcid.org/0000-0002-1958-1920)

Zhejiang University

A job needs a set of skills at the same time. Choosing the cheapest team for each job in isolation can leave no feasible schedule. This repository contains the solvers, synthetic instances, run records and checks for the paper. The [technical supplement](supplement/Technical_Supplement.pdf) gives the formulations, proofs and per-instance results.

## Start with the paired comparisons

Run `python3 -B check_pairs.py` at the repository root with Python 3.10 or newer. The script uses only the standard library and checks the digests of its inputs. It reads the archived runs without invoking a solver. An optional argument selects a different copy of the public `benchmarks` directory.

| Question | Files and calculation |
| --- | --- |
| Did a team choice rule out the deadline? | [Suite A](benchmarks/core_ae/suite_a_exact.csv) separates 73 infeasible fixed assignments, 27 more expensive outcomes and 20 ties. All 73 failures have excess early demand even counting only unique cheapest profiles. |
| Did a better lower bound yield a certificate? | [Method records](benchmarks/bp_eg/suite_g_metrics.csv) and [pooled bounds](benchmarks/bp_eg/certified_bounds.csv) reproduce Table 4. With the same starting schedules, 30 instances were certified by both methods, 10 only by TI+Start, five only by branch-price-and-cut and nine by neither. Each run had its own 60-second budget. |
| Why do the paired menu variants have identical root improvements? | The script checks all 22 G4 and G5 inputs. Removing shift-independent, task-private alternatives leaves identical shared problems within each pair. Section S6 explains the cost offset. The resulting values for G5W-02 through G5W-05 are post hoc deductions and never enter the timed counts. |
| How many copies are needed? | [M1](benchmarks/robust_r/suite_r_managerial_m1.csv) checks the implied depth rule on 480 records, including the 20 cases used to identify the baseline requirements. |
| Which spare policy costs less? | [M2](benchmarks/robust_r/suite_r_managerial_m2.csv) compares both reference policies under the same realized budget and computes the mean of per-mission percentage savings. A separate sensitivity check changes three of 40 reserve schedules at equal nominal cost. It uses one-loss prices to break ties before comparing larger budgets. At budget three this changes the ordering of the mean bills at the three higher spreads. |

Suite E uses LNS and TI budgets of 15 and 30 seconds at S1–S2, then 30 and 60 seconds at S3–S5. In Suite G the pooled cost includes a pre-cutoff log value when a schedule at that cost was verified separately. This changes the pooled upper bound for G3-01 and G5W-05, with no effect on proof counts. See Section S6 for the sensitivity check.

## Repository contents

- [Core schedules and repair](benchmarks/core_ae/) include the C++20 scheduler, reference MILPs, frozen inputs and paired statistics.
- [Block pricing and search](benchmarks/bp_eg/) include the pricing implementation, rational certificates and independent replay code.
- [Persistent failures](benchmarks/robust_r/) include the robust engine, physical-scenario MILP and replacement witnesses.
- [Figures](figures/) include the eight [PDFs](figures/pdf/), four editable PowerPoint exhibits, the Blender scene generator and both figure builders.
- [Publication checksums](ARTIFACTS.sha256) cover the figure files, supplement and both verification scripts. Verify with `shasum -a 256 -c ARTIFACTS.sha256` or `sha256sum -c ARTIFACTS.sha256` from the root.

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

### 3. Reprice the archived dual vectors

[verify_certificates.py](verify_certificates.py) checks the block-pricing archive against its manifest, builds the original pricing oracles in a temporary directory and compares fresh reports with the stored JSON. It leaves the archive unchanged. Use Python 3.10 or later, PuLP, a C++20 compiler and Boost.JSON. The verifier uses assertions, so leave Python optimization off. Set `CXX` to the compiler executable if needed. For Homebrew Boost, set `CPATH="$(brew --prefix boost)/include"` and `LIBRARY_PATH="$(brew --prefix boost)/lib"` in the environment if those locations are outside the compiler search path.

```bash
python3 -B verify_certificates.py --case clique4     # example in Fig. 3
python3 -B verify_certificates.py --case E-0845 --case G5W-05
python3 -B verify_certificates.py --jobs 4           # all 109 case reports
```

The 109 reports cover 54 G instances, 50 E instances and five mechanism tests. Together they contain 246,709 rational certificates and 368,229 search nodes. The replay verifies stored bounds and plans. New timed solves can follow different search paths.

## Fresh Linux Re-Execution (Clean Writable Copy)

For the original batches use a Linux host with logical CPUs 0–47 available, both `python` and `python3` pointing at the same Python environment, NumPy 1.26.4, NetworkX 3.2.1, Matplotlib and the Debian/Ubuntu package metadata for `libboost-json1.83.0` used by the environment recorder. Full benchmark re-runs target Linux with GCC 13.3.0 (`-O3 -std=c++20`), `libboost_json`, `taskset`, Python 3.12, PuLP 3.3.2, CBC 2.10.3, and single-thread numerical settings (`OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1`). Always run fresh experiments in a separate writable copy of each benchmark directory:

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
   *Note:* In the two intermediate 65 s stages (`finalize.sh` and `repeat_root.sh`), `campaign/audit_pairs.py` writes all audit tables and then exits with code `1` on its final censored-root assertion whenever any 65 s root LP hits `WALL_LIMIT`. After confirming that the audit tables were written and missing gaps are solely timeouts, proceed to the next stage; the final `extended.sh` stage must exit with code `0`. Read the new records from `results/` and `h1/diagnostics/`. The copies at the suite root belong to the original archive. Use an intact publication copy for digest checks and figure generation.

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
python3 -B environment.py       # refresh local runtime metadata, including private host and account details
python3 -B seal.py              # after batch processes exit, checks scratch files and writes summaries
```
Keep the local runtime record private. *(The trailing two integers passed to `batch.py` and `audit_batch.py` specify the inclusive pinned CPU range.)*

### Proactive Robust Optimization & Managerial Cohorts (`benchmarks/robust_r/`)
Use a fresh writable copy. Exclude `managerial_inputs/`, `tmp/`, `managerial/results_cpp/`, `src/engine/results_cpp/`, `src/engine/results_cbc/`, `src/engine/fresh_regression/` and `src/engine/build/`. Keep the frozen core inputs, the engine preregistration and the source headers. The make variable is relative to `src/engine/`. The archived Makefile's fallback points outside `src/`.
```bash
make -B -C src/engine FROZEN_CPP=../cpp
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export TMPDIR="$PWD/tmp"
taskset -c 32-47 python3 -B protocol/freeze_managerial.py
taskset -c 32-47 python3 -B protocol/run_suite.py
python3 -B protocol/physical_review.py
python3 -B protocol/analyze.py
python3 -B protocol/verify.py
```

---

## Rebuild figures

Use a writable copy. The Python figure builders require NumPy, pandas, Matplotlib and python-pptx. Set `SOFFICE_BIN` if LibreOffice is not on the search path. The scene render is included. To rebuild it first with Blender 5.2.2, use `blender -b -P figures/render_fig1a_blender.py`.

```bash
python3 -B figures/build_pptx_figures.py
python3 -B figures/build_data_figures.py
```

The first command creates editable sources for Figs. 1–4 and exports the PDFs with lossless image compression. The second reads the benchmark records for Figs. 5–8, including the paired check for Fig. 6. Set `ITS_DATA_ROOT` to override the benchmark directory. The published builds use Arial. Font substitutions, application versions and document timestamps can change the exported bytes. The checksums identify the distributed files.

## License

Released under the [MIT License](LICENSE).
