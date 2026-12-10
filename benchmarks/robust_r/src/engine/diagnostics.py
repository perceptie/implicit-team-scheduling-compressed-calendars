"""Fresh independent Pareto frontiers and end-to-end rational/long-calendar diagnostics."""
import itertools,json,os,sys,subprocess
from fractions import Fraction as Q
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/"h3_gamma_robust"))
from audit import raw_teams,evaluate
def nondominated(front,v):
    if any(all(x<=y for x,y in zip(w,v)) for w in front):return
    front.difference_update([w for w in front if all(x<=y for x,y in zip(v,w))]);front.add(v)
def frontiers(d,budgets):
    slots=[a for a,g in d["runs"] for _ in range(g)]
    choices=[[(h,team) for h,a in enumerate(slots) if d["allowed"][u][a] for team in raw_teams(d,u)] for u in range(len(d["needs"]))]
    front={g:set() for g in budgets};examined=0
    for plan in itertools.product(*choices):
        examined+=1;score=evaluate(d,plan,max(budgets),"multi",False)
        for g in budgets:
            v=tuple(max(score[:j+1]) for j in range(g+1))
            if v[-1]!=float("inf"):nondominated(front[g],v)
    return front,examined
def main():
    assert len(os.sched_getaffinity(0))==1
    rows=[]
    for r in json.loads((ROOT/"preregistered.json").read_text())["matrix"]:
        if r["suite"]!="reg":continue
        ident=r["id"];d=json.loads((ROOT/"inputs"/(ident+".json")).read_text())
        front,n=frontiers(d,r["budgets"])
        for g,ref in front.items():
            out=json.loads((ROOT/"results_cpp"/f"{ident}__multi__{g}.json").read_text())
            got=set(map(tuple,out.get("pareto",[])));rows.append(dict(id=ident,g=g,examined=n,reference_size=len(ref),reported_size=len(got),match=got==ref))
    files=ROOT/"diagnostic_fixtures";files.mkdir(exist_ok=True)
    raw=dict(needs=[1,1,2],masks=[1,3],runs=[[0,3],[1,3]],allowed=[[True,True]]*3,
             d=[["-2/3",0],["1/4",0],[0,1]],alpha=[[[0,"1/2"],[0,1]]]*3,
             beta=[[["1/3",3],[2,"-2/3"],[4,"1/2"]],[[3,"1/4"],["-1/3",4],[5,"2/3"]]])
    def exact(x):
        if isinstance(x,list):return [exact(k) for k in x]
        return Q(x)
    q=dict(raw);q.update({k:exact(raw[k]) for k in ["alpha","beta","d"]})
    slots=[a for a,n in raw["runs"] for _ in range(n)]
    all_plans=itertools.product(*[[(h,t) for h in range(len(slots)) for t in raw_teams(q,u)] for u in range(len(raw["needs"]))])
    expected=None
    for plan in all_plans:
        v=evaluate(q,plan,1,"r2",False);cand=(max(v),v[0]);expected=cand if expected is None else min(cand,expected)
    extra=[]
    for name,runs in [("short",raw["runs"]),("long",[[0,10**12-3],[1,3]])]:
        raw["runs"]=runs;path=files/(name+".json");path.write_text(json.dumps(raw)+"\n")
        for mode in ["r2","r2-mip"]:
            out=json.loads(subprocess.check_output([str(ROOT/"robust_rf"),str(path),mode,"1"],timeout=90))
            result=tuple(Q(out[k]) for k in ["objective","nominal"]);extra.append(dict(id=name,mode=mode,route=out["route"],expected=list(map(str,expected)),observed=list(map(str,result)),match=result==expected))
    (ROOT/"diagnostics.json").write_text(json.dumps(dict(pareto=rows,rational=extra),indent=1)+"\n")
if __name__=="__main__":main()
