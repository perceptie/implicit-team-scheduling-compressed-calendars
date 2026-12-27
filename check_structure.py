"""Eligibility and proof diagnostics on the archived A, B3, E and G instances.

The eligibility test is equivalent to Lemma 2. A profile belongs to a
minimal transversal iff it occurs in an inclusion-minimal supplier set.
All frequencies are descriptive counts on the frozen design, not estimates
for a population or additional timed proofs. Uses the standard library.
"""
import argparse
import csv
import gzip
import json
import os
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

from check_pairs import Suite, index, require


def bits(mask):
    while mask:
        bit = mask & -mask
        yield bit
        mask -= bit


def structure(p, rank=False):
    copies = Counter(p["robot_skills"])
    suppliers = defaultdict(set)
    for profile in copies:
        for skill in bits(profile):
            suppliers[skill].add(profile)
    forced, eligible = [], []
    for mask in p["requirements"]:
        edges = {frozenset(suppliers[b]) for b in bits(mask)}
        require(edges and frozenset() not in edges, "uncovered demand")
        minimal = [e for e in edges if not any(f < e for f in edges)]
        forced.append({next(iter(e)) for e in minimal if len(e) == 1})
        eligible.append(set().union(*minimal))
    # A potential conflict requires simultaneous availability. This test is
    # local. It does not assert that all users will select the profile.
    starts = {r["type"] for r in p["runs"] if r["length"]}
    allowed = [{a for a in starts if avail[a]} for avail in p["availability"]]
    users = Counter((a, q) for u, es in enumerate(eligible) for q in es for a in allowed[u])
    demand = Counter(q for es in eligible for q in es)
    optional = [es - mandatory for es, mandatory in zip(eligible, forced)]
    shared = [{q for q in es if demand[q] >= 2} for es in optional]
    overlap = [{q for q in es if any(users[a, q] >= 2 for a in allowed[u])}
               for u, es in enumerate(shared)]
    crowded = [{q for q in es if any(users[a, q] > copies[q] for a in allowed[u])}
               for u, es in enumerate(overlap)]
    alternatives = Counter(q for es in optional for q in es)
    both = sum(any(alternatives[q] > 1 for q in es) for es in optional)
    number = ""
    if rank:
        pair = [suppliers[b] for b in bits(p["requirements"][0])]
        require(len(pair) == 2 and not pair[0] & pair[1] and
                all(alternatives[q] >= 2 for q in pair[0] | pair[1]), "unexpected rank design")
        number = len(pair[0]) * len(pair[1])
    return dict(tasks=len(eligible), leaves=sum(len(e) == 1 for e in eligible),
                max_degree=max(map(len, eligible)), optional=sum(map(bool, optional)),
                shared_optional=sum(map(bool, shared)), same_type=sum(map(bool, overlap)),
                more_users_than_copies=sum(map(bool, crowded)), mutually_optional=both, task0_teams=number)


def manifests(core):
    # Compare the original instance design with the rerun that supplies the results.
    def entries(stem):
        data = json.loads(core.read("results/" + stem + "benchmark_manifest.json"))
        return index(data["instances"], "id")

    first, fresh = entries(""), entries("fresh_")
    require(len(fresh) == 895 and set(first) == set(fresh), "core inventory")
    for name, item in first.items():
        item2 = fresh[name]
        def design(row):
            return {k: v for k, v in row.items() if k not in {"worker_cpu", "raw_sha256"}}
        require(design(item) == design(item2), name + " design")
        for field in ("input", "raw"):
            path = "results/" + item2[field + "_file"]
            require(core.digest[path] == item2[field + "_sha256"], path + " manifest")
            core.read(path)
    print("Original designs, inputs and rerun outputs checked:", len(fresh))


def check_time_indexed_e(core, name, optimum):
    row = json.loads(gzip.decompress(core.read("results/raw/" + name + ".json.gz")))
    answer = row["replies"]["MILP-TI"]
    verified = row["checks"].get("MILP-TI", {}).get("valid", False)
    if verified:
        require(not answer.get("watchdog") and answer["status"] in ("OPTIMAL", "TIME_LIMIT"), name)
        cost = Fraction(answer["cost"])
        require(cost >= optimum and (answer["status"] != "OPTIMAL" or cost == optimum), name)
        return ("Opt" if answer["status"] == "OPTIMAL" else "TL"), int(cost == optimum)
    require(not answer.get("plan"), name)
    if answer.get("watchdog"):
        require(answer["status"] == "TIME_LIMIT", name)
        return "WD", 0
    require(answer["status"] == "NO_INCUMBENT", name)
    return "NI", 0


