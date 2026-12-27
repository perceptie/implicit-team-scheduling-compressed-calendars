from collections import Counter,defaultdict
from pathlib import Path
from statistics import median,quantiles
import csv,hashlib,json
ROOT=Path(__file__).resolve().parent
def read(f):return json.loads((ROOT/f).read_text())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def count(xs):return dict(Counter(xs))
def stats(xs):
    xs=[x for x in xs if x is not None]
    if not xs:return dict(n=0,median=None,q1=None,q3=None)
    q=quantiles(xs,n=4,method="inclusive") if len(xs)>1 else [xs[0]]*3
    return dict(n=len(xs),median=median(xs),q1=q[0],q3=q[2])
def pct(x,b): return 100*(x-b)/b if x is not None and b is not None and b>0 else None
def collect():
    spec=read("preregistered.json");phys=read("physical_metrics.json")
    assert digest(ROOT/"preregistered.json")== (ROOT/"preregistration.sha256").read_text().split()[0]
    result={};counts={};diff=[];allrows=defaultdict(list);speed=defaultdict(list);statuses=defaultdict(list)
    for backend in ["cpp","cbc"]:
        rows=[json.loads(f.read_text()) for f in (ROOT/("results_"+backend)).glob("*.json")]
        result[backend]={(r["id"],r["model"],r["g"]):r for r in rows}
        counts[backend]=count(r["status"] for r in rows)
    def pkey(ident,m,g):return phys.get(f"cpp|{ident}|{m}|{g}",{})
    for rec in spec["matrix"]:
        ident=rec["id"];s=rec["suite"];path=ROOT/"inputs"/(ident+".json")
        assert digest(path)==rec["sha256"]
        d=json.loads(path.read_text());P=len(d["masks"]);L=len(d["d"][0])
        if s=="reg":continue
        for g in rec["budgets"]:
            row=dict(id=ident,n=len(d["needs"]),profiles=P,H=sum(k for a,k in d["runs"]),labels=L,gamma=g,
                     min_copies=min(map(len,d["beta"])),max_copies=max(map(len,d["beta"])),
                     mixed_profile_count=sum(any((r[a]-t[a])*(r[b]-t[b])<0 for r in rate for t in rate for a in range(L) for b in range(a)) for rate in d["beta"]))
            for m in rec["models"]:
                col=lambda k,v:row.__setitem__(m+"_"+k,v)
                x=result["cpp"][ident,m,g];y=result["cbc"][ident,m,g];p=pkey(ident,m,g)
                for prefix,record in [("cpp",x),("cbc",y)]:
                    for k in ["status","objective","nominal","sec"]:col(prefix+"_"+k,record.get(k))
                col("cut_size",len(x["cut"]) if "cut" in x else None);col("route",x.get("route"));col("threshold_calls",x.get("threshold_calls"))
                if m=="multi":col("pareto_size",len(x.get("pareto",[])))
                certified=x["status"] in {"optimal","infeasible"} and y["status"] in {"optimal","infeasible"}
                matched=(x["status"],x.get("objective"),x.get("nominal"))==(y["status"],y.get("objective"),y.get("nominal"))
                col("comparison","match" if certified and matched else ("discrepancy" if certified else y["status"]))
                if certified and not matched:diff.append([s,ident,m,g])
                ratio=y["sec"]/x["sec"] if x["status"]==y["status"]=="optimal" and matched else None
                col("paired_speedup",ratio);speed[s,m].append(ratio);statuses[s,m].append((x["status"],y["status"],certified and matched))
                col("audited_worst",p.get("worst"));col("verified_scenarios",p.get("total"));col("robust_plan_crashes",p.get("crash"))
                if s=="full":
                    kind="single" if m=="r2" else "multi";nom=pkey(ident,"r1",0);risk=nom.get(f"{kind}_{g}",{})
                    col("nominal_plan_crashes",risk.get("crash"));col("nominal_plan_scenarios",risk.get("total"))
                    col("nominal_premium_pct",pct(p.get("nominal"),nom.get("nominal")))
                    col("worst_vs_nominal_opt_pct",pct(p.get("worst"),nom.get("nominal")))
                    col("worst_vs_own_nominal_pct",pct(p.get("worst"),p.get("nominal")))
                    if m=="r2":
                        for label,other in [("uniform_r1",pkey(ident,"r1",1)),("r2_all",pkey(ident,"r2",P))]:
                            price=other.get(f"single_{g}",{}).get("worst");col(label+"_worst",price);col(label+"_saving_pct",(100*(price-p["worst"])/price if price and p else None))
            allrows[s].append(row)
    summaries={}
    for s,rows in allrows.items():
        with (ROOT/f"suite_r_{s}.csv").open("w",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
        for m in ["r1","r2"]+(["multi"] if s=="full" else []):
            pairs=statuses[s,m];summaries[s+"_"+m]=dict(cpp=count(x for x,y,z in pairs),cbc=count(y for x,y,z in pairs),
                match=sum(z for x,y,z in pairs),paired_speedup=stats(speed[s,m]),cpp_ms=stats(r[m+"_cpp_sec"]*1000 for r in rows))
    horizon=[]
    for rep in range(5):
        for g in [1,3]:
            for m in ["r1","r2"]:
                values={(r[m+"_cpp_objective"],r[m+"_cpp_nominal"],r[m+"_audited_worst"]) for r in allrows["horizon"] if int(r["id"].split("-")[1])==rep and r["gamma"]==g}
                horizon.append(dict(rep=rep,g=g,model=m,invariant=len(values)==1,tuples=sorted(values)))
    cash={}
    for m in ["r1","r2","multi"]:
        for g in [0,1,2,3,5]:
            xs=[r for r in allrows["full"] if r["gamma"]==g]
            fields=["nominal_premium_pct","worst_vs_nominal_opt_pct","worst_vs_own_nominal_pct"]
            if m=="r2":fields+=["uniform_r1_saving_pct","r2_all_saving_pct"]
            v={col:stats(r[m+"_"+col] for r in xs) for col in fields}
            for k in ["nominal_plan_crashes","nominal_plan_scenarios","robust_plan_crashes","verified_scenarios"]:
                v[k]=sum((r[m+"_"+k] or 0) for r in xs)
            v["nominal_plan_with_any_crash"]=sum(bool(r[m+"_nominal_plan_crashes"]) for r in xs)
            v["nominal_plan_count"]=sum(r[m+"_nominal_plan_scenarios"] is not None for r in xs)
            cash[f"{m}_{g}"]=v
    reg=read("regression.json");local=read("local_regression.json");diag=read("diagnostics.json");physical=read("physical_audit.json")
    audit=dict(input_sha256=digest(ROOT/"preregistered.json"),input_counts=count(r["suite"] for r in spec["matrix"]),paired_rows={k:len(v) for k,v in allrows.items()},
               solver_outcomes=counts,regression_matches=sum(r["match"] for r in reg),regression_cases=len(reg),
               local_oracle_matches=sum(r["local-mip_match"] and r["local-dp_match"] for r in local[:90]),local_oracle_cases=90,
               local_extra_matches=sum(r["local-mip_match"] and r["local-dp_match"] for r in local[90:]),
               pareto_matches=sum(r["match"] for r in diag["pareto"]),global_rational_matches=sum(r["match"] for r in diag["rational"]),
               wide_matches=sum(r["match"] for r in read("wide_validation.json")),release_outputs=read("release_comparison.json"),physical=physical,paired_discrepancies=diff,metrics=summaries,full_metrics=cash,horizon=horizon)
    (ROOT/"audit.json").write_text(json.dumps(audit,indent=2)+"\n")
    return audit,allrows
if __name__=="__main__":collect()
