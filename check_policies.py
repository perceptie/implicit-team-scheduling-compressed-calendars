"""Untimed finite enumeration for the four-zone experiments.

Reconstruct the registered M1 and M2 objective tuples with integer arithmetic.
Compute minimum selective upgrades and pointwise cost ranges over design ties
post hoc. This enumerator exploits the single joint call and the two shifts of
these inputs. It does not call the benchmark scheduling solver.
"""
import argparse
from collections import Counter, defaultdict
import csv
from functools import lru_cache, reduce
from itertools import combinations, product
import json
from operator import or_
import os
from pathlib import Path

from check_pairs import Suite, bills, index, require


def menus(p):
    """Generate all legal (type, team, fixed fee) options from raw skills."""
    zones = p["design"]["zones"]
    require(sorted(sum(zones, [])) == list(range(len(p["masks"]))), "zone partition")
    where = {q: i for i, zone in enumerate(zones) for q in zone}
    assignments = [dict() for _ in zones]
    joint = set()
    for u, need in enumerate(p["needs"]):
        eligible = [q for q, mask in enumerate(p["masks"]) if mask & need]
        location = {where[q] for q in eligible}
        require(len(location) == 1, "cross-zone skill")
        options = []
        for r in range(1, len(eligible) + 1):
            for team in combinations(eligible, r):
                def covers(members):
                    return need & reduce(or_, (p["masks"][q] for q in members), 0) == need
                if not covers(team) or any(covers(set(team) - {q}) for q in team):
                    continue
                if r > 1:
                    joint.add(u)
                for a, ok in enumerate(p["allowed"][u]):
                    if ok:
                        fee = p["d"][u][a] + sum(p["alpha"][u][q][a] for q in team)
                        options.append((a, team, fee))
        require(bool(options), p["id"])
        assignments[location.pop()][u] = options
    require(len(joint) == 1, "expected a single possible joint service")
    return assignments


def patterns(p):
    """Distinct local call counts with their cheapest supporting assignments."""
    require([a for a, _ in p["runs"]] == [0, 1], "shift order")
    for q, rates in enumerate(p["beta"]):
        for column in zip(*rates):
            require(len(set(column)) == len(rates), "strict marginal costs required")
            if len(rates) >= 4:
                require(column[3] > max(column[:3]), "reserve order")
    out = []
    for region, jobs in zip(p["design"]["zones"], menus(p)):
        least = {}
        for choice in product(*jobs.values()):
            counts = Counter((q, a) for a, team, fee in choice for q in team)
            totals = tuple((q, counts[q, 0], counts[q, 1]) for q in region)
            fixed = sum(o[2] for o in choice)
            if totals not in least or fixed < least[totals][0]:
                least[totals] = (fixed, tuple((u, a, t) for u, (a, t, _) in zip(jobs, choice)))
        out.append(least)
    return out


def calendar(p, chosen):
    """Place the joint service first. Assign each remaining call to a least-loaded slot."""
    shifts, slots = [], defaultdict(list)
    for a, length in p["runs"]:
        for _ in range(length):
            slots[a].append(len(shifts))
            shifts.append(a)
    use = Counter()
    plan = [None] * len(p["needs"])
    for u, a, team in sorted(chosen, key=lambda x: (-len(x[2]), x[0])):
        h = min(slots[a], key=lambda t: sum(use[q, t] for q in team))
        for q in team:
            use[q, h] += 1
        plan[u] = [h, list(team)]
    require(all(plan), "unassigned service")
    return plan


def join(left, right):
    """Separate budgets combine by max-plus convolution, including budget zero."""
    require(len(left) == len(right), "budget dimension")
    return tuple(max(left[k] + right[j-k] for k in range(j+1)) for j in range(len(left)))


@lru_cache(maxsize=20000)
def wear(rates, loads, cap, budget):
    """Enumerate persistent physical losses. Never permute IDs between shifts."""
    m = len(rates)
    rank = [tuple(sorted(range(m), key=lambda i: rates[i][a])) for a in range(2)]
    out = []
    for j in range(min(cap, budget) + 1):
        worst = -1
        for lost in combinations(range(m), j):
            cost = 0
            for a in range(2):
                kept = [rates[i][a] for i in rank[a] if i not in lost]
                cost += sum(sum(kept[:q]) for q in loads[a])
            worst = max(worst, cost)
        out.append(worst)
    return tuple(out + [out[-1]] * (budget + 1 - len(out)))


