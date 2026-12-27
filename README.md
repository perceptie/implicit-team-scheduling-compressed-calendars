# Implicit team scheduling with shared robots on compressed calendars

[Zixi Wang](https://orcid.org/0009-0005-0050-1598) and [Weimin Wu](https://orcid.org/0000-0002-1958-1920) · The State Key Laboratory of Industrial Control Technology, Institute of Cyber-Systems and Control, Zhejiang University, Hangzhou 310027, China

Two inspections can compete for the same robot in the only available slot. Which teams can meet the deadline at minimum cost? This repository contains solvers, synthetic instances and run records for scheduling tasks specified by skills and for keeping appointments when robots fail across shifts.

See the [technical supplement](supplement/Technical_Supplement.pdf) for proofs, instance records (S6) and reproduction instructions (S7). Use separate working directories for [timed runs](#repeat-the-timed-experiments-on-linux) and [new failure instances](#solve-new-failure-instances).

Release tag for this paper: `paper-20261227`.

## Check the archive

Start at the repository root with Python 3.10 or later. Keep assertions enabled (unset `PYTHONOPTIMIZE` and omit `-O`). These read-only checks use the standard library.

```bash
python3 -B check_pairs.py
python3 -B check_structure.py
python3 -B check_node.py
python3 -B verify_schedules.py
python3 -B check_policies.py
(cd benchmarks/robust_r && python3 -B protocol/verify.py)
```

| Records | What the checks establish |
| --- | --- |
| [Scheduling and repair](benchmarks/core_ae/) · Table 2, Fig. 5, Tables S2–S3 | In [A](benchmarks/core_ae/suite_a_exact.csv), the residual-forest solver (RF-ITS), time-indexed model (TI) and enumerated-team model (ET) agreed. `check_pairs.py` identifies 73 infeasible fixed-team choices, 27 higher costs and 20 ties. All 73 failures overload the first shift. Of the 1,355 tasks restricted to that shift, 879 have two available profiles. Their cheapest calls cost −7 and −4. |
| [Forest pricing in E](benchmarks/bp_eg/suite_e_metrics.csv) · Table 3, Table S4 | `check_structure.py` checks the 895 designs and outputs, counts competing suppliers in A, B3-rank, E and G and distinguishes eight TI timeouts with a schedule from 29 external terminations without one. In E the first pricing round after initialization certified all 50 schedules with 550 block evaluations and no restricted master solves. |
| [Cyclic blocks in G](benchmarks/bp_eg/suite_g_metrics.csv) · Tables 4–5, Fig. 6, Tables S5–S8 | `check_pairs.py` compares proofs and 11 narrow/wide pairs. `verify_schedules.py` checks 9,066 physical calls in 54 reconstructed schedules and compares bounds with optima. `check_node.py` verifies that at G3-04 tree entry 125 the active LP and the LP with individual seats and the same clique rows have values 64 and 68, respectively. |
| [Persistent losses](benchmarks/robust_r/suite_r_full.csv) · Table 6 | In R-Full the algorithms and the physical-scenario MILP agreed on 208 finite optima and 92 infeasibilities. Across the failure study `protocol/verify.py` replays 1,692 witnesses covering 1,372 plans and 320 policy evaluations. |
| [Fleet depth](benchmarks/robust_r/suite_r_managerial_m1.csv) and [replacement costs](benchmarks/robust_r/suite_r_managerial_m2.csv) · Table 7, Figs. 7–8, Tables S9–S11 | `check_pairs.py` reprices recorded schedules and tests a tie-breaking rule. `check_policies.py` independently enumerates selective additions and optimal policy cost vectors. |

### Supplementary offline checks

The [`checks/`](checks/README.md) directory (also distributed standalone with the submission as `COR-checks.zip`) reproduces the supplementary comparisons in Section 6, Section 7 and Supplement S6 using only the Python 3.10+ standard library:

```bash
python3 -B checks/first_shift/verify.py .
python3 -B checks/cliques/verify.py .
python3 -B checks/contrasts.py .
```

`first_shift/verify.py` checks 214 first-shift price bounds on A and 685 fixed-deadline per-skill LP certificates across A–D; `cliques/verify.py` checks 162 rational single-task LP bounds, 2,221 block schedule distributions, 1,198 five-cycle substitutions, ten layered G4 optima and a separating objective on G5N-00; `contrasts.py` checks B3/C2/E/G/M1/M2 contrasts including minimax regret across failure budgets. None of these checks modifies any recorded timing or proof count.

[ARTIFACTS.sha256](ARTIFACTS.sha256) covers the release files outside `benchmarks/` (except the checklist itself), plus the three suite manifests and two nested checklists. The three suite manifests list **6,004 files** (2,199 + 1,576 + 2,229), excluding themselves. Compare the first 32 hexadecimal digits of their digests with **Table S12**. On Linux, substitute `sha256sum` for `shasum -a 256`.

```bash
(
  set -e
  shasum -a 256 -c ARTIFACTS.sha256
  for d in benchmarks/core_ae benchmarks/bp_eg benchmarks/robust_r; do
    (cd "$d" && shasum -a 256 -c SHA256SUMS)
  done
  shasum -a 256 benchmarks/*/SHA256SUMS
)
```

In `benchmarks/core_ae/results/`, `benchmark_manifest.json` supplies design fields and input digests. Use `fresh_benchmark_manifest.json` for the 895 corresponding raw outputs. Earlier raw-output hashes and build-time digests of sources and manifests belong to the original run history. The release checksums above identify the distributed files.

## Distinguish a bound from a timed proof

In G, forest and level-one root pricing returned identical schedules on all 54 inputs. Retaining cycles raised 44 bounds and increased proofs from zero to ten. Below the root, branch-and-bound inherited prices and branch-and-price reoptimized them. Adding clique cuts to branch-and-price (CC) raised 32 root bounds, gained 15 proofs and lost one.

Each method had to match its own bound with a verified schedule. Given the same initial schedule and separate 60-second budgets, TI+Start proved 40 optima and CC proved 35. Both succeeded on 30 inputs, TI+Start alone on ten and CC alone on five. Nine [pooled intervals](benchmarks/bp_eg/certified_bounds.csv) remained open. For G3-01 and G5W-05 the pooled upper bound uses a cost logged by cutoff with a schedule verified later.

Of 162 method records, 143 have CBC logs and 19 reached the ET menu limit before CBC started. To replay all 162, install PuLP 3.3.2 and run `python3 -B check_pairs.py --replay-cbc`. This uses the in-memory verifier without rerunning the solver. Use `cutoff_log_bytes` from [wall_results](benchmarks/bp_eg/wall_results/) when present, or the whole available log otherwise. In 29 derived records in [wall_verified](benchmarks/bp_eg/wall_verified/), the historical offsets exceed the published log lengths by 88 bytes for TI (15 records) or 132 bytes for TI+Start (14 records). All other fields match the replay, including costs, verified schedules and proof status. The standalone `verify_wall.py` command writes to the benchmark directory, so use it only on a working copy.

### Reconstruct the 54 optima after the runs

`check_projection.py` removes dedicated suppliers and uses variable elimination on the shared calls, independently of timed bounds and paired optima. On G5W-05, CC returned 63 and the pooled interval was [20, 56]. Reconstruction gives 36, agreeing with the narrow optimum of 42 adjusted by −6 in dedicated fees. These offline reconstruction results add no timed proofs.

The [G5 protocol](benchmarks/bp_eg/g5_preregistered.json) excluded structural optimum solvers. Applying one here to the twelve G5 instances goes beyond that protocol. The original comparison and all its time limits and proof counts remain as recorded.

The two root searches attained the same 15 optima. None coincided with the six exact forest bounds. Ten coincided with the 18 exact level-one bounds, all in G1. The CC root bound equaled the optimum in 38 cases, with 15 root proofs. Of 19 CC timeouts, ten lacked only an optimal schedule, three only a matching integer bound and six both.

## Regenerate the analysis files

Use Python 3.12 and NumPy 1.26.4 for the G reconstruction. Choose new output directories outside `benchmarks/` and compare the outputs with [analysis/](analysis/).

```bash
python3 -B check_structure.py --dump audit_g
python3 -B check_projection.py benchmarks --dump audit_g
python3 -B verify_schedules.py benchmarks audit_g
python3 -B check_policies.py --dump audit_m
```

`audit_g/` contains `structure.csv`, `projection.csv` and `schedules.json`. The policy enumeration writes `targeted.csv`, `policy_ranges.csv` and `policy_witnesses.json` to `audit_m/`.

## Replay the pricing certificates

[verify_certificates.py](verify_certificates.py) builds pricing routines in a temporary directory, reprices saved dual vectors and checks branching and active rows against the archived reports. Install PuLP, a C++20 compiler and Boost.JSON. Set `CXX` if needed. For Homebrew Boost outside the compiler search path, export `CPATH="$(brew --prefix boost)/include"` and `LIBRARY_PATH="$(brew --prefix boost)/lib"`.

```bash
python3 -B verify_certificates.py --case clique4    # four-task example in Fig. 3
python3 -B verify_certificates.py --jobs 4          # all reports
```

The 109 reports cover 50 E instances, 54 G instances and five mechanism tests, with 246,709 rational certificates and 368,229 search nodes.

## Read the policy comparisons

R1 minimizes nominal cost subject to survival. R2 minimizes the worst bill with at most one loss per profile. MULTI permits concentrated losses. The selective additions and comparisons across design ties are supplementary analyses.

**M1.** Enumeration recovers 317 finite and 163 infeasible outcomes. With three copies per profile and two losses allowed in one profile, seven of ten missions need [one to four additions](analysis/targeted.csv) to restore service. We reoptimize appointments for each fleet and hold them fixed through the losses. Mission 01 needs one addition for service and four to match the minimum worst bill at uniform depth four. Its best bills with one to four additions are 2,301, 2,222, 2,206 and 2,202. With at most one loss per profile, only mission 03 benefits from a fourth copy, saving 18 units at budget two.

**M2.** Ten missions at four price spreads give 40 inputs. Reserve uses R1 with one spare per profile and slot. All-loss uses R2 with a loss at every profile, breaking ties by nominal cost. For each input, both schedules are repriced at budgets 1, 2, 3 and 5 and compared with R2 optimized at each budget. At spread 5 and budget 5 the optimum saves 2.747% against reserve and 0.702% against all-loss, averaging the ten mission-level percentages.

The one-loss optimum ties reserve on nominal cost in 37 of 40 comparisons and lowers the one-loss bill in three of those ties. At spread 5 and budget 3 the recorded mean reserve bill exceeds the mean all-loss bill by 8.6 units. Across [all design ties](analysis/policy_ranges.csv) the minimum and maximum differences are −3.4 and 20.6. Only mission 02 changes the comparison at the tested budgets. At every spread, reserve has the lower mean at one loss and all-loss at five. At three losses either rule can win. Using the one-loss schedule only for a strict one-loss saving at equal nominal cost attains the lower endpoint for all 16 comparisons of mean cost in this cohort. The full enumeration gives a second check. Among 54 reserve cost vectors counted by design, 44 minimize the one-loss bill within their design. Every one also minimizes the bill among reserve optima at all four study budgets. The remaining ties on mission 09 differ at budget seven.

## Solve new failure instances

The frozen R2 solver can return an invalid plan if the loss budget is positive and a required skill has no supplier. The frozen CBC comparator assumes default loss caps. All 150 archived inputs have full coverage and default caps. For new inputs use [build_robust.py](build_robust.py), which checks coverage, validates profile caps and applies them in the comparator.

Choose a new destination outside `benchmarks/`. Install Make, a C++20 compiler, Boost.JSON and PuLP with CBC. For the R2 example below, the archived worst-case and nominal costs at budget two are 280 and 261.

```bash
python3 -B build_robust.py checked --cbc --recheck
checked/src/engine/robust_rf benchmarks/robust_r/src/engine/inputs/RF-A1-0001-full.json r2 2
```

The build tests missing skills, protected profiles, replacement charges and multiprecision arithmetic. `--cbc` adds PuLP/CBC tests. `--recheck` re-solves the 1,353 archived C++ cases without timing, comparing status and, for finite solutions, objective and nominal cost. Frozen sources and timings stay intact.

The checked C++ solver accepts integer fees and exact rational strings. The CBC comparator expands the horizon and accepts integer fees only. Use short calendars and a common integer unit within CBC's numerical range, converting both objectives back to the original units afterwards. PuLP 3.3.2 needs a temporary directory whose absolute path contains no whitespace.

## Repeat the timed experiments on Linux

The original runs used GCC 13.3.0 (`-O3 -std=c++20`), Boost.JSON, Python 3.12.3, PuLP 3.3.2, CBC 2.10.3, NumPy 1.26.4, NetworkX 3.2.1 and Matplotlib. Use a writable path without whitespace for the working tree and temporary files. The scripts require Bash, Make, system `g++`, GNU `stdbuf`, `taskset`, access to logical CPUs 0–47 and Debian or Ubuntu package metadata for `libboost-json1.83.0`. Use the same environment for `python` and `python3`. Keep generated environment records private. Times and proof counts can vary.

Run [prepare_runs.py](prepare_runs.py) once with a new destination outside `benchmarks/`. It verifies the files it copies and creates three independent working directories without starting solvers.

```bash
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
python3 -B prepare_runs.py fresh
```

Run the following blocks from the root in the same shell. Each block uses its own prepared inputs.

### A–F and the Suite E root diagnostics

Preparation restores the six files patched by the launcher and retains the `--fresh` analysis script. In Suite E, neighborhood search and TI have limits of 15 and 30 seconds at S1–S2, then 30 and 60 at S3–S5. Run each line separately.

```bash
(cd fresh/core_ae && bash campaign/launch.sh)
(cd fresh/core_ae && bash campaign/finalize.sh)
(cd fresh/core_ae && bash campaign/repeat_root.sh)
(cd fresh/core_ae && bash campaign/extended.sh)
```

During the parallel or serial 65-second root LP stage, `campaign/audit_pairs.py` can exit 1 on its final assertion. Continue only if all tables were written and `WALL_LIMIT` explains every missing gap. Investigate any other failure. The 180-second diagnostic must exit zero. Within `fresh/core_ae/`, read the A–E tables in `results/`, the Suite F report in `suite_f_verification.json` and the root diagnostics in `h1/diagnostics/`. The parallel, serial and extended root LP records are under `campaign/root_lp_parallel/`, `campaign/root_lp_serial_65/` and `campaign/root_lp_diagnostic_180/`.

### E and G pricing, branching and CBC comparisons

The arguments 16 and 31 specify the inclusive CPU range. The external-clock runs, subsequent witness recovery and certificate replay are separate steps. Run `seal.py` once the batch processes have exited.

```bash
(
  set -e
  cd fresh/bp_eg
  bash build.sh rf
  bash build.sh replay
  bash build.sh h1
  bash build.sh regression
  bash build.sh rmp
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
  python3 -B environment.py
  python3 -B seal.py
)
```

### Persistent failures and cohorts M1 and M2

Keep `fresh/robust_r/tmp` absent until the launcher creates it. The header path is relative to `src/engine/`.

```bash
(
  set -e
  cd fresh/robust_r
  make -B -C src/engine FROZEN_CPP=../cpp
  export TMPDIR="$PWD/tmp"
  taskset -c 32-47 python3 -B protocol/freeze_managerial.py
  taskset -c 32-47 python3 -B protocol/run_suite.py
  python3 -B protocol/physical_review.py
  python3 -B protocol/analyze.py
  python3 -B protocol/verify.py
)
```

## Print figures and archived drawing programs

The *Computers & Operations Research* manuscript uses **eight figure PDFs** in [`figures/pdf/`](figures/pdf/) plus the companion native LaTeX cost table [`figures/costs.tex`](figures/costs.tex) for Fig. 6. Filenames keep the archive numbering: `fig1_inspection.pdf`–`fig4_pricing.pdf` correspond to Figs. 1–4, `fig6_scaling.pdf`–`fig9_policies.pdf` correspond to Figs. 5–8, and the earlier Fig. 5 two-shift counterexample is folded into Section 5.2 of the article. Fig. 1(a) combines a Blender 5.2.2 LTS Cycles render of a UR5e model from MuJoCo Menagerie (Copyright 2018 ROS Industrial Consortium, BSD-3-Clause; full license in [`licenses/UR5e-BSD-3-Clause-LICENSE.txt`](licenses/UR5e-BSD-3-Clause-LICENSE.txt)) with a TikZ vector overlay; Figs. 2–8 are vector TikZ PDFs.

The earlier nine-figure PowerPoint/Matplotlib builders (`figures/render_inspection.py`, `figures/build_pptx_figures.py`, `figures/build_data_figures.py`, `figures/*.pptx`, and `figures/inspection_*.png`) are preserved for provenance. Running them in a writable copy of the repository overwrites [`figures/pdf/`](figures/pdf/) with the earlier archived nine-figure layouts:

```bash
blender --background --factory-startup --python figures/render_inspection.py
python3 -B figures/build_pptx_figures.py
python3 -B figures/build_data_figures.py
```

These legacy commands require Blender 5.2.2 (optional scene re-render), NumPy, pandas, Matplotlib, python-pptx and LibreOffice Impress (`SOFFICE_BIN` if `soffice` is outside the search path).

## License

Code, scripts and original documentation are released under the [MIT License](LICENSE). The UR5e robot model rendered in Fig. 1(a) originates from MuJoCo Menagerie (Copyright 2018 ROS Industrial Consortium) under the [BSD-3-Clause License](licenses/UR5e-BSD-3-Clause-LICENSE.txt).
