"""Verify the fixed-threshold mixed formulation against integral child assignments."""
from itertools import product
from math import inf
from pathlib import Path
import json
import random
import tempfile
import os
import pulp as pl
from robust_rf import profile_fee

def verify(seed):
    rng=random.Random(seed)
    B,n=2+seed%2,3+seed%3
    m=2+seed%2
    buckets=[(a,list(range(1+(a+seed)%2))) for a in range(B)]
    rate=[[rng.randint(-3,7) for a in range(B)] for r in range(m)]
    theta=seed%7
    fixed=[int(a==seed%B and seed%3!=0) for a in range(B)]
    caps=[(m-1)*len(ss) for a,ss in buckets]
    # Option=(bucket, responsibility group, price). One or zero groups in each fixture.
    groups=seed%3
    labels=[rng.randrange(-1,B) for _ in range(groups)]
    rows=[]
    for i in range(n):
        row=[(a,-1,rng.randint(-3,4)) for a in range(-1,B) if rng.random()<.75]
        row += [(a,k,rng.randint(-3,4)) for k,a in enumerate(labels) if rng.random()<.65]
        rows.append(row or [(-1,-1,0)])
    def pay(loads):
        base=profile_fee(rate,loads,buckets)
        return max([base]+[profile_fee(rate,loads,buckets,(r,))-theta for r in range(m)])
    best=inf
    for opts in product(*rows):
        if any(sum(k==j for a,k,c in opts)!=1 for j in range(groups)):
            continue
        xx=[v+sum(a==b for a,k,c in opts) for b,v in enumerate(fixed)]
        if all(x<=c for x,c in zip(xx,caps)):
            best=min(best,sum(c for a,k,c in opts)+pay(xx))
    prob=pl.LpProblem("local_oracle",pl.LpMinimize)
    y={(i,j):pl.LpVariable(f"e_{i}_{j}",0,1) for i,row in enumerate(rows) for j,opt in enumerate(row)}
    for i,row in enumerate(rows):
        prob+=pl.lpSum(y[i,j] for j in range(len(row)))==1
    for k in range(groups):
        prob+=pl.lpSum(y[i,j] for i,row in enumerate(rows) for j,(_,grp,_) in enumerate(row) if grp==k)==1
    x=[pl.LpVariable(f"x_{b}",0,c,cat="Integer") for b,c in enumerate(caps)]
    for b in range(B):
        prob+=x[b]==fixed[b]+pl.lpSum(y[i,j] for i,row in enumerate(rows) for j,(a,_,_) in enumerate(row) if a==b)
    v=pl.LpVariable("fee",lowBound=None)
    for sid,F in enumerate([()]+[(r,) for r in range(m)]):
        aux=[pl.LpVariable(f"f_{sid}_{b}",lowBound=None) for b in range(B)]
        for b in range(B):
            values=[profile_fee(rate,(i,),[buckets[b]],F) for i in range(caps[b]+1)]
            for i in range(caps[b]):
                prob+=aux[b]>=values[i]+(values[i+1]-values[i])*(x[b]-i)
        prob+=v>=pl.lpSum(aux)-(theta if F else 0)
    prob+=v+pl.lpSum(y[i,j]*c for i,row in enumerate(rows) for j,(b,k,c) in enumerate(row))
    with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as td:
        solver=pl.PULP_CBC_CMD(msg=False,threads=0,gapRel=0,gapAbs=0)
        solver.tmpDir=td
        prob.solve(solver)
    if best==inf:
        assert prob.status==pl.LpStatusInfeasible
        return "infeasible"
    assert prob.status==pl.LpStatusOptimal and abs(pl.value(prob.objective)-best)<1e-6
    return "optimal"

if __name__=="__main__":
    from collections import Counter
    statuses=Counter(verify(s) for s in range(90))
    Path("fixed_threshold_oracle.json").write_text(json.dumps(dict(seeds=[0,89],results=statuses),indent=2)+"\n")
    print(statuses)

