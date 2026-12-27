"""Supplementary contrasts against the frozen release. Python 3.10+.

Usage: python3 -B contrasts.py REPO
Re-evaluate E at archived prices. Reconstruct the fixed-team exchanges in G.
Compare capacity upgrades and policies using the independently checked vectors.
See S6 for scope. No timing or proof status is changed.
"""

from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from statistics import median
import csv
import gzip
import json
import sys


def ensure(condition, *why):
    if not condition:
        raise ValueError(why)


ANALYSIS_HASHES = {
    "analysis/policy_ranges.csv": "7ae79dbd7abca0f50210ed2728f9612dd46972f246332b29728ccfe47509ab05",
    "analysis/policy_witnesses.json": "8461d85937c09c84a10e32f9228d6348f4c391bd3ee16526538303f3a69a9d10",
    "analysis/projection.csv": "c75a1a05d3c3034ab0c1a8c9457a44a5e3e37874301d9addf7c9ad4d918ecba6",
    "analysis/schedules.json": "59241455b92b23e0a40a6ec580cce17975a66964ebbad39d9873ba961d934522",
    "analysis/structure.csv": "da03197f2d66f296bb9061cdf16b3682ab8a3cd854870dc52eeed77f6f46cc12",
    "analysis/targeted.csv": "e355a1807afe611138f9a3b27090264ad6a9cdc650f130a91ee0762fe3c50b08",
}


class Archive:
    def __init__(self, root):
        self.root = Path(root)
        self.hashes = {}
        for folder, sha in (
            ("core_ae", "184faa6064754f7aaa632099daa70886fada815638be87347bfcf1b97e647b17"),
            ("bp_eg", "fa443d507a04efd1503d20c5739b2b19add78ddc78c2aeca717b0fc8ee237e8c"),
            ("robust_r", "c16a2e1a8909fe89de17e2ed9b80e66ee51f3fa053a2dfaa1f16d0688af9db49"),
        ):
            self.index("benchmarks/" + folder + "/", "SHA256SUMS", sha)
        self.index("", "ARTIFACTS.sha256", None)
        for rel, expected in ANALYSIS_HASHES.items():
            ensure(self.hashes.get(rel) == expected, "ARTIFACTS.sha256", rel)

    def index(self, prefix, name, sha):
        raw = (self.root / (prefix + name)).read_bytes()
        if sha is not None:
            ensure(sha256(raw).hexdigest() == sha, prefix, name)
        for line in raw.decode().splitlines():
            digest, rel = line.split(None, 1)
            self.hashes[prefix + rel.removeprefix("./")] = digest

    def read(self, name):
        raw = (self.root / name).read_bytes()
        ensure(sha256(raw).hexdigest() == self.hashes[name], name)
        if name.endswith(".csv"):
            return list(csv.DictReader(raw.decode().splitlines()))
        return json.loads(gzip.decompress(raw) if name.endswith(".gz") else raw)

    def suite(self, name):
        return self.read("benchmarks/" + name)

    def get(self, name):
        return self.suite("bp_eg/" + name)


def teams(target, types):
    """Generate all inclusion-minimal profile teams covering a skill mask."""
    eligible = [m for m in types if m & target]
    ensure(len(eligible) <= 15, "Unexpectedly large menu")
    for size in range(1, min(len(eligible), target.bit_count()) + 1):
        for team in combinations(eligible, size):
            covered = common = 0
            for m in team:
                common |= covered & m
                covered |= m
            if covered & target == target and all(m & target & ~common for m in team):
                yield team


def physical(p, record):
    slots = [str(q["type"]) for q in p["runs"] for _ in range(q["length"])]
    skills = p["robot_skills"]
    plan = sorted(record["plan"], key=lambda z: z["task"])
    ensure(len(plan) == len(p["requirements"]), "incomplete plan")
    seats = set()
    cost = 0
    for u, row in enumerate(plan):
        h, rr = row["slot"], row["robots"]
        ensure(row["task"] == u and 0 <= h < len(slots), "slot")
        t = slots[h]
        ensure(t == row["type"] and p["availability"][u][t], "time window")
        need = p["requirements"][u]
        covered = common = 0
        for r in rr:
            ensure(0 <= r < len(skills) and (h, r) not in seats, u, r, h)
            seats.add((h, r))
            common |= covered & skills[r]
            covered |= skills[r]
        ensure(covered & need == need and all(skills[r] & need & ~common for r in rr), "skills")
        cost += p["d"][u][t] + sum(p["c"][u][r][t] for r in rr)
    ensure(cost == Fraction(record["cost"]), "cost")
    return cost


