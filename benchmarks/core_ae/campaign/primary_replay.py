# Raw reply enrichment and independent verifier replay from the benchmark's primary reproducibility source.
# Original source SHA-256: b7cd97a5682822241e28d9860b3910368d59cb59fc34511be84f5b3ebe820a70
import collections
from fractions import Fraction
from benchmark import methods
from disruptions import apply
from verifier import verify

def enrich(rows):
    opt=next((Fraction(r["cost"]) for r in rows if r["method"] in ("RF-ITS","Full","exact_weighted","adaptive","MILP-TI","MILP-ET")
              and r["status"]=="OPTIMAL" and r["cost"] is not None),None)
    only_makespan=rows[0]["regime"]=="B2_forest"
    first=rows[0]
    for r in rows:
        r["opt_cost"]=str(opt) if opt is not None and not only_makespan else None
        cost=Fraction(r["cost"]) if r["cost"] is not None else None
        gap=cost-opt if cost is not None and opt is not None and not only_makespan else None
        r["delta_cost"]=str(gap) if gap is not None else None;r["delta_cost_float"]=float(gap) if gap is not None else None
        r["normalized_gap"]=float(gap/max(1,abs(opt))) if gap is not None else None
        r["exact_match"]=((cost==opt) if r["status"]=="OPTIMAL" and opt is not None and not only_makespan else None)
        if rows[0]["regime"]=="D":
            full=next(x for x in rows if x["method"]=="Full")
            r["full_solve_ms"]=full["engine_solve_ms"]
            # Core-to-core excludes raw model parsing from both. End-to-end full time is retained separately.
            if r["method"]=="Incremental":
                r["speedup"]=full["engine_solve_ms"]/r["repair_ms"] if r.get("repair_ms") and full["engine_solve_ms"] is not None else None
                r["speedup_with_cache_refresh"]=full["engine_solve_ms"]/(r["repair_ms"]+r["cache_refresh_ms"]) if r.get("repair_ms") and full["engine_solve_ms"] is not None else None
        else:
            comparable=all(x["status"] in ("OPTIMAL","FEASIBLE") for x in (first,r))
            r["speedup"]=r["solve_ms"]/first["solve_ms"] if comparable and first["solve_ms"] and r["solve_ms"] is not None else None
        if r["regime"]=="E" and r["method"]=="MILP-TI":
            r.setdefault("cbc_gap",None);r["timed_out"]=r["status"]=="TIME_LIMIT"
        if r["method"] in ("mga_weighted","mga_unweighted"):
            r["reported_bb_closed"]=r["bb_closed"];r["bb_closed"]=None

def audit_instance(s,d,p):
    got=collections.Counter(r["method"] for r in d["rows"]);mult=5 if s["regime"]=="D" else 1
    assert got=={m:mult for m in methods(s)},(s,got)
    assert d["spec"]==s
    if s["regime"]=="C2_micro":return 0,0
    rr=d["replies"]; checks={};fail=[]
    def audit(key,res):
        if res.get("plan") or res["status"] in ("FEASIBLE","OPTIMAL"):
            check=verify(p,s["H"],res);checks[key]=check
            if not check["valid"]:fail.append([key,check])
    if s["regime"]=="D":
        audit("base_full",rr["base_full"]);audit("base_incremental",rr["incremental_stream"])
        for j,e in enumerate(rr["events"]):
            apply(p,e);audit(f"{j}-Incremental",rr["incremental_stream"]["repairs"][j])
            for m,res in rr[f"event_{j+1}"].items():audit(f"{j}-{m}",res)
    else:
        for m,res in rr.items():audit(m,res)
    assert checks==d["checks"],(s["id"],"replay differs")
    return len(checks)-len(fail),len(fail)
