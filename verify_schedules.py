"""Verify G schedules, proof sources and the two retrospective CC comparisons.

This standard-library check uses skill masks directly. It neither imports nor
runs the elimination algorithm. For open intervals it uses certified G3
lower bounds or transfers narrow-case bounds *after* checking that the
two residual scheduling problems and the claimed shifts agree.
"""
import argparse
from collections import Counter
import csv
from fractions import Fraction
from functools import reduce
import gzip
import json
from operator import or_
import os
from pathlib import Path

from check_pairs import Suite, index, require


def cost(problem, plan, name):
    types = [r["type"] for r in problem["runs"] for _ in range(r["length"])]
    skill = problem["robot_skills"]
    required = problem["requirements"]
    check = plan["plan"]
    require(sorted(e["task"] for e in check) == list(range(len(required))), name)
    require(max(e["slot"] + 1 for e in check) == plan["makespan"], name)
    used, total = set(), 0
    for entry in check:
        u, h, robots = entry["task"], entry["slot"], entry["robots"]
        require(0 <= h < len(types), name)
        a = types[h]
        require(problem["availability"][u][a] and len(robots) == len(set(robots)), name)
        total += problem["d"][u][a]
        for r in robots:
            require(0 <= r < len(skill) and (r, h) not in used, name)
            total += problem["c"][u][r][a]
            used.add((r, h))

        def covers(excl):
            union = reduce(or_, (skill[r] for r in robots if r != excl), 0)
            return (union & required[u]) == required[u]

        require(covers(None) and not any(covers(r) for r in robots), name + " minimality")
    require(total == plan["cost"], name + " total")
    return total, len(used)


def residual(p):
    """Detect dedicated calls on the requirement side, independently of pricing."""
    skills, required = p["robot_skills"], p["requirements"]
    keep = set(range(len(skills)))
    reduced, shift = [], 0
    for u, req in enumerate(required):
        mask = req
        elsewhere = reduce(or_, (v for i, v in enumerate(required) if i != u), 0)
        for j in range(req.bit_length()):
            bit = 1 << j
            if not (req & bit) or elsewhere & bit:
                continue
            group = [r for r, q in enumerate(skills) if q & bit]
            require(group, "no supplier")
            prices = set()
            for r in group:
                require((skills[r] & req) == bit and not (skills[r] & elsewhere), "coupled call")
                require(len(set(p["c"][u][r].values())) == 1, "nonconstant price")
                prices.update(p["c"][u][r].values())
                keep.remove(r)
            mask -= bit
            shift += min(prices)
        reduced.append(mask)
    signature = (reduced, p["runs"], p["d"], p["availability"],
                 [skills[r] for r in sorted(keep)],
                 [[row[r] for r in sorted(keep)] for row in p["c"]])
    return signature, shift


def roots(suite, name, value, stats, family):
    """Compare exact root prices and named schedules before any G branching."""
    answers = {}
    previous = None
    for key in ("cg0", "cg1", "cc"):
        r = json.loads(suite.read(f"results/{name}.{key}.json"))
        ledger, idx = r["ledger"], r["root_cert"]
        require(r["root_lp_exact"] and 0 <= idx < len(ledger) and
                ledger[idx]["lb"] == r["root_num"] and not ledger[0]["pi"], name)
        root = Fraction(r["root_num"], r["D"])
        require(root <= value and r["schedule_verified"], name)
        here = r["integer_optimal"] if key != "cc" else r["tree"][0]["action"] == "bound"
        stats[key, "exact"] += int(root == value)
        stats[key, "closed"] += int(here)
        stats[key, "schedule"] += int(Fraction(r["inc"]["cost"]) == value)
        if key != "cc":
            tight_match = root == value == Fraction(r["inc"]["cost"])
            require(bool(here) == tight_match, name + " proof overlap")
            if tight_match:
                stats[key, "overlap " + family] += 1
        if key == "cg0":
            previous = r["inc"]["plan"]
        if key == "cg1":
            require(previous == r["inc"]["plan"], name + " changed root schedule")
        parts = {tuple(sorted(tasks)): tuple(sorted(cut)) for tasks, cut in r["parts"]}
        cliques = sorted((slot, rhs, tuple(sorted(tasks)))
                         for _, _, slot, rhs, tasks in r["rows"] if tasks)
        answers[key] = parts, cliques, root
    return answers