def individual(p, log):
    """Reprice single tasks without calling a block oracle or reading its minima."""
    lengths = Counter()
    for q in p["runs"]:
        lengths[q["type"]] += q["length"]
    ensure(len(log["ledger"]) == log["iterations"] == 1 and log["rmp_calls"] == 0, "E prices")
    dual = Counter()
    D = log["D"]
    for k, value in log["ledger"][0]["pi"]:
        r, a, h, cap, clique = log["rows"][k]
        ensure(
            not clique
            and h == -1
            and 0 <= r < len(p["robot_skills"])
            and value >= 0
            and cap == lengths[str(a)],
            "capacity row",
        )
        dual[r, str(a)] += value
    return reprice(p, dual, D, lengths)


def reprice(p, dual, D, lengths):
    ensure(type(D) is int and D > 0, "price denominator")
    copies = defaultdict(list)
    for r, mask in enumerate(p["robot_skills"]):
        copies[mask].append(r)
    total = -sum(lengths[a] * v for (r, a), v in dual.items())
    for u, need in enumerate(p["requirements"]):
        menu = list(teams(need, copies))
        total += min(
            D * p["d"][u][a]
            + sum(min(D * p["c"][u][r][a] + dual[r, a] for r in copies[m]) for m in team)
            for a in lengths
            if p["availability"][u][a]
            for team in menu
        )
    return Fraction(total, D)


def suite_b(db):
    """Distinguish submitted schedules, matching the optimum and proving it."""
    rank = Counter()
    ratios = defaultdict(list)
    for i in range(470, 570):
        key = f"B3_{'rank' if i >= 520 else 'copies'}-{i:04d}"
        raw = db.suite(f"core_ae/results/raw/{key}.json.gz")
        p = db.suite(f"core_ae/results/inputs/{key}.json.gz")
        methods = raw["replies"]
        rf = methods["RF-ITS"]
        ensure(rf["status"] == "OPTIMAL", key)
        opt = physical(p, rf)
        if i < 520:
            times = {x["method"]: x["solve_ms"] for x in raw["rows"]}
            et = methods["MILP-ET"]
            ensure(et["status"] == "OPTIMAL" and physical(p, et) == opt, key)
            ratios[raw["spec"]["level"]].append(times["MILP-ET"] / times["RF-ITS"])
        else:
            ti = methods["MILP-TI"]
            rank["TI proofs"] += ti["status"] == "OPTIMAL"
            if ti.get("plan"):
                v = physical(p, ti)
                ensure(v >= opt and (v == opt or ti["status"] != "OPTIMAL"), key)
                rank["TI plans"] += 1
                rank["TI optima"] += v == opt
                if i >= 560:
                    rank["top tier optima"] += v == opt
            if i >= 560:
                rank["top tier timeouts"] += ti["status"] == "TIME_LIMIT"
    print("B3 rank", dict(rank))
    for depth, times in sorted(ratios.items()):
        print(
            "B3 copies, depth, pairs, ET faster, median ET/RF",
            depth,
            len(times),
            sum(x < 1 for x in times),
            round(median(times), 2),
        )


