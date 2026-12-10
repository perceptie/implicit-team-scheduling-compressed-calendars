"""MILP-TI, MILP-ET and team-first schedule-second on the OR1/OR3 raw schema."""
import argparse
import json
import math
import tempfile
import time
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

import pulp

from verifier import verify

from cbc_clock import ClockedCBC, CBCDeadline
ROOT = Path(__file__).resolve().parent


class MenuOverflow(Exception):
    pass


def skills(mask):
    while mask:
        low = mask & -mask
        yield low
        mask -= low


def minimal_menus(profiles, need, cap, end=math.inf):
    """Extend on an uncovered skill; a redundant partial member can never regain privacy."""
    seen, menus = set(), []
    stack = [(frozenset(), 0)]
    while stack:
        if time.monotonic() >= end:
            raise TimeoutError("team enumeration exceeded its wall-clock budget")
        selected, covered = stack.pop()
        if selected in seen:
            continue
        seen.add(selected)
        missing = need & ~covered
        if not missing:
            menus.append(tuple(sorted(selected)))
            if len(menus) > cap:
                raise MenuOverflow
            continue
        possible = min(([p for p, row in enumerate(profiles) if row & bit]
                        for bit in skills(missing)), key=len)
        for p in possible:
            child = selected | {p}
            members = [profiles[i] & need for i in child]
            unique, shared = 0, 0
            for row in members:
                shared |= unique & row
                unique |= row
            if all(row & ~shared for row in members):
                stack.append((child, covered | profiles[p]))
    return menus


def calendar(problem, h, cap=None):
    if not 0 <= h <= sum(x["length"] for x in problem["runs"]):
        raise ValueError("invalid deadline")
    used = defaultdict(int)
    out, start = [], 0
    for run in problem["runs"]:
        a = str(run["type"])
        count = max(0, min(h - start, run["length"]))
        if cap is not None:
            count = min(count, cap - used[a])
        out.extend((start + i, a) for i in range(count))
        used[a] += count
        start += run["length"]
    return out