def profile(rates, sizes, calls, cap, budget):
    limit = min(cap, budget)
    loads = []
    for count, h in zip(calls, sizes):
        base, extra = divmod(count, h)
        loads.append((base+1,) * extra + (base,) * (h-extra))
    peak = max(map(max, loads))
    if peak > len(rates) - limit:
        return None
    return wear(tuple(map(tuple, rates)), tuple(loads), cap, budget), peak + limit


def local(p, patterns_by_zone, cap, budget, target=False):
    """For each cost vector keep a support of minimum upgrade cardinality."""
    sizes = [length for _, length in p["runs"]]
    rates = p["beta"]
    out = []
    cache = {}
    for table in patterns_by_zone:
        zone = {}
        for counts, (fixed, assignment) in table.items():
            v = (fixed,) * (budget+1)
            add = []
            for q, a, b in counts:
                if (q, a, b) not in cache:
                    cache[q, a, b] = profile(rates[q], sizes, (a, b), cap, budget)
                value = cache[q, a, b]
                if value is None:
                    break
                vector, depth = value
                v = join(v, vector)
                if target and depth > 3:
                    add.append(q)
            else:
                key = v, len(add)
                zone.setdefault(key, (tuple(add), assignment))
        out.append(zone)
    return out


def frontier(support):
    """Pareto pruning for minimization only. Never use this to enumerate ties."""
    result = {}
    for (v, k), witness in sorted(support.items()):
        if any(k >= h and all(a >= b for a, b in zip(v, w)) for w, h in result):
            continue
        result[v, k] = witness
    return result


def combine(zones, budget, prune):
    result = {((0,) * (budget + 1), 0): ((), ())}
    for z in zones:
        nxt = {}
        if prune:
            z = frontier(z)
        for ((x, k), (left, a)), ((y, h), (right, b)) in product(result.items(), z.items()):
            nxt.setdefault((join(x, y), k+h), (left+right, a+b))
        result = frontier(nxt) if prune else nxt
    return result


def record(suite, p, model, g):
    return json.loads(suite.read(f"managerial/results_cpp/{p['id']}__{model}__{g}.json"))


def check_opt(suite, p, model, g, profiles):
    row = record(suite, p, model, g)
    if not profiles:
        require(row["status"] == "infeasible", (p["id"], model, g))
        return 0
    values = min((v[g], v[0]) for v, _ in profiles)
    require(row["status"] == "optimal" and (row["objective"], row["nominal"]) == values,
            (p["id"], model, g, values))
    return 1


def inspect_plan(p, plan, extra, cap, g):
    """Reprice an actual selective-upgrade commitment slot by slot."""
    require(len(plan) == len(p["needs"]), "one start per task")
    shift = [a for a, n in p["runs"] for _ in range(n)]
    use = Counter()
    fixed = 0
    for u, (h, team) in enumerate(plan):
        require(0 <= h < len(shift) and all(0 <= q < len(p["beta"]) for q in team), "appointment")
        a, need = shift[h], p["needs"][u]
        require(p["allowed"][u][a] and len(set(team)) == len(team), p["id"])
        fixed += p["d"][u][a]
        for q in team:
            others = reduce(or_, (p["masks"][r] for r in team if q != r), 0)
            require(need & ~others & p["masks"][q], "redundant call")
            fixed += p["alpha"][u][q][a]
            use[q, h] += 1
        require(need & ~reduce(or_, (p["masks"][q] for q in team), 0) == 0, "unserved skill")
    v = (fixed,) * (g+1)
    for q, group in enumerate(p["beta"]):
        ids = range(3 + int(q in extra))
        costs = []
        for k in range(min(g, cap) + 1):
            choices = []
            for removed in combinations(ids, k):
                price = 0
                for h, a in enumerate(shift):
                    available = sorted(group[i][a] for i in ids if i not in removed)
                    require(use[q, h] <= len(available), "insufficient survivors")
                    price += sum(available[:use[q, h]])
                choices.append(price)
            costs.append(max(choices))
        v = join(v, tuple(costs + [costs[-1]] * (g+1-len(costs))))
    return v


