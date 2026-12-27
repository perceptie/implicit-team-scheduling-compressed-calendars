"""Verify first-shift prices (A) and fixed-deadline skill assignments (A through D).

Run: python3 -B verify.py /path/to/public/repository [--prices prices.json]
All arithmetic after JSON decoding is integral. The verifier enumerates sets
of physical robots for A, checks the compact schedules and never calls an optimizer.
"""

from collections import Counter
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from statistics import median
import argparse
import gzip
import json

DIGEST = "184faa6064754f7aaa632099daa70886fada815638be87347bfcf1b97e647b17"
HERE = Path(__file__).resolve().parent


def demand(ok, *why):
    if not ok:
        raise ValueError(why)


def items(root, compact=False):
    core = root / "benchmarks/core_ae"
    manifest = (core / "SHA256SUMS").read_bytes()
    demand(sha256(manifest).hexdigest() == DIGEST, "Unexpected core release")
    hashes = {row.split(None, 1)[1]: row.split(None, 1)[0] for row in manifest.decode().splitlines()}

    def item(path):
        data = (core / path).read_bytes()
        demand(sha256(data).hexdigest() == hashes[path], path)
        return json.loads(gzip.decompress(data))

    for path in sorted(hashes):
        labels = ("A", "B1-", "B2_cost-", "B3_", "C1-", "C2_e2e-", "D-") if compact else ("A",)
        if path.startswith(tuple("results/inputs/" + x for x in labels)) and path.endswith(".json.gz"):
            x, record = item(path), item(path.replace("/inputs/", "/raw/"))
            spec = record["spec"]
            key = spec["id"]
            demand(path.endswith("/" + key + ".json.gz"), key)
            demand(set(x) == {"runs", "requirements", "robot_skills", "d", "c", "availability"}, key)
            # In B1, n starts cannot require more than n slots of one type.
            # The retained slots are the first n within each run. Index a
            # certificate by the concatenation of these retained prefixes.
            if key.startswith("B1-"):
                runs = x["runs"]
                demand(len({o["type"] for o in runs}) == len(runs), key, "repeated type")
                demand(sum(o["length"] for o in runs) == spec["H"], key, "B1 calendar")
                n = len(x["requirements"])
                slots = [o["type"] for o in runs for _ in range(min(n, o["length"]))]
                yield key, x, slots, record["replies"]
                continue
            demand(spec["H"] > 0 and sum(o["length"] for o in x["runs"]) == spec["H"], key)
            slots = [o["type"] for o in x["runs"] for _ in range(o["length"])]
            demand(slots and len(slots) == spec["H"], key, "calendar")
            first = slots[0]
            if not compact:
                demand(slots.count(first) == x["runs"][0]["length"], key, "first shift")
            yield key, x, slots, record["replies"]


def options(x, slots):
    # One entry per allowed type and physical team. Delete a member to test
    # minimality. In Suite A at most nine robots overlap a single task.
    skills = x["robot_skills"]
    for u, need in enumerate(x["requirements"]):
        eligible = [r for r, m in enumerate(skills) if m & need]
        modes = []
        for subset in range(1, 1 << len(eligible)):
            robots = tuple(r for i, r in enumerate(eligible) if subset & (1 << i))

            def covers(excluded):
                mask = 0
                for r in robots:
                    if r != excluded:
                        mask |= skills[r]
                return mask & need == need

            if not covers(None) or any(covers(r) for r in robots):
                continue
            team = tuple(sorted(skills[r] for r in robots))
            demand(len(set(team)) == len(team), "duplicate profile")
            for a in dict.fromkeys(slots):
                if x["availability"][u][a]:
                    fee = x["d"][u][a] + sum(x["c"][u][r][a] for r in robots)
                    demand(type(fee) is int, u, a, "noninteger fee")
                    modes.append((fee, a, robots, team))
        demand(modes, u, "no legal mode")
        yield modes


def validate(choices, slots, plan):
    demand(sorted(o["task"] for o in plan) == list(range(len(choices))), "incomplete plan")
    cost = 0
    used = set()
    for o in plan:
        u, h = o["task"], o["slot"]
        demand(0 <= h < len(slots) and slots[h] == o["type"], u, h)
        robots = tuple(sorted(o["robots"]))
        fees = [f for f, a, rs, _ in choices[u] if rs == robots and a == slots[h]]
        demand(len(fees) == 1, u, h, robots, "illegal mode")
        for r in robots:
            demand((r, h) not in used, r, h, "collision")
            used.add((r, h))
        cost += fees[0]
    return cost


def lower(group, slots, prices):
    h = slots.count(slots[0])
    return sum(
        min(f + (sum(prices.get(r, 0) for r in rs) if a == slots[0] else 0) for f, a, rs, _ in opts)
        for opts in group
    ) - h * sum(prices.values())


