"""Materialize and check a worst physical failure set with same-slot copy substitutions."""
from collections import defaultdict
from itertools import combinations
from pathlib import Path
import json

def witness(data,plan,gamma,one_per_profile):
    jobs=defaultdict(list)
    types=[a for a,g in data["runs"] for _ in range(g)]
    base=0
    for u,(h,team) in enumerate(plan):
        a=types[h]
        base+=data["d"][u][a]+sum(data["alpha"][u][p][a] for p in team)
        for p in team:
            jobs[p,h].append(u)
    scenario=[(0,())]+[None]*gamma
    for p,rate in enumerate(data["beta"]):
        limit=min(gamma,1 if one_per_profile else len(rate))
        worst=[]
        for k in range(limit+1):
            candidates=[]
            for F in combinations(range(len(rate)),k):
                remaining=[r for r in range(len(rate)) if r not in F]
                value=0
                for (q,h),calls in jobs.items():
                    if q!=p:
                        continue
                    assert len(remaining)>=len(calls)
                    order=sorted(remaining,key=lambda r:(rate[r][types[h]],r))
                    value+=sum(rate[r][types[h]] for r in order[:len(calls)])
                candidates.append((value,F))
            worst.append(max(candidates,key=lambda item:item[0]))
        new=[None]*(gamma+1)
        for j,prior in enumerate(scenario):
            if prior is None:
                continue
            for k,(value,F) in enumerate(worst[:gamma-j+1]):
                val=prior[0]+value
                if new[j+k] is None or val>new[j+k][0]:
                    new[j+k]=(val,prior[1]+tuple((p,r) for r in F))
        scenario=new
    price,failed=max((v for v in scenario if v is not None),key=lambda v:v[0])
    lost=set(failed)
    calls=[]
    nominal=post=base
    for (p,h),us in sorted(jobs.items()):
        rate=data["beta"][p]
        a=types[h]
        order=sorted(range(len(rate)),key=lambda r:(rate[r][a],r))
        old=order[:len(us)]
        surviving=set(r for r in old if (p,r) not in lost)
        spares=iter(r for r in order if (p,r) not in lost and r not in surviving)
        repaired=[r if (p,r) not in lost else next(spares) for r in old]
        assert len(set(repaired))==len(us) and all((p,r) not in lost for r in repaired)
        for u,r,s in zip(us,old,repaired):
            assert (p,r) in lost or r==s
            calls.append([u,h,p,r,s])
            nominal+=rate[r][a]
            post+=rate[s][a]
    assert post==base+price and len(lost)<=gamma
    return dict(nominal=nominal,post=post,failed=failed,calls=calls)

def main():
    inputs={p.stem:json.loads(p.read_text()) for p in Path("missions").glob("*.json")}
    count=0
    with open("physical_witnesses.jsonl","w") as out:
        for file in ["dp.jsonl","multi_dp.jsonl"]:
            for line in Path(file).read_text().splitlines():
                r=json.loads(line)
                if r["plan"] is None:
                    continue
                w=witness(inputs[r["id"]],r["plan"],r["g"],r["model"]=="r2")
                assert w["nominal"]==r["nominal"]
                assert w["post"]==(r["own_risk"]["worst"] if r["model"]=="r1" else r["objective"])
                out.write(json.dumps(dict(id=r["id"],model=r["model"],g=r["g"],**w),separators=(",",":"))+"\n")
                count+=1
    print("physical_witnesses",count)
if __name__=="__main__":
    main()

