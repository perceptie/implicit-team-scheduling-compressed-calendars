"""Remote exactness audit. Each comparison is made on a fresh public CLI request."""
import argparse
import copy
import hashlib
import itertools
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import time
from collections import Counter
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "python"))
from verifier import amount, verify
from baselines import solve as baseline

BINARY = ROOT / "build/rf_its"
FIX = ROOT / "fixtures"
SEED = 271828
CUTS = ("exact_weighted", "mga_weighted")
ORACLES = ("adaptive", "general_pruned", "general_unpruned")


def check(condition, *context):
    if not condition:
        raise AssertionError(context)


def load(name):
    return json.loads((FIX / name).read_text())


class Audit:
    def __init__(self):
        self.proc = subprocess.Popen([BINARY, "--jsonl"], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, text=True, bufsize=1)
        self.counts = Counter()
        self.timing = {}
        self.tiers = Counter()
        self.details = []
        self.context = ""

    def call(self, problem, h, **options):
        msg = dict(problem=problem, deadline=h, **options)
        self.proc.stdin.write(json.dumps(msg, separators=(",", ":")) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        check(line, "CLI exited", self.proc.poll(), self.context)
        ret = json.loads(line)
        check(ret.get("status") != "ERROR", self.context, options, ret)
        stats = ret.get("stats", {})
        self.tiers.update({k: stats[k] for k in ("tier1", "tier2", "tier3") if k in stats})
        return ret

    def plan(self, problem, h, ret, family):
        if ret["status"] in ("FEASIBLE", "OPTIMAL"):
            report = verify(problem, h, ret)
            check(report["valid"], self.context, family, ret, report)
            self.counts[family + "_verified_plans"] += 1

    def compare(self, problem, h, ans, expected, lex=False, family=""):
        self.plan(problem, h, ans, family)
        check(ans["status"] == expected["status"], self.context, family, ans, expected)
        if ans["status"] == "OPTIMAL":
            check(amount(ans["cost"]) == amount(expected["cost"]), self.context, family, ans, expected)
            if lex:
                check(ans["makespan"] == expected["makespan"], self.context, family, ans, expected)

    def or3(self):
        inputs, results = load("or3_inputs.json"), load("or3_results.json")
        cases = {c["id"]: c for c in inputs["fixed_cases"] + inputs["seeded_cases"]}
        for row in results["records"]:
            case = cases[row["id"]]
            self.context = "OR3/" + case["id"]
            p = case["problem"]
            queries = [(v["deadline"], v, False) for v in row["deadline_results"]]
            queries.append((hmax(p), row["lexicographic"], True))
            for h, expected, lex in queries:
                self.counts["or3_lex_queries" if lex else "or3_deadline_queries"] += 1
                for cut, oracle in itertools.product(("supplied", *CUTS), ORACLES):
                    ans = self.call(p, h, cut_mode=cut, cut=case["deletion_tasks"], oracle_mode=oracle,
                                    objective="lexicographic" if lex else "deadline")
                    self.compare(p, h, ans, expected, lex, "or3")
                    self.counts["or3_solver_comparisons"] += 1
            self.counts["or3_inputs"] += 1
        check((self.counts["or3_inputs"], self.counts["or3_deadline_queries"], self.counts["or3_lex_queries"],
               self.counts["or3_solver_comparisons"]) == (28, 102, 28, 1170), self.counts)

    def s3(self):
        inputs, saved = load("s3_inputs.json"), load("s3_root_results.json")
        cases = {x["id"]: x["problem"] for x in inputs["cases"]}
        given = {x["case"]: x["given_cut"] for x in saved["deadline_records"]}
        for records, lex in [(saved["deadline_records"], False), (saved["lexicographic_records"], True)]:
            for row in records:
                self.context = "S3/" + row["case"]
                p = cases[row["case"]]
                h = hmax(p) if lex else row["horizon"]
                for route, target in row["targets"].items():
                    cand = target["candidate_prefix"]["answer"] if lex else target["candidate"]
                    opts = {"additive_enumeration": {"mode": "additive"}, "forest": {"mode": "forest_cost"},
                            "zero_choice_auto": {"mode": "arbitrary_zero_choice"},
                            "zero_choice_given": {"mode": "arbitrary_zero_choice", "cut_mode": "supplied",
                                                 "cut": given[row["case"]]}}[route]
                    ret = self.call(p, h, objective="lexicographic" if lex else "deadline", **opts)
                    if target["check"]["comparison_scope"] == "support-status":
                        check(ret["status"] == cand["status"], self.context, route, ret, cand["status"])
                        self.counts["s3_support_status"] += 1
                    else:
                        self.compare(p, h, ret, row["reference"], lex, "s3")
                        self.counts["s3_supported"] += 1
        self.counts["s3_inputs"] = len(cases)
        check((len(cases), self.counts["s3_supported"], self.counts["s3_support_status"]) == (39, 444, 284))

    def deep(self):
        n = 505
        p = dict(robot_skills=[1 << i for i in range(n + 1)], requirements=[3 << i for i in range(n)],
                 runs=[{"type": "a", "length": 2}], c=[[{"a": 0}] * (n + 1)] * n)
        for mode in ("forest_feasibility", "additive", "arbitrary_zero_choice"):
            self.context = "deep-path/" + mode
            for h, status in ((1, "INFEASIBLE"), (2, "OPTIMAL")):
                ans = self.call(p, h, mode=mode, objective="lexicographic")
                self.compare(p, h, ans, {"status": status, "cost": "0", "makespan": 2}, True, "deep")
                self.timing[self.context + "/H" + str(h) + "_ms"] = ans["stats"]["solve_ms"]
                self.counts["deep_comparisons"] += 1

    def stress_one(self, i):
        self.context = f"stress/{i}"
        p, arbitrary = generate(i)
        h = hmax(p)
        ref = brute(p, h)
        self.counts["stress_raw_" + ref["status"]] += 1
        for cut, oracle in itertools.product(CUTS, ORACLES):
            ret = self.call(p, h, mode="arbitrary_zero_choice" if arbitrary else "additive",
                            cut_mode=cut, oracle_mode=oracle)
            self.compare(p, h, ret, ref, family="stress")
            self.counts["stress_solver_comparisons"] += 1
            self.details.append({"cut": cut, "oracle": oracle, "solve_ms": ret["stats"]["solve_ms"],
                                 "central_width": ret["central_width"], "cut_size": len(ret["cut"])})
        for mode in ["MILP-TI", "MILP-ET"] if h < 100 else []:
            ans = baseline(p, h, mode)
            self.compare(p, h, ans, ref, family=mode)
            self.counts[mode + "_comparisons"] += 1
        for mode in ["TF-SS", "RF-LNS", "MS-LS", "Greedy-MRTA", "Auction-CF"]:
            ans = (baseline(p, h, mode) if mode == "TF-SS" else
                   self.call(p, h, mode=mode, seconds=0.022, seed=SEED+i))
            self.plan(p, h, ans, mode)
            if ans["status"] in ("OPTIMAL", "FEASIBLE"):
                check(ref["status"] == "OPTIMAL" and amount(ans["cost"]) >= amount(ref["cost"]),
                      self.context, mode, ans, ref)
            else:
                check(ans["status"] in ("NO_INCUMBENT", "FIXED_TEAMS_INFEASIBLE", "INFEASIBLE"),
                      self.context, mode, ans)
            self.counts[mode + "_attempts"] += 1
            self.counts[mode + "_" + ans["status"]] += 1
        self.counts["stress_instances"] += 1
        self.counts["stress_arbitrary" if arbitrary else "stress_additive"] += 1
        if h > 2**40:
            self.counts["stress_binary_gaps"] += 1

    def stress(self):
        from concurrent.futures import ThreadPoolExecutor, as_completed

        def trial(i):
            individual = Audit()
            try:
                individual.stress_one(i)
                return i, individual.counts, individual.tiers, individual.details
            finally:
                individual.proc.stdin.close()
                individual.proc.wait()

        with ThreadPoolExecutor(max_workers=4) as pool:
            pending = {pool.submit(trial, i): i for i in range(120)}
            for index, future in enumerate(as_completed(pending), 1):
                i, counts, tiers, variants = future.result()
                self.counts.update(counts)
                self.tiers.update(tiers)
                self.details.append({"seed": SEED+i, "case": i, "counts": dict(counts), "variants": variants})
                if index % 10 == 0:
                    print("stress", index, "/120", flush=True)
        for method in ("TF-SS", "RF-LNS", "MS-LS", "Greedy-MRTA", "Auction-CF"):
            check(self.counts[method+"_verified_plans"] > 0, method)
        check(self.counts["stress_solver_comparisons"] == 720)

    def repair(self):
        rng = random.Random(SEED)
        sample = []
        for i in range(10):
            p = repair_case(i)
            work = copy.deepcopy(p)
            h = hmax(p)
            events = []
            for k in range(10):
                u, a = rng.randrange(len(p["requirements"])), rng.choice(["a", "b"])
                if k in (0,8):
                    e = {"kind": "copy_failure" if k == 0 else "capacity_drop", "robot": 3 if k == 0 else 1}
                    if k == 8 and i % 2:
                        e["type"] = a
                elif k % 3 == 1:
                    e = {"kind": "surcharge", "robot": rng.randrange(7), "type": a,
                         "delta": str(Fraction(rng.choice([-7, 4, 9]), 3))}
                elif k % 3 == 2:
                    e = {"kind": "availability", "task": u, "type": a, "value": bool(k % 2)}
                else:
                    e = {"kind": "task_cost", "task": u, "type": a, "value": str(Fraction(rng.randint(-9, 9), 2))}
                events.append(e)
            self.context = f"repair/{i}"
            stream = self.call(p, h, mode="incremental_repair", events=events)
            self.plan(p, h, stream, "repair_initial")
            check(len(stream["repairs"]) == len(events))
            for k, (e, row) in enumerate(zip(events, stream["repairs"])):
                self.context = f"repair/{i}/{k}/{e}"
                apply_event(work, e)
                mode = "arbitrary_zero_choice" if i % 3 == 1 else "additive"
                full = self.call(work, h, mode=mode)
                if full["central_width"] > 0:
                    self.counts["repair_positive_central_width"] += 1
                if mode == "arbitrary_zero_choice":
                    self.counts["repair_arbitrary_prices"] += 1
                self.plan(work, h, full, "full_resolve")
                self.compare(work, h, row, full, family="repair")
                check(0 <= row["nodes_updated"] <= row["total_nodes"])
                self.counts["repair_events"] += 1
                self.counts["repair_fast_path" if row["local_absorption"] else "repair_path"] += 1
                sample.append(row["repair_ms"])
        self.timing["repair_median_ms"] = statistics.median(sample)
        check(self.counts["repair_events"] == 100 and self.counts["repair_fast_path"] and self.counts["repair_path"])

def apply_event(p, e):
    kind = e["kind"]
    if kind in ("capacity_drop", "copy_failure"):
        if "type" in e:
            p.setdefault("disabled_types", {}).setdefault(str(e["robot"]), []).append(e["type"])
        else:
            p.setdefault("disabled", []).append(e["robot"])
    elif kind == "surcharge":
        for row in p["c"]:
            fees = row[e["robot"]]
            fees[e["type"]] = str(Fraction(fees[e["type"]]) + Fraction(e["delta"]))
    elif kind == "task_cost":
        p["d"][e["task"]][e["type"]] = e["value"]
    elif kind == "availability":
        p["availability"][e["task"]][e["type"]] = e["value"]

def repair_case(i):
    rng = random.Random(i)
    rows = [1,1,2,2,4,8,16]
    need = [3,6,12,24] if i % 2 == 0 else [3,3,6,12,24]
    if i % 3 == 2:
        rows = [3,3,5,5,8,16,32]
        need = [1,1,2,4,8,16,32]
    avail = [{"a": True, "b": True} for _ in need]
    fees = [{a: rng.randrange(-2,3) for a in "ab"} for _ in need]
    alpha = [{p: {a: rng.randrange(-3,3) for a in "ab"} for p in rows} for _ in need]
    return dict(robot_skills=rows, requirements=need, runs=[dict(type="a",length=2),dict(type="b",length=2)],
                availability=avail, d=fees,
                c=[[{a: f[p][a] + (u*r if i % 3 == 1 else 0) for a in "ab"}
                    for r,p in enumerate(rows)] for u,f in enumerate(alpha)])

def hmax(p):
    return sum(run["length"] for run in p["runs"])

def generate(i):
    rng = random.Random(SEED + i)
    n = 2 + i % 5
    arbitrary = i % 3 == 1
    if arbitrary:
        rows = [3, 3, 5, 8, 8]
        need = [1] + [rng.choice([2, 4, 6, 8, 10]) for _ in range(n - 1)]
    else:
        rows = rng.choice([[3, 3, 5, 6, 8], [1, 1, 2, 3, 4], [3, 5, 6, 9, 12]])
        need = [rng.randint(1, 15) for _ in range(n)]
    gap = i % 8 == 0
    runs = ([dict(type="idle", length=2**40)] if gap else []) + [
        dict(type="a", length=1 + i % 2), dict(type="b", length=1), dict(type="a", length=1)]
    labels = list(dict.fromkeys(r["type"] for r in runs))
    avail = [{a: a != "idle" and (a == "a" or rng.random() < .78) for a in labels} for _ in need]
    d = [{a: str(Fraction(rng.randint(-8, 6), rng.choice([1,2,3]))) for a in labels} for _ in need]
    beta = [{a: Fraction(rng.randrange(-4,6),3) for a in labels} for _ in rows]
    c = []
    for u in range(n):
        alpha = {p: {a: Fraction(rng.randrange(-6,6),2) for a in labels} for p in rows}
        c.append([{a: str(alpha[p][a] + beta[r][a] + (Fraction(u*(r+1),5) if arbitrary else 0)) for a in labels}
                  for r,p in enumerate(rows)])
    return dict(robot_skills=rows, requirements=need, runs=runs, availability=avail, d=d, c=c), arbitrary


def brute(p, h):
    """Enumerate physical-ID subsets and available actual slots; signed suffix lower bound."""
    intervals, at = [], 0
    for run in p["runs"]:
        a = str(run["type"])
        if any(row.get(a,False) for row in p["availability"]):
            end = min(h, at + run["length"])
            check(end-at <= 16, "literal reference received a long available run")
            intervals.extend((s,a) for s in range(at,end))
        at += run["length"]
    options = []
    rows = p["robot_skills"]
    for u, need in enumerate(p["requirements"]):
        choices = []
        for mask in range(1 << len(rows)):
            ids = [r for r in range(len(rows)) if mask >> r & 1]
            def covers(excluded):
                hit = 0
                for r in ids:
                    if r != excluded:
                        hit |= rows[r]
                return hit & need == need
            if not covers(-1) or any(covers(r) for r in ids):
                continue
            for s,(t,a) in enumerate(intervals):
                if p["availability"][u].get(a,False):
                    fee = Fraction(p["d"][u][a]) + sum(Fraction(p["c"][u][r][a]) for r in ids)
                    choices.append((fee, s, mask))
        if not choices:
            return {"status": "INFEASIBLE"}
        options.append(sorted(choices))
    options.sort(key=len)
    suffix = [Fraction()] * (len(options)+1)
    for u in reversed(range(len(options))):
        suffix[u] = suffix[u+1] + options[u][0][0]
    busy = [0] * len(intervals)
    best = None
    def rec(u, paid):
        nonlocal best
        if best is not None and paid + suffix[u] >= best:
            return
        if u == len(options):
            best = paid
            return
        for fee,s,mask in options[u]:
            if busy[s] & mask:
                continue
            busy[s] |= mask
            rec(u+1, paid+fee)
            busy[s] ^= mask
    rec(0,Fraction())
    return {"status":"OPTIMAL","cost":str(best)} if best is not None else {"status":"INFEASIBLE"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sections = ("or3", "s3", "deep", "stress", "repair")
    parser.add_argument("--sections", nargs="+", choices=sections, default=list(sections))
    parser.add_argument("--output", type=Path, default=ROOT / "suite_f_verification.json")
    args = parser.parse_args()
    audit = Audit()
    report = {"passed": False, "sections": {}, "seed": SEED, "host": platform.node(),
              "python": sys.version, "binary": str(BINARY),
              "compiler": subprocess.check_output(["/usr/bin/g++", "--version"], text=True).splitlines()[0],
              "flags": "-O3 -march=native -std=c++20", "inputs_sha256": {}, "source_sha256": {},
              "binary_sha256": hashlib.sha256(BINARY.read_bytes()).hexdigest()}
    for f in FIX.glob("*.json"):
        report["inputs_sha256"][f.name] = hashlib.sha256(f.read_bytes()).hexdigest()
    for f in [*sorted((ROOT/"cpp").glob("*")), *sorted((ROOT/"python").glob("*.py")), Path(__file__), ROOT/"Makefile"]:
        report["source_sha256"][str(f.relative_to(ROOT))] = hashlib.sha256(f.read_bytes()).hexdigest()
    try:
        for name in args.sections:
            start = time.monotonic()
            getattr(audit, name)()
            report["sections"][name] = {"passed":True, "elapsed_seconds":time.monotonic()-start}
            print(name, report["sections"][name], flush=True)
        report["passed"] = True
        report["full_suite"] = set(args.sections) == set(sections)
    except Exception as e:
        report["error"] = repr(e)
        report["context"] = audit.context
        raise
    finally:
        audit.proc.stdin.close()
        audit.proc.wait()
        report.update(counts=dict(audit.counts), timings=audit.timing, oracle_calls=dict(audit.tiers),
                      stress_records=sorted(audit.details, key=lambda record: record["case"]))
        args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")

if __name__ == "__main__":
    main()

