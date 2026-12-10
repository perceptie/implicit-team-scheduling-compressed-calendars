"""Verify the requested experimental design and all agreement claims on the exported records."""
import collections,csv,gzip,hashlib,json
from fractions import Fraction
from pathlib import Path
from benchmark import OUT,SUITES,cached,methods
from structure import structure
from verifier import verify


def nonadditive_witness(p):
    groups=collections.defaultdict(list)
    for r,mask in enumerate(p["robot_skills"]):groups[mask].append(r)
    for mask,robots in groups.items():
        if len(robots)<2:continue
        # Consider only users for which the profile has a private skill witness.
        for label in p["availability"][0]:
            prev={}
            for u,need in enumerate(p["requirements"]):
                bits=[1<<j for j in range(need.bit_length()) if (1<<j)&need&mask]
                eligible=False
                for b in bits:
                    cover=mask
                    for m in groups:
                        if not m&b:cover|=m
                    if cover&need==need:eligible=True;break
                if not eligible:continue
                for k in robots[1:]:
                    diff=Fraction(p["c"][u][k][label])-Fraction(p["c"][u][robots[0]][label])
                    if k in prev and prev[k][1]!=diff:
                        return dict(users=[prev[k][0],u],copies=[robots[0],k],shift=label,
                                    price_differences=[str(prev[k][1]),str(diff)])
                    prev[k]=(u,diff)
    return None


def check_additive_calls(p):
    groups=collections.defaultdict(list)
    for r,mask in enumerate(p["robot_skills"]):groups[mask].append(r)
    labels=list(p["availability"][0])
    for mask,robots in groups.items():
        if len(robots)==1:continue
        users=[u for u,need in enumerate(p["requirements"]) if need&mask]
        if not users:continue
        anchor=robots[0];first=p["c"][users[0]]
        for a in labels:
            for r in robots[1:]:
                wear=first[r][a]-first[anchor][a]
                assert all(p["c"][u][r][a]-p["c"][u][anchor][a]==wear for u in users)


def main():
    summary=json.loads((OUT/"benchmark_summary.json").read_text())
    manifest=json.loads((OUT/"benchmark_manifest.json").read_text())["instances"]
    counts=collections.Counter();proofs={};calendars={};trajectories=collections.Counter()
    reasons=collections.Counter();rows=collections.defaultdict(list)
    for suite,name in SUITES.items():
        table=json.loads((OUT/(name+".json")).read_text())
        with (OUT/(name+".csv")).open() as f:
            crows=list(csv.DictReader(f))
            assert len(crows)==len(table)
            for a,b in zip(table,crows):
                assert (a["instance"],a["method"],a["status"])==(b["instance"],b["method"],b["status"])
                assert (a["cost"] or "")==b["cost"]
        for x in table:rows[x["instance"]].append(x)
    for s in manifest:
        reg=s["regime"];p=cached(OUT/s["input_file"]);m=s["structure"];rs=rows[s["id"]];counts[reg]+=1
        for tag in ("input","raw"):
            assert hashlib.sha256((OUT/s[tag+"_file"]).read_bytes()).hexdigest()==s[tag+"_sha256"]
        if reg!="C2_micro":
            recomputed=structure(p)
            assert json.loads(json.dumps(recomputed))=={k:m[k] for k in recomputed}
            assert all(not r.get("verifier_passed") is False for r in rs)
            if reg!="A3":check_additive_calls(p)
        if reg.startswith("A"):
            assert (m["H"],m["w"]) in [(16,2),(16,3)]
            if reg=="A1": assert m["tau"]==0 and m["lambda_count"]==3
            if reg=="A2": assert 1<=m["tau"]<=3 and 2<=m["tau_w"]<=7 and m["lambda_count"]==2
            if reg=="A3":
                assert m["tau_0"] in (1,2);witness=nonadditive_witness(p);assert witness,s["id"];proofs[s["id"]]=witness
            assert all(r["exact_match"] is not False for r in rs)
        elif reg=="B1":
            assert (m["n"],m["tau"],m["w"],m["lambda_count"])==(30,1,2,3)
            assert sum(p["availability"][0].values())==1 and p["availability"][0][p["runs"][-1]["type"]]
            a=cached(OUT/s["raw_file"])["replies"]["RF-ITS"]
            assert a["status"]=="OPTIMAL" and next(t for t in a["plan"] if t["task"]==0)["slot"]==m["H"]-1
            signature={k:v for k,v in p.items() if k!="runs"}
            sig=hashlib.sha256(json.dumps(signature,sort_keys=True,separators=(",",":")).encode()).hexdigest()
            assert calendars.setdefault(s["replicate"],sig)==sig
        elif reg=="B2_cost":assert (m["tau"],m["w"],m["lambda_count"])==(s["t"],2,3)
        elif reg=="B2_forest":assert (m["tau"],m["w"],m["lambda_count"])==(0,8,16)
        elif reg.startswith("B3"):
            assert (m["tau"],m["w"],m["lambda_count"])==(1,2,2)
            assert m[{"B3_forced":"max_forced","B3_copies":"max_multiplicity","B3_rank":"cycle_rank"}[reg]]==s["level"]
        elif reg=="C1":assert set(map(int,m["width_hist"]))==set(range(6))
        elif reg=="C2_e2e":
            assert all(r["central_width"]==s["D"] for r in rs) and m["lambda_count"]+1==s["B"]
            assert all(x["status"]=="OPTIMAL" for x in rs) and len({r["cost"] for r in rs})==1
        elif reg=="C2_micro":assert all(r["oracle_witness_verified"] for r in rs) and len({r["cost"] for r in rs})==1
        elif reg=="D":assert len([r for r in rs if r["method"]=="Incremental" and r["exact_match"]])==5
        elif reg=="E":
            assert (m["n"],m["P"],m["R_tot"],m["skills"],m["H"])==(s["n"],s["P"],s["R"],s["S"],s["H"])
            assert all(2<=need.bit_count()<=4 for need in p["requirements"])
            assert m["tau"]=={50:8,100:16,200:28,350:44,500:60}[s["n"]]
            for r in rs:
                if r["method"] not in ("RF-LNS","MS-LS"):continue
                seq=r["anytime"]
                for a,b in zip(seq,seq[1:]):assert a["seconds"]<=b["seconds"] and Fraction(a["cost"])>Fraction(b["cost"])
                assert not seq or r["cost"]==seq[-1]["cost"]
                assert not seq or seq[-1]["seconds"]<=r["budget_seconds"]+.1
                trajectories[r["method"]]+=1
                if r["method"]=="RF-LNS" and r["neighborhoods_solved"]:
                    assert r["neighborhood_min"]<=r["neighborhood_mean"]<=r["neighborhood_max"]
        for r in rs:reasons[r["status"]]+=1
    assert sum(counts.values())==895 and sum(reasons.values())==3615
    assert summary["verification_failures"]==0 and summary["incremental"]["optimal_matches"]==250
    assert summary["rf_cbc"]["pairs"]==summary["rf_cbc"]["matches"] and summary["local_oracle"]["unanimous_optima"]==120
    report=dict(instance_counts=dict(counts),statuses=dict(reasons),strict_nonadditive_A3_witnesses=proofs,
                B1_matched_input_without_runs=calendars,anytime_series=dict(trajectories),suite_design_checks_passed=True,
                csv_and_json_matched=True,raw_and_input_hashes_verified=2*sum(counts.values()))
    (OUT/"design_audit.json").write_text(json.dumps(report,indent=2)+"\n")
    print("Design audit passed",dict(counts),dict(trajectories))
if __name__=="__main__":main()

