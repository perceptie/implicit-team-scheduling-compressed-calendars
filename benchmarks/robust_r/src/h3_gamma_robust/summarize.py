"""Produce exactness checks, raw frontier and aggregated report inputs from the saved results."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
from statistics import mean,median
from audit import evaluate

def rows(file):
    return [json.loads(s) for s in Path(file).read_text().splitlines()]
def save_csv(file,items):
    with open(file,"w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=items[0])
        writer.writeheader()
        writer.writerows(items)

G=(0,1,2,3,5)
mdata={p.stem:json.loads(p.read_text()) for p in sorted(Path("missions").glob("*.json"))}
for name,h in json.loads(Path("input_manifest.json").read_text())["inputs"]:
    assert hashlib.sha256((Path("missions")/name).read_bytes()).hexdigest()==h
cpp={r["id"]:r for r in json.loads(Path("nominal_cpp.json").read_text())["rows"]}
dp={(r["id"],r["model"],r["g"]):r for f in ["dp.jsonl","multi_dp.jsonl"] for r in rows(f)}
br={(r["id"],r["model"]):r for r in rows("brute.jsonl")}
milp=rows("milp.jsonl")
full_milp=rows("full_milp.jsonl")
for r in milp+full_milp:
    key=(r["id"],r["model"],r["g"])
    d=dp[key]
    assert r["status"] in {"optimal","infeasible"}
    assert (r["status"]=="optimal")==bool(d["plan"]) and r["objective"]==d["objective"],key
    if key[:2] in br:
        assert br[key[:2]]["values"][key[2]]==[d["objective"],d["nominal"]],key
for id,r in cpp.items():
    assert r["nominal"]==dp[id,"r2",0]["nominal"]
full=[id for id in mdata if id.endswith("-full")]
front=[]
for id in full:
    d=mdata[id]
    P=len(d["masks"])
    cpprow=cpp[id]
    denom=cpprow["nominal"]
    naive=dp[id,"r1",1]
    over=dp[id,"r2",P]
    for g in G:
        r=dp[id,"r2",g]
        cost=r["objective"]
        info=cpprow["risk_grid"][str(g)]
        multi=cpprow["multi_grid"][str(g)]
        def cost_at(plan,g):
            return max(evaluate(d,plan,g,"r2",False)) if plan is not None else None
        naive_worst=cost_at(naive["plan"],g)
        over_worst=cost_at(over["plan"],g)
        front.append(dict(id=id,g=g,n=len(d["needs"]),profiles=P,m=sum(map(len,d["beta"])),nom0=denom,
                          nominal=r["nominal"],worst=cost,por=(100*(r["nominal"]-denom)/denom if cost is not None else None),
                          r1_nom=dp[id,"r1",g]["nominal"],multi_worst=dp[id,"multi",g]["objective"],
                          r2_naive_nom=naive["nominal"],r2_naive_worst=naive_worst,r2_all_nom=over["nominal"],r2_all_worst=over_worst,
                          changed_teams=(sum(set(t)!=set(tt) for (h,t),(hh,tt) in zip(cpprow["plan"],r["plan"])) if cost is not None else None),
                          possible=info["upto_total"],crash=info["upto_crash"],spike=info["upto_spike"],
                          worst_finite=info["worst_finite"],exact_possible=info["exact_total"],exact_crash=info["exact_crash"],
                          multi_possible=multi["upto_total"],multi_crash=multi["upto_crash"],dp_sec=r["sec"]))
save_csv("mission_frontier.csv",front)
summ=[]
for g in G:
    rr=[r for r in front if r["g"]==g]
    ok=[r for r in rr if r["worst"] is not None]
    nt=sum(r["possible"] for r in rr)
    cr=sum(r["crash"] for r in rr)
    sp=sum(r["spike"] for r in rr)
    paired=[r for r in ok if r["r2_all_worst"] is not None]
    summ.append(dict(g=g,n_ok=len(ok),survivable_r1=sum(r["r1_nom"] is not None for r in rr),
                     nominal_crash_missions=sum(r["crash"]>0 for r in rr),scenarios=nt,crash=cr,
                     nominal_mean_crash=mean(100*r["crash"]/r["possible"] for r in rr),
                     nominal_pooled_crash=100*cr/nt,conditional_spikes=100*sp/(nt-cr),n_spikes=sp,
                     multi_mean_crash=mean(100*r["multi_crash"]/r["multi_possible"] for r in rr),
                     median_largest_finite=median(100*(r["worst_finite"]/r["nom0"]-1) for r in rr),
                     por_median=median(r["por"] for r in ok),por_min=min(r["por"] for r in ok),por_max=max(r["por"] for r in ok),
                     worst_premium=median(100*(r["worst"]/r["nom0"]-1) for r in ok),
                     naive_improved=sum(r["r2_naive_worst"]>r["worst"] for r in paired),
                     all_improved=sum(r["r2_all_worst"]>r["worst"] for r in paired),
                     max_save_vs_all=max(100*(1-r["worst"]/r["r2_all_worst"]) for r in paired),
                     median_save_vs_all=median(100*(1-r["worst"]/r["r2_all_worst"]) for r in paired),
                     max_save_vs_naive=max(100*(1-r["worst"]/r["r2_naive_worst"]) for r in paired),
                     improved_teams=sum(r["changed_teams"]>0 for r in ok),
                     dp_ms=median(1000*r["dp_sec"] for r in ok)))
save_csv("frontier_summary.csv",summ)
times=[]
for source,subset in [("tiny",milp),("full",full_milp)]:
    for g in G:
        sel=[r for r in subset if r["model"]=="r2" and r["g"]==g]
        ds=[dp[r["id"],"r2",g]["sec"] for r in sel]
        ms=[r["sec"] for r in sel]
        times.append(dict(group=source,g=g,n=len(sel),optimal=sum(r["status"]=="optimal" for r in sel),
                          rf_median_ms=median(ds)*1000,milp_median_ms=median(ms)*1000,
                          paired_ratio=median(m/d for m,d in zip(ms,ds))))
save_csv("runtime_summary.csv",times)
print("small",[(model,dict(Counter(r["status"] for r in milp if r["model"]==model))) for model in ("r1","r2","multi")])
print("brute_schedules",sum(r["count"] for (id,model),r in br.items() if model=="r2"))
print("multi_deep",[(r["g"],r["nominal"],r["objective"]) for (id,model,g),r in dp.items() if "deep" in id and model=="multi"])
print("cpp",len(cpp),"budgeted DP",len([k for k in dp if k[1]=="multi"]))

