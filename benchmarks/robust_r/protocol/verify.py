"""Check expected cells, model pairings, input custody, preregistration and audit coverage."""
import csv
import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENG = ROOT/"src/engine"


def read(p):
    return json.loads(p.read_text())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read_csv(name):
    with (ROOT/name).open(newline="") as stream:
        return list(csv.DictReader(stream))


def verify():
    from physical_review import replay
    core=read(ENG/"preregistered.json")
    manager=read(ROOT/"preregistered_managerial.json")
    freeze=read(ROOT/"freeze_verified_before_solving.json")
    env=read(ROOT/"environment.json")
    a=read(ROOT/"audit.json")
    gate=read(ROOT/"regression_gate.json")
    for k,n in dict(fresh_h3=105,frozen_h3=105,local=94,pareto=35,rational=4,wide=20).items():
        assert gate[k]=={"passed":n,"count":n}
    assert datetime.fromisoformat(manager["frozen_utc"]) <= datetime.fromisoformat(freeze["utc"])
    assert freeze["core_sha256"]==sha(ENG/"preregistered.json")==manager["frozen_core_sha256"]==(ENG/"preregistration.sha256").read_text().split()[0]
    assert freeze["managerial_sha256"]==sha(ROOT/"preregistered_managerial.json")==(ROOT/"preregistration_managerial.sha256").read_text().split()[0]
    assert sha(ENG/"freeze.py")==core["seed_recipe"]
    assert sha(ROOT/"protocol/freeze_managerial.py")==manager["generator_sha256"]
    assert sha(ROOT/"protocol/run_suite.py")==env["runner_sha256"]
    for name,h in core["h3"].items():
        assert sha(ROOT/"src/h3_gamma_robust"/name)==h
    for name,h in env["headers"].items():
        assert sha(ROOT/"src/cpp"/name)==h
    for name,h in env["engine_sources"].items():
        assert sha(ENG/name)==h
    for name in ["robust_rf","robust_rf_wide"]:
        if (ENG/name).exists():
            assert sha(ENG/name)==env[name+"_sha256"]
    assert len(list((ENG/"local_fixtures").glob("*.json")))==94 and len(list((ENG/"diagnostic_fixtures").glob("*.json")))==8
    assert env["solver_affinities"]==list(range(32,48)) and set(env["thread_env"].values())=={"1"}
    assert env["cbc_threads"]==0 and env["cbc_total_seconds"]==60 and env["horizon_guard"]==200
    pairs=Counter()
    expected=set()
    finite=set()
    cores=set()
    origin=[]
    for suite_rows,inputs,out in [(core["matrix"],ENG/"inputs",ENG),(manager["matrix"],ROOT/"managerial_inputs",ROOT/"managerial")]:
        for row in suite_rows:
            ident,suite=row["id"],row["suite"]
            path=inputs/(ident+".json")
            assert row["sha256"]==sha(path)
            d=read(path)
            cases={(m,g) for m in row["models"] for g in row["budgets"]}
            aux=set()
            if suite in ("m2","full"):
                aux.add(("r2",len(d["masks"])))
            if suite=="m2":
                aux.add(("r1",1))
            for m,g in cases|aux:
                backends=["cpp","cbc"] if suite in ("full","horizon","scale") and (m,g) in cases else ["cpp"]
                previous=None
                for b in backends:
                    f=out/("results_"+b)/f"{ident}__{m}__{g}.json"
                    expected.add(f)
                    r=read(f)
                    assert (r["id"],r["model"],r["g"],r["suite"])==(ident,m,g,suite)
                    assert r["core"] in env["solver_affinities"]
                    assert previous is None or previous==r["core"]
                    previous=r["core"]
                    cores.add(r["core"])
                    origin.append(r["started_utc"])
                    assert r["status"] in ("optimal","infeasible","horizon_guard","limit") if b=="cbc" else r["status"] in ("optimal","infeasible")
                    H=sum(l for t,l in d["runs"])
                    assert (r["status"]=="horizon_guard")==bool(b=="cbc" and suite=="horizon" and H>200)
                    if r["status"]=="optimal":
                        finite.add((b,ident,m,g))
                    if b=="cbc":
                        c=read(out/"results_cpp"/f.name)
                        if r["status"] in ("infeasible","optimal"):
                            assert (r["status"],r.get("objective"),r.get("nominal"))==(c["status"],c.get("objective"),c.get("nominal"))
                        pairs[suite,r["status"]]+=1
    actual=set()
    for d in (ENG,ROOT/"managerial"):
        for b in ("cpp","cbc"):
            actual.update((d/("results_"+b)).glob("*.json"))
    assert expected==actual and len(actual)==1861
    assert min(origin)>=freeze["utc"] and sorted(cores)==env["solver_affinities"]
    assert pairs["full","optimal"]==208 and pairs["full","infeasible"]==92
    assert len(a["horizon"])==20 and all(h["invariant"] and len(h["tuples"])==1 and None not in h["tuples"][0] for h in a["horizon"])
    assert not a["paired_discrepancies"]
    for stem,n in [("full",100),("horizon",50),("scale",54),("managerial_m1",480),("managerial_m2",160)]:
        rows=read_csv(f"suite_r_{stem}.csv")
        assert len(rows)==n
    assert a["full_pooled_speedup"]["n"]==208
    # Confirm treatment isolation directly on the raw JSON.
    for rep in range(10):
        for family in ("m1","m2"):
            group=[r for r in manager["matrix"] if r["suite"]==family and r["replicate"]==rep]
            assert len(group)==4
            ds=[read(ROOT/"managerial_inputs"/(r["id"]+".json")) for r in group]
            for i,d in enumerate(ds):
                assert len(d["needs"])==30 and 10<=len(d["masks"])<=12 and len(d["runs"])==2
                assert all(d[k]==ds[0][k] for k in ("needs","masks","runs","allowed","d","alpha","seed"))
                for p,rates in enumerate(d["beta"]):
                    assert len(rates)==group[i]["depth"]
                    assert (rates[0][0]-rates[1][0])*(rates[0][1]-rates[1][1])<0
                    if family=="m1":
                        assert rates==ds[-1]["beta"][p][:len(rates)]
                    else:
                        for col in zip(*rates):
                            x,y,z=sorted(col)
                            assert 10*y==round(group[i]["spread"]*10)*x and z-y==y-x
    got=Counter()
    revalued=Counter()
    for line in (ROOT/"physical_witnesses.jsonl").open():
        w=json.loads(line)
        key=tuple(w[k] for k in ("method","id","model","g"))
        assert key in finite and w["crash"]==0 and w["calls"]
        b,ident,m,g=key
        out,inputs=(ROOT/"managerial",ROOT/"managerial_inputs") if ident.startswith(("M1-","M2-")) else (ENG,ENG/"inputs")
        replay(read(inputs/(ident+".json")),read(out/("results_"+b)/f"{ident}__{m}__{g}.json"),w)
        if w["role"]=="returned_plan":
            got[key]+=1
        else:
            revalued[(*key,w["evaluated_g"])]+=1
    required_revaluations={(*key,q) for key in finite if key[1].startswith("M2-") and (key[2]=="r1" or key[3]>=10) for q in (1,2,3,5)}
    assert set(got)==finite and all(n==1 for n in got.values())
    assert set(revalued)==required_revaluations and all(n==1 for n in revalued.values())
    assert len(got)==a["physical"]["returned_plans"] and len(got)+len(revalued)==a["physical"]["witnesses"]
    return dict(raw_solver_records=len(actual), verified_cores=sorted(cores), physical_plans=len(finite), heuristic_reevaluations=len(revalued),
                first_solve_utc=min(origin), paired_statuses={"|".join(k):v for k,v in sorted(pairs.items())})


if __name__=="__main__":
    print(json.dumps(verify(),ensure_ascii=False,indent=2))
