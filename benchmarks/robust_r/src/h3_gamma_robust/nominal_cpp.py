"""Read-only benchmark of the frozen Phase-1 engine; independently price its raw witness."""
import hashlib
import json
import subprocess
import time
from fractions import Fraction
from pathlib import Path
from run import risk,G
from audit import evaluate

BINARY=Path("../../build/rf_its").resolve()
def convert(d):
    ids=[(p,r) for p,rr in enumerate(d["beta"]) for r in range(len(rr))]
    def label(row):
        return {str(a):x for a,x in enumerate(row)}
    raw=dict(robot_skills=[d["masks"][p] for p,r in ids],requirements=d["needs"],
             runs=[dict(type=str(a),length=g) for a,g in d["runs"]],
             availability=[label(row) for row in d["allowed"]],d=[label(row) for row in d["d"]],
             c=[[label([x+y for x,y in zip(d["alpha"][u][p],d["beta"][p][r])]) for p,r in ids]
                for u in range(len(d["needs"]))])
    return raw,ids

def main():
    output=[]
    for file in sorted(Path("missions").glob("*.json")):
        d=json.loads(file.read_text())
        raw,ids=convert(d)
        q=dict(problem=raw,deadline=sum(g for _,g in d["runs"]),mode="additive",objective="deadline",
               oracle_mode="adaptive",cut_mode="exact_weighted",seed=d["source"]["solver_seed"])
        start=time.perf_counter()
        proc=subprocess.run([str(BINARY),"--jsonl"],input=json.dumps(q)+"\n",text=True,
                            capture_output=True,check=True,timeout=30)
        elapsed=time.perf_counter()-start
        ans=json.loads(proc.stdout)
        assert ans["status"]=="OPTIMAL",ans
        assert sorted(v["task"] for v in ans["plan"])==list(range(len(raw["requirements"])))
        occupied=set()
        actual=0
        for v in ans["plan"]:
            u,h,robots=v["task"],v["slot"],v["robots"]
            a=v["type"]
            assert a==str([a for a,g in d["runs"] for _ in range(g)][h])
            actual+=raw["d"][u][a]
            for r in robots:
                assert (r,h) not in occupied
                occupied.add((r,h))
                actual+=raw["c"][u][r][a]
        assert actual==Fraction(ans["cost"])
        plan=[(v["slot"],sorted(ids[r][0] for r in v["robots"])) for v in sorted(ans["plan"],key=lambda v:v["task"])]
        nominal=risk(d,plan,0,"r2")["worst"]
        assert nominal==Fraction(ans["cost"])
        output.append(dict(id=d["id"],sec=elapsed,plan=plan,raw_plan=ans["plan"],nominal=nominal,
                           risk_grid={i:risk(d,plan,i,"r2") for i in G},
                           multi_grid={i:risk(d,plan,i,"multi") for i in G}))
    Path("nominal_cpp.json").write_text(json.dumps(dict(binary_sha256=hashlib.sha256(BINARY.read_bytes()).hexdigest(),
                                                     rows=output),separators=(",",":"))+"\n")
    print("nominal_cpp",len(output))
if __name__=="__main__":
    main()

