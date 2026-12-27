"""Check independent single-task LP certificates against the frozen G inputs.

Python 3.10+. All feasibility and optimality checks use integer arithmetic.
The inputs are immutable. No solver, LP basis or block-pricing code is needed.
"""

from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from functools import reduce, lru_cache
from operator import or_
from itertools import combinations, permutations, product
from pathlib import Path
import argparse
import gzip
import json
import re


MANIFEST = "fa443d507a04efd1503d20c5739b2b19add78ddc78c2aeca717b0fc8ee237e8c"
LEVELS = ("base", "inside", "all")


def check(condition, detail):
    if not condition:
        raise ValueError(detail)


class Data:
    def __init__(self, repo):
        self.folder = Path(repo) / "benchmarks" / "bp_eg"
        contents = (self.folder / "SHA256SUMS").read_bytes()
        check(sha256(contents).hexdigest() == MANIFEST, "Wrong release manifest")
        self.sha = {p: h for h, p in (line.split(None, 1) for line in contents.decode().splitlines())}
        self.ids = sorted(
            m[1]
            for f in self.sha
            if (m := re.fullmatch(r"inputs/((?:G[1-5]|cycles-)[^/]+)\.json\.gz", f))
        )
        check(len(self.ids) == 54, "Missing entries in G")

    def read(self, rel):
        raw = (self.folder / rel).read_bytes()
        check(sha256(raw).hexdigest() == self.sha[rel], rel)
        return json.loads(gzip.decompress(raw) if rel.endswith(".gz") else raw)

    def records(self, name):
        return [self.read(f"results/{name}.{method}.json") for method in ("cg0", "cg1", "cc")]


def groups(graph, vertices):
    """Enumerate maximal cliques of size at least three on the indicated vertices."""

    def visit(partial, candidates, excluded):
        if not candidates and not excluded and len(partial) >= 3:
            yield tuple(sorted(partial))
        while candidates:
            u = min(candidates)
            candidates.remove(u)
            yield from visit(partial + [u], candidates & graph[u], excluded & graph[u])
            excluded.add(u)

    yield from visit([], set(vertices), set())


def supplier_lists(p):
    """For each demand bit list all its suppliers, from the raw physical masks."""
    need, skills = p["requirements"], p["robot_skills"]
    users = [tuple(u for u, req in enumerate(need) if req & skills[r]) for r in range(len(skills))]
    options = []
    for u, req in enumerate(need):
        by_bit = defaultdict(list)
        for r, skill in enumerate(skills):
            bit = skill & req
            if bit:
                check(bit.bit_count() == 1, (u, r, "multi-bit call"))
                by_bit[bit].append(r)
        check(req and sum(by_bit) == req, (u, "coverage"))
        for pool in by_bit.values():
            check(len({users[r] for r in pool}) == 1, (u, "partly shared pool"))
            if len(users[pool[0]]) > 1:
                check(all(skills[r].bit_count() == 1 for r in pool), (u, "shared profile"))
        options.append([by_bit[key] for key in sorted(by_bit)])
    return users, options


class Instance:
    def __init__(self, data, name, parts):
        self.name = name
        raw = data.read(f"inputs/{name}.json.gz")
        self.family = raw["family"]
        p = raw["problem"]
        users, choices = supplier_lists(p)
        self.n = len(choices)
        self.slots = [run["type"] for run in p["runs"] for _ in range(run["length"])]
        self.h = len(self.slots)
        self.parts = [tuple(sorted(block)) for block, _ in parts]
        check(sorted(sum(self.parts, ())) == list(range(self.n)), "partition")
        # A singleton pool used by several tasks induces a conflict on every pair.
        self.adj = [set() for _ in choices]
        self.modes = []
        for u, pools in enumerate(choices):
            for pool in pools:
                if len(pool) == 1:
                    self.adj[u].update(set(users[pool[0]]) - {u})
            for h, a in enumerate(self.slots):
                if not p["availability"][u][a]:
                    continue
                fee = [row[a] for row in p["c"][u]]
                # A task-private bit has no cross-task effect. Use a cheapest robot for it.
                menus = [
                    pool if len(users[pool[0]]) > 1 else [min(pool, key=lambda r: (fee[r], r))]
                    for pool in pools
                ]
                for members in product(*menus):
                    cost = p["d"][u][a] + sum(fee[r] for r in members)
                    check(type(cost) is int, "integer cost expected")
                    shared = tuple(sorted(r for r in members if len(users[r]) > 1))
                    self.modes.append((u, h, cost, shared))
        check(all(u in self.adj[v] for u in range(self.n) for v in self.adj[u]), "asymmetry")
        self.seats = sorted({(h, r) for _, h, _, robots in self.modes for r in robots})
        self.cliques = {
            "base": [],
            "inside": sorted(c for b in self.parts for c in groups(self.adj, b)),
            "all": sorted(groups(self.adj, range(self.n))),
        }

    def matrix(self, kind):
        # Each column has a unit in one equality and in all indicated capacity rows.
        seat = {x: i for i, x in enumerate(self.seats)}
        clique_rows = defaultdict(list)
        nr = len(seat)
        for group in self.cliques[kind]:
            for h in range(self.h):
                for u in group:
                    clique_rows[u, h].append(nr)
                nr += 1
        cols = [
            (u, c, [seat[h, r] for r in robots] + clique_rows[u, h]) for u, h, c, robots in self.modes
        ]
        return nr, cols