def describe(base):
    core, suites = (Suite(base / group) for group in ("core_ae", "bp_eg"))
    manifests(core)
    statuses = Counter()
    attained = 0
    a = index([r for r in core.rows("suite_a_exact.csv") if r["method"] == "RF-ITS"], "instance")
    scaling = core.rows("suite_b_scaling.csv")
    rank = index([r for r in scaling if r["method"] == "RF-ITS" and r["regime"] == "B3_rank"],
                 "instance")
    copies = [r for r in scaling if r["method"] == "RF-ITS" and r["regime"] == "B3_copies"]
    require(len(rank) == len(copies) == 50, "B3 counts")
    for r in copies:
        require((int(r["tier3"]) > 0) == (int(r["max_multiplicity"]) >= 20), r["instance"])
    print("B3-copies: general routines, flow networks",
          *(sum(int(r[k]) for r in copies) for k in ("tier3", "flow_networks")))
    e = index(suites.rows("suite_e_metrics.csv"), "instance")
    g = index(suites.rows("certified_bounds.csv"), "instance")
    require((len(a), len(e), len(g)) == (120, 50, 54), "incomplete design")
    rows = []
    for key, registry, data, folder in (("A", a, core, "results/inputs/"),
                                        ("B3-rank", rank, core, "results/inputs/"),
                                        ("E", e, suites, "inputs/"),
                                        ("G", g, suites, "inputs/")):
        for name, record in sorted(registry.items()):
            raw = json.loads(gzip.decompress(data.read(folder + name + ".json.gz")))
            p = raw["problem"] if key == "G" else raw
            res = structure(p, key == "B3-rank")
            if key == "B3-rank":
                require(int(record["n"]) == res["tasks"] == res["mutually_optional"], name)
                require(int(record["tier2"]) > 0 and int(record["tier3"]) == 0 and
                        int(record["flow_networks"]) == 0, name)
            cohort = record.get("regime", record.get("family", key + str(res["tasks"])))
            rows.append(dict(suite=key, family=cohort, instance=name, **res))
            if key == "E":
                run = json.loads(data.read("results/" + name + ".cg0.json"))
                require(run["schedule_verified"] and run["integer_optimal"] and
                        run["root_lp_exact"] and run["root_cert"] == 0, name)
                require(run["iterations"] == len(run["ledger"]) == 1 and
                        len(run["parts"]) == run["price_calls"] == int(record["blocks"])
                        and run["rmp_calls"] == 0, name + " counts")
                label, same = check_time_indexed_e(core, name, Fraction(record["optimum"]))
                statuses[label] += 1
                attained += same
                rows[-1].update(ti=label, ti_optimal_cost=same if label in ("Opt", "TL") else "")
                entry = run["ledger"][0]
                require(len(entry["min"]) == len(run["parts"]) and
                        Fraction(entry["lb"], run["D"]) == Fraction(record["optimum"])
                        == Fraction(record["root_lb"]) == Fraction(record["singleton_lb"])
                        == Fraction(entry["lp_inc"]["cost"]), name + " equality")
    print("B3-rank: subset calls", sum(int(r["tier2"]) for r in rank.values()))
    print("B3-rank: tasks, central teams", sorted({(r["tasks"], r["task0_teams"]) for r in rows
                                                   if r["suite"] == "B3-rank"}))
    for suite in ("A", "B3-rank", "E", "G"):
        data = [r for r in rows if r["suite"] == suite]
        print(suite, len(data), "instances")
        for field in ("tasks", "optional", "shared_optional", "same_type", "more_users_than_copies", "mutually_optional"):
            counts = [r[field] for r in data]
            print(" ", field, sum(counts), "instances with at least one", sum(map(bool, counts)))
    print("E time-indexed statuses", dict(statuses), "optimal costs", attained)
    print("E block evaluations", sum(int(r["blocks"]) for r in e.values()))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", nargs="?", type=Path,
                        default=Path(os.environ.get("ITS_DATA_ROOT", Path(__file__).parent/"benchmarks")))
    parser.add_argument("--dump", type=Path, help="optional output directory")
    args = parser.parse_args()
    result = describe(args.base)
    if args.dump:
        args.dump.mkdir(parents=True, exist_ok=True)
        with (args.dump / "structure.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(result[0])+["ti", "ti_optimal_cost"], lineterminator="\n")
            writer.writeheader()
            writer.writerows(result)
