"""Audit every returned plan and replay all stored replacement calls from the raw inputs."""
import importlib.util
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "src/engine"
MANAGER = ROOT / "managerial"
spec = importlib.util.spec_from_file_location("production_physical_audit", ENGINE / "audit.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def read(p):
    return json.loads(p.read_text())


def save(p, data):
    p.write_text(json.dumps(data, indent=2) + "\n")


def replay(d, raw, w):
    from bisect import bisect_right
    from itertools import accumulate
    ends = list(accumulate(length for a,length in d["runs"]))
    failed = set(map(tuple, w["failed"]))
    assert w["crash"] == 0 and len(failed) == len(w["failed"]) <= w["evaluated_g"]
    if w["failure_family"] == "single":
        assert len({p for p,r in failed}) == len(failed)
    assert all(0 <= p < len(d["masks"]) and 0 <= r < len(d["beta"][p]) for p,r in failed)
    nominal = worst = 0
    indexed = set()
    before, after = set(), set()
    for u, (h, team) in enumerate(raw["plan"]):
        a = d["runs"][bisect_right(ends, h)][0]
        val = d["d"][u][a] + sum(d["alpha"][u][p][a] for p in team)
        nominal += val
        worst += val
        indexed.update((u,h,p) for p in team)
    for u,h,p,r,s in w["calls"]:
        indexed.remove((u,h,p))
        assert (p,s) not in failed and ((p,r) in failed or r == s)
        assert (h,p,r) not in before and (h,p,s) not in after
        before.add((h,p,r))
        after.add((h,p,s))
        a = d["runs"][bisect_right(ends, h)][0]
        nominal += d["beta"][p][r][a]
        worst += d["beta"][p][s][a]
    assert not indexed and nominal == w["nominal"] == raw["nominal"] and worst == w["worst"]


def main():
    # Original release auditor on both backends, including its independent worst-set search.
    core = audit.main()
    assert not core["errors"], core["errors"]
    save(ENGINE/"physical_audit.json", core)
    managerial_spec = read(ROOT/"preregistered_managerial.json")
    meta = {x["id"]:x for x in managerial_spec["matrix"]}
    witnesses = []
    for line in (ENGINE/"physical_witnesses.jsonl").read_text().splitlines():
        w = json.loads(line)
        w.update(evaluated_g=w["g"], failure_family="single" if w["model"]=="r2" else "multi", role="returned_plan")
        witnesses.append(w)
    for f in sorted((MANAGER/"results_cpp").glob("*.json")):
        r = read(f)
        if r["status"] != "optimal":
            assert "plan" not in r
            continue
        ident, model, g = r["id"], r["model"], r["g"]
        d = read(ROOT/"managerial_inputs"/(ident+".json"))
        a = audit.Physical(d, r["plan"], r["copies"])
        w = a.risk(g, model=="r2", True)
        assert (w["nominal"] if model=="r1" else w["worst"]) == r["objective"] and w["nominal"] == r["nominal"]
        witnesses.append(dict(id=ident, method="cpp", model=model, g=g, evaluated_g=g, role="returned_plan",
                              failure_family="single" if model=="r2" else "multi", **w))
        if r["suite"]=="m2" and (model=="r1" or g==len(d["masks"])):
            for actual in meta[ident]["budgets"]:
                w=a.risk(actual, True, True)
                witnesses.append(dict(id=ident, method="cpp", model=model, g=g, evaluated_g=actual,
                                      role="heuristic_at_actual_budget", failure_family="single", **w))
        audit.Physical.local.cache_clear()
    expected = {}
    for out, inputs in [(ENGINE, ENGINE/"inputs"), (MANAGER, ROOT/"managerial_inputs")]:
        for backend in ["cbc","cpp"]:
            for path in (out/("results_"+backend)).glob("*.json"):
                r=read(path)
                if "plan" in r or r["status"]=="optimal":
                    assert r["status"]=="optimal" and r["plan"]
                    key=(backend,r["id"],r["model"],r["g"])
                    assert key not in expected
                    expected[key]=(r, inputs/(r["id"]+".json"))
    returned=Counter()
    count=Counter()
    with (ROOT/"physical_witnesses.jsonl").open("w") as stream:
        for w in witnesses:
            key=tuple(w[k] for k in ("method","id","model","g"))
            r,path=expected[key]
            replay(read(path),r,w)
            if w["role"]=="returned_plan":
                returned[key]+=1
            count[(r["suite"],w["method"],w["role"])]+=1
            stream.write(json.dumps(w,separators=(",",":"))+"\n")
    assert set(returned)==set(expected) and all(n==1 for n in returned.values())
    totals=dict(returned_plans=len(expected), witnesses=len(witnesses), additional_policy_revaluations=len(witnesses)-len(expected),
                replay_errors=0, missing_witnesses=0, breakdown={"|".join(k):v for k,v in sorted(count.items())},
                witness_schema=["task","physical_slot","profile","nominal_local_copy","surviving_local_copy"],
                costs="Integer cost units. failed uses [profile,local_copy]. evaluated_g is the budget for the witness; g is the generating optimization budget.")
    save(ROOT/"physical_coverage.json",totals)
    return totals


if __name__=="__main__":
    print(main())