def vector(entries, length):
    ans = [0] * length
    for i, v in entries:
        check(
            type(i) is int and 0 <= i < length and type(v) is int and v != 0 and ans[i] == 0,
            "invalid sparse vector",
        )
        ans[i] = v
    return ans


def certify(n, nr, cols, evidence):
    # Dual variables have the LP convention: free on equalities, nonpositive on <=.
    den, x, y, z = evidence
    check(type(den) is int and den > 0, "denominator")
    x = vector(x, len(cols))
    y = vector(y, n)
    z = vector(z, nr)
    check(max(z, default=0) <= 0 and min(x) >= 0, "sign")
    jobs, loads = [0] * n, [0] * nr
    value = 0
    for weight, (u, fee, rows) in zip(x, cols):
        check(y[u] + sum(z[row] for row in rows) <= den * fee, "dual inequality")
        jobs[u] += weight
        value += fee * weight
        for i in rows:
            loads[i] += weight
    check(jobs == [den] * n and max(loads, default=0) <= den, "primal infeasibility")
    check(value == sum(y) + sum(z), "nonzero gap")
    return Fraction(value, den)


def obstruct(instance):
    """Exhibit a full-clique feasible point outside a cyclic block's projection."""
    ring = tuple(range(2, instance.n, 3))
    size = len(ring)
    check(ring in instance.parts and instance.h == 4 and size in (4, 5, 6), "ring")
    labels = [0] * size if size % 2 else [0, 1] + [2] * (size - 2)
    support = {u: tuple(range(4)) for u in range(instance.n)}
    for i, u in enumerate(ring):
        check(ring[(i + 1) % size] in instance.adj[u], "missing conflict")
        a, b = labels[i - 1], labels[i]
        support[u] = (a, b) if a != b else (a, 1 if a == 0 else 3)
    # Pick one physical mode per supported start, with a consistent robot order.
    first = {}
    for i, (u, h, _, _) in enumerate(instance.modes):
        first.setdefault((u, h), i)
    needed = {first[u, h]: 4 // len(s) for u, s in support.items() for h in s}
    nr, cols = instance.matrix("all")
    loads = [0] * nr
    for j, weight in needed.items():
        for row in cols[j][2]:
            loads[row] += weight
    check(max(loads) <= 4, "violates a seat or a clique")
    # Each marked edge-slot has expected use one. Every schedule with positive
    # mass in a decomposition would have to use it exactly once.
    possible = saturated = 0
    for assignment in product(*(support[u] for u in ring)):
        edges = list(zip(assignment, assignment[1:] + assignment[:1]))
        if all(a != b for a, b in edges):
            possible += 1
            if all(t in pair for t, pair in zip(labels, edges)):
                saturated += 1
    check(saturated == 0, "the proposed obstruction failed")
    if size == 5:
        # Different objective on the same feasible sets. Charge a unit only
        # for a cycle task starting after the first two slots.
        plan = (1, 2, 0, 0, 3, 1, 1, 2, 0, 0, 3, 1, 3, 0, 2)
        seats = []
        for u, h in enumerate(plan):
            col = first[u, h]
            seats.extend((r, h) for r in instance.modes[col][3])
        check(len(plan) == instance.n and len(set(seats)) == len(seats), "illustrative schedule")
        check(sum(plan[u] >= 2 for u in ring) == 1, "illustrative cost")
        check(all(h < 2 for u in ring for h in support[u]), "illustrative relaxation")
    return possible


def can_lift(ins, proof):
    """Arrange the specified task modes into d equally likely block schedules.

    A positive test proves the supplied marginals are attainable. A negative
    test alone would not rule out other denominators. Each block has its
    own mixing law. Global rows constrain expected use across the blocks.
    """
    d, weights = proof[:2]
    check(0 < d <= 6, "Unexpected denominator in the supplied lift test")
    copies, seats = defaultdict(list), {}
    for j, w in weights:
        u, h, _, robots = ins.modes[j]
        copies[u].extend([j] * w)
        seats[j] = frozenset((h, r) for r in robots)
    check(all(len(copies[u]) == d for u in range(ins.n)), "mode counts")

    def arrange(block):
        order = sorted(block, key=lambda u: -sum(len(seats[j]) for j in copies[u]))

        def extend(i, used):
            if i == len(order):
                return True
            row = copies[order[i]]
            # Permuting the d schedules leaves the first row fixed without loss.
            trials = sorted(set(permutations(row))) if i else [row]
            for trial in trials:
                if all(a.isdisjoint(seats[j]) for a, j in zip(used, trial)):
                    new = [a | seats[j] for a, j in zip(used, trial)]
                    if extend(i + 1, new):
                        return True
            return False

        return extend(0, [frozenset()] * d)

    return all(arrange(block) for block in ins.parts)


def odd_cycle(ins, proof):
    """An optimal full-clique point excluded by one of the G5W-05 blocks."""
    events = [(7, 3), (11, 3), (24, 3), (24, 0), (16, 0), (16, 1), (7, 1)]
    check(any({u for u, h in events} <= set(block) for block in ins.parts), "common block")
    for (u, h), (v, k) in zip(events, events[1:] + events[:1]):
        check((h == k and v in ins.adj[u]) or (u == v and h != k), "events can coexist")
    d, weights = proof[:2]
    mass = Counter()
    for j, w in weights:
        mass[ins.modes[j][:2]] += w
    check(all(2 * mass[e] == d for e in events), "event probabilities")
    # At most three events can occur in a legal schedule. Check all binary vectors.
    maximum = max(
        sum(x) for x in product((0, 1), repeat=7) if all(x[i] + x[i - 1] <= 1 for i in range(7))
    )
    check(sum(mass[e] for e in events) > maximum * d, "no separation")

    # Also exhibit a liftable optimum. Swap slots within both types, then
    # take the half-sum with the original point. Keep the same dual prices.
    check(ins.slots == ["0", "0", "1", "1"], "within-type permutation")
    index = {m: j for j, m in enumerate(ins.modes)}
    check(len(index) == len(ins.modes), "duplicate mode")
    averaged = Counter()
    for j, w in weights:
        u, h, c, robots = ins.modes[j]
        averaged[j] += w
        averaged[index[u, h ^ 1, c, robots]] += w
    return [2 * d, sorted(averaged.items())] + [[(j, 2 * w) for j, w in prices] for prices in proof[2:]]


def verify(repo, evidence, supplied):
    data = Data(repo)
    check(sorted(evidence) == data.ids, "unexpected set of instances")
    totals = defaultdict(Counter)
    witnesses = {}
    lifted = Counter()
    for name in data.ids:
        logs = data.records(name)
        ins = Instance(data, name, logs[1]["parts"])
        base = Instance(data, name, logs[0]["parts"])
        check(logs[1]["parts"] == logs[2]["parts"], "different level-one blocks")
        check(base.modes == ins.modes, "inconsistent mode order")
        for report in logs[:2]:
            check(not any(row[-1] for row in report["rows"]), "unexpected clique row")
        cross = {
            (h, clique)
            for clique in ins.cliques["all"]
            if not any(set(clique) <= set(b) for b in ins.parts)
            for h in range(ins.h)
        }
        cuts = [(h, tuple(sorted(c))) for _, _, h, cap, c in logs[2]["rows"] if c and cap == 1]
        check(
            set(cuts) == cross and len(cuts) == sum(bool(c) for *_, c in logs[2]["rows"]),
            "cross-block clique rows",
        )
        row = totals[ins.family]
        check(logs[0]["inc"]["plan"] == logs[1]["inc"]["plan"], "different schedules")
        cost = int(logs[0]["inc"]["cost"])
        check(cost == int(logs[1]["inc"]["cost"]), "different costs")
        check(set(evidence[name]) == set(LEVELS), "missing certificate")
        values = []
        for kind, log in zip(LEVELS, logs):
            matrix = ins.matrix(kind)
            val = certify(ins.n, *matrix, evidence[name][kind])
            if kind == "base":
                proof = supplied[name][kind]
                if proof != evidence[name][kind]:
                    check(certify(ins.n, *matrix, proof) == val, "different optima")
                check(can_lift(base, proof), (name, kind, "no equal-weight lift"))
                lifted[kind] += len(base.parts)
            else:
                # The projection claims refer to specific optimal points in
                # bounds.json. Alternative solver bases may choose other points.
                proof = supplied[name][kind]
                if proof != evidence[name][kind]:
                    check(certify(ins.n, *matrix, proof) == val, "different optima")
                if kind == "all" and name == "G5W-05":
                    proof = odd_cycle(ins, proof)
                    check(certify(ins.n, *matrix, proof) == val, "average changed value")
                    print(
                        name,
                        "full-clique optimum",
                        val,
                        "seven events sum to 7/2 > 3. Averaging preserves this optimum.",
                    )
                check(can_lift(ins, proof), (name, kind, "no equal-weight lift"))
                lifted[kind] += len(ins.parts)
            check(
                log["root_lp_exact"] and val == Fraction(int(log["root_num"]), int(log["D"])),
                (name, kind, val, "frozen bound mismatch"),
            )
            row[kind + "_hits"] += int(val == cost)
            values.append(val)
        check(values[0] <= values[1] <= values[2] <= cost, (name, values))
        row["n"] += 1
        row["inside_cliques"] += len(ins.cliques["inside"])
        row["all_cliques"] += len(ins.cliques["all"])
        row["first_gain"] += int(values[0] < values[1])
        row["second_gain"] += int(values[1] < values[2])
        if ins.family == "G1":
            check(
                all(
                    len(b) == 3 and all(u in ins.adj[v] for u, v in combinations(b, 2))
                    for b in ins.parts
                ),
                "G1 triangle",
            )
        if ins.family in ("G4N", "G4W") and name[-2:] in ("01", "03", "04"):
            witnesses[name] = obstruct(ins)
    for key in sorted(totals):
        print(key, dict(totals[key]))
    print("All", dict(sum(totals.values(), Counter())))
    print("Lifted block distributions (after one within-type average):", dict(lifted))
    print("Supports excluded by the block, with counts before saturation:", witnesses)
    print(len(data.ids) * len(LEVELS), "exact optima equal the corresponding root values.")


class Costs:
    """Reduce nominal costs to shift prices when every shared pool has a unit conflict."""

    def __init__(self, data, key):
        raw = data.read(f"inputs/{key}.json.gz")
        p = raw["problem"]
        self.family = raw["family"]
        check(not p.get("disabled") and not p.get("disabled_types"), "calendar exclusions")
        req, masks = p["requirements"], p["robot_skills"]
        relevant = reduce(or_, req)
        suppliers = defaultdict(list)
        for r, mask in enumerate(masks):
            bit = mask & relevant
            check(bit.bit_count() == 1, (key, "overlapping demands"))
            suppliers[bit].append(r)
        self.n = len(req)
        check(reduce(or_, suppliers) == relevant and min(req) > 0, (key, "missing demand"))
        self.pools = {b: tuple(u for u in range(self.n) if b & req[u]) for b in suppliers}
        self.adj = [set() for _ in req]
        units = set()
        shared = defaultdict(list)
        for b, users in self.pools.items():
            if len(users) > 1:
                copies = suppliers[b]
                check(all(masks[r] == b for r in copies), (key, "profile"))
                shared[users].append(b)
                if len(copies) == 1:
                    units.add(users)
                    for u in users:
                        self.adj[u].update(set(users) - {u})
        self.multi = {k: v for k, v in self.pools.items() if len(v) > 1 and len(suppliers[k]) > 1}
        check(all(v in units for v in self.multi.values()), (key, "unpaired pool"))
        self.units = sorted(g for g in units if len(g) > 2)
        self.shared = dict(shared)
        self.width = [
            sum(len({masks[r] for r in a}) > 1 for b, a in suppliers.items() if req[u] & b)
            for u in range(self.n)
        ]
        self.cap = Counter()
        for run in p["runs"]:
            self.cap[run["type"]] += run["length"]
        self.types = sorted(self.cap)
        check(all(all(x[a] for a in self.types) for x in p["availability"]), (key, "availability"))
        self.cost = {
            (u, a): p["d"][u][a]
            + sum(min(p["c"][u][r][a] for r in a0) for b, a0 in suppliers.items() if b & mask)
            for u, mask in enumerate(req)
            for a in self.types
        }
        check(all(type(x) == int for x in self.cost.values()), "cost")
        self.cliques = sorted(groups(self.adj, range(self.n)))
        check(all(any(set(g) <= set(C) for C in self.cliques) for g in self.units), "missing clique")
        self.edges = [(u, v) for u in range(self.n) for v in sorted(self.adj[u]) if u < v]

    def after_deletion(self, ring):
        # Acyclicity in the task-profile incidence graph, including parallel pools.
        for cut in ring:
            if self.width[cut] > 3:
                continue
            comps = [{u} for u in ring if u != cut]
            valid = True
            for users, bits in self.shared.items():
                for _ in bits:
                    touched = [c for c in comps if not c.isdisjoint(users)]
                    if sum(len(c.intersection(users)) for c in touched) != len(touched):
                        valid = False
                        break
                    if len(touched) > 1:
                        comps = [c for c in comps if c not in touched] + [set.union(*touched)]
                if not valid:
                    break
            if valid:
                return cut
        return None

    def holes(self):
        # Start with the least index and keep just one of the two orientations.
        def walk(path):
            u, v = path[0], path[-1]
            for x in sorted(self.adj[v]):
                if x <= u or x in path or not self.adj[x].isdisjoint(path[1:-1]):
                    continue
                if len(path) == 4:
                    if x in self.adj[u] and path[1] < x:
                        yield path + (x,)
                elif len(path) == 1 or x not in self.adj[u]:
                    yield from walk(path + (x,))

        for first in range(self.n):
            yield from walk((first,))


@lru_cache(None)
def ring_columns(multiplicities):
    """All distinct type sequences of a proper coloring of the five-cycle."""
    slots = [i for i, m in enumerate(multiplicities) for _ in range(m)]
    return sorted(
        set(
            tuple(slots[x] for x in z)
            for z in product(range(len(slots)), repeat=5)
            if all(z[i] != z[i - 1] for i in range(5))
        )
    )


def system(s, ring, strength, global_rows=True):
    """One ring block and all singleton blocks, or ordinary odd-cycle cuts."""
    cliques = s.cliques if global_rows else s.units
    rows = [(C, 1) for C in s.edges + cliques]
    if strength == "cut":
        rows.append((ring, 2))
    if strength == "cuts":
        rows.extend((C, 2) for C in ring)
    bound = [q * s.cap[a] for C, q in rows for a in s.types]
    where = defaultdict(list)
    for i, (C, _) in enumerate(rows):
        for u in C:
            for j, a in enumerate(s.types):
                where[u, a].append(i * len(s.types) + j)

    def column(eq, assignment):
        return (eq, sum(s.cost[p] for p in assignment), [r for p in assignment for r in where[p]])

    out = []
    if strength == "block":
        for seq in ring_columns(tuple(s.cap[a] for a in s.types)):
            out.append(column(0, list(zip(ring, [s.types[j] for j in seq]))))
    if strength == "block":
        unit = [u for u in range(s.n) if u not in ring]
    else:
        unit = list(range(s.n))
    for i, u in enumerate(unit, start=int(strength == "block")):
        for a in s.types:
            out.append(column(i, [(u, a)]))
    return s.n - 4 * int(strength == "block"), bound, out


def cycle_models(s, legal, all_rings):
    """Pairs of systems for primal (upper) and dual (lower) certificates.

    One block implies its five-cycle inequalities. An upper bound from
    an actual block distribution and an equal lower bound from the
    single-task model with those inequalities certify both optima.
    """
    for r in legal:
        label = ",".join(map(str, r))
        yield label, system(s, r, "block"), system(s, r, "cut")
    for label, rings in [("admissible", legal), ("all", all_rings)]:
        model = system(s, rings, "cuts")
        yield label, model, model
    if s.family in ("G4N", "G4W") and legal:
        # In G4-03 the compulsory one-copy profiles already enforce all
        # maximal cliques. Switch off even these redundant clique cuts.
        r = (0, 3, 6, 9, 12)
        check(r in legal, "G4 example")
        yield "bare", system(s, r, "block", False), system(s, r, "cut", False)


def bound_pair(upper, lower, proof):
    (dx, x), (dy, y, z) = proof
    n, caps, cols = upper
    check(type(dx) is int and dx > 0 and type(dy) is int and dy > 0, "cycle denominator")
    primal = vector(x, len(cols))
    check(min(primal) >= 0, "negative cycle mass")
    mass = [0] * n
    load = [0] * len(caps)
    value = 0
    for w, (b, c, rows) in zip(primal, cols):
        mass[b] += w
        value += w * c
        for j in rows:
            load[j] += w
    check(mass == [dx] * n and all(a <= dx * b for a, b in zip(load, caps)), "cycle distribution")
    n, caps, cols = lower
    y, z = vector(y, n), vector(z, len(caps))
    check(
        max(z) <= 0 and all(y[b] + sum(z[i] for i in rows) <= dy * c for b, c, rows in cols),
        "cycle lower bound",
    )
    lower_value = sum(y) + sum(a * b for a, b in zip(z, caps))
    check(lower_value * dx == value * dy, "unequal cycle bounds")
    return Fraction(value, dx)


def layered(s):
    """A second computation on G4. Condition on the slots in the first triangle."""
    graph = set(s.edges)
    n = s.n
    closed = (0, n - 3) in graph
    check(n % 3 == 0 and n >= 12 and sum(s.cap.values()) == 4, "layer size")
    expected = {
        (u, v)
        for u, v in combinations(range(n), 2)
        if u // 3 == v // 3 or v - u == 3 or closed and v - u == n - 3
    }
    check(graph == expected, "unexpected edge in layered input")
    # Slots of a given type are interchangeable. Any fixed order is sufficient.
    slots = [a for a in s.types for _ in range(s.cap[a])]
    states = list(permutations(range(4), 3))
    compatible = {x: {y for y in states if all(i != j for i, j in zip(x, y))} for x in states}

    def fee(k, x):
        return sum(s.cost[3 * k + i, slots[h]] for i, h in enumerate(x))

    values = []
    for start in states:
        tab = {start: fee(0, start)}
        for j in range(1, n // 3):
            step = {}
            for x in states:
                before = tab.keys() & compatible[x]
                if before:
                    step[x] = fee(j, x) + min(tab[y] for y in before)
            tab = step
        values.extend(v for x, v in tab.items() if not closed or x in compatible[start])
    return min(values)


def separating_prices(
    s, rings, *,
    pairs="11 02 23 23 11 00 23 03 03 02 03 11 23 02 23",
    schedule=(1, 0, 3, 3, 1, 0, 2, 2, 2, 0, 3, 1, 3, 0, 3),
):
    """An illustrative price change only. Do not alter any benchmark charges."""
    ring = (3, 8, 14, 6, 9)
    check(ring in rings and s.after_deletion(ring) is not None, "cycle eligibility")
    check(s.n == 15 and list(s.cap.values()) == [2, 1, 1], "example calendar")
    free = [(3, 2), (9, 2), (6, 2), (14, 2), (14, 3), (8, 3), (3, 3)]
    for j, (u, t) in enumerate(free):
        v, h = free[j - 1]
        check(u == v or h == t and v in s.adj[u], "event adjacency")
    # Adjacent events are mutually exclusive, so 7/2 is an upper bound on
    # total free mass. In an integer block this total is at most three.
    # groups() lists cliques of size at least three. Check every physical
    # conflict edge separately, including those in no triangle.
    families = (("edge", s.edges, 1), ("clique", s.cliques, 1), ("five-cycle", rings, 2))
    check(len(set(free)) == 7 and {u for u, t in free} == set(ring), "exemptions")
    for assignments, den in ((pairs.split(), 2), (list(map(str, schedule)), 1)):
        check(len(assignments) == s.n, "start vector")
        check(all(len(q) == den and set(q) <= set("0123") for q in assignments), "mass")
        for kind, group, limit in families:
            for row in group:
                for t in "0123":
                    load = sum(assignments[u].count(t) for u in row)
                    check(load <= den * limit, (kind, tuple(row), int(t), load, den))
        hits = sum(assignments[u].count(str(t)) for u, t in free)
        check(hits == (7 * den) // 2, "tight lower bound")
        print("Repriced G5N-00, denominator, cost, edge, clique and five-cycle rows",
              den, Fraction(5 * den - hits, den), *(4 * len(rows) for _, rows, _ in families))


def verify_cycles(repo, evidence):
    """Rebuild every induced five-cycle, without a solver or floating point."""
    data = Data(repo)
    stats = Counter()
    used = set()
    paired = {}
    layer_values = {}
    g4_users = Counter()
    for name in data.ids:
        s = Costs(data, name)
        stats["multi-copy profiles"] += len(s.multi)
        stats["user incidences"] += sum(map(len, s.multi.values()))
        for users, skills in s.shared.items():
            if name.startswith("G4"):
                check(len(users) in (2, 3), (name, users))
                g4_users[len(users)] += len(skills)
            else:
                check(len(users) == 2, (name, users))
        if name.startswith("G4"):
            layer_values[name] = layered(s)
        all_rings = list(s.holes())
        legal = [r for r in all_rings if s.after_deletion(r) is not None]
        check(len(set(map(frozenset, all_rings))) == len(all_rings), "duplicate cycle")
        stats["induced"] += len(all_rings)
        stats["admissible"] += len(legal)
        if legal:
            cap = tuple(sorted(s.cap.values(), reverse=True))
            stats["calendar " + "+".join(map(str, cap))] += len(legal)
            if cap == (2, 2):
                patterns = {x for x in product(range(2), repeat=5) if len(set(x)) == 2}
                check(set(ring_columns(cap)) == patterns, "two types")
        if name == "G5N-00":
            separating_prices(s, all_rings)
        if not all_rings:
            continue
        check(legal and name in evidence, "omitted cycle case")
        used.add(name)
        record = data.read(f"results/{name}.cc.json")
        check(record["root_lp_exact"], "missing clique optimum")
        base = Fraction(int(record["root_num"]), int(record["D"]))
        proofs = evidence[name]
        values = {}
        for label, hi, lo in cycle_models(s, legal, all_rings):
            check(label in proofs, "omitted cycle model")
            values[label] = bound_pair(hi, lo, proofs[label])
        check(values.keys() == proofs.keys(), "extra cycle model")
        changes = {label: v - base for label, v in values.items() if "," in label}
        check(len(changes) == len(legal) and min(changes.values()) >= 0, "cycle comparison")
        best = base + max(changes.values())
        check(base <= best <= values["admissible"] <= values["all"], "cycle ordering")
        if "bare" in values:
            check(values["bare"] == values["0,3,6,9,12"], "G4 bare block")
        if name[2] == "N":
            paired[name[:2] + name[3:]] = (
                dict(changes),
                values["admissible"] - base,
                values["all"] - base,
            )
        else:
            check(
                name[2] == "W"
                and paired[name[:2] + name[3:]]
                == (dict(changes), values["admissible"] - base, values["all"] - base),
                "paired gains",
            )
        positive = sum(v > 0 for v in changes.values())
        stats["strict"] += positive
        stats["instances"] += best > base
        stats["combined admissible above best"] += values["admissible"] > best
        stats["combined all above best"] += values["all"] > best
        print(
            name,
            "induced, admissible, strict:",
            len(all_rings),
            len(legal),
            positive,
            "base, best single, combined admissible, combined all:",
            base,
            best,
            values["admissible"],
            values["all"],
            "one maximizer:",
            min(k for k in changes if base + changes[k] == best),
        )
    check(used == set(evidence), "unexpected cycle cases")
    print("G4 shared profiles by number of users", dict(sorted(g4_users.items())))
    print("G4 optimum costs by layer", layer_values)
    print("Post hoc five-cycle tests", dict(stats), "matched pairs", len(paired))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    parser.add_argument("--certificates", type=Path, default=Path(__file__).with_name("bounds.json"))
    parser.add_argument("--cycles", type=Path, default=Path(__file__).with_name("five.json"))
    args = parser.parse_args()
    supplied = json.loads(Path(__file__).with_name("bounds.json").read_text())
    verify(args.repository, json.loads(args.certificates.read_text()), supplied)
    verify_cycles(args.repository, json.loads(args.cycles.read_text()))
