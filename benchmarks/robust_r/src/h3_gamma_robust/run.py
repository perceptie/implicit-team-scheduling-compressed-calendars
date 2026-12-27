"""All experiments are sequential. Set TMPDIR/affinity using run_remote.sh."""
import argparse
import json
import math
import os
import platform
import time
from collections import Counter
from pathlib import Path
import pulp
from audit import brute,evaluate
from robust_rf import Engine
from robust_milp import solve as milp

G=(0,1,2,3,5)
def log(file,row):
    with open(file,"a") as stream:
        stream.write(json.dumps(row,allow_nan=False,separators=(",",":"))+"\n")

def risk(data,plan,g,kind):
    dist=evaluate(data,plan,g,kind)
    nom=next(iter(dist[0]))
    one=dist[g]
    allcounts=sum(dist,Counter())
    finite=[x for x in allcounts if math.isfinite(x)]
    return dict(exact_total=sum(one.values()),exact_crash=one[math.inf],
                upto_total=sum(allcounts.values()),upto_crash=allcounts[math.inf],
                upto_spike=sum(n for x,n in allcounts.items() if math.isfinite(x) and 10*(x-nom)>=nom),
                worst_finite=max(finite),worst=None if allcounts[math.inf] else max(finite))

def run_dp(file,data):
    allg=sorted(set(G)|{len(data["beta"])})
    for model in ["r2","r1"]:
        for g in (allg if model=="r2" else G):
            start=time.perf_counter()
            res=Engine(data).solve(g,model)
            elapsed=time.perf_counter()-start
            row=dict(id=data["id"],model=model,g=g,sec=elapsed,**res)
            if res["plan"] is not None:
                rr=risk(data,res["plan"],g,model)
                assert rr["upto_crash"]==0
                assert (rr["worst"] if model=="r2" else risk(data,res["plan"],0,model)["worst"])==res["objective"]
                assert risk(data,res["plan"],0,model)["worst"]==res["nominal"]
                row.update(own_risk=rr)
                if model=="r2":
                    row["risk_grid"]={i:risk(data,res["plan"],i,"r2") for i in G}
                    if g==0:
                        row["multi_grid"]={i:risk(data,res["plan"],i,"multi") for i in G}
            log(file,row)

def run_milp(file,data,full):
    for model in (["r2"] if full else ["r2","r1","multi"]):
        for g in G:
            start=time.perf_counter()
            res=milp(data,g,model,limit=15 if full else 40)
            log(file,dict(id=data["id"],model=model,g=g,sec=time.perf_counter()-start,**res))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=["dp","brute","milp","full_milp"])
    args=parser.parse_args()
    assert len(os.sched_getaffinity(0))==1
    mode=args.mode
    file=Path(mode+".jsonl")
    file.write_text("")
    for path in sorted(Path("missions").glob("*.json")):
        data=json.loads(path.read_text())
        full=data["id"].endswith("-full")
        if mode=="dp":
            run_dp(file,data)
        elif mode=="brute" and not full:
            for model in ["r2","r1","multi"]:
                start=time.perf_counter()
                out,count=brute(data,5,model)
                log(file,dict(id=data["id"],model=model,values=out,count=count,sec=time.perf_counter()-start))
        elif mode=="milp" and not full:
            run_milp(file,data,False)
        elif mode=="full_milp" and full and data["source"]["replicate"]==1:
            run_milp(file,data,True)
    print(mode, len(file.read_text().splitlines()), flush=True)

if __name__=="__main__":
    main()

