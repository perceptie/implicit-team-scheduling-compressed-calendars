"""Independent time-indexed extensive form using original skills and physical copy variables."""
import itertools
import os
from pathlib import Path
import tempfile
import pulp as pl


def solve(data,gamma,kind,limit=30):
    T=range(len(data["needs"]))
    P=range(len(data["masks"]))
    types=[a for a,g in data["runs"] for _ in range(g)]
    H=range(len(types))
    L=pl.LpProblem("same_slot_attrition",pl.LpMinimize)
    def binary(name):
        return pl.LpVariable(name,cat="Binary")
    z={}
    x={}
    base=[]
    for u in T:
        need=data["needs"][u]
        eligible=[p for p in P if data["masks"][p]&need]
        skills=[1<<j for j in range(need.bit_length()) if need&(1<<j)]
        clauses=[tuple(p for p in eligible if data["masks"][p]&s) for s in skills]
        for h in H:
            a=types[h]
            if not data["allowed"][u][a]:
                continue
            x[u,h]=binary(f"x_{u}_{h}")
            base.append(data["d"][u][a]*x[u,h])
            for p in eligible:
                z[u,p,h]=binary(f"z_{u}_{p}_{h}")
                L+=z[u,p,h]<=x[u,h]
                base.append(data["alpha"][u][p][a]*z[u,p,h])
            for clause in clauses:
                L+=pl.lpSum(z[u,p,h] for p in clause)>=x[u,h]
            for p in eligible:
                available=[]
                for j,clause in enumerate(clauses):
                    if p not in clause:
                        continue
                    s=binary(f"w_{u}_{h}_{p}_{j}")
                    available.append(s)
                    for q in clause:
                        if q!=p:
                            L+=s+z[u,q,h]<=1
                L+=z[u,p,h]<=pl.lpSum(available)
        L+=pl.lpSum(x[u,h] for h in H if (u,h) in x)==1
    V={}
    for p in P:
        rate=data["beta"][p]
        m=len(rate)
        kmax=min(m,gamma if kind!="r2" else min(gamma,1))
        Q={h:pl.lpSum(z[u,p,h] for u in T if (u,p,h) in z) for h in H}
        for h in H:
            L+=Q[h]<=m-kmax
        for j in range((0 if kind=="r1" else gamma)+1):
            V[p,j]=pl.LpVariable(f"v_{p}_{j}",lowBound=None)
        for k in range((0 if kind=="r1" else kmax)+1):
            for i,lost in enumerate(itertools.combinations(range(m),k)):
                cost=[]
                for h in H:
                    if not any((u,p,h) in z for u in T):
                        continue
                    y={r:pl.LpVariable(f"copy_{p}_{k}_{i}_{h}_{r}",0,1)
                       for r in range(m) if r not in lost}
                    L+=pl.lpSum(y.values())==Q[h]
                    cost.extend(rate[r][types[h]]*var for r,var in y.items())
                fee=pl.lpSum(cost)
                for j in range(k,(0 if kind=="r1" else gamma)+1):
                    L+=V[p,j]>=(V[p-1,j-k] if p else 0)+fee
    primary=pl.lpSum(base)+V[len(P)-1,0 if kind=="r1" else gamma]
    nominal=pl.lpSum(base)+V[len(P)-1,0]
    bound=sum(max(abs(v) for v in data["d"][u])+sum(max(abs(data["alpha"][u][p][a]+row[a]) for row in data["beta"][p] for a in range(len(row))) for p in P if data["masks"][p]&data["needs"][u]) for u in T)
    L+=primary if kind=="r1" or gamma==0 else (2*bound+1)*primary+nominal
    with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as td:
        log=Path(td)/"cbc.log"
        # In CBC zero disables parallel branch-and-bound; exactly one execution thread.
        solver=pl.PULP_CBC_CMD(msg=False,threads=0,timeLimit=limit,timeMode="elapsed",
                               gapRel=0,gapAbs=0,options=["randomSeed 1","randomCbcSeed 1"],logPath=str(log))
        solver.tmpDir=td
        L.solve(solver)
        logtext=log.read_text()
        if "Result - Optimal solution found" in logtext or ("Optimal objective" in logtext and "Stopped" not in logtext):
            status="optimal"
        elif "infeasible" in logtext.lower() and L.status==pl.LpStatusInfeasible:
            status="infeasible"
        elif L.status==pl.LpStatusOptimal and L.sol_status==pl.LpSolutionOptimal and "Stopped" not in logtext:
            status="optimal"
        else:
            status="limit" if "Stopped" in logtext or "time limit" in logtext else "unknown"
        out=dict(status=status,variables=len(L.variables()),constraints=len(L.constraints))
        if status=="optimal":
            out.update(objective=round(pl.value(primary)),nominal=round(pl.value(nominal)),plan=[])
            for u in T:
                h=next(h for h in H if (u,h) in x and x[u,h].value()>.5)
                out["plan"].append([h,[p for p in P if (u,p,h) in z and z[u,p,h].value()>.5]])
        return out
