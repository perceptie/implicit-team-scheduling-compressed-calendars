# Team choices in A and skill assignments in A through D

This is an offline check of the team-selection comparison in Section 6.1 and Supplement S6.1 of *Implicit team scheduling with shared robots on compressed calendars*. It uses the archived [public code and data](https://github.com/perceptie/implicit-team-scheduling-compressed-calendars/tree/paper-20261227) at tag `paper-20261227`. The check does not change any run, timing or solver status.

## Check the certificates

Use Python 3.10 or later from this directory. Set `repo` to the root of a checkout containing `benchmarks/`. With the layout in the [archive instructions](../README.md), the checkout is a sibling of the unpacked archive. Only the Python standard library is needed.

```sh
repo="../../implicit-team-scheduling-compressed-calendars"
python3 -B verify.py "$repo"
```

The verifier checks the release manifest and all 120 pairs of input and output files. It enumerates physical teams, excludes redundant members, tests the stored assignments against the original calendar and checks each price certificate by integer arithmetic. Each task may retain any team of profiles attaining its minimum stand-alone cost. All admissible starts and physical realizations of that team remain available in the scheduling step.

## What the prices certify

The file [prices.json](prices.json) uses zero-based identifiers. The three entries for each feasible comparison are sparse maps of robot IDs to nonnegative first-shift capacity prices. Missing entries have price zero. The keys `joint`, `selected` and `ties` refer to all legal teams, the recorded profile team for each task, and all tied individual minima. Each problem has its own vector of prices.

For each task take the minimum cost over its allowed choices, charging every first-shift call the corresponding robot price as well. Add these minima and subtract the length of that shift times the sum of prices. Every robot can work at most once per slot, so this expression is a lower bound. No prices are imposed on later slots. Equality with a collision-free physical plan certifies optimality.

The 73 overloads need only a count of first-shift calls from tasks with unique minimizing teams. On the remaining 47 instances the verifier checks two restricted problems as well as the joint one. This gives 214 finite certificates in total. Even under optimal tie breaking, 27 costs exceed the joint optimum. The smallest, median and largest excesses are 1, 15 and 71. In the three-slot group all 36 restrictions remain feasible and 18 raise the cost.

For each task consider a profile that appears in some but not all its minimal teams. Count it as a shared option when another eligible user has a common shift type with that task. Of 1,528 tasks with options, all 1,528 meet this test and 1,515 also have a profile optional for both users in a common type. The counts are by task, even when several profiles and users qualify.

Only A2-0062 improves under a different tie decision. Starting from the recorded TF-SS schedule, the two entries in `changes` place task 28 on robot 20 and task 34 on robot 18, both in slot 1. The cost falls from −171 to −174. The joint minimum is −185.

## Generate alternative prices

The optional [recover.py](recover.py) formulates a linear program in one price per robot and one free variable per task. Each possible execution of the task gives an upper bound on this variable. SciPy supplies candidate prices. The program rounds them to integers and checks all equalities exactly before printing. Alternative dual optima can give different price vectors. The checked schedule change above is supplied as an explicit witness. The program does not search for it.

```sh
out="$(mktemp -d)"
python3 -B recover.py "$repo" > "$out/prices.json"
python3 -B verify.py "$repo" --prices "$out/prices.json"
```

The supplied prices were checked with Python 3.12.14. Price generation used NumPy 2.5.5 and SciPy 1.18.1. Different optimal dual solutions need not round to valid integer certificates. If regenerated prices fail validation, the supplied ones can be checked independently of SciPy.

## Compact formulation for fixed deadlines

The same command verifies an independent set of schedules and prices in [skills.json](skills.json). A physical robot supplies at most one required skill of any given task in the 685 inputs below. This is checked directly from the masks, for each task separately. A robot can still be shared across many tasks. The compact model uses a start variable for each allowed slot and one call variable per eligible robot and start. For each required skill, its call variables sum to the start variable. The other constraints assign each task once, limit each robot to one call per slot and impose nonnegativity. There are no team columns. The model omits redundant capacity rows with a single variable.

A separate continuous LP solve produced an integral schedule for every original fixed-deadline cost input in A through D. This covers 120 in A, 80 in B1, 180 in B2-cost, 50 each in B3-forced, B3-copies and B3-rank, 60 in C1, 45 complete C2 instances and 50 initial D schedules. In D we compare with the full solve before any update. B1 varies the calendar of ten task sets. The 685 files therefore include repeated designs. B2-forest minimizes makespan. The other C2 cases are individual transitions. E permits a single robot to meet several skill requirements on the same task.

In B1 each type has one run. For n tasks, keep the first min(n, length) slots of each run, in calendar order. Slot indices in the proof refer to these consecutive prefixes. To recover the physical time, add the total number of slots omitted from preceding runs. For instance, a run of length 1,000 with 30 retained slots adds 970 to the indices in every later run. Any selection of at most n starts in the long run can be relabeled into its retained slots. For a run longer than n slots, distribute each task's fractional mode weights uniformly over the n retained slots. Each robot has total expected use at most n in that run, so its load in any retained slot is at most one. Leave shorter runs unchanged. This proves the value comparison without expanding a horizon of up to a trillion slots.

We used no warm start. The observed integrality depends on the instances and objectives. Even with disjoint skill pools for each task, a triangle of conflicts can have an integrality gap. For tasks requiring overlapping skills from the same robot, the assignment equalities may exclude legal teams. Supplement S6 explains both boundaries.

Each proof is a triple. It contains the common price denominator, a list of nonzero `[robot, slot, price numerator]` entries and a list of `[slot, robot list]` assignments in task order. Indices start at zero. For a given start, add the least price-adjusted call cost for each skill to the execution fee. Minimize over starts and sum over tasks. Subtract all the seat prices. This gives a lower bound on the continuous model. The verifier checks feasibility and equality to the recovered schedule's cost with integer arithmetic. Only then does it compare with the archived objective. No archived team, solution or price enters this LP.

To reproduce these checks from the same directory, use Python with SciPy. The supplied compact LP certificates were obtained with SciPy 1.18.1 and the HiGHS solver. An alternative optimal basis may give a fractional solution. The script rejects such a basis and leaves the supplied solutions unchanged.

```sh
out="$(mktemp -d)"
python3 -B recover.py --skills "$repo" > "$out/skills.json"
python3 -B verify.py "$repo" --skills "$out/skills.json"
```

The calculations compare optimal values. They provide no measurements of relative execution time.