def place(p, report, target):
    """Reconstruct a separate E diagnostic, given its integral task patterns.

    The input includes the assignment of types and teams, but the order,
    slots and copies below are determined afresh from the recorded seed.
    """
    import random

    n = len(p["requirements"])
    h = report["spec"]["H"]
    stream = random.Random(report["spec"]["solver_seed"])
    slots = [z["type"] for z in p["runs"] for _ in range(z["length"])]
    ensure(h == len(slots) and max(Counter(slots).values()) <= n, "E representative slots")
    masks = p["robot_skills"]
    groups = sorted(set(masks))
    copies = [[r for r, x in enumerate(masks) if x == g] for g in groups]
    choices = report["pattern_primal"]
    ensure(
        [u for u, _, _, _ in choices] == list(range(n))
        and all(Fraction(w) == 1 for u, team, a, w in choices),
        "nonintegral diagnostic",
    )
    menu = {u: (team, a) for u, team, a, w in choices}
    prices = report["warm_prices"]
    types = list(dict.fromkeys(slots))
    ensure(len(prices) == len(masks) and all(len(q) == len(types) for q in prices), "price shape")
    dual = Counter({(r, a): v[i] for r, v in enumerate(prices) for i, a in enumerate(types)})
    ensure(all(type(v) is int and v >= 0 for v in dual.values()), "negative prices")
    computed = reprice(p, dual, report["price_scale"], Counter(slots))
    ensure(computed == target == Fraction(report["fd_primal"]), "diagnostic lower bound")
    for attempt in range(1, 21):
        # One draw per task, even for a single positive pattern.
        for _ in menu:
            stream.random()
        order = list(menu)
        stream.shuffle(order)
        order.sort(key=lambda u: -len(menu[u][0]))
        used = Counter()
        result = []
        for u in order:
            team, a = menu[u]
            candidates = []
            for t, b in enumerate(slots):
                if b != a or any(used[t, g] >= len(copies[g]) for g in team):
                    continue
                rr = [sorted(copies[g], key=lambda r: p["c"][u][r][a])[used[t, g]] for g in team]
                fee = p["d"][u][a] + sum(p["c"][u][r][a] for r in rr)
                candidates.append((fee, sum(used[t, g] for g in team), stream.random(), t, rr))
            if not candidates:
                break
            *_, t, rr = min(candidates)
            used.update((t, g) for g in team)
            result.append(dict(task=u, slot=t, type=a, robots=rr))
        else:
            ordered = sorted(result, key=lambda row: row["task"])
            achieved = sum(
                p["d"][z["task"]][z["type"]] + sum(p["c"][z["task"]][r][z["type"]] for r in z["robots"])
                for z in ordered
            )
            ensure(achieved >= target, "impossible lower bound")
            if achieved == target:
                ensure(
                    ordered == report["recovered"]["plan"]
                    and physical(p, report["recovered"]) == target,
                    "physical placement",
                )
                return attempt
    raise ValueError("diagnostic could not reproduce the placement")


def suite_e(db):
    trials = Counter()
    counts = Counter()
    differences = []
    tiers = Counter()
    for i in range(845, 895):
        name = f"E-{i:04d}"
        p = db.get(f"inputs/{name}.json.gz")
        ensure(p == db.suite(f"core_ae/results/inputs/{name}.json.gz"), name)
        log = db.get(f"results/{name}.cg0.json")
        val = individual(p, log)
        diag = db.suite(f"core_ae/h1/diagnostics/a_{name}.json")
        trials[place(p, diag, val)] += 1
        ensure(val == physical(p, log["inc"]) == Fraction(log["root_num"], log["D"]), name)
        raw = db.suite(f"core_ae/results/raw/{name}.json.gz")
        rows = raw["rows"]
        methods = ["RF-LNS", "MS-LS"]
        ensure(
            [r["method"] for r in rows[:2]] == methods
            and rows[0]["budget_seconds"] == rows[1]["budget_seconds"],
            name,
        )
        tiers[rows[0]["budget_seconds"]] += 1
        final = []
        for m in methods:
            rec = raw["replies"][m]
            cost = physical(p, rec)
            ensure(cost >= val, name)
            counts[m + " attained"] += cost == val
            final.append(cost)
        init = [Fraction(raw["replies"][m]["anytime"][0]["cost"]) for m in methods]
        counts["same initial cost"] += init[0] == init[1]
        counts["single-task equality"] += 1
        differences.append(final[1] - final[0])
    pos = [x for x in differences if x > 0]
    print("E diagnostic, trial reaching the optimum", dict(trials))
    print("E", dict(counts), "budgets", dict(tiers))
    print(
        "RF-LNS lower, equal, higher",
        len(pos),
        differences.count(0),
        sum(d < 0 for d in differences),
        "positive differences",
        min(pos),
        median(pos),
        max(pos),
    )


