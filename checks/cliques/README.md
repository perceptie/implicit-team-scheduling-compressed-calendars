# Single-task bounds for the cyclic schedules

This supplementary comparison in Section 6 and Supplement S6 uses Suite G of the [public repository](https://github.com/perceptie/implicit-team-scheduling-compressed-calendars/tree/paper-20261227). It does not modify recorded timings or proof counts.

## Check all 162 optimal values

Use Python 3.10 or later. No external package is needed to verify [bounds.json](bounds.json) and [five.json](five.json). From this directory, set `repo` to the root of a checkout containing `benchmarks/`. With the directory layout in the [archive instructions](../README.md), the checkout is a sibling of the unpacked archive.

```sh
repo="../../implicit-team-scheduling-compressed-calendars"
python3 -B verify.py "$repo"
```

[verify.py](verify.py) checks the benchmark manifest and every input and report that it reads. It forms the legal one-task schedules from skill masks, calendars and costs. On these inputs every call covers one required skill of the task. Each skill can either be met privately or requires a specific shared profile. For an allowed slot the program retains a cheapest private supplier per private skill and enumerates all combinations of shared copies. A private robot's capacity cannot bind across tasks. The program checks these conditions before using them.

Every column has one unit of mass in the task row. Its charges include execution, the cheapest private choices and the shared copies. Each shared physical robot has capacity one per slot. Tasks conflict if they both require a particular robot with no alternative. The three controls differ only in the clique inequalities added to the single-task model.

| Key | Clique rows per slot | Archived root for comparison |
| --- | --- | --- |
| `base` | None | `cg0` |
| `inside` | Maximal cliques within each recorded level-one block | `cg1` |
| `all` | Maximal cliques in the whole conflict graph | `cc` |

Only cliques of size at least three need extra rows. The comparison uses recorded block membership for the middle control. No archived objective, dual price, branch or assignment enters the optimization. Archived bounds are read to check equality after certification.

## Certificate format and interpretation

Each instance has three lists of the form `[denominator, primal, task_dual, capacity_dual]`. The last three lists contain zero-based index and signed numerator pairs, omitting zeros. The common denominator is positive. Column and row order are deterministic in `Instance.matrix`. Task duals are unrestricted. Capacity and clique duals are nonpositive. For every column the sum of applicable dual entries must be at most the column cost. The verifier checks primal feasibility, dual feasibility and equal objective values exactly after clearing denominators.

The three sets of values reproduce the three sets of recorded bounds. The controls have the same objectives on these inputs, even where their feasible regions differ. The checks in `obstruct` construct six such points, test every individual capacity and global clique, and exhaust the allowed assignments on each cycle support. For two five-cycle inputs a different cost function illustrates a strict gap on the same underlying structure. That illustration is separate from the original costs and run counts. None of the linear program comparisons measures speed or predicts performance after branching.

## Which optimal points extend to blocks?

For a supplied optimal primal solution with denominator d, repeat each mode as many times as its numerator. Within every block, arrange each task's d entries into d schedules without a robot collision in any schedule. The uniform distribution on those schedules has exactly the prescribed task marginals. Blocks have separate distributions. Only their expected loads enter the shared capacity and cross-block clique constraints. The script checks the clique rows against the recorded partition. It finds distributions for 963 forest blocks and 629 level-one blocks in each of the two strengthened comparisons. A failed search at a fixed denominator would not by itself prove that a point is excluded.

One supplied solution needs an additional step. At the original prices in G5W-05, the full-clique optimum is 39/2. In one block, consider the following zero-based (task, slot) events in cyclic order.

    (7,3) (11,3) (24,3) (24,0) (16,0) (16,1) (7,1)

Adjacent events either assign one task twice or need the same compulsory robot at the same time. A legal block schedule contains at most three events. The supplied optimum assigns each probability 1/2, giving a sum of 7/2. The block excludes that optimal point. Interchanging slots 0 and 1 and slots 2 and 3 simultaneously preserves costs and feasibility in the single-task LP. Averaging the two optima gives a point that the script does extend to all blocks. The two optimal values therefore agree even though the optimal faces differ.

These pointwise checks always use the supplied file. An alternative certificate passed with `--certificates` must prove the same optimal value but may select another point.

## Regenerate certificates

[recover.py](recover.py) uses SciPy's HiGHS interior-point solver with crossover. It rationalizes the candidate solutions and checks them before writing. An alternative optimal solution can yield different certificates. The supplied data were generated with Python 3.12.14 and SciPy 1.18.1. If a new solver version returns solutions that do not rationalize exactly, the original certificates are still independently checkable.

```sh
out="$(mktemp -d)"
python3 -B recover.py "$repo" > "$out/bounds.json"
python3 -B verify.py "$repo" --certificates "$out/bounds.json"
```

## Changing the cyclic block at the original prices

The same verification command reads [five.json](five.json). It tests every induced five-cycle in the conflict graphs of G. Cycles have no chord, start at the lowest task number and take the smaller of the two neighboring numbers next. There are 1,318 cycles. Of these, 1,198 pass the original block test. Removing one task of choice width at most three must leave a forest in the incidence graph. The test retains parallel skill profiles even when they have the same users. On each trial the partition consists of the five tasks in that cycle and one singleton per remaining task. Every global clique constraint is kept.

### Why a calculation by shift type is exact here

Every demand bit is supplied separately. In the 54 instances, each of the 168 shared profiles with multiple copies has exactly the same users as a compulsory one-copy profile. Those users must occupy different slots. Consequently a task can use its cheapest available copy of every profile for a given slot, without affecting the optimum. In a single-task relaxation the corresponding load is bounded by the unit profile's load. In a block, each realized assignment already separates the users. The reduced calculation preserves optimal costs and start choices. A distribution over individual copies is not required to stay fixed.

For each singleton, enumerate its shift types. For a cycle block, enumerate all proper colorings by actual slots and keep one column per distinct sequence of shift types. All columns have unit weight in their block's convexity row. Other rows bound the total occupancy of each edge or clique in type `a` by the number of slots of type `a`. The charges are the sums of cheapest task fees for the chosen types. Summing over slots projects any original solution into this formulation. Conversely, distribute each block coloring uniformly over permutations of slots within each type. This restores all slot rows in expectation. A matching argument is unnecessary on these particular instances.

### What each certificate proves

Each cycle entry contains two vectors with separate denominators. The first gives a feasible block solution. The second gives dual variables for a single-task relaxation with an extra inequality per slot. At most two vertices of the cycle may occupy the slot. In type coordinates the right-hand side is twice the number of slots. Every block solution satisfies the inequality. The two exact objective values coincide, so the two bounds agree. The check uses integers after clearing denominators. It establishes equality for the prices tested, without identifying the two feasible regions.

In 96 of the 1,198 trials the bound exceeds the full-clique optimum. There is at least one gain in every one of the seven narrow–wide pairs containing a five-cycle. The two menu variants have the same gains cycle by cycle. The 40 other inputs have no such cycle. The label `bare` in G4N-03 and G4W-03 omits clique cuts but keeps all compulsory capacity rows. The labels `admissible` and `all` use ordinary five-cycle inequalities for all admitted cycles together and for all induced cycles together, respectively. Overlapping cycles in these last two tests need not form a partition. The two sets of cuts beat the best single candidate in six and eight instances, respectively.

Across the ten G4 inputs, 276 shared profiles have two users and 96 have three. The program counts each distinct shared skill profile once per input, regardless of its number of copies. It also recomputes the ten G4 optima by dynamic programming over the triangular layers. Each layer has 24 possible slot assignments. A transition keeps the tasks linked by a matching in different slots. If the layers form a cycle, the last layer must be compatible with the fixed first layer. This is a separate check of the integer values.

To regenerate the additional certificates from this directory, use SciPy and an empty output directory. Generation uses the HiGHS dual simplex solver followed by exact checks.

```sh
out="$(mktemp -d)"
python3 -B recover.py --cycles "$repo" > "$out/five.json"
python3 -B verify.py "$repo" --cycles "$out/five.json"
```

The three root comparisons use the original timed partitions. All alternative blocks, pooled cycle inequalities and the layer calculation are offline analyses with no time-limit performance claim.

## When a cycle block and cuts differ

Of the admitted cycles, 672 have two shift types with two slots each. A proper coloring exists for every nonconstant choice of the two types by the five tasks. The verifier checks all 30 such choices. Supplement S6 explains why in this case the two formulations have the same projection onto type totals for the five tasks in the trial.

G5N-00 instead has one pair of interchangeable slots and two other slots. For a separate mathematical example set all prices to zero except for a unit execution cost on each of tasks 3, 8, 14, 6 and 9. Exempt the seven task and slot pairs listed in `separating_prices`. Consecutive exemptions are incompatible around a seven-cycle. The verifier tests both certificates at all four slots. It checks the 41 conflict edges, 14 maximal cliques of size at least three and 30 induced five-cycles. Six edges belong to no triangle, so checking the larger cliques alone would miss those conflicts.

- The fractional solution gives half the start mass to each of two listed slots per task. A repeated digit gives the entire mass to that slot. It costs 3/2, satisfies every clique row and all 120 rows from induced five-cycles, and meets the lower bound obtained by adding the seven conflicts.
- The integer schedule costs two. It attains the bound obtained by rounding the free mass down to three in every column of this five-task block.

This check uses the original constraints. No illustrative charges or schedules enter the 1,198 tests at the archived prices.