def targets(suite, p, ps, model, cap, g, support):
    old = json.loads(suite.read("managerial_inputs/" + p["id"][:-1] + "3.json"))
    for key in ("masks", "needs", "allowed", "d", "alpha", "runs"):
        require(old[key] == p[key], key)
    require(old["beta"] == [group[:3] for group in p["beta"]], "price prefix")
    first = min(support, key=lambda vk: (vk[1], vk[0][g], vk[0][0]))
    best = min(support, key=lambda vk: (vk[0][g], vk[0][0], vk[1]))
    primary = min(support, key=lambda vk: (vk[0][g], vk[1], vk[0][0]))
    prior = record(suite, old, model, g)
    out = dict(instance=p["id"], model=model, budget=g, depth3=prior.get("objective", ""),
               depth4=best[0][g], depth4_nominal=best[0][0])
    require((first[1] == 0) == (prior["status"] == "optimal"), "depth three")
    witnesses = {}
    for label, key in (("feasible", first), ("worst", primary), ("both", best)):
        extra, choice = support[key]
        plan = calendar(p, choice)
        actual = inspect_plan(p, plan, extra, cap, g)
        require(actual == key[0] and len(extra) == key[1], (p["id"], actual, key))
        out[label] = len(extra)
        out[label + "_profiles"] = " ".join(map(str, sorted(extra)))
        witnesses[label] = dict(supplemented=sorted(extra), costs=actual, plan=plan)
    if prior["status"] == "optimal":
        original = inspect_plan(p, prior["plan"], [], cap, g)
        require(original[g] == prior["objective"] and original[0] == prior["nominal"], old["id"])
        require(original == inspect_plan(p, prior["plan"], range(len(p["beta"])), cap, g),
                "old appointments changed value after adding dearer robots")
    # A solution using fewer extra robots can be padded without changing its cost:
    # the fourth copy always costs more and three copies already cover its losses.
    curve = {}
    for limit in range(first[1], best[1]+1):
        key = min((item for item in support if item[1] <= limit),
                  key=lambda vk: (vk[0][g], vk[0][0], vk[1]))
        extra, choice = support[key]
        plan = calendar(p, choice)
        full = list(extra) + [q for q in range(len(p["beta"])) if q not in extra]
        paid = sorted(full[:limit])
        value = inspect_plan(p, plan, paid, cap, g)
        require(value == key[0] and len(paid) == limit, "intermediate upgrades")
        curve[limit] = dict(supplemented=paid, costs=value, plan=plan)
    witnesses["upgrade_curve"] = curve
    out["additions"] = " ".join(map(str, curve))
    out["worst_bills"] = " ".join(str(x["costs"][g]) for x in curve.values())
    out["nominal_bills"] = " ".join(str(x["costs"][0]) for x in curve.values())
    return out, witnesses


def ties(suite, p, ps):
    budget = len(p["masks"])
    zones = local(p, ps, 1, budget)
    opt = combine(zones, budget, True)
    for g in (1, 2, 3, 5, budget):
        check_opt(suite, p, "r2", g, opt)
    answers = {}
    archive = {}
    for name, objective, model, g in (("reserve", lambda v: v[0], "r1", 1),
                                    ("all", lambda v: (v[-1], v[0]), "r2", budget)):
        # The two design criteria add across zones. Filter on the criterion
        # alone before joining, with no componentwise dominance tests.
        candidates = []
        for z in zones:
            lo = min(objective(v) for v, _ in z)
            candidates.append({(v, k): w for (v, k), w in z.items() if objective(v) == lo})
        alternatives = combine(candidates, budget, False)
        archive[name] = []
        for (v, _), (_, choice) in sorted(alternatives.items()):
            plan = calendar(p, choice)
            require(v == tuple(bills(p, plan).values()), p["id"] + " tied plan")
            archive[name].append(dict(costs=v, plan=plan))
        vectors = [v for v, _ in alternatives]
        result = record(suite, p, model, g)
        original = tuple(bills(p, result["plan"]).values())
        require(original in vectors and result["nominal"] == original[0] and
                result["objective"] == original[0 if model == "r1" else g], p["id"])
        answers[name] = vectors, original
    a, x = answers["reserve"]
    b, y = answers["all"]
    candidate = tuple(bills(p, record(suite, p, "r2", 1)["plan"]).values())
    tie = candidate if candidate[0] == x[0] and candidate[1] < x[1] else x
    require(tie in a and len(b) == 1, "one-loss tie rule or all-loss uniqueness")
    require(any(all(v[g] == max(w[g] for w in a) for g in (1, 2, 3, 5)) for v in a),
            "no common upper endpoint")
    # Separate the two recorded choices from the entire set of design optima.
    best_one = min(v[1] for v in a)
    selected = [v for v in a if v[1] == best_one]
    rows = []
    for g in (1, 2, 3, 5):
        r = [v[g] for v in a]
        require(max(v[g] for v in selected) == min(r),
                (p["id"], g, "remaining one-loss ties disagree at a study budget"))
        f = [v[g] for v in b]
        require(tie[g] == min(r), (p["id"], g, "one-loss rule", tie[g], min(r)))
        rows.append(dict(instance=p["id"], spread=p["design"]["second_to_first_tenths"]/10,
                         mission=p["design"]["replicate"], budget=g,
                         reserve_vectors=len(a), all_vectors=len(b),
                         reserve_min=min(r), reserve_max=max(r), all_min=min(f), all_max=max(f),
                         lower=min(r)-max(f), recorded=x[g]-y[g], upper=max(r)-min(f),
                         one_loss_rule=tie[g]-y[g]))
    return rows, archive


