"""Post hoc exact audit of the frozen G instances. Python 3.10+, NumPy.

All min-sum tables, minimizers and physical witnesses are reconstructed
from the registered inputs. No time or proof flags are changed. The
explicit small-horizon restriction is specific to this diagnostic.
"""
import argparse
import csv
import gzip
import itertools as it
import json
import os
from collections import defaultdict, Counter
from pathlib import Path
import sys

import numpy as np
from check_pairs import Suite, index, require


def private_and_shared(p):
    """Identify disjoint private clauses and forced shared calls from raw masks."""
    need, robots = p["requirements"], p["robot_skills"]
    copies = defaultdict(list)
    local = defaultdict(list)
    for r, mask in enumerate(robots):
        slots = [u for u, demand in enumerate(need) if demand & mask]
        require(slots, "unused robot")
        if len(slots) == 1:
            u = slots[0]
            bit = need[u] & mask
            require(bit.bit_count() == 1, "private robot bundles skills")
            local[u, bit].append(r)
        else:
            require(mask.bit_count() == 1, "shared profile bundles skills")
            copies[mask].append(r)
    chosen = [[] for _ in need]
    shift = 0
    remaining = need.copy()
    for (u, bit), opts in sorted(local.items()):
        require(bit not in copies, "private requirement has a shared supplier")
        fees = []
        for r in opts:
            vals = set(p["c"][u][r].values())
            require(len(vals) == 1, "variable private price")
            fees.append((vals.pop(), r))
        price, robot = min(fees)
        chosen[u].append(robot)
        shift += price
        remaining[u] ^= bit
    require(all(v and v & sum(copies) == v for v in remaining), "uncovered shared skill")
    jobs = {k: tuple(u for u, v in enumerate(remaining) if k & v) for k in copies}
    return chosen, shift, copies, jobs


def match(users, seats, starts, p, types):
    """Minimum injection for each occupied slot of a single profile."""
    groups = defaultdict(list)
    for u, h in zip(users, starts):
        groups[h].append(u)
    value, calls = 0, []
    for h, group in groups.items():
        if len(group) > len(seats):
            return None, ()
        cost, best = min((sum(p["c"][u][r][types[h]] for u, r in zip(group, perm)), perm)
                         for perm in it.permutations(seats, len(group)))
        value += cost
        calls.extend(zip(group, best))
    return value, calls


def eliminate(factors, n, horizon):
    """Greedy minimum fill. Tie-break by current degree, then task index."""
    adj = {u: set() for u in range(n)}
    for scope, _ in factors:
        for u in scope:
            adj[u].update(set(scope) - {u})

    def key(u):
        s = adj[u]
        return sum(j not in adj[i] for i, j in it.combinations(s, 2)), len(s), u

    history = []
    while adj:
        u = min(adj, key=key)
        rest = tuple(sorted(adj.pop(u)))
        active = [(s, t) for s, t in factors if u in s]
        factors = [(s, t) for s, t in factors if u not in s]
        scope = rest + (u,)
        total = np.zeros((horizon,) * len(scope), dtype=np.int64)
        for s, t in active:
            # Every stored scope is sorted. Move the minimization axis last.
            axis = s.index(u)
            axes = tuple(i for i in range(len(s)) if i != axis) + (axis,)
            total += t.transpose(axes).reshape(tuple(horizon if v in s else 1 for v in scope))
        history.append((u, rest, np.argmin(total, axis=-1).astype(np.uint8)))
        factors.append((rest, total.min(axis=-1)))
        del total
        for v in rest:
            adj[v].remove(u)
            adj[v].update(set(rest) - {v})
    starts = [-1] * n
    for u, rest, decision in reversed(history):
        starts[u] = int(decision[tuple(starts[v] for v in rest)])
    return sum(int(t) for s, t in factors), starts, [(u, len(rest)) for u, rest, _ in history]