def inspect(key, x, slots, replies, proof):
    skills = x["robot_skills"]
    masks = sorted(set(skills))
    count = Counter(skills)
    joint = list(options(x, slots))
    tied = []
    tied_tasks = 0
    mandatory = Counter()
    for opts in joint:
        m = min(f for f, _, _, _ in opts)
        pool = {t for f, _, _, t in opts if f == m}
        tied_tasks += len(pool) > 1
        # Retain all admissible modes of each cheapest team, including
        # modes that are themselves more expensive at the chosen start.
        tied.append([o for o in opts if o[3] in pool])
        if all(a == slots[0] for _, a, _, _ in opts):
            demand(len(pool) == 1 and len(next(iter(pool))) == 1, key, "ambiguous early task")
            mandatory[next(iter(pool))[0]] += 1
    overload = any(n > count[p] * slots.count(slots[0]) for p, n in mandatory.items())
    sol = replies["RF-ITS"]
    tf = replies["TF-SS"]

    def certify(label, choices, plan):
        values = proof[label]
        prices = {int(r): v for r, v in values.items()}
        demand(
            len(values) == len(prices)
            and all(0 <= r < len(skills) and type(v) is int and v >= 0 for r, v in prices.items()),
            key,
            label,
            "prices",
        )
        lb = lower(choices, slots, prices)
        money = validate(choices, slots, plan)
        demand(lb == money, key, label, lb, money)
        return money

    optimum = certify("joint", joint, sol["plan"])
    demand(optimum == Fraction(sol["cost"]), key, "joint objective")
    result = dict(joint=optimum, overloaded=overload, tied_tasks=tied_tasks,
                  first_length=slots.count(slots[0]))
    # A second task may be forced to use a profile that is optional for u.
    # Count only users eligible in the same shift type as u.
    eligible, optional = [], []
    for modes in joint:
        compulsory = set.intersection(*(set(mode[3]) for mode in modes))
        uses = {(a, p) for f, a, rs, team in modes for p in team}
        eligible.append(uses)
        optional.append({(a, p) for a, p in uses if p not in compulsory})
    for label, collection in [("shared", eligible), ("both_optional", optional)]:
        counts = Counter(pair for uses in collection for pair in uses)
        result[label] = sum(any(counts[x] > 1 for x in row) for row in optional)
    result["has_option"] = sum(map(bool, optional))
    demand(overload == (tf["status"] == "FIXED_TEAMS_INFEASIBLE"), key, "first-shift test")
    if overload:
        demand(set(proof) == {"joint"}, key)
        return result
    demand(tf["status"] == "FEASIBLE", key, "schedule missing")
    selected = []
    for u, opts in enumerate(tied):
        team = tuple(sorted(masks[p] for p in tf["fixed_teams"][str(u)]))
        selected.append([o for o in opts if o[3] == team])
        demand(selected[-1], key, "selected a team outside the individual minimum", u)
    fixed = certify("selected", selected, tf["plan"])
    demand(fixed == Fraction(tf["cost"]), key, "fixed decision")
    revised = [dict(o) for o in tf["plan"]]
    edits = proof.get("changes", {})
    demand(set(edits) <= set(map(str, range(len(joint)))), key, "task outside range")
    for o in revised:
        if str(o["task"]) in edits:
            h, rs = edits[str(o["task"])]
            demand(0 <= h < len(slots), key, "start")
            o.update(slot=h, type=slots[h], robots=rs)
    best = certify("ties", tied, revised)
    demand(optimum <= best <= fixed, key, "set inclusion")
    result.update(selected=fixed, best=best)
    return result


def check(root, prices):
    certs = json.loads(prices.read_text())
    rows = {k: inspect(k, x, s, ans, certs[k]) for k, x, s, ans in items(root)}
    demand(set(rows) == set(certs) and len(rows) == 120, "Release coverage")
    rest = {k: v for k, v in rows.items() if not v["overloaded"]}
    excess = [v["best"] - v["joint"] for v in rest.values() if v["best"] > v["joint"]]
    print("Number of exact bounds:", len(rows) + 2 * len(rest))
    print("Joint optima:", len(rows), "Infeasible choices:", len(rows) - len(rest))
    for h in sorted({v["first_length"] for v in rows.values()}):
        finite = [v for v in rest.values() if v["first_length"] == h]
        infeasible = sum(v["overloaded"] and v["first_length"] == h for v in rows.values())
        higher = sum(v["best"] > v["joint"] for v in finite)
        print("First-shift length, infeasible, dearer, equal:", h, infeasible, higher, len(finite) - higher)
    print("A tasks with options, eligible second user, optional for both in a common shift:",
          *(sum(v[key] for v in rows.values()) for key in ("has_option", "shared", "both_optional")))
    print(
        "Individual profile-team ties:",
        sum(v["tied_tasks"] for v in rows.values()),
        "tasks in",
        sum(v["tied_tasks"] > 0 for v in rows.values()),
        "instances",
    )
    print("A higher cost survives best tie breaking:", len(excess))
    print(
        "Costlier cases with at least one tied task:",
        sum(v["best"] > v["joint"] and v["tied_tasks"] > 0 for v in rest.values()),
    )
    print("Gaps (minimum, median, maximum):", min(excess), median(excess), max(excess))
    print("Joint optimum also attainable by separate selection:", len(rest) - len(excess))
    for k, v in rest.items():
        if v["best"] < v["selected"]:
            print("Lower cost by resolving a tie:", k, v["selected"], v["best"], v["joint"])
    return rows


