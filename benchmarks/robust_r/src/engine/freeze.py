"""Deterministically generate Suite R before launching any solver."""
from pathlib import Path
from hashlib import sha256
from datetime import datetime, timezone
import copy
import json
import random

ROOT=Path(__file__).resolve().parent
H3=ROOT.parent/"h3_gamma_robust"
OUT=ROOT/"inputs"
OUT.mkdir(exist_ok=True)
def write(path, data):
    path.write_text(json.dumps(data,sort_keys=True,separators=(",",":"))+"\n")
def digest(path):
    return sha256(path.read_bytes()).hexdigest()

matrix=[]
def add(suite,d,budgets,models,cbc=True):
    path=OUT/(d["id"]+".json")
    write(path,d)
    matrix.append(dict(suite=suite,id=d["id"],sha256=digest(path),budgets=budgets,models=models,cbc=cbc))
def gadget(n,tau,L,seed):
    rng=random.Random(seed)
    masks=[]; needs=[]; counts=[]
    for i in range((n+4)//5):
        s=1<<(i*4)
        masks.extend([s|2*s,s|4*s,s|8*s])
        counts.extend([4+(i+seed)%2,4+(i+seed+1)%2,3])
        needs.extend([s,s if i<tau else 2*s,2*s,4*s,2*s][:n-len(needs)])
    beta=[]
    for p,m in enumerate(counts):
        gap=[2,3,5][p%3]
        order=[rng.sample(range(m),m) for _ in range(L)]
        beta.append([[a-1+gap*(r not in order[a][:1+(a+p)%2]) for a in range(L)] for r in range(m)])
    return dict(id="",masks=masks,needs=needs,runs=[[a,2 if a==0 else 4] for a in range(L)],beta=beta,
                alpha=[[[rng.randrange(-2,3) if mask&req else 0 for a in range(L)] for mask in masks] for req in needs],
                d=[[20+(3*a)+(u%4 if a==0 else 0) for a in range(L)] for u in range(n)],
                allowed=[[a!=0 or (u+seed)%5!=2 for a in range(L)] for u in range(n)],
                design=dict(n=n,tau=tau,labels=L,seed=seed))
Gs=[0,1,2,3,5]
for path in sorted((H3/"missions").glob("*.json")):
    d=json.loads(path.read_text())
    if not d["id"].endswith("-full"):
        add("reg",d,Gs,["r1","r2","multi"],False)
        continue
    rep=d["source"]["replicate"]
    for p,rate in enumerate(d["beta"]):
        m=2+(p+rep)%3
        while len(rate)<m:
            rate.append([max(row[a] for row in rate)+3+(p+a)%4 for a in range(len(rate[0]))])
        del rate[m:]
        if (p+rep)%2:
            vals=[row[1] for row in reversed(rate)]
            for row,v in zip(rate,vals): row[1]=v
    d["id"]="RF-"+d["id"]; add("full",d,Gs,["r1","r2","multi"])
for i,n in enumerate([20,23,26,30,33,36,40,43,47,50]):
    d=gadget(n,i%3,2+i%2,8100+i); d["id"]=f"RF-deep-{i:02}"
    add("full",d,Gs,["r1","r2","multi"])
for i in range(5):
    d=gadget(10, i%2,2,8200+i)
    for H in [16,64,1000,10**6,10**12]:
        row=copy.deepcopy(d); row["runs"]=[[0,H//2],[1,H-H//2]]
        row["id"]=f"RH-{i}-{H}"
        add("horizon",row,[1,3],["r1","r2"],H<=200)
for n in [50,100,200]:
    for tau in [0,1,2]:
        for L in [2,3]:
            d=gadget(n,tau,L,8300+n+tau*10+L); d["id"]=f"RS-{n}-{tau}-{L}"
            add("scale",d,[1,3,5],["r1","r2"])
spec=dict(schema=1,utc=datetime.now(timezone.utc).isoformat(),matrix=matrix,
          oracle_seeds=list(range(90)),extra_oracles=["long","zero_bucket","rational","fixed_parent_and_central"],
          budgets=Gs,cores=[44,45,46,47],single_threaded=True,cbc_threads=0,cbc_total_seconds=30,
          cpp_seconds=120,horizon_guard=200,
          comparators="Frozen H3 brute-force tuple + CBC primary + H3 DP tuple. Full compares independent raw time MILP primary, nominal tie where certified.",
          tie="minimize worst then nominal; R1 minimizes nominal with concentrated loss capacity; report R1 under R2 failure family for savings",
          statistics="median and inclusive quartiles, only paired proven optimal primary objectives, wall-clock includes parsing and construction for both; failures, timeouts, horizon guards retained",
          deep="Concentrated Gamma=5 removes every copy of any one profile when m<=5. Certify infeasibility as an outcome. All deep jobs have an eligible profile with at least 4 copies.",
          extra="Full includes auxiliary R2 budget |P|, each horizon replicate uses identical raw prices and sufficiently many slots per type",
          seed_recipe=digest(Path(__file__)),h3={p.name:digest(p) for p in [H3/(s+ext) for s,ext in [('dp','.jsonl'),('multi_dp','.jsonl'),('milp','.jsonl'),('brute','.jsonl'),('fixed_threshold_oracle','.py'),('robust_milp','.py')]]})
write(ROOT/"preregistered.json",spec)
(ROOT/"preregistration.sha256").write_text(digest(ROOT/"preregistered.json")+"  preregistered.json\n")