def exchange(p, seed):
    """Use only the planted plan, integer costs and time windows."""
    plan = sorted(seed["plan"], key=lambda x: x["task"])
    modes = [set(t["robots"]) for t in plan]
    starts = [t["slot"] for t in plan]
    types = [str(q["type"]) for q in p["runs"] for _ in range(q["length"])]

    def fee(u, h):
        a = types[h]
        return p["d"][u][a] + sum(p["c"][u][r][a] for r in modes[u])

    def objective():
        return sum(fee(u, h) for u, h in enumerate(starts))

    for _ in range(8):
        was = objective()
        for a, b in combinations(range(len(types)), 2):
            left = {i for i, h in enumerate(starts) if h in (a, b)}
            # Swapping an entire connected component preserves seat capacity.
            # The costs of different components add, so visit order is immaterial.
            while left:
                component = {left.pop()}
                todo = list(component)
                while todo:
                    j = todo.pop()
                    more = {u for u in left if modes[u] & modes[j]}
                    component.update(more)
                    left -= more
                    todo.extend(more)
                alt = {u: a + b - starts[u] for u in component}
                if (
                    all(p["availability"][u][types[h]] for u, h in alt.items())
                    and sum(fee(u, h) - fee(u, starts[u]) for u, h in alt.items()) < 0
                ):
                    for u, h in alt.items():
                        starts[u] = h
        if objective() == was:
            break
    return [(u, h, sorted(modes[u])) for u, h in enumerate(starts)], objective()


def suite_g(db):
    totals = Counter()
    orders = Counter()
    evidence = Counter()
    beyond = []
    instances = db.read("analysis/projection.csv")
    ensure(len(instances) == len({z["instance"] for z in instances}) == 54, "G identifiers")
    for row in instances:
        key = row["instance"]
        best = int(row["audit_z"])
        raw = db.get(f"inputs/{key}.json.gz")
        p = raw["problem"]
        c = physical(p, raw["plant"])
        reconstructed, new = exchange(p, raw["plant"])
        ensure(best <= new <= c, key)
        totals["improved"] += c > new
        totals["optimal initially"] += c == best
        totals["optimal after exchange"] += new == best
        for method in ("cg0", "cg1"):
            report = db.get(f"results/{key}.{method}.json")
            sol = report["inc"]
            rows = sorted((x["task"], x["slot"], sorted(x["robots"])) for x in sol["plan"])
            ensure(physical(p, sol) == new and rows == reconstructed, key, method)
            totals["root matches " + method] += 1
            totals["root proofs " + method] += report["integer_optimal"]
        cc = db.get(f"results/{key}.cc.json")
        ti = db.get(f"wall_verified/{key}.start.json")
        ensure(cc["budget_s"] == ti["budget_s"] == 60 and ti["mipstart_loaded"], key)
        ensure(cc["initial_sha256"] == ti["initial_sha256"] and int(ti["cbc_start_cost"]) == c, key)
        cc_cost = physical(p, cc["inc"])
        ti_cost = physical(p, ti)
        ensure(best <= min(cc_cost, ti_cost) <= max(cc_cost, ti_cost) <= c, key)
        orders["lower" if cc_cost < ti_cost else "higher" if cc_cost > ti_cost else "equal"] += 1
        bp = db.get(f"results/{key}.bp.json")
        bp_cost = physical(p, bp["inc"])
        ensure(bp["initial_sha256"] == cc["initial_sha256"] and best <= bp_cost, key)
        evidence["bp vs cc", "bp cheaper"] += bp_cost < cc_cost
        evidence["bp vs cc", "cc cheaper"] += cc_cost < bp_cost
        evidence["bp vs cc", "same"] += cc_cost == bp_cost
        if cc["integer_optimal"] and not bp["integer_optimal"]:
            evidence["cc new proofs", "bp had optimum" if bp_cost == best else "also cheaper"] += 1
        if bp["integer_optimal"] and not cc["integer_optimal"]:
            evidence["lost proof", key] += 1
        sol = cc["inc"]
        returned = sorted((x["task"], x["slot"], sorted(x["robots"])) for x in sol["plan"])
        if cc_cost < ti_cost:
            evidence["cc lower than start", "already cheaper after exchange"] += new < ti_cost
            evidence["cc lower than start", "same plan as exchange"] += returned == reconstructed
        cmp = min(ti_cost, new)
        evidence[
            "cc vs better of start and exchange",
            "lower" if cc_cost < cmp else "equal" if cc_cost == cmp else "higher",
        ] += 1
        if cc_cost < cmp:
            print("Below both TI+Start and exchange, CC, B&P, CC proof:",
                  key, cc_cost, bp_cost, bool(cc["integer_optimal"]))
        if key in ("G3-05", "G3-04"):
            print(
                key,
                "plant, exchange, BP, CC, TI+Start, optimum",
                c,
                new,
                bp_cost,
                cc_cost,
                ti_cost,
                best,
            )
        cold = db.get(f"wall_verified/{key}.ti.json")
        for label, check in (("ti", cold), ("start", ti)):
            live = db.get(f"wall_results/{key}.{label}.json")
            source = check.get("incumbent_provenance")
            if source is None:
                ensure(not live.get("plan") and not check.get("plan"), key, "missing")
                evidence[label, "no plan"] += 1
            elif source in ("native_export", "input_plant"):
                ensure(live["plan"] == check["plan"], key, "direct export")
                evidence[label, source] += 1
            else:
                ensure(physical(p, check) == int(check["precutoff_best_log_cost"]), key, "late witness")
                if live.get("plan"):
                    ensure(label == "start" and physical(p, live) == c, key, "given plan")
                evidence[label, "cost verified later"] += 1
                evidence[label + " witness source", source] += 1
        for name, method in [("TI+Start", ti), ("TI", cold), ("BP", bp), ("CC", cc)]:
            rec = method.get("inc", method)
            if rec.get("plan"):
                amount = physical(p, rec)
                proved = bool(method.get("integer_optimal", method["status"] == "OPTIMAL"))
                ensure(amount >= best and (not proved or amount == best), key)
                evidence[name, "verified (including later witnesses)"] += 1
                evidence[name, "attained"] += amount == best
                evidence[name, "proved"] += proved

        if key.startswith("G4") and ti["status"] == "OPTIMAL" and ti["wall_s"] > 15:
            beyond.append(key)
        if key.startswith("G4"):
            n = raw["n"]
            layer = {tuple(sorted((j, (j + 3) % n))) for j in range(n if raw["wrap"] else n - 3)}
            layer.update((u, v) for i in range(0, n, 3) for u, v in combinations(range(i, i + 3), 2))
            ensure(layer == set(map(tuple, raw["edges"])), key, "triangular layers")
    print("G", dict(totals))
    for (method, what), n in sorted(evidence.items()):
        print(method, what, n)
    print("G final cost, CC relative to TI+Start", dict(orders))
    print("G4 TI+Start proofs taking over 15 seconds externally", sorted(beyond))


