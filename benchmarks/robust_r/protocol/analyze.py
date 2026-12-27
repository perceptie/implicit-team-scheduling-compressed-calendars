"""Aggregate prespecified paired estimands and package the production core tables."""
import csv
import hashlib
import importlib.util
import json
import shutil
from collections import Counter
from pathlib import Path
from statistics import mean, median, quantiles

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "src/engine"


def read(p):
    return json.loads(p.read_text())


def save(p, v):
    p.write_text(json.dumps(v, indent=2, allow_nan=False)+"\n")


def summarize(values):
    xs=[v for v in values if v is not None]
    return dict(n=len(xs),mean=mean(xs) if xs else None,median=median(xs) if xs else None,
                min=min(xs) if xs else None,max=max(xs) if xs else None)


def pct(x, base):
    return 100*(x-base)/base if x is not None and base is not None and base>0 else None


def writecsv(p, rows):
    with p.open("w",newline="") as stream:
        w=csv.DictWriter(stream,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def core_tables():
    # The historical collector expects build provenance in release_comparison.json.
    # This run times the freshly compiled production release only.
    env=read(ROOT/"environment.json")
    save(ENGINE/"release_comparison.json",dict(protocol="One fresh build, no second timing release",
         binary_sha256=env["robust_rf_sha256"], wide_binary_sha256=env["robust_rf_wide_sha256"]))
    spec=importlib.util.spec_from_file_location("production_summary",ENGINE/"summarize.py")
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    audit,tables=mod.collect()
    expected={"full":(100,3),"horizon":(50,2),"scale":(54,2)}
    for suite,(n,models) in expected.items():
        assert len(tables[suite])==n
        shutil.copyfile(ENGINE/f"suite_r_{suite}.csv",ROOT/f"suite_r_{suite}.csv")
    rows=tables["full"]
    ratios=[r[m+"_paired_speedup"] for r in rows for m in ("r1","r2","multi") if r[m+"_paired_speedup"] is not None]
    q=quantiles(ratios,n=4,method="inclusive")
    audit["full_pooled_speedup"]=dict(n=len(ratios),median=median(ratios),q1=q[0],q3=q[2])
    audit["regression_gate"]=read(ROOT/"regression_gate.json")
    for label in ["horizon","scale"]:
        stats=Counter(r[m+"_comparison"] for r in tables[label] for m in ["r1","r2"])
        audit[label+"_comparisons"]=dict(stats)
    return audit


def main():
    audit=core_tables()
    spec=read(ROOT/"preregistered_managerial.json")
    xs=[read(p) for p in (ROOT/"managerial/results_cpp").glob("*.json")]
    result={(r["id"],r["model"],r["g"]):r for r in xs}
    assert len(result)==len(xs)==720
    witnesses={}
    for line in (ROOT/"physical_witnesses.jsonl").open():
        w=json.loads(line)
        if w["id"].startswith(("M1-","M2-")):
            key=(w["id"],w["model"],w["g"],w["role"],w["evaluated_g"])
            assert key not in witnesses
            witnesses[key]=w
    m1,m2=[],[]
    def finite(ident,m,g,actual=None):
        key=(ident,m,g,"returned_plan" if actual is None else "heuristic_at_actual_budget",g if actual is None else actual)
        w=witnesses.get(key,{})
        r=result[ident,m,g]
        assert bool(w)==(r["status"]=="optimal")
        return r,w
    def meta(rec):
        ident=rec["id"]
        d=read(ROOT/"managerial_inputs"/(ident+".json"))
        return dict(id=ident,replicate=rec["replicate"],seed=d["seed"],tasks=len(d["needs"]),profiles=len(d["masks"]),
                    shifts=len(d["runs"]),depth=rec["depth"])
    for rec in spec["matrix"]:
        ident=rec["id"]
        head=meta(rec)
        for g in rec["budgets"]:
            if rec["suite"]=="m1":
                for m in rec["models"]:
                    r,w=finite(ident,m,g)
                    _,nom=finite(ident,m,0)
                    if rec["depth"]>2:
                        prev,pw=finite(f"M1-{rec['replicate']:02d}-m{rec['depth']-1}",m,g)
                    else:
                        prev,pw={},{}
                    old=pw.get("worst")
                    new=w.get("worst")
                    change=old-new if old is not None and new is not None else None
                    if change is not None:
                        assert change>=0
                    if pw:
                        assert w
                    m1.append(dict(**head,gamma=g,model=m,status=r["status"],cpp_sec=r["sec"],baseline_nominal=nom.get("nominal"),
                                   plan_nominal=w.get("nominal"),worst=new,nominal_premium_pct=pct(w.get("nominal"),nom.get("nominal")),
                                   worst_increase_pct=pct(new,nom.get("nominal")),worst_over_own_nominal_pct=pct(new,w.get("nominal")),
                                   prior_depth_status=prev.get("status"),prior_worst=old,marginal_reduction_units=change,
                                   marginal_reduction_pct=100*change/old if change is not None else None,
                                   newly_feasible=(bool(w) and prev.get("status")=="infeasible") if prev else None,
                                   surviving_scenarios=w.get("total")))
            else:
                p=head["profiles"]
                r,w=finite(ident,"r2",g)
                naive,wn=finite(ident,"r1",1,g)
                af,wa=finite(ident,"r2",p,g)
                assert r["status"]==naive["status"]==af["status"]
                v,vn,va=w.get("worst"),wn.get("worst"),wa.get("worst")
                if w:
                    assert v<=min(vn,va)
                m2.append(dict(**head,spread=rec["spread"],regime=rec["regime"],gamma=g,aware_status=r["status"],
                               naive_status=naive["status"],allfail_status=af["status"],aware_nominal=w.get("nominal"),
                               naive_nominal=wn.get("nominal"),allfail_nominal=wa.get("nominal"),aware_worst=v,
                               naive_worst_at_gamma=vn,allfail_worst_at_gamma=va,naive_saving_units=vn-v if w else None,
                               allfail_saving_units=va-v if w else None,naive_saving_pct=100*(vn-v)/vn if w else None,
                               allfail_saving_pct=100*(va-v)/va if w else None,allfail_design_gamma=p,
                               aware_cpp_sec=r["sec"],naive_cpp_sec=naive["sec"],allfail_cpp_sec=af["sec"]))
    assert len(m1)==480 and len(m2)==160
    grid={}
    for m in ["r2","multi"]:
        for g in range(6):
            by_depth={}
            for dep in [2,3,4,5]:
                cells=[r for r in m1 if (r["model"],r["gamma"],r["depth"])==(m,g,dep)]
                assert len(cells)==10
                survive=sum(r["status"]=="optimal" for r in cells)
                unresolved=sum(r["status"] not in ("optimal","infeasible") for r in cells)
                for r in cells:
                    r["cohort_survival_pct"]=100*survive/len(cells)
                by_depth[dep]=dict(finite=survive,n=len(cells),survival_pct=100*survive/len(cells),unresolved=unresolved,
                     newly_feasible=sum(bool(r["newly_feasible"]) for r in cells) if dep>2 else None,
                     **{k:summarize(r[k] for r in cells) for k in ("nominal_premium_pct","worst_increase_pct","worst_over_own_nominal_pct","marginal_reduction_pct","marginal_reduction_units")})
            elbow=next((d for d in [2,3,4] if all(v["newly_feasible"]==0 and v["unresolved"]==0 and
                       v["marginal_reduction_pct"]["n"]>0 and v["marginal_reduction_pct"]["mean"]<1
                       for depth,v in by_depth.items() if depth>d)),None)
            grid[m+"_"+str(g)]=dict(depths=by_depth,elbow=elbow)
    pricing={}
    for spread in [1.2,2,3.5,5]:
        for g in [1,2,3,5,None]:
            cells=[r for r in m2 if r["spread"]==spread and (g is None or r["gamma"]==g)]
            pricing[f"{spread:g}_{g if g is not None else 'all'}"]=dict(n=len(cells),naive=summarize(r["naive_saving_pct"] for r in cells),
                allfail=summarize(r["allfail_saving_pct"] for r in cells))
    writecsv(ROOT/"suite_r_managerial_m1.csv",m1)
    writecsv(ROOT/"suite_r_managerial_m2.csv",m2)
    audit.update(managerial=dict(input_sha256=hashlib.sha256((ROOT/"preregistered_managerial.json").read_bytes()).hexdigest(),
               m1_cases=len(m1),m2_comparisons=len(m2),m1_sizing=grid,m2_pricing=pricing,m2_unique_solves=240,
               managerial_solver_statuses=dict(Counter(r["status"] for r in xs))),physical=read(ROOT/"physical_coverage.json"))
    save(ROOT/"audit.json",audit)


if __name__=="__main__":
    main()