def demands(x):
    """Demand bits of each task, with a separate supplier pool per bit."""
    ans = []
    for req in x["requirements"]:
        row = {}
        for r, mask in enumerate(x["robot_skills"]):
            bit = mask & req
            if bit:
                demand(bit.bit_count() == 1, "joint contribution")
                row.setdefault(bit, []).append(r)
        demand(sum(row) == req and row, "missing skill")
        ans.append(row)
    return ans


def skill_value(x, slots, evidence):
    """An integral schedule and a matching lower bound using only seat prices."""
    scale, cert, plan = evidence
    demand(type(scale) is int and scale > 0, "skill denominator")
    price = Counter()
    for r, h, v in cert:
        demand(
            all(type(z) is int for z in (r, h, v))
            and (r, h) not in price
            and 0 <= r < len(x["robot_skills"])
            and 0 <= h < len(slots)
            and v > 0,
            "skill price",
        )
        price[r, h] = v
    demand(len(plan) == len(x["requirements"]), "missing skill plan")
    raw = 0
    bound = -sum(price.values())
    used = set()
    size = 0
    for u, pools in enumerate(demands(x)):
        options = []
        for t, a in enumerate(slots):
            if not x["availability"][u][a]:
                continue
            size += 1 + sum(map(len, pools.values()))
            fee = scale * x["d"][u][a]
            options.append(
                fee
                + sum(
                    min(scale * x["c"][u][r][a] + price[r, t] for r in group) for group in pools.values()
                )
            )
        bound += min(options)
        h, team = plan[u]
        demand(type(h) is int and 0 <= h < len(slots) and x["availability"][u][slots[h]], "skill time")
        demand(
            all(type(r) is int for r in team)
            and len(team) == len(pools)
            and all(len(set(team).intersection(g)) == 1 for g in pools.values()),
            "skill coverage",
        )
        a = slots[h]
        raw += x["d"][u][a]
        for r in team:
            demand((r, h) not in used, "skill collision")
            used.add((r, h))
            raw += x["c"][u][r][a]
    demand(scale * raw == bound, "skill dual gap", raw, bound)
    return raw, size


def verify_skills(root, json_file):
    proofs = json.loads(json_file.read_text())
    keys = set()
    sizes = []
    totals = Counter()
    scales = Counter()
    for key, x, slots, records in items(root, compact=True):
        demand(key in proofs, key, "missing skill certificate")
        value, size = skill_value(x, slots, proofs[key])
        method = {"C1": "exact_weighted", "C2_e2e": "adaptive", "D": "base_full"}.get(
            key.split("-")[0], "RF-ITS"
        )
        demand(records[method]["status"] == "OPTIMAL", key, "unexpected comparator")
        demand(value == Fraction(records[method]["cost"]), key, "archived value")
        if key.startswith("B1-"):
            # Lift the indices to the original calendar without expanding a run.
            original = []
            offset = 0
            n = len(x["requirements"])
            for run in x["runs"]:
                keep = min(n, run["length"])
                original.extend(range(offset, offset + keep))
                offset += run["length"]
            demand(len(original) == len(set(original)) == len(slots), key, "calendar injection")
            demand(original[-1] < offset, key, "horizon")
        scales[proofs[key][0]] += 1
        category = "A" if key.startswith("A") else key.split("-")[0]
        totals[category] += 1
        if key.startswith("B3_rank") and len(x["requirements"]) == 162:
            sizes.append(size)
        keys.add(key)
    demand(keys == set(proofs), "wrong compact proof keys")
    print(
        "Skill LP, independently recovered integer schedules",
        dict(totals),
        "denominators",
        dict(scales),
        "top rank variables",
        min(sizes),
        max(sizes),
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("repository", type=Path)
    ap.add_argument("--prices", type=Path, default=HERE / "prices.json")
    ap.add_argument("--skills", type=Path, default=HERE / "skills.json")
    opt = ap.parse_args()
    check(opt.repository, opt.prices)
    verify_skills(opt.repository, opt.skills)