def efficient(rows):
    """Remove dominated bill vectors for minimization, never for enumerating ties."""
    keep = []
    for v in sorted(set(rows)):
        if not any(all(x <= y for x, y in zip(u, v)) for u in keep):
            keep.append(v)
    return keep


def mission(p):
    """Find the nondominated vectors of bills for the M2 instances, from raw skills.

    Only one task can require several profiles. Place that task first in its shift.
    The other calls use one profile and can fill its slots in balanced order.
    A single physical loss persists across the two shifts. An exposure is the
    largest resulting increase in the sum of charges, including both shifts.
    """
    profiles = p["masks"]
    zones = p["design"]["zones"]
    ensure(sorted(sum(zones, [])) == list(range(len(profiles))), "partition")
    lengths = [h for a, h in p["runs"]]
    ensure([a for a, h in p["runs"]] == [0, 1] and min(lengths) > 0, "M2 shifts")
    jobs = [[] for zone in zones]
    multi = set()
    for u, need in enumerate(p["needs"]):
        candidates = [q for q, m in enumerate(profiles) if m & need]
        zones_u = [j for j, z in enumerate(zones) if set(candidates) <= set(z)]
        ensure(len(zones_u) == 1 and candidates, "split task")
        options = []
        for size in range(1, len(candidates) + 1):
            for group in combinations(candidates, size):
                union = overlap = 0
                for q in group:
                    overlap |= union & profiles[q]
                    union |= profiles[q]
                if (union & need) != need or not all(profiles[q] & need & ~overlap for q in group):
                    continue
                if size > 1:
                    multi.add(u)
                for a, ok in enumerate(p["allowed"][u]):
                    if ok:
                        charge = p["d"][u][a] + sum(p["alpha"][u][q][a] for q in group)
                        options.append((a, group, charge))
        ensure(options, "empty menu")
        jobs[zones_u[0]].append(options)
    ensure(len(multi) <= 1, "joint calls")
    # For each zone and load vector keep the cheapest fixed charge.
    width = len(profiles)
    old = [(0,) * (width + 1)]
    for zone, requirements in zip(zones, jobs):
        state = {(0,) * (2 * len(zone)): 0}
        for options in requirements:
            new = {}
            for v, fee in state.items():
                for a, group, charge in options:
                    w = list(v)
                    for q in group:
                        w[2 * zone.index(q) + a] += 1
                    if any(
                        w[2 * zone.index(q) + a] > (len(p["beta"][q]) - 1) * lengths[a] for q in group
                    ):
                        continue
                    z = tuple(w)
                    new[z] = min(new.get(z, fee + charge), fee + charge)
            state = new
        tables = {}

        def profile(q, counts):
            key = q, counts
            if key not in tables:
                rates = p["beta"][q]

                def cost(lost):
                    charge = 0
                    for a, (total, h) in enumerate(zip(counts, lengths)):
                        bill = sorted(c[a] for j, c in enumerate(rates) if j != lost)
                        lo, b = divmod(total, h)
                        ensure(lo + (b > 0) <= len(bill), "too few seats")
                        charge += h * sum(bill[:lo]) + (b * bill[lo] if b else 0)
                    return charge

                base = cost(None)
                tables[key] = base, max(cost(r) for r in range(len(rates))) - base
            return tables[key]

        local = set()
        for counts, fee in state.items():
            increments = []
            for j, q in enumerate(zone):
                charge, delta = profile(q, counts[2 * j : 2 * j + 2])
                fee += charge
                increments.append(delta)
            increments.sort(reverse=True)
            local.add(tuple(fee + sum(increments[:g]) for g in range(width + 1)))
        # Independent zones share only the loss budget (max-plus convolution).
        candidates = efficient(local)
        old = efficient(
            tuple(max(x[j] + y[g - j] for j in range(g + 1)) for g in range(width + 1))
            for x in old
            for y in candidates
        )
    return old