def block_structure(problem, records, name, counts):
    """Check cuts, nesting, compulsory unit conflicts and the G4 two-task case."""
    copies = Counter(problem["robot_skills"])
    suppliers = {}
    for q in copies:
        mask = q
        while mask:
            bit = mask & -mask
            suppliers.setdefault(bit, set()).add(q)
            mask ^= bit
    eligible, single, width = [], [], []
    for mask in problem["requirements"]:
        edges = set()
        while mask:
            bit = mask & -mask
            edges.add(frozenset(suppliers[bit]))
            mask ^= bit
        minimal = [e for e in edges if not any(f < e for f in edges)]
        eligible.append(set().union(*minimal))
        single.append({q for e in minimal if len(e) == 1 for q in e if copies[q] == 1})
        width.append(sum(len(e) > 1 for e in minimal))

    def forest(users):
        parent = {}
        def find(v):
            while v in parent:
                v = parent[v]
            return v
        for u in users:
            for q in eligible[u]:
                a, b = find(u), find(~q)
                if a == b:
                    return False
                parent[a] = b
        return True

    small = records["cg0"][0]
    large = records["cg1"][0]
    for partition in (small, large, records["cc"][0]):
        require(sorted(u for part in partition for u in part) == list(range(len(eligible))), name)
    require(records["cc"][0].keys() == large.keys(), name + " clique partition")
    for block in small:
        require(forest(block) and any(set(block) <= set(b) for b in large), name + " nesting")
    counts["forest blocks"] += len(small)
    counts["level-one blocks"] += len(large)
    for block, cut in large.items():
        require(len(cut) <= 1 and set(cut) <= set(block) and forest(set(block) - set(cut))
                and all(width[u] <= 3 for u in cut), name + " cut")
        if not forest(block):
            counts["cyclic"] += 1
            if name.startswith("G4"):
                counts["G4 cyclic"] += 1
                if len(block) == 2:
                    require(single[block[0]] & single[block[1]], name + " forced unit")
                    counts["G4 cyclic pairs"] += 1
    for slot, rhs, members in records["cc"][1]:
        require(rhs == 1 and all(single[u] & single[v] for i, u in enumerate(members)
                                 for v in members[i+1:]), name + " clique row")
        counts["clique rows"] += 1


