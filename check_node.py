"""Reprice the example of seat aggregation after branching in Supplement S1.

G3-04, zero-based CC tree record 125. Enumerate all legal start vectors in
each block. Every shared skill in this instance has just one supplier.
Private choices can be minimized per call. Uses integer arithmetic throughout.
"""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import gzip
from itertools import product
import json
import os
from pathlib import Path

from check_pairs import Suite, require
from check_structure import bits


def example(base):
    suite = Suite(base / "bp_eg")
    raw = json.loads(gzip.decompress(suite.read("inputs/G3-04.json.gz")))
    p = raw["problem"]
    report = json.loads(suite.read("results/G3-04.cc.json"))
    node = report["tree"][125]
    require(node["action"] == "bound" and node["cert"] == 147, "node")
    cert = report["ledger"][node["cert"]]
    D = report["D"]
    parts = [members for members, _ in report["parts"]]
    types = [run["type"] for run in p["runs"] for _ in range(run["length"])]
    require(types == ["0", "0", "1", "1"] and raw["h"] == len(types), "calendar")
    off = set(map(tuple, cert["off"]))
    split = {(r, int(types[h])) for _, r, h in off}
    require((11, 0) in split and (12, 0) not in split, "active rows")
    require(report["rows"][55] == [11, 0, 1, 1, []] and cert["pi"] == [[55, 5 * D]],
            "initial prices")
    need = p["requirements"]
    require(sorted(sum(parts, [])) == list(range(len(need))), "task partition")
    used = 0
    for n in need:
        used |= n
    suppliers = defaultdict(list)
    for r, mask in enumerate(p["robot_skills"]):
        b = mask & used
        require(b.bit_count() == 1, "expected one relevant skill per robot")
        suppliers[b].append(r)
    private = set()
    for skill, rr in suppliers.items():
        if len(rr) > 1:
            require(sum(int(bool(n & skill)) for n in need) == 1, "contested alternatives")
            private.update(rr)
    require(not (private & ({11, 12} | {r for _, r, _ in off})), "nonlocal seat")
    for r, a, h, cap, clique in report["rows"]:
        if r >= 0:
            continue
        for i, u in enumerate(clique):
            for v in clique[i+1:]:
                require(any(len(suppliers[b]) == 1 for b in bits(need[u] & need[v])),
                        "clique lacks compulsory pair conflict")
    choices = {}
    for u, n in enumerate(need):
        for h, a in enumerate(types):
            if p["availability"][u][a]:
                team = tuple(min(suppliers[b], key=lambda r: p["c"][u][r][a]) for b in bits(n))
                price = p["d"][u][a] + sum(p["c"][u][r][a] for r in team)
                choices[u, h] = price, team
    # Check the primal support at the archived prices against actual active rows.
    load, occupancy, mass = Counter(), Counter(), Counter()
    total = 0
    for i, w, calls in cert["lp_basis"]:
        require(w > 0 and len(calls) == len(parts[i]), "block mass")
        mass[i] += w
        seats = set()
        for u, (h, rr) in zip(parts[i], calls):
            a = types[h]
            require((u, h) in choices and
                    sorted(p["robot_skills"][r] & used for r in rr) == sorted(bits(need[u])),
                    "incomplete or redundant team")
            total += w * (p["d"][u][a] + sum(p["c"][u][r][a] for r in rr))
            load[u, h] += w
            for r in rr:
                require((r, h) not in seats and (i, r, h) not in off, "illegal block support")
                seats.add((r, h))
                occupancy[r, h] += w
    require(all(mass[i] == D for i in range(len(parts))) and total == cert["lb"], "active primal")
    for r, a, h, cap, clique in report["rows"]:
        if r < 0:
            value = sum(load[u, h] for u in clique)
        elif (r, a) in split:
            if h < 0:
                continue
            value = occupancy[r, h]
        else:
            if h >= 0:
                continue
            value = sum(occupancy[r, j] for j, t in enumerate(types) if int(t) == a)
        require(value <= D * cap, "active row")
    require(occupancy[12, 0] == 2 * D, "collision")

    def columns(i, members):
        for starts in product(*[[h for h in range(len(types)) if (u, h) in choices]
                                for u in members]):
            seats = set()
            cost = 0
            for u, h in zip(members, starts):
                price, team = choices[u, h]
                if any((i, r, h) in off or (r, h) in seats for r in team):
                    break
                cost += price
                seats.update((r, h) for r in team)
            else:
                yield cost, frozenset(seats), starts

    pool = [list(columns(i, members)) for i, members in enumerate(parts)]
    def minima(extra):
        return [min(c + 5 * ((11, 1) in rr) + extra * ((12, 0) in rr)
                    for c, rr, _ in block) for block in pool]
    old, full = minima(0), minima(1)
    require([D * v for v in old] == cert["min"] and sum(old) - 5 == Fraction(total, D),
            "active optimum")
    require(full[:2] == [v+1 for v in old[:2]] and full[2:] == old[2:], "extra seat price")
    avoid = [min(c + 5 * ((11, 1) in rr) for c, rr, _ in block if (12, 0) not in rr)
             for block in pool[:2]]
    print("Feasible starts per block", list(map(len, pool)))
    print("Block 0 and 1 priced minima", old[:2], "without seat (12,0)", avoid)
    print("Active optimum", sum(old)-5, "global incumbent", node["ub_at_fathom"],
          "full seat lower bound", sum(full)-6)
    # A second certificate, this time for *all* named seat rows and the
    # original cliques. These are candidate dual prices, not target values.
    # A disjoint selection of minimizing columns proves equality independently.
    clique = frozenset((4, 5, 6, 7))
    require([-1, -1, 1, 1, sorted(clique)] in report["rows"], "clique row")
    def price(i, col):
        cost, occupied, slots = col
        return cost + 4 * ((12, 0) in occupied) + 5 * sum(
            u in clique and h == 1 for u, h in zip(parts[i], slots))
    minimum = [min(price(i, col) for col in block) for i, block in enumerate(pool)]
    candidates = {i: [col for col in block if price(i, col) == minimum[i]]
                  for i, block in enumerate(pool)}
    bound = sum(minimum) - (4 + 5)

    def assemble(open_blocks, cost, plan):
        if not open_blocks:
            if cost == bound:
                return plan
            return None
        i = min(open_blocks, key=lambda j: len(open_blocks[j]))
        for charge, seats, starts in open_blocks[i]:
            remaining = {b: [col for col in cols if seats.isdisjoint(col[1])]
                         for b, cols in open_blocks.items() if b != i}
            if all(remaining.values()):
                answer = assemble(remaining, cost + charge, plan | dict(zip(parts[i], starts)))
                if answer is not None:
                    return answer
        return None
    plan = assemble(candidates, 0, {})
    require(plan is not None and len(plan) == len(need), "no attaining tuple")
    for r, a, h, cap, members in report["rows"]:
        if r < 0:
            require(sum(plan[u] == h for u in members) <= cap, "start clique")
    print("Full seat and clique LP: block minima", minimum, "total", sum(minimum),
          "deduction", 9, "attained bound", bound)
    print("Attaining starts in task order", [plan[u] for u in range(len(need))])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", nargs="?", type=Path,
                        default=Path(os.environ.get("ITS_DATA_ROOT", Path(__file__).parent/"benchmarks")))
    example(parser.parse_args().base)