def solve(problem, h, mode="MILP-TI", seconds=60.0, threads=1, menu_cap=5000,
          slot_limit=100000, seed=1, plant=None, log=None, audit=None, start=None):
    start = time.monotonic() if start is None else start
    end = start + seconds
    if mode not in ("MILP-TI", "MILP-TI-Comp", "MILP-ET", "TF-SS"):
        raise ValueError(mode)
    compressed = mode == "MILP-TI-Comp"
    if mode not in ("TF-SS", "MILP-TI-Comp") and h > slot_limit:
        return {"status": "HORIZON_LIMIT", "deadline": h, "slot_limit": slot_limit}
    profiles = sorted(set(problem["robot_skills"]))
    profile_id = {mask: p for p, mask in enumerate(profiles)}
    copies = defaultdict(list)
    for r, mask in enumerate(problem["robot_skills"]):
        if r not in problem.get("disabled", ()):
            copies[profile_id[mask]].append(r)
    n = len(problem["requirements"])
    representatives = calendar(problem, h, n if compressed or mode == "TF-SS" else None)
    all_slots = ([(index, label) for index, (_, label) in enumerate(representatives)]
                 if compressed else representatives)
    variable_count = 0

    def run(tasks, slots, menus=None, fixed=None):
        nonlocal variable_count
        lp = pulp.LpProblem("joint_schedule", pulp.LpMinimize)
        x, y, occupancy, terms = {}, {}, defaultdict(list), []
        q = {}
        witness_vars = {}
        for u in tasks:
            if time.monotonic() >= end:
                return {"status": "TIME_LIMIT"}
            task_slots = []
            need = problem["requirements"][u]
            profiles_u = [p for p, mask in enumerate(profiles) if mask & need and copies[p]]
            if fixed is not None:
                profiles_u = list(fixed[u])
            for s, a in slots:
                if "availability" in problem and not problem["availability"][u].get(a, False):
                    continue
                if time.monotonic() >= end:
                    return {"status": "TIME_LIMIT"}
                slot = x[u, s] = pulp.LpVariable(f"x_{u}_{s}", cat="Binary")
                task_slots.append(slot)
                d = Fraction(problem["d"][u].get(a, 0)) if "d" in problem else Fraction()
                terms.append((d, slot))
                for p in profiles_u:
                    assignments = []
                    for r in copies[p]:
                        if a in problem.get("disabled_types", {}).get(str(r), ()):
                            continue
                        var = y[u, s, r] = pulp.LpVariable(f"y_{u}_{s}_{r}", cat="Binary")
                        assignments.append(var)
                        occupancy[r, s].append(var)
                        terms.append((Fraction(problem["c"][u][r][a]), var))
                    lp.addConstraint(pulp.lpSum(assignments) <= slot)
            lp.addConstraint(pulp.lpSum(task_slots) == 1)
            for p in profiles_u:
                q[p] = pulp.lpSum(y[u, s, r] for s, a in slots for r in copies[p] if (u, s, r) in y)
            if fixed is not None:
                for p in profiles_u:
                    lp.addConstraint(q[p] == 1)
            elif menus is not None:
                team_vars = [pulp.LpVariable(f"menu_{u}_{i}", cat="Binary") for i in range(len(menus[u]))]
                lp.addConstraint(pulp.lpSum(team_vars) == 1)
                for p in profiles_u:
                    lp.addConstraint(q[p] == pulp.lpSum(v for v, team in zip(team_vars, menus[u]) if p in team))
            else:
                witnesses = defaultdict(list)
                for bit in skills(need):
                    suppliers = [p for p in profiles_u if profiles[p] & bit]
                    lp.addConstraint(pulp.lpSum(q[p] for p in suppliers) >= 1)
                    for p in suppliers:
                        w = pulp.LpVariable(f"w_{u}_{p}_{bit.bit_length()}", cat="Binary")
                        lp.addConstraint(w <= q[p])
                        for other in suppliers:
                            if other != p:
                                lp.addConstraint(w + q[other] <= 1)
                        witnesses[p].append(w)
                        witness_vars[u,p,bit] = w
                for p in profiles_u:
                    lp.addConstraint(q[p] <= pulp.lpSum(witnesses[p]))
        for values in occupancy.values():
            lp.addConstraint(pulp.lpSum(values) <= 1)
        scale = math.lcm(*(set(v.denominator for v, _ in terms)))
        integer_fees = [int(f * scale) for f, _ in terms]
        divisor = max(1, math.gcd(*integer_fees))
        coeff = [f // divisor for f in integer_fees]
        if sum(abs(i) for i in coeff) >= 2**49:
            return {"status": "CBC_NUMERIC_RANGE"}
        lp += pulp.lpSum(i * var for i, (_, var) in zip(coeff, terms))
        variable_count += len(lp.variables())
        remaining = end - time.monotonic()
        if remaining <= 0:
            return {"status": "TIME_LIMIT"}
        temp_root = ROOT / "tmp"
        temp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temp_root) as tmp:
            if plant is not None:
                by_task = {call["task"]: call for call in plant["plan"]}
                for (u,s),variable in x.items():
                    variable.setInitialValue(int(s == by_task[u]["slot"]))
                for (u,s,r),variable in y.items():
                    variable.setInitialValue(int(s == by_task[u]["slot"] and r in by_task[u]["robots"]))
                for (u,p,bit),variable in witness_vars.items():
                    chosen = {profile_id[problem["robot_skills"][r]] for r in by_task[u]["robots"]}
                    variable.setInitialValue(int(p in chosen and all(k==p or not(profiles[k]&bit) for k in chosen)))
                assert lp.valid(0) and Fraction(int(pulp.value(lp.objective) or 0)*divisor,scale)==Fraction(plant["cost"])
                audit["start_feasible_in_model"] = True
            solver = ClockedCBC(deadline=end, log=log, audit=audit, seed=seed, warmStart=plant is not None)
            solver.tmpDir = tmp
            try:
                lp.solve(solver)
            except CBCDeadline:
                return {"status":"TIME_LIMIT","cbc_clock_stop":True}
        if lp.status == pulp.LpStatusInfeasible:
            return {"status": "INFEASIBLE", "cost": None, "makespan": None, "plan": []}
        if lp.sol_status not in (pulp.LpSolutionOptimal, pulp.LpSolutionIntegerFeasible):
            return {"status": "TIME_LIMIT" if time.monotonic() >= end else "NO_INCUMBENT"}
        plan = []
        for u in tasks:
            chosen = [(s, a) for s, a in slots if (u, s) in x and x[u, s].value() > .5]
            if len(chosen) != 1:
                raise ArithmeticError("CBC returned a non-integral task assignment")
            s, a = chosen[0]
            robots = [r for r in range(len(problem["robot_skills"])) if (u, s, r) in y and y[u, s, r].value() > .5]
            actual = representatives[s][0] if compressed else s
            plan.append({"task": u, "slot": actual, "type": a, "robots": robots})
        total = sum((f for f, var in terms if var.value() is not None and var.value() > .5), Fraction())
        return {"status": "OPTIMAL" if lp.sol_status == pulp.LpSolutionOptimal else "FEASIBLE",
                "plan": plan, "makespan": max((row["slot"] + 1 for row in plan), default=0), "cost": str(total)}

    menus, fixed = None, None
    if mode == "MILP-ET":
        try:
            available = [mask if copies[p] else 0 for p, mask in enumerate(profiles)]
            menus = [minimal_menus(available, need, menu_cap, end) for need in problem["requirements"]]
        except TimeoutError:
            return {"status": "TIME_LIMIT"}
        except MenuOverflow:
            return {"status": "MENU_OVERFLOW", "menu_cap": menu_cap}
    if mode == "TF-SS":
        fixed = {}
        for u in range(n):
            first = run([u], calendar(problem, h, 1))
            if first["status"] != "OPTIMAL":
                return first if first["status"] != "FEASIBLE" else {"status": "TIME_LIMIT"}
            fixed[u] = sorted(profile_id[problem["robot_skills"][r]] for r in first["plan"][0]["robots"])
    result = run(range(n), all_slots, menus, fixed)
    if compressed:
        result["representatives"] = representatives
    if result["status"] in ("FEASIBLE", "OPTIMAL"):
        check = verify(problem, h, result)
        if not check["valid"]:
            raise ArithmeticError(check)
        if fixed is not None:
            result["fixed_teams"] = fixed
            result["status"] = "FEASIBLE"
    elif fixed is not None and result["status"] == "INFEASIBLE":
        result["status"] = "FIXED_TEAMS_INFEASIBLE"
    result.update(elapsed_seconds=time.monotonic() - start, variables=variable_count)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("problem", type=Path)
    parser.add_argument("--mode", choices=["MILP-TI", "MILP-TI-Comp", "MILP-ET", "TF-SS"], default="MILP-TI")
    parser.add_argument("--deadline", required=True, type=int)
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--threads", type=int, default=1)
    args = parser.parse_args()
    print(json.dumps(solve(json.loads(args.problem.read_text()), args.deadline, args.mode,
                           seconds=args.seconds, threads=args.threads)))