def flow_counts(db):
    widths = Counter()
    paths = defaultdict(Counter)
    for i in range(630, 675):
        key = f"C2_e2e-{i:04d}"
        methods = db.suite(f"core_ae/results/raw/{key}.json.gz")["replies"]
        level = methods["adaptive"]["central_width"]
        widths[level] += 1
        for name, row in methods.items():
            stats = row["stats"]
            ensure(len(row["cut"]) == 1 and row["central_width"] == level, key)
            ensure(sum(row["widths"][u] for u in row["cut"]) == level, key)
            paths[name].update({s: stats[s] for s in ("tier1", "tier2", "tier3", "networks")})
    print("C2 complete inputs by central width", dict(widths))
    for name, counts in paths.items():
        print("C2 local routes and networks", name, dict(counts))


def bills(p, plan, budget, upgrades=None):
    """Reprice fixed starts and teams under persistent losses.

    M1 tests every subset of up to two losses, allowing both in one profile.
    M2 permits a single loss per profile. Choose the worst lost identities
    per profile and convolve their bills under the shared budget.
    """
    slots = [a for a, length in p["runs"] for _ in range(length)]
    ensure(len(plan) == len(p["needs"]), "commitment length")
    m1 = upgrades is not None
    fixed = 0
    loads = Counter()
    for u, (h, team) in enumerate(plan):
        ensure(0 <= h < len(slots) and len(set(team)) == len(team), "start or team", u)
        a = slots[h]
        need = p["needs"][u]
        ensure(p["allowed"][u][a] and need, "unavailable", u)
        fixed += p["d"][u][a]
        union = overlap = 0
        for q in team:
            ensure(0 <= q < len(p["masks"]), "profile")
            mask = p["masks"][q]
            overlap |= union & mask
            union |= mask
            loads[q, h] += 1
            fixed += p["alpha"][u][q][a]
        ensure(union & need == need and all(p["masks"][q] & need & ~overlap for q in team), u)
    totals = [fixed] * (budget + 1)
    for q, rates in enumerate(p["beta"]):
        n = (3 + int(q in upgrades)) if m1 else len(rates)
        ensure(n <= len(rates), "upgrade")
        local = []
        for m in range(1 + (budget if m1 else 1)):
            prices = []
            for failed in combinations(range(n), m):
                charge = 0
                for h, a in enumerate(slots):
                    fees = sorted(rates[j][a] for j in range(n) if j not in failed)
                    ensure(loads[q, h] <= len(fees), "infeasible commitment", q, h)
                    charge += sum(fees[: loads[q, h]])
                prices.append(charge)
            local.append(max(prices))
        totals = [
            max(totals[g - j] + x for j, x in enumerate(local) if j <= g) for g in range(budget + 1)
        ]
    return fixed, totals