def solve(x, verify):
    p = x["problem"]
    n = len(p["requirements"])
    h = sum(run["length"] for run in p["runs"])
    require(set(p) == {"runs", "requirements", "robot_skills", "c", "d", "availability"}
            and n == x["n"] and h == x["h"] and 0 < h <= 4, "unexpected instance domain")
    types = [run["type"] for run in p["runs"] for _ in range(run["length"])]
    require(all(set(types) <= set(a) for row in p["c"] for a in row), "missing price")
    chosen, offset, copies, jobs = private_and_shared(p)
    fees = [v for row in p["c"] for d in row for v in d.values()]
    fees.extend(v for d in p["d"] for v in d.values())
    require(all(type(v) is int for v in fees), "noninteger fee")
    bound = max(map(abs, fees)) * (n + sum(map(len, jobs.values())))
    penalty = 2 * bound + 1
    require((n + len(copies)) * penalty + bound < 2**63, "unsafe integer range")
    factors = [((u,), np.array([p["d"][u][a] if p["availability"][u][a] else penalty
                                for a in types], dtype=np.int64)) for u in range(n)]
    for k, users in jobs.items():
        table = np.full((h,) * len(users), penalty, dtype=np.int64)
        for starts in np.ndindex(table.shape):
            value, _ = match(users, copies[k], starts, p, types)
            if value is not None:
                table[starts] = value
        factors.append((users, table))
    cost, starts, order = eliminate(factors, n, h)
    require(cost <= bound, "no feasible schedule")
    for k, users in jobs.items():
        _, calls = match(users, copies[k], [starts[u] for u in users], p, types)
        for u, r in calls:
            chosen[u].append(r)
    plan = [{"task": u, "slot": s, "robots": sorted(chosen[u])} for u, s in enumerate(starts)]
    result = dict(cost=cost + offset, makespan=max(starts) + 1, plan=plan)
    check = verify(p, h, result)
    require(check["valid"], str(check))
    return result, order, offset, sum(map(len, copies.values())), max(map(len, jobs.values()))


def calculate(base, dump=None):
    suite = Suite(base / "bp_eg")
    # Use the archived raw-ID checker on schedules, without importing solver code.
    sys.path.insert(0, str(suite.path / "frozen/python"))
    suite.read("frozen/python/verifier.py")
    from verifier import verify
    methods = index(suite.rows("suite_g_metrics.csv"), "instance", "method")
    bounds = index(suite.rows("certified_bounds.csv"), "instance")
    require(len(bounds) == 54 and len(methods) == 486 and
            all({i for i, j in methods if j == key} == set(bounds) for key in {j for i, j in methods}),
            "incomplete G suite")
    rows, witnesses = [], {}
    for i, record in sorted(bounds.items()):
        x = json.loads(gzip.decompress(suite.read("inputs/" + i + ".json.gz")))
        require(x["name"] == i, "input label")
        result, order, offset, shared, arity = solve(x, verify)
        z = result["cost"]
        L, U = int(record["LB"]), int(record["UB"])
        require(L <= z <= U, "outside pooled interval " + i)
        cc = methods[i, "RF-B&P(1)+CC v2"]
        lc, uc = int(cc["integer_lb"]), int(cc["feasible_ub"])
        require(lc <= z <= uc, "outside CC interval " + i)
        for (j, m), r in methods.items():
            if j == i:
                require(not r["integer_lb"] or int(r["integer_lb"]) <= z, i + m)
                require(not r["feasible_ub"] or z <= int(r["feasible_ub"]), i + m)
        rows.append(dict(instance=i, family=record["family"], tasks=x["n"], H=x["h"],
                         copies=len(x["problem"]["robot_skills"]), shared=shared,
                         arity=arity, width=max(w for u, w in order), offset=offset,
                         pooled_L=L, audit_z=z, pooled_U=U, CC_L=lc, CC_U=uc,
                         CC_dual=z-lc, CC_primal=uc-z))
        witnesses[i] = dict(schedule=result, elimination=order)
    if dump is not None:
        dump.mkdir(parents=True, exist_ok=True)
        with (dump / "projection.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        (dump / "schedules.json").write_text(
            json.dumps(witnesses, sort_keys=True, separators=(",", ":"))+"\n", encoding="utf-8")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", nargs="?", type=Path,
                        default=Path(os.environ.get("ITS_DATA_ROOT", Path(__file__).parent/"benchmarks")))
    parser.add_argument("--dump", type=Path, help="optional directory for regenerated records")
    args = parser.parse_args()
    rows = calculate(args.base, args.dump)
    print("Post hoc. All", len(rows), "raw schedules verified.")
    for f in sorted({r["family"] for r in rows}):
        group = [r for r in rows if r["family"] == f]
        print(f, len(group), "ranges", {k:(min(r[k] for r in group),max(r[k] for r in group))
                                         for k in ("tasks","copies","shared","width","arity")})
    print("CC (bound short, schedule expensive)",
          Counter((r["CC_dual"]>0,r["CC_primal"]>0) for r in rows))
    print("Nonzero pooled gaps (L, z, U)")
    for r in rows:
        if r["pooled_L"] < r["pooled_U"]:
            print(r["instance"], r["pooled_L"], r["audit_z"], r["pooled_U"])
