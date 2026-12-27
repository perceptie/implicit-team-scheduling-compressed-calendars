# Supplementary checks for *Implicit team scheduling with shared robots on compressed calendars*

These files reproduce the supplementary comparisons in Section 6, Section 7 and Supplement S6. They use the [archived inputs, solver reports and policy vectors](https://github.com/perceptie/implicit-team-scheduling-compressed-calendars/tree/paper-20261227). They do not rerun the timed experiments. The main article and supplement compile independently of this archive.

## Run the checks

Use Python 3.10 or later. Unpack `COR-checks.zip` in an empty directory. Run the following commands **from that directory** with the checkout next to it. If using an existing checkout of the indicated tag, skip the first two commands and set `repo` to its root.

```sh
git clone https://github.com/perceptie/implicit-team-scheduling-compressed-calendars.git ../implicit-team-scheduling-compressed-calendars
git -C ../implicit-team-scheduling-compressed-calendars checkout --detach paper-20261227
repo="../implicit-team-scheduling-compressed-calendars"
shasum -a 256 -c SHA256SUMS
python3 -B first_shift/verify.py "$repo"
python3 -B cliques/verify.py "$repo"
python3 -B contrasts.py "$repo"
```

On Linux, `sha256sum -c SHA256SUMS` is equivalent. The Python checks require only the standard library and verify the release manifests and the hashes of the records they use. To generate alternative candidate certificates, follow the SciPy instructions in the first two subdirectories. Solver versions may select different optima.

## What each check establishes

1. [Team selection](first_shift/README.md) checks 214 price bounds and corresponding schedules. In 73 of 120 cases, the individually cheapest teams overload the first shift. Of the other 47, 27 still cost more than the joint optimum after the best possible tie breaking. Only 15 of those 27 have tied teams. A separate compact assignment LP gives an integer schedule and matching capacity prices for each of 685 fixed-deadline cost inputs in A through D.
2. [Root bounds](cliques/README.md) checks 162 rational primal and dual pairs and constructs distributions of feasible schedules for 2,221 blocks. It tests which points of the ordinary clique relaxations the blocks exclude, including an optimum at the original prices on G5W-05. It then evaluates all 1,198 admissible five-cycle substitutions, checks the corresponding odd-cycle inequalities and independently solves the ten G4 instances layer by layer. A separate change of objective on G5N-00 illustrates why the original-price equalities need not persist.
3. [Additional comparisons](contrasts.py) checks B3 schedules, timing contrasts and C2 transitions, reprices E one task at a time, replays a separate placement procedure and compares the recorded heuristics. It reconstructs both root schedules in G from the supplied starts using only fixed-team exchanges, distinguishes CBC exports from subsequently verified schedules and compares costs. It also reprices the M1 upgrade plans and an alternative placement of task 22 at the same total cost, compares each budget-specific M2 plan with the better of two policies under favorable tie breaking and verifies the one-task change on mission 05.

In the two-policy comparison, each mission and budget uses the smaller of the two minimum policy costs over all tied designs. The output lists the ten cost differences in mission order and then the mean of the ten percentage savings. This script reads the policy ranges and G optima already in the frozen release. To reconstruct those inputs independently, use `check_policies.py` and `check_projection.py` as described in Supplement S7. For M2 the script also uses the skill masks and marginal charges to recompute the nondominated cost vectors, test for a common optimum at neighboring budgets and minimize maximum regret when the budget is unknown. None of these calculations changes an archived bound, time limit or proof count.