def verify(base, result):
    suite = Suite(base / "bp_eg")
    bounds = index(suite.rows("certified_bounds.csv"), "instance")
    runs = index(suite.rows("suite_g_metrics.csv"), "instance", "method")
    with (result / "projection.csv").open(encoding="utf-8") as f:
        projection = index(csv.DictReader(f), "instance")
    witnesses = json.loads((result / "schedules.json").read_bytes())
    require(set(bounds) == set(projection) == set(witnesses) and len(bounds) == 54,
            "incomplete G design")
    z, residuals, offsets = {}, {}, {}
    checked = 0
    source, outcome, pooled, cc_gaps = Counter(), Counter(), Counter(), Counter()
    require(len(runs) == 9*len(bounds) and all({i for i, j in runs if j == key} == set(bounds)
            for key in {j for i, j in runs}), "incomplete G methods")
    root_results, stats, blocks = {}, Counter(), Counter()
    transfer = set()
    for name, item in sorted(witnesses.items()):
        raw = json.loads(gzip.decompress(suite.read("inputs/" + name + ".json.gz")))
        require(raw["name"] == name, name)
        p, row = raw["problem"], projection[name]
        value, calls = cost(p, item["schedule"], name)
        checked += calls
        z[name] = value
        require(row["family"] == bounds[name]["family"], name + " family")
        root_results[name] = roots(suite, name, value, stats, row["family"])
        block_structure(p, root_results[name], name, blocks)
        require(value == int(row["audit_z"]) and
                len(p["requirements"]) == int(row["tasks"]) == raw["n"] and
                len(p["robot_skills"]) == int(row["copies"]), name)
        lo, hi = (int(bounds[name][f]) for f in ("LB", "UB"))
        require(lo == int(row["pooled_L"]) <= value <= int(row["pooled_U"]) == hi, name)
        pooled[lo < value, value < hi] += 1
        if lo == hi:
            source["closed interval"] += 1
        elif lo == value:
            source["lower bound and reconstructed schedule"] += 1
        else:
            require(name.startswith("G5W"), "no independent lower bound " + name)
            transfer.add(name)
        if name.startswith(("G4", "G5")):
            residuals[name], offsets[name] = residual(p)
            require(offsets[name] == int(row["offset"]), name + " local fees")
        cc = runs[name, "RF-B&P(1)+CC v2"]
        a, b = int(cc["integer_lb"]), int(cc["feasible_ub"])
        require(a == int(row["CC_L"]) <= value <= int(row["CC_U"]) == b, name)
        require((value-a, b-value) == (int(row["CC_dual"]), int(row["CC_primal"])), name)
        cc_gaps[a < value, b > value] += 1
        report = json.loads(suite.read("results/" + name + ".cc.json"))
        root = Fraction(report["root_num"], report["D"])
        require(report["root_lp_exact"] and root == Fraction(cc["root_lb"]) <= value, name)
        act = report["tree"][0]["action"]
        closed = report["integer_optimal"]
        require(act in {"split", "bound"} and closed == (cc["integer_optimal"] == "True")
                and closed == (a == b) and (closed or act == "split"), name + " action")
        step = ("root" if act == "bound" else "later") if closed else "timeout"
        for what, target in (("U", hi), ("z", value)):
            outcome[what, root == target, step] += 1
    pairs = 0
    changed = Counter()
    for narrow in sorted(residuals):
        if narrow[2] != "N":
            continue
        wide = narrow[:2] + "W" + narrow[3:]
        require(residuals[narrow] == residuals[wide], "different residuals " + narrow)
        require(z[narrow] == int(bounds[narrow]["LB"]) == int(bounds[narrow]["UB"]), narrow)
        require(z[wide] == z[narrow] + offsets[wide] - offsets[narrow], wide + " transfer")
        for method in ("cg0", "cg1", "cc"):
            p1, rows1, l1 = root_results[narrow][method]
            p2, rows2, l2 = root_results[wide][method]
            require(p1.keys() == p2.keys() and rows1 == rows2 and
                    l2-l1 == offsets[wide]-offsets[narrow], method + " " + wide)
            changed[method] += int(p1 != p2)
        if wide in transfer:
            transfer.remove(wide)
            source["verified transfer and reconstructed schedule"] += 1
        pairs += 1
    require(not transfer and pairs == 11, "unchecked pair")
    print(f"G: {len(z)} schedules, {checked} physical calls, {pairs} equal residual pairs")
    print("Partitions", dict(blocks))
    print("Root diagnostics (schedule counts for CC include subsequent search)", dict(stats))
    print("Equal blocks, rows and exact price shifts. Pairs changing a cut", dict(changed))
    print("Independent support for each optimum:", dict(source))
    for target in ("U", "z"):
        for eq in (True, False):
            print("CC root", "=" if eq else "<", target, "(root, later, timeout)",
                  tuple(outcome[target, eq, step] for step in ("root", "later", "timeout")))
    print("Gaps (lower bound short, cost high): pooled", dict(pooled), "CC", dict(cc_gaps))


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", nargs="?", type=Path,
                        default=Path(os.environ.get("ITS_DATA_ROOT", root / "benchmarks")))
    parser.add_argument("analysis", nargs="?", type=Path, default=root / "analysis")
    args = parser.parse_args()
    verify(args.base, args.analysis)