def budget_plan(db, p, g):
    name = p["id"]
    row = db.suite(f"robust_r/managerial/results_cpp/{name}__r2__{g}.json")
    ensure(row["id"] == name and row["g"] == g and row["model"] == "r2", "archived plan")
    plan = row["plan"]
    fixed, vector = bills(p, plan, 5)
    ensure((row["nominal"], row["objective"]) == (vector[0], vector[g]), name, g)
    return plan, vector


def sensitivity(db, costs, alternatives):
    tested = (1, 2, 3, 5)
    misses = []
    records = []
    upward = Counter()
    committed = []
    common = Counter()
    for key in sorted({i for i, g in costs}):
        p = db.suite("robust_r/managerial_inputs/" + key + ".json")
        front = mission(p)
        n = len(p["masks"])
        best = [min((v[g], v[0]) for v in front) for g in range(n + 1)]

        def meets(v, g):
            return (v[g], v[0]) == best[g]

        def excess(v):
            return max(v[g] - best[g][0] for g in tested)

        regret = min(map(excess, front))
        for g in range(1, 6):
            upward[g] += any(meets(x, g) and meets(x, g + 1) for x in front)
        if key.endswith("-steep"):
            _, vector = budget_plan(db, p, 5)
            ensure(meets(vector, 5) and excess(vector) >= regret, key, "high-budget plan")
            committed.append((key, excess(vector), regret))
            if key == "M2-05-steep":
                plan, original = budget_plan(db, p, 3)
                ensure(plan[29] == [4, [11]] and meets(original, 3), "example input")
                moved = plan.copy()
                moved[29] = [0, plan[29][1]]
                _, revised = bills(p, moved, 5)
                ensure(excess(revised) == regret, "one-task minimax example")
                for name, v in (("three losses", original), ("five losses", vector), ("move 29", revised)):
                    print(key, name, "nominal, bills at", tested, "regret",
                          v[0], [v[g] for g in tested], excess(v))
        for g in tested:
            r = costs[key, g]
            v = alternatives[key, g]
            ensure(best[g] == (int(r["aware_worst"]), int(r["aware_nominal"])), (key, g, "optimum"))
            # Dominance pruning preserves the existence of a common optimizer.
            if not any(
                meets(x, g) and any(0 < h <= n and meets(x, h) for h in (g - 1, g + 1)) for x in front
            ):
                misses.append((key, g))
            else:
                common[g] += 1
            reserve, all_loss = int(v["reserve_min"]), int(v["all_min"])
            ensure(
                reserve == min(x[g] for x in front if x[0] == best[0][0])
                and all_loss == min(x[g] for x in front if meets(x, n)),
                "tied rule",
            )
            ensure(
                best[0][0] == int(r["naive_nominal"]) and best[n][1] == int(r["allfail_nominal"]),
                "reference nominal",
            )
            if float(r["spread"]) == 5 and g == 5:
                worst, nominal = best[g]
                baseline = min(reserve, all_loss)
                nominal_ties = {
                    c for w, c in [(reserve, best[0][0]), (all_loss, best[n][1])] if w == baseline
                }
                ensure(len(nominal_ties) == 1, "ambiguous nominal for the better reference")
                records.append(
                    (
                        int(r["replicate"]),
                        regret,
                        nominal - best[0][0],
                        int(r["naive_worst_at_gamma"]) - worst,
                        nominal - min(nominal_ties),
                        baseline - worst,
                    )
                )
    records.sort()
    ensure([x[0] for x in records] == list(range(10)), "budget order")
    print(
        "M2 shared lexicographic optimum with a positive adjacent budget",
        sum(common.values()),
        dict(common),
        "exceptions",
        misses,
    )
    print("M2 common optima from g to g+1", dict(upward), "from tested", sum(upward[g] for g in tested))
    print("M2 minimax regret at spread 5 across budgets", tested, [x[1] for x in records])
    print("M2 recorded five-loss regrets", [x for _, x, _ in committed],
          "already minimax", sum(x == y for _, x, y in committed))
    print(
        "Nominal change and worst-cost saving against recorded reserve and better reference",
        [sum(row[j] for row in records) / len(records) for j in range(2, 6)],
    )


