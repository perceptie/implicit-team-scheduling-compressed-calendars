"""Independent raw assignment oracle for local epigraph tests, and comparison to frozen H3 references."""
from pathlib import Path
from itertools import product
from fractions import Fraction as Q
import subprocess,json,random,os,sys,hashlib
ROOT=Path(__file__).resolve().parent
H3=ROOT.parent/"h3_gamma_robust"
def initial(seed):
    rng=random.Random(seed);B,n=2+seed%2,3+seed%3;m=2+seed%2
    lengths=[1+(a+seed)%2 for a in range(B)]
    rate=[[rng.randint(-3,7) for a in range(B)] for r in range(m)]
    theta=seed%7;fixed=[int(a==seed%B and seed%3!=0) for a in range(B)]
    labels=[rng.randrange(-1,B) for _ in range(seed%3)]
    rows=[]
    for i in range(n):
        row=[(a,-1,rng.randint(-3,4)) for a in range(-1,B) if rng.random()<.75]
        row += [(a,k,rng.randint(-3,4)) for k,a in enumerate(labels) if rng.random()<.65]
        rows.append(row or [(-1,-1,0)])
    return dict(lengths=lengths,rates=rate,theta=theta,fixed=fixed,labels=labels,rows=rows)
def brute(d):
    best=None;m=len(d["rates"])
    for choice in product(*d["rows"]):
        if any(sum(e[1]==k for e in choice)!=1 for k in range(len(d["labels"]))):continue
        loads=[x+sum(e[0]==b for e in choice) for b,x in enumerate(d["fixed"])]
        if any(x>g*(m-1) for x,g in zip(loads,d["lengths"])):continue
        scenario=[]
        for lost in range(-1,m):
            total=Q(0)
            for a,(load,g) in enumerate(zip(loads,d["lengths"])):
                if load:
                    prices=sorted(Q(row[a]) for r,row in enumerate(d["rates"]) if r!=lost)
                    q,extra=divmod(load,g)
                    total+=g*sum(prices[:q])+ (extra*prices[q] if extra else 0)
            scenario.append(total-(Q(d["theta"]) if lost>=0 else 0))
        value=(max(scenario)+sum(Q(e[2]) for e in choice),scenario[0]+sum(Q(e[-1]) for e in choice))
        if best is None or value<best:best=value
    return best
def local():
    assert len(os.sched_getaffinity(0))==1
    inputs=ROOT/"local_fixtures";inputs.mkdir(exist_ok=True);rows=[]
    extras=[]
    for name,lengths in [("long",[10**12,10**12]),("zero_bucket",[0,10**12]),("rational",[2,3]),("fixed_parent_and_central",[1,4])]:
        extras.append((name,dict(lengths=lengths,rates=[["-1/3",4],[3,"-2/3"],[1,3],[5,1]],theta="2/5",fixed=[0 if name=="zero_bucket" else 2,1],labels=[1],rows=[[(0,-1,2,-1),(1,0,2,1),(-1,-1,3,1)],[(0,-1,1,3),(1,0,2,1),(1,-1,0,-2)]])))
    for ident,d in [(str(i),initial(i)) for i in range(90)]+extras:
        f=inputs/(ident+".json");f.write_text(json.dumps(d)+"\n")
        ref=brute(d);row=dict(id=ident,reference=None if ref is None else list(map(str,ref)))
        for mode in ["local-dp","local-mip"]:
            proc=subprocess.run([str(ROOT/"robust_rf"),str(f),mode],capture_output=True,text=True,timeout=60)
            o=json.loads(proc.stdout) if proc.returncode==0 else dict(status="error",error=proc.stderr[-300:])
            val=tuple(Q(o[k]) for k in ["objective","nominal"]) if o["status"]=="optimal" else None
            row[mode]=o;row[mode+"_match"]=(o["status"]=="infeasible" and ref is None) or (val is not None and val==ref)
        rows.append(row)
    (ROOT/"local_regression.json").write_text(json.dumps(rows,indent=1)+"\n")
def regression():
    def load(f):return [json.loads(x) for x in (H3/f).read_text().splitlines()]
    brute={(r["id"],r["model"]):r["values"] for r in load("brute.jsonl")}
    def key(r):return (r["id"],r["model"],r["g"])
    milp={key(r):r for r in load("milp.jsonl")}
    dp={key(r):r for f in ["dp.jsonl","multi_dp.jsonl"] for r in load(f)}
    rows=[]
    for k,c in milp.items():
        id,m,g=k;ref=brute[id,m][g];r=dp[k];target=ROOT/"results_cpp"/f"{id}__{m}__{g}.json"
        o=json.loads(target.read_text())
        val=[o.get("objective"),o.get("nominal")]
        match=val==ref==[r["objective"],r["nominal"]] and c["objective"]==val[0] and o["status"]==c["status"] and o["status"] in {"optimal","infeasible"}
        rows.append(dict(id=id,model=m,g=g,cpp=val,h3_brute=ref,h3_dp=[r["objective"],r["nominal"]],h3_cbc=c["objective"],match=match))
    (ROOT/"regression.json").write_text(json.dumps(rows,indent=1)+"\n")
if __name__=="__main__": {"local":local,"regression":regression}[sys.argv[1]]()
