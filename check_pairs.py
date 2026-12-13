"""Read-only paired diagnostics for Suites A, G, M1 and M2 (standard library by default).

The transfer of a narrow optimum is post hoc. It never changes timed outcomes.
Run with an optional argument pointing to the directory containing the suites.
Use --replay-cbc with PuLP installed to recheck published CBC log records.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import statistics
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


class Suite:
    def __init__(self, path):
        self.path = path
        lines = (path / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
        self.digest = {name: sha for sha, name in (line.split(None, 1) for line in lines)}

    def read(self, name):
        data = (self.path / name).read_bytes()
        require(hashlib.sha256(data).hexdigest() == self.digest[name], f"Checksum: {name}")
        return data

    def rows(self, name):
        return list(csv.DictReader(io.StringIO(self.read(name).decode("utf-8"))))


def index(rows, *fields):
    out = {}
    for row in rows:
        key = tuple(row[f] for f in fields)
        key = key[0] if len(key) == 1 else key
        require(key not in out, f"Duplicate key {key}")
        out[key] = row
    return out


def early_requests(p):
    """Count first-run-only calls forced by the stand-alone optimum."""
    first = p["runs"][0]["type"]
    require(sum(run["type"] == first for run in p["runs"]) == 1, "Repeated early type")
    copies = defaultdict(list)
    for r, mask in enumerate(p["robot_skills"]):
        copies[mask].append(r)
    forced, prices = Counter(), Counter()
    restricted = 0
    for u, skill in enumerate(p["requirements"]):
        if {a for a, ok in p["availability"][u].items() if ok} != {first}:
            continue
        restricted += 1
        # A one-skill task needs exactly one profile. Its execution fee is fixed.
        require(skill > 0 and skill & (skill - 1) == 0, "Multi-skill early task")
        offers = sorted((min(p["c"][u][r][first] for r in rs), mask)
                        for mask, rs in copies.items() if mask & skill)
        require(1 <= len(offers) <= 2, "Early menu")
        if len(offers) == 2:
            prices[tuple(fee for fee, mask in offers)] += 1
        if len(offers) == 1 or offers[0][0] < offers[1][0]:
            forced[offers[0][1]] += 1
    length = p["runs"][0]["length"]
    overload = any(k > len(copies[mask]) * length for mask, k in forced.items())
    return length, overload, prices, restricted


def team_first(suite):
    data = index(suite.rows("suite_a_exact.csv"), "instance", "method")
    ids = sorted({i for i, method in data})
    require(len(ids) == 120, "Suite A size")
    counts, auction, pressure = Counter(), Counter(), defaultdict(Counter)
    prices = defaultdict(Counter)
    early = 0
    for i in ids:
        r, t, a = (data[i, m] for m in ("RF-ITS", "TF-SS", "Auction-CF"))
        require(r["status"] == "OPTIMAL" and r["verifier_passed"] == "True", i)
        auction[a["status"]] += 1
        if t["status"] == "FIXED_TEAMS_INFEASIBLE":
            outcome = "infeasible"
        else:
            require(t["status"] == "FEASIBLE" and t["verifier_passed"] == "True", i)
            diff = Fraction(t["cost"]) - Fraction(r["cost"])
            require(diff == Fraction(t["delta_cost"]) and diff >= 0, i)
            outcome = "higher" if diff else "equal"
        counts[t["regime"], outcome] += 1
        p = json.loads(gzip.decompress(suite.read(f"results/inputs/{i}.json.gz")))
        require(len(p["requirements"]) == int(t["n"]) and
                sum(run["length"] for run in p["runs"]) == int(t["H"]), i)
        length, overloaded, offers, count = early_requests(p)
        early += count
        require(overloaded == (outcome == "infeasible"), f"Early pressure mismatch: {i}")
        pressure[length]["overloaded" if overloaded else "other"] += 1
        prices[length].update(offers)
    print("A: fixed teams (infeasible, higher cost, equal cost)")
    for regime in ("A1", "A2", "A3", "Total"):
        print(regime, *(sum(n for (r, k), n in counts.items() if k == cat and
                            regime in (r, "Total")) for cat in ("infeasible", "higher", "equal")))
    print("A: Auction-CF", dict(auction))
    print("A: single-skill first-shift tasks", early, "with two offers",
          sum(sum(v.values()) for v in prices.values()))
    # Run length and restricted demand vary jointly. Report the price pairs separately.
    require(set(pressure) == {1, 2, 3}, "Suite A pressure designs")
    for length, results in sorted(pressure.items()):
        print(f"A: initial run length {length}, "
              f"{results['overloaded']}/{sum(results.values())} unavoidable overloads, "
              f"two-profile price pairs {dict(prices[length])}")


def cbc_witnesses(suite):
    """Replay the published prefixes without invoking a solver or writing derived files.

    Requires PuLP for the archived verifier's imports. Its CLI writes to the
    benchmark tree, so use the in-memory interface. Check the archived files
    against the suite manifest before importing the verifier.
    """
    import sys
    require(__debug__, "The CBC verifier needs assertions enabled")
    for filename in suite.digest:
        suite.read(filename)
    sys.path.insert(0, str(suite.path.resolve()))
    from verify_wall import names, results_for
    instances = names()
    require(len(instances) == len(set(instances)) == 54, "G instance set")
    offsets, sources = Counter(), Counter()
    for case in instances:
        for method in ("ti", "start", "et"):
            key = f"{case}.{method}"
            original = json.loads(suite.read(f"wall_results/{key}.json"))
            witness = json.loads(suite.read(f"wall_verified/{key}.json"))
            replayed = results_for(case, method)
            if "cutoff_log_bytes" in original:
                public_length = original["cutoff_log_bytes"]
                log_bytes = suite.read(f"wall_results/{key}.log")
                require(0 <= public_length <= len(log_bytes), f"Published log prefix: {key}")
                require(replayed["cutoff_log_bytes"] == public_length, f"Verifier prefix: {key}")
                legacy_length = witness["cutoff_log_bytes"]
                if legacy_length != public_length:
                    require(legacy_length > len(log_bytes), f"Unexpected legacy offset: {key}")
                    offsets[method, legacy_length - public_length] += 1
                    # This comparison copy stays in memory. Keep the historical JSON unchanged.
                    witness = dict(witness, cutoff_log_bytes=public_length)
            require(witness == replayed, f"Mismatch in the CBC record: {key}")
            sources[replayed["incumbent_provenance"]] += 1
    print("G: CBC records reproduced", sum(sources.values()), "sources", dict(sources))
    print("G: legacy byte counts by method and excess length", dict(offsets))


def timed(suite):
    bounds = index(suite.rows("certified_bounds.csv"), "instance")
    runs = index(suite.rows("suite_g_metrics.csv"), "instance", "method")
    ids = set(bounds)
    methods = sorted({method for i, method in runs})
    require(len(ids) == 54 and len(methods) == 9 and len(runs) == len(ids)*len(methods),
            "Suite G matrix")
    proved = {m: set() for m in methods}
    for i, row in bounds.items():
        lower, upper = [], []
        for m in methods:
            r = runs[i, m]
            require(r["integer_optimal"] in ("True", "False"), f"{i} {m}")
            if r["integer_lb"]:
                lower.append(int(r["integer_lb"]))
            if r["feasible_ub"]:
                upper.append(int(r["feasible_ub"]))
            if r["integer_optimal"] == "True":
                require(int(r["integer_lb"]) == int(r["feasible_ub"]), f"{i} {m}")
                proved[m].add(i)
        require(max(lower) == int(row["LB"]) <= int(row["UB"]) == min(upper), i)
        require({m for m in methods if i in proved[m]} ==
                set(filter(None, row["exact_methods"].split("|"))), i)
    print("G: timed integer certifications", {m: len(s) for m, s in proved.items()
                                               if m != "Explicit Mode-LP"})
    cc = proved["RF-B&P(1)+CC v2"]
    for other in ("MILP-TI+Start", "RF-B&P(1)"):
        base = proved[other]
        print(f"G: +CC v2 vs {other}: both {len(cc & base)}, neither {len(ids - cc - base)}")
        for label, subset in (("+CC v2", cc - base), (other, base - cc)):
            print(f"  {label} only ({len(subset)}):", *sorted(subset))
    summary = defaultdict(Counter)
    start = "MILP-TI+Start"
    for i, case in bounds.items():
        t, c = runs[i, start], runs[i, "RF-B&P(1)+CC v2"]
        require(t["mipstart_loaded"] == "True" and t["plant_sha256"] and
                t["plant_sha256"] == c["plant_sha256"], i)
        solvers = [runs[i, "RF-CG(0)"], runs[i, "RF-CG(1)"], c]
        require(all(s["root_lp_closed"] == "True" for s in solvers), i)
        z0, z1, zc = (Fraction(s["root_lb"]) for s in solvers)
        require(z0 <= z1 <= zc <= int(case["UB"]), i)
        f = summary[case["family"]]
        f["cases"] += 1
        f["blocks"] += int(z0 < z1)
        f["cuts"] += int(z1 < zc)
        f[("neither", "C", "T", "both")[2*(i in proved[start]) + (i in cc)]] += 1
        if case["family"] == "G2":
            require(zc == int(case["LB"]) == int(case["UB"]) and i in proved[start], i)
    names = ("cases", "blocks", "cuts", "both", "T", "C", "neither")
    print("G: family", *names)
    for k, row in sorted(summary.items()):
        print(k, *(row[name] for name in names))
    return bounds, runs


def eliminate(x):
    """Remove only disjoint, task-private one-skill suppliers with flat tariffs.

    Each private requirement needs exactly one supplier by minimality. Its
    cheapest supplier can be inserted in every schedule of the shared part,
    without conflicts or changes to other requirements or slot costs.
    """
    tag, p, n = x["name"], x["problem"], x["n"]
    require(set(p) == {"availability", "c", "d", "requirements", "robot_skills", "runs"}, tag)
    need, robots = p["requirements"], p["robot_skills"]
    types = {run["type"] for run in p["runs"]}
    require(sum(run["length"] for run in p["runs"]) == x["h"], tag)
    require(all(len(p[k]) == n for k in ("c", "d", "requirements", "availability")), tag)
    require(all(len(row) == len(robots) for row in p["c"]), tag)
    shared, private = [], defaultdict(list)
    shared_mask = 0
    for r, skills in enumerate(robots):
        users = [u for u, wanted in enumerate(need) if skills & wanted]
        require(users, f"{tag}: unused copy {r}")
        if len(users) > 1:
            shared.append((skills, [row[r] for row in p["c"]]))
            shared_mask |= skills
            continue
        u = users[0]
        bit = skills & need[u]
        fee = p["c"][u][r]
        require(bit & (bit - 1) == 0, f"{tag}: bundled private skills")
        require(set(fee) == types and len(set(fee.values())) == 1, f"{tag}: tariff")
        private[u, bit].append(next(iter(fee.values())))
    residual, offset = need.copy(), 0
    for (u, bit), prices in private.items():
        require(not (bit & shared_mask), f"{tag}: overlapping suppliers")
        residual[u] ^= bit
        offset += min(prices)
    require(all(t and (t & shared_mask) == t for t in residual), f"{tag}: coverage")
    return (x["h"], p["runs"], p["availability"], p["d"], residual, shared), offset


def pairs(suite, bounds, runs, family, size):
    meta = index(json.loads(suite.read(f"{family.lower()}_preregistered.json"))["instances"], "name")
    require(len(meta) == 2 * size, family)
    rates = defaultdict(list)
    print(f"{family}: post hoc only. Nopt offset Wopt W_LB W_UB Wopt-LB UB-Wopt root_gain")
    for i in range(size):
        names = [f"{family}{width}-{i:02d}" for width in "NW"]
        cores, costs, roots = [], [], []
        for name in names:
            raw = suite.read(f"inputs/{name}.json.gz")
            require(hashlib.sha256(raw).hexdigest() == meta[name]["sha256"], name)
            x = json.loads(gzip.decompress(raw))
            require(x["name"] == name and x["n"] == meta[name]["n"], name)
            core, price = eliminate(x)
            cores.append(core)
            costs.append(price)
            a, b = [runs[name, f"RF-CG({k})"] for k in (0, 1)]
            require(a["root_lp_closed"] == b["root_lp_closed"] == "True", name)
            z0, z1 = Fraction(a["root_lb"]), Fraction(b["root_lb"])
            ub = int(bounds[name]["UB"])
            require(Fraction(bounds[name]["cg0_root"]) == z0 <= z1 <= ub, name)
            roots.append((z0, z1))
            if ub > z0:
                rates[name[2]].append(100 * (z1 - z0) / (ub - z0))
        require(cores[0] == cores[1], f"{names}: different shared problems")
        narrow, wide = [bounds[name] for name in names]
        require(narrow["LB"] == narrow["UB"] and narrow["exact_methods"], names[0])
        opt = int(narrow["UB"])
        delta = costs[1] - costs[0]
        require(all(w - n == delta for n, w in zip(*roots)), f"{names}: root shifts")
        value = opt + delta
        lb, ub = int(wide["LB"]), int(wide["UB"])
        require(lb <= value <= ub, f"{names}: transferred value outside bounds")
        print(names[1], opt, delta, value, lb, ub, value - lb, ub - value, roots[1][1] - roots[1][0])
    for width, values in rates.items():
        print(f"{family}{width}: median root closure {float(statistics.median(values)):.3f}%"
              f" among {len(values)} positive initial deficits")


def capacity(suite, witnesses):
    """Infer minimum nominal capacity d from two anchor cells per replicate."""
    rows = index(suite.rows("suite_r_managerial_m1.csv"), "replicate", "depth", "model", "gamma")
    require(len(rows) == 480, "M1 matrix")
    meta = index(json.loads(suite.read("preregistered_managerial.json"))["matrix"], "id")
    minima = Counter()
    for rep in range(10):
        anchors = [rows[str(rep), "2", "r2", g]["status"] for g in ("0", "1")]
        require(anchors[0] == "optimal" and anchors[1] in ("optimal", "infeasible"), rep)
        d = 1 if anchors[1] == "optimal" else 2
        minima[d] += 1
        for depth in range(2, 6):
            tag = f"M1-{rep:02d}-m{depth}"
            raw = suite.read(f"managerial_inputs/{tag}.json")
            require(hashlib.sha256(raw).hexdigest() == meta[tag]["sha256"], tag)
            p = json.loads(raw)
            core = [p[k] for k in ("needs", "masks", "runs", "allowed", "seed")]
            if depth == 2:
                reference = core
            require(core == reference and p["needs"] and all(p["needs"]) and
                    len(p["beta"]) == len(p["masks"]) and
                    all(len(group) == depth for group in p["beta"]), tag)
            for model in ("r2", "multi"):
                for g in range(6):
                    row = rows[str(rep), str(depth), model, str(g)]
                    result = json.loads(suite.read(f"managerial/results_cpp/{tag}__{model}__{g}.json"))
                    reserve = min(g, 1) if model == "r2" else g
                    feasible = depth >= d + reserve
                    status = "optimal" if feasible else "infeasible"
                    key = (tag, model, g, "returned_plan", g)
                    require((result["id"], result["model"], result["g"]) == key[:3] and
                            row["id"] == tag and row["status"] == result["status"] == status and
                            (key in witnesses) == feasible, key)
                    if feasible:
                        # Every copy can fail, with at most one per profile in R2.
                        n = len(p["masks"])
                        scenarios = sum(math.comb(n, k) * depth**k if model == "r2"
                                        else math.comb(n * depth, k) for k in range(g + 1))
                        require(witnesses[key]["total"] == int(row["surviving_scenarios"]) ==
                                scenarios and witnesses[key]["crash"] == 0, key)
    print(f"M1: d=1 for {minima[1]}, d=2 for {minima[2]} missions. "
          f"All {len(rows)} statuses consistent, including 20 anchor cells.")


def bills(p, plan):
    """Reprice a fixed commitment with one persistent loss per affected profile."""
    tag = p["id"]
    shifts = [a for a, length in p["runs"] for _ in range(length)]
    require(len(plan) == len(p["needs"]), tag)
    load = [Counter() for _ in p["masks"]]
    nominal = 0
    for u, (h, team) in enumerate(plan):
        require(0 <= h < len(shifts) and p["allowed"][u][shifts[h]], tag)
        a = shifts[h]
        nominal += p["d"][u][a]
        remaining = p["needs"][u]
        require(len(set(team)) == len(team) and all(0 <= j < len(load) for j in team), tag)
        for j in team:
            private = p["needs"][u] & p["masks"][j]
            for k in team:
                if k != j:
                    private &= ~p["masks"][k]
            require(private, f"{tag}: redundant profile")
            remaining &= ~p["masks"][j]
            load[j][h] += 1
            nominal += p["alpha"][u][j][a]
        require(not remaining, f"{tag}: uncovered skill")
    exposure = []
    for group, uses in zip(p["beta"], load):
        require(len(group) == 3 and max(uses.values(), default=0) <= 2, tag)

        def charge(failed):
            return sum(sum(sorted(row[shifts[h]] for r, row in enumerate(group)
                                  if r != failed)[:q]) for h, q in uses.items())

        normal = charge(None)
        nominal += normal
        exposure.append(max(charge(r) for r in range(len(group))) - normal)
    exposure.sort(reverse=True)
    return {g: nominal + sum(exposure[:g]) for g in range(len(exposure) + 1)}


def reserve_ties(suite, rows):
    """Post hoc tie rule fixed across the 40 cases, using only budget one."""
    meta = index(json.loads(suite.read("preregistered_managerial.json"))["matrix"], "id")
    candidates, equal, seen = {}, 0, set()
    for (spread, g, rep), row in rows.items():
        if g != "1":
            continue
        tag = row["id"]
        require(tag not in seen, f"Repeated M2 input: {tag}")
        seen.add(tag)
        raw = suite.read(f"managerial_inputs/{tag}.json")
        require(hashlib.sha256(raw).hexdigest() == meta[tag]["sha256"], tag)
        p = json.loads(raw)
        require(p["id"] == tag and p["design"]["replicate"] == int(rep) and
                p["design"]["second_to_first_tenths"] == 10 * Fraction(spread), tag)
        original, alt = [json.loads(suite.read(f"managerial/results_cpp/{tag}__{m}__1.json"))
                         for m in ("r1", "r2")]
        for m, result in (("r1", original), ("r2", alt)):
            require((result["id"], result["model"], result["g"], result["status"]) ==
                    (tag, m, 1, "optimal"), tag)
        old, new = bills(p, original["plan"]), bills(p, alt["plan"])
        require(old[0] == original["nominal"] == original["objective"] == int(row["naive_nominal"])
                and old[1] == int(row["naive_worst_at_gamma"]), tag)
        require(new[0] == alt["nominal"] == int(row["aware_nominal"]) >= old[0] and
                new[1] == alt["objective"] == int(row["aware_worst"]) <= old[1], tag)
        equal += old[0] == new[0]
        if new[0] == old[0] and new[1] < old[1]:
            candidates[tag] = (new, alt["plan"])
    require(len(seen) == 40, "M2 one-loss screen")
    print(f"M2: equal nominal cost in {equal}/{len(seen)}, strict one-loss improvement in "
          f"{len(candidates)} of those.")
    # The larger-budget matches are checked only after selection.
    for tag, (new, plan) in sorted(candidates.items()):
        for g in (2, 3):
            r = json.loads(suite.read(f"managerial/results_cpp/{tag}__r2__{g}.json"))
            require((r["id"], r["model"], r["g"], r["status"]) == (tag, "r2", g, "optimal")
                    and r["plan"] == plan and r["nominal"] == new[0] and
                    r["objective"] == new[g], f"{tag}: budget {g} cross-check")
        print(tag, "nominal, bills at 1, 2, 3, 5:", *(new[g] for g in (0, 1, 2, 3, 5)))
    return {tag: new for tag, (new, plan) in candidates.items()}


def wear(suite, witnesses):
    rows = index(suite.rows("suite_r_managerial_m2.csv"), "spread", "gamma", "replicate")
    require(len(rows) == 160, "M2 matrix")
    seeds = {rep: rows["1.2", "1", str(rep)]["seed"] for rep in range(10)}
    require(len(set(seeds.values())) == 10, "M2 mission seeds")
    replacements = reserve_ties(suite, rows)
    print("M2: spread budget rule R1_cheaper full_cheaper ties mean_saving_vs_R1(%) vs_full(%) "
          "mean_R1_minus_full(units)")
    for spread in ("1.2", "2.0", "3.5", "5.0"):
        for g in ("1", "2", "3", "5"):
            cases = []
            for rep in range(10):
                row = rows[spread, g, str(rep)]
                require(row["aware_status"] == row["naive_status"] ==
                        row["allfail_status"] == "optimal", row["id"])
                require(row["allfail_design_gamma"] == row["profiles"], row["id"])
                exact = int(row["aware_worst"])
                costs = [int(row[m + "_worst_at_gamma"]) for m in ("naive", "allfail")]
                require(row["seed"] == seeds[rep] and
                        row["id"] == rows[spread, "1", str(rep)]["id"], row["id"])
                for model, design, bill in (("r1", 1, costs[0]), ("r2", int(row["profiles"]), costs[1])):
                    key = (row["id"], model, design, "heuristic_at_actual_budget", int(g))
                    w = witnesses[key]
                    require(w["failure_family"] == "single" and w["crash"] == 0 and
                            w["worst"] == bill, key)
                for method, value in zip(("naive", "allfail"), costs):
                    require(value >= exact and value > 0, row["id"])
                    pct = 100 * (value - exact) / value
                    require(math.isclose(pct, float(row[method + "_saving_pct"])), row["id"])
                cases.append((row["id"], exact, *costs))
            for rule in ("recorded", "tie"):
                wins, savings, differences = Counter(), [[], []], []
                for tag, exact, a, b in cases:
                    if rule == "tie" and tag in replacements:
                        a = replacements[tag][int(g)]
                    require(a >= exact and a > 0, tag)
                    differences.append(a - b)
                    wins[(a > b) - (a < b)] += 1
                    for values, bill in zip(savings, (a, b)):
                        values.append(100 * (bill - exact) / bill)
                print(spread, g, rule, wins[-1], wins[1], wins[0],
                      *(f"{statistics.mean(values):.5f}" for values in savings),
                      f"{statistics.mean(differences):.1f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("benchmarks", type=Path, nargs="?",
                        default=Path(__file__).resolve().parent / "benchmarks")
    parser.add_argument("--replay-cbc", action="store_true",
                        help="check CBC logs and witness recovery in memory (requires PuLP)")
    args = parser.parse_args()
    root = args.benchmarks
    team_first(Suite(root / "core_ae"))
    suite = Suite(root / "bp_eg")
    bounds, runs = timed(suite)
    pairs(suite, bounds, runs, "G4", 5)
    pairs(suite, bounds, runs, "G5", 6)
    robust = Suite(root / "robust_r")
    records = map(json.loads, robust.read("physical_witnesses.jsonl").splitlines())
    witnesses = index((w for w in records if w["id"].startswith(("M1-", "M2-"))),
                      "id", "model", "g", "role", "evaluated_g")
    capacity(robust, witnesses)
    wear(robust, witnesses)
    if args.replay_cbc:
        cbc_witnesses(suite)


if __name__ == "__main__":
    main()
