"""Check an attained schedule directly against raw physical IDs and calendar runs."""
import argparse
import json
from fractions import Fraction
from pathlib import Path


def amount(x):
    if isinstance(x, dict):
        return Fraction(x["numerator"], x["denominator"])
    if type(x) not in (str, int, Fraction):
        raise ValueError("fee must have an exact rational encoding")
    return Fraction(x)


def verify(problem, deadline, result):
    errors = []
    try:
        if type(deadline) is not int or not 0 <= deadline <= sum(r["length"] for r in problem["runs"]):
            raise ValueError("deadline outside calendar")
        requirements = problem["requirements"]
        profiles = problem["robot_skills"]
        n = len(requirements)
        seen, seats = set(), set()
        cost, makespan = Fraction(), 0
        for entry in result["plan"]:
            u, slot, robots = entry["task"], entry["slot"], entry["robots"]
            if type(u) is not int or not 0 <= u < n or u in seen:
                raise ValueError("invalid or duplicate task")
            seen.add(u)
            if type(slot) is not int or not 0 <= slot < deadline:
                raise ValueError(f"task {u} has an invalid integer slot")
            start = 0
            for run in problem["runs"]:
                start += run["length"]
                if slot < start:
                    label = str(run["type"])
                    break
            if entry.get("type", label) != label:
                raise ValueError(f"task {u} has wrong calendar label")
            if "availability" in problem and not problem["availability"][u].get(label, False):
                raise ValueError(f"task {u} unavailable")
            if any(type(r) is not int or not 0 <= r < len(profiles) for r in robots):
                raise ValueError(f"task {u} has invalid robot")
            if any(r in problem.get("disabled", ()) or label in problem.get("disabled_types", {}).get(str(r), ()) for r in robots):
                raise ValueError("failed copy used")
            if len(set(profiles[r] for r in robots)) != len(robots):
                raise ValueError(f"task {u} repeats a profile")
            if any((r, slot) in seats for r in robots):
                raise ValueError(f"task {u} reuses an occupied copy")
            seats.update((r, slot) for r in robots)
            prefix = [0]
            for r in robots:
                prefix.append(prefix[-1] | profiles[r])
            need = requirements[u]
            if prefix[-1] & need != need:
                raise ValueError(f"task {u} uncovered")
            suffix = 0
            for k in range(len(robots) - 1, -1, -1):
                if (prefix[k] | suffix) & need == need:
                    raise ValueError(f"redundant robot {robots[k]} on task {u}")
                suffix |= profiles[robots[k]]
            cost += amount(problem["d"][u].get(label, 0)) if "d" in problem else 0
            cost += sum(amount(problem["c"][u][r][label]) for r in robots)
            makespan = max(makespan, slot + 1)
        if seen != set(range(n)):
            raise ValueError("missing task")
        if cost != amount(result["cost"]):
            raise ValueError(f"cost mismatch, raw cost {cost}")
        if type(result["makespan"]) is not int or makespan != result["makespan"]:
            raise ValueError(f"makespan mismatch, raw makespan {makespan}")
    except (KeyError, ValueError, TypeError, IndexError, ZeroDivisionError) as exc:
        errors.append(str(exc))
    return {"valid": not errors, "errors": errors}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("problem", type=Path)
    p.add_argument("deadline", type=int)
    p.add_argument("schedule", type=Path)
    a = p.parse_args()
    report = verify(json.loads(a.problem.read_text()), a.deadline, json.loads(a.schedule.read_text()))
    print(json.dumps(report))
    raise SystemExit(int(not report["valid"]))