def budgets(db):
    summaries = db.suite("robust_r/src/engine/regression.json")
    keys = {(z["id"], z["model"], z["g"]) for z in summaries}
    ids = {i for i, _, _ in keys}
    ensure(len(keys) == len(summaries) and all(z["match"] for z in summaries), "regression")
    ensure(
        keys == {(i, m, g) for i in ids for m in ("r1", "r2", "multi") for g in (0, 1, 2, 3, 5)},
        "model and budget grid",
    )
    fronts = db.suite("robust_r/src/engine/diagnostics.json")["pareto"]
    ensure(all(r["match"] and r["reported_size"] == r["reference_size"] for r in fronts), "fronts")
    print(
        "R task sets, cases, frontier sizes",
        len(ids),
        len(keys),
        dict(Counter(x["reported_size"] for x in fronts)),
    )

    case = db.suite("robust_r/managerial_inputs/M1-01-m4.json")
    ensure(case["runs"] == [[0, 2], [1, 3]], case["runs"])
    tasks = [
        u
        for u, want in enumerate(case["needs"])
        if case["allowed"][u] == [True, False]
        and [i for i, x in enumerate(case["masks"]) if x & want] == [9]
    ]
    ensure(len(tasks) > 2, "insufficient to force an addition")
    curve = db.read("analysis/policy_witnesses.json")["M1-01-m4-multi-2"]["upgrade_curve"]
    print("M1-01 first-shift tasks confined to profile 9:", tasks)
    for k in sorted(curve):
        z = curve[k]
        base, _, loss = z["costs"]
        fixed, priced = bills(case, z["plan"], 2, z["supplemented"])
        ensure(priced == z["costs"] and len(z["supplemented"]) == int(k), "M1 curve")
        print("M1-01 fixed charges, nominal and worst copy charges", fixed, base - fixed, loss - fixed)
        print(
            "Additions, profiles, nominal, worst increase over nominal, total",
            k,
            z["supplemented"],
            base,
            loss - base,
            loss,
        )

        if k in ("1", "2"):
            # An alternative decomposition at the same cost for each budget.
            shifted = list(z["plan"])
            ensure(shifted[22] == [1, [10]], "M1 task 22")
            shifted[22] = [2, [10]]
            new_fixed, new_totals = bills(case, shifted, 2, z["supplemented"])
            ensure(new_totals == priced and new_fixed == fixed - 10, "M1 shifted charges")
            print("M1-01 moved task 22, additions, fixed fees, bills", k, new_fixed, new_totals)

    # These are the public vectors checked by check_policies.py and the
    # budget-specific objectives checked by the physical replay. The stronger
    # comparator may use the cheaper of the two rules separately per mission.
    alternatives = {(r["instance"], int(r["budget"])): r for r in db.read("analysis/policy_ranges.csv")}
    costs = {(r["id"], int(r["gamma"])): r for r in db.suite("robust_r/suite_r_managerial_m2.csv")}
    ensure(len(costs) == 160 and costs.keys() == alternatives.keys(), "M2 joins")
    cells = defaultdict(dict)
    revision = defaultdict(Fraction)
    for k, r in alternatives.items():
        s = costs[k]
        ensure(float(r["spread"]) == float(s["spread"]) and int(r["mission"]) == int(s["replicate"]), k)
        lower = min(int(r["reserve_min"]), int(r["all_min"]))
        optimum = int(s["aware_worst"])
        ensure(0 < optimum <= lower, k)
        # The one-loss tie break changes only the reserve plan.
        revised = int(r["one_loss_rule"]) + int(s["allfail_worst_at_gamma"])
        ensure(int(r["reserve_min"]) <= revised <= int(r["reserve_max"]), k)
        if float(r["spread"]) == 5:
            revision[k[1]] += Fraction(10 * (revised - optimum), revised)
        cells[float(s["spread"]), k[1]][int(r["mission"])] = (lower - optimum, lower)
    sensitivity(db, costs, alternatives)
    print(
        "M2 savings against revised reserve at spread 5 (%)",
        {k: round(float(x), 6) for k, x in sorted(revision.items())},
    )
    print("M2 spread, budget, gains over better reference, mean percent saved")
    for pair, values in sorted(cells.items()):
        ensure(sorted(values) == list(range(10)), pair)
        gains = [values[i][0] for i in range(10)]
        pct = sum(Fraction(10 * g, ref) for g, ref in values.values())
        print(*pair, gains, f"{float(pct):.6f}")


if __name__ == "__main__":
    db = Archive(sys.argv[1])
    suite_b(db)
    suite_e(db)
    flow_counts(db)
    suite_g(db)
    budgets(db)
