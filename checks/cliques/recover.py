"""Build alternative single-task primal and dual certificates. Requires SciPy."""

from fractions import Fraction
from math import lcm
import argparse
import json
from pathlib import Path

from scipy.optimize import linprog
from scipy.sparse import coo_matrix

from verify import Data, Instance, LEVELS, certify, check


def generate(n, nr, cols):
    rows, indices, cost = [], [], []
    for j, (u, fee, capacities) in enumerate(cols):
        rows.append(u)
        rows.extend(n + c for c in capacities)
        indices.extend([j] * (1 + len(capacities)))
        cost.append(fee)
    mat = coo_matrix(([1] * len(rows), (rows, indices)), shape=(n + nr, len(cols))).tocsr()
    result = linprog(cost, A_ub=mat[n:], b_ub=[1] * nr, A_eq=mat[:n], b_eq=[1] * n, method="highs-ipm")
    check(result.success, result.message)
    vectors = [
        [Fraction(float(x)).limit_denominator(1000000) for x in values]
        for values in (result.x, result.eqlin.marginals, result.ineqlin.marginals)
    ]
    den = lcm(*(x.denominator for v in vectors for x in v))
    proof = [den] + [[[j, int(x * den)] for j, x in enumerate(v) if x] for v in vectors]
    certify(n, nr, cols, proof)
    return proof


def solve(n, bounds, cols):
    rows, idx, c = [], [], []
    for j, (i, a, e) in enumerate(cols):
        idx.extend([j] * (1 + len(e)))
        rows.extend([i] + [n + r for r in e])
        c.append(a)
    mat = coo_matrix(([1] * len(idx), (rows, idx)), shape=(n + len(bounds), len(c))).tocsr()
    sol = linprog(c, A_eq=mat[:n], b_eq=[1] * n, A_ub=mat[n:], b_ub=bounds, method="highs-ds")
    check(sol.success, sol.message)
    vecs = [
        [Fraction(float(x)).limit_denominator(1000000) for x in v]
        for v in [sol.x, sol.eqlin.marginals, sol.ineqlin.marginals]
    ]
    den = lcm(*(x.denominator for v in vecs for x in v))
    p, y, z = [[int(a * den) for a in arr] for arr in vecs]
    check(max(z) <= 0 and min(p) >= 0, "sign")
    loads = [0] * len(bounds)
    jobs = [0] * n
    val = 0
    for j, (i, a, e) in enumerate(cols):
        check(y[i] + sum(z[r] for r in e) <= den * a, "dual")
        jobs[i] += p[j]
        val += a * p[j]
        for r in e:
            loads[r] += p[j]
    check(jobs == [den] * n and all(x <= den * b for x, b in zip(loads, bounds)), "loads")
    check(val == sum(y) + sum(a * b for a, b in zip(z, bounds)), "gap")
    return Fraction(val, den), [den] + [[[j, v] for j, v in enumerate(vec) if v] for vec in (p, y, z)]


def generate_cycles(data):
    from verify import Costs, cycle_models

    result = {}
    for name in data.ids:
        s = Costs(data, name)
        rings = list(s.holes())
        if not rings:
            continue
        legal = [r for r in rings if s.after_deletion(r) is not None]
        proofs = result[name] = {}
        for label, hi, lo in cycle_models(s, legal, rings):
            a, p = solve(*hi)
            b, q = solve(*lo) if hi is not lo else (a, p)
            check(a == b, "different cycle costs")
            proofs[label] = [p[:2], q[:1] + q[2:]]
    return result


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("repository", type=Path)
    args.add_argument(
        "--cycles", action="store_true", help="recover the separate five-cycle certificates"
    )
    opts = args.parse_args()
    data = Data(opts.repository)
    if opts.cycles:
        print(json.dumps(generate_cycles(data), sort_keys=True, separators=(",", ":")))
        raise SystemExit(0)
    proofs = {}
    for name in data.ids:
        parts = data.read(f"results/{name}.cg1.json")["parts"]
        ins = Instance(data, name, parts)
        proofs[name] = {k: generate(ins.n, *ins.matrix(k)) for k in LEVELS}
    print(json.dumps(proofs, sort_keys=True, separators=(",", ":")))
