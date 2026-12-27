"""Generate Suite A prices, or use --skills for independent fixed-deadline LP solutions from A through D.
Run with Python 3.10+ and SciPy. Output is written to stdout. No file changes.
The 2-row change is an explicit feasible witness from the paper, checked by verify.py.
"""

import json
from pathlib import Path
from sys import argv
from scipy.optimize import linprog
from scipy.sparse import coo_matrix
from verify import items, options, inspect, demand, skill_value


def fit(groups, slots):
    # For every mode j of task u: z_u - sum_r a_ujr * pi_r <= c_uj.
    # Maximize sum z_u - H1 * sum pi_r. Some environments may return
    # different optimal multipliers. We check integer candidates exactly.
    n = len(groups)
    robots = {}
    row, col, val, b = [], [], [], []
    for u, modes in enumerate(groups):
        for cost, a, rs, _ in modes:
            row.append(len(b))
            col.append(u)
            val.append(1)
            if a == slots[0]:
                for r in rs:
                    row.append(len(b))
                    col.append(robots.setdefault(r, n + len(robots)))
                    val.append(-1)
            b.append(cost)
    A = coo_matrix((val, (row, col)), shape=(len(b), n + len(robots)))
    sol = linprog(
        [-1] * n + [slots.count(slots[0])] * len(robots),
        A_ub=A,
        b_ub=b,
        bounds=[(None, None)] * n + [(0, None)] * len(robots),
        method="highs",
    )
    demand(sol.success, sol.message)
    pr = {r: round(sol.x[idx]) for r, idx in robots.items()}
    return {str(r): int(v) for r, v in sorted(pr.items()) if v}


def reproduce(root):
    result = {}
    for key, x, slots, records in items(root):
        groups = list(options(x, slots))
        profiles = sorted(set(x["robot_skills"]))
        out = {"joint": fit(groups, slots)}
        tf = records["TF-SS"]
        if "fixed_teams" in tf:
            saved, ties = [], []
            for u, modes in enumerate(groups):
                selected = tuple(sorted(profiles[j] for j in tf["fixed_teams"][str(u)]))
                cheapest = min(z[0] for z in modes)
                pool = {t for f, _, _, t in modes if f == cheapest}
                saved.append([z for z in modes if z[3] == selected])
                ties.append([z for z in modes if z[3] in pool])
            out.update(selected=fit(saved, slots), ties=fit(ties, slots))
            if key == "A2-0062":
                out["changes"] = {"28": [1, [20]], "34": [1, [18]]}
        inspect(key, x, slots, records, out)
        result[key] = out
    return result


def continuous(x, slots):
    """Use only raw data in the LP. The verifier checks results independently."""
    from collections import defaultdict
    from math import lcm
    from fractions import Fraction

    n = len(x["requirements"])
    neq = n
    equality = []
    objective = []
    capacity = defaultdict(list)
    modes = []
    for u, req in enumerate(x["requirements"]):
        eligible = [r for r, m in enumerate(x["robot_skills"]) if req & m]
        demand(all((req & x["robot_skills"][r]).bit_count() == 1 for r in eligible), "overlap")
        for h, a in enumerate(slots):
            if not x["availability"][u][a]:
                continue
            j = len(objective)
            objective.append(x["d"][u][a])
            equality.append((u, j, 1))
            eq = {}
            for bit in range(req.bit_length()):
                if req >> bit & 1:
                    eq[1 << bit] = neq
                    equality.append((neq, j, -1))
                    neq += 1
            modes.append((u, h, j, eligible))
            for r in eligible:
                equality.append((eq[req & x["robot_skills"][r]], len(objective), 1))
                capacity[r, h].append(len(objective))
                objective.append(x["c"][u][r][a])
    seats = [key for key, group in capacity.items() if len(group) > 1]
    i, j, v = zip(*equality)
    A = coo_matrix((v, (i, j)), shape=(neq, len(objective)))
    loc = [(z, c) for z, s in enumerate(seats) for c in capacity[s]]
    i, j = zip(*loc)
    B = coo_matrix(([1] * len(i), (i, j)), shape=(len(seats), len(objective)))
    result = linprog(
        objective, A_eq=A, b_eq=[1] * n + [0] * (neq - n), A_ub=B, b_ub=[1] * len(seats), method="highs"
    )
    demand(result.success, result.message)
    price = [Fraction(float(-v)).limit_denominator(100000) for v in result.ineqlin.marginals]
    scale = lcm(*(q.denominator for q in price))
    prices = [[r, h, int(scale * q)] for (r, h), q in zip(seats, price) if q]
    pick = [round(t) for t in result.x]
    demand(all(abs(q - t) < 1e-7 and t in (0, 1) for t, q in zip(pick, result.x)), "fractional LP")
    plan = [None] * n
    for u, h, j, pool in modes:
        if pick[j]:
            demand(plan[u] is None, "two starts")
            plan[u] = [h, [r for z, r in enumerate(pool, j + 1) if pick[z]]]
    proof = [scale, prices, plan]
    skill_value(x, slots, proof)
    return proof


def generate_skills(root):
    return {k: continuous(x, slots) for k, x, slots, _ in items(root, compact=True)}


if __name__ == "__main__":
    if "--skills" in argv:
        (path,) = [v for v in argv[1:] if v != "--skills"]
        print(json.dumps(generate_skills(Path(path)), sort_keys=True, separators=(",", ":")))
        raise SystemExit(0)
    print(json.dumps(reproduce(Path(argv[1])), indent=2))