def save(dest, stem, rows):
    with (dest / (stem + ".csv")).open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run(suite, dest=None):
    cohort = index(json.loads(suite.read("preregistered_managerial.json"))["matrix"], "id")
    outcomes = Counter()
    depth, ranges, witnesses = [], [], {}
    for name, meta in sorted(cohort.items()):
        p = json.loads(suite.read("managerial_inputs/" + name + ".json"))
        require(p["id"] == name and meta["sha256"] == suite.digest["managerial_inputs/"+name+".json"],
                "instance manifest")
        ps = patterns(p)
        if meta["suite"] == "m1":
            for mode in ("multi", "r2"):
                for g in range(6):
                    cap = g if mode == "multi" else 1
                    post = meta["depth"] == 4 and (g == 2 if mode == "multi" else g > 0)
                    support = combine(local(p, ps, cap, g, target=post), g, True)
                    outcomes[check_opt(suite, p, mode, g, support)] += 1
                    if post:
                        row, archive = targets(suite, p, ps, mode, cap, g, support)
                        depth.append(row)
                        witnesses[f"{name}-{mode}-{g}"] = archive
        else:
            require(meta["suite"] == "m2", meta)
            rows, witnesses[name] = ties(suite, p, ps)
            ranges.extend(rows)
    require(sum(outcomes.values()) == 480 and len(depth) == 60 and len(ranges) == 160, "coverage")
    print("M1", outcomes[1], "finite,", outcomes[0], "infeasible. M2 40 x 6 designs verified.")
    print("The recorded tie rule and every reserve optimum minimizing the one-loss bill")
    print("attain all", len(ranges), "reserve minima at the four study budgets.")
    total = remaining = 0
    for key, entry in sorted(witnesses.items()):
        if "reserve" not in entry:
            continue
        costs = [item["costs"] for item in entry["reserve"]]
        total += len(costs)
        best = min(v[1] for v in costs)
        chosen = [v for v in costs if v[1] == best]
        remaining += len(chosen)
        if len(chosen) > 1:
            first = next(i for i, col in enumerate(zip(*chosen)) if len(set(col)) > 1)
            print(key, "first difference at budget", first, sorted({v[first] for v in chosen}))
    print("Reserve vectors before / after the one-loss criterion:", total, remaining)
    for model in ("multi", "r2"):
        for g in sorted({r["budget"] for r in depth if r["model"] == model}):
            items = [r for r in depth if (r["model"], r["budget"]) == (model, g)]
            print(model, g, {k: [r[k] for r in items] for k in ("feasible", "worst", "both")})
    for s in sorted({r["spread"] for r in ranges}):
        for g in (1, 2, 3, 5):
            items = [r for r in ranges if (r["spread"], r["budget"]) == (s, g)]
            require({r["mission"] for r in items} == set(range(10)), "missions")
            print(s, g, "lower/recorded/upper",
                  [sum(r[k] for r in items)/10 for k in ("lower", "recorded", "upper")])
    if dest:
        dest.mkdir(parents=True, exist_ok=True)
        save(dest, "targeted", depth)
        save(dest, "policy_ranges", ranges)
        (dest / "policy_witnesses.json").write_text(
            json.dumps(witnesses, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", nargs="?", type=Path,
                        default=Path(os.environ.get("ITS_DATA_ROOT", Path(__file__).parent/"benchmarks")))
    parser.add_argument("--dump", type=Path, help="Optional output directory")
    args = parser.parse_args()
    run(Suite(args.base / "robust_r"), args.dump)
