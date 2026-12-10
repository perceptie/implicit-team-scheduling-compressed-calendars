from bench_common import *
from collections import defaultdict
from itertools import product
import pulp
from baselines import minimal_menus,MenuOverflow
def explicit(inst):
    p=inst['problem'];rows=p['robot_skills'];labels=[str(v['type']) for v in p['runs'] for _ in range(v['length'])]
    profiles=sorted(set(rows));copies=defaultdict(list)
    for i,row in enumerate(rows):copies[row].append(i)
    meta={};terms=[];occupancy=defaultdict(list);lp=pulp.LpProblem('explicit_mode',pulp.LpMinimize)
    start=time.monotonic();end=start+60
    try:
        for u,need in enumerate(p['requirements']):
            teams=minimal_menus(profiles,need,5000,end);xs=[]
            for s,a in enumerate(labels):
                if not p['availability'][u].get(a,False):continue
                for team in teams:
                    for rr in product(*(copies[profiles[j]] for j in team)):
                        v=pulp.LpVariable('x'+str(len(terms)),0)
                        cost=p['d'][u][a]+sum(p['c'][u][r][a] for r in rr)
                        terms.append((v,cost));xs.append(v);meta[v]=(u,s,list(rr))
                        for r in rr:occupancy[r,s].append(v)
            lp+=pulp.lpSum(xs)==1
            if time.monotonic()>=end:raise TimeoutError
    except MenuOverflow:return dict(status='MENU_OVERFLOW',seconds=time.monotonic()-start)
    except TimeoutError:return dict(status='TIME_LIMIT',seconds=time.monotonic()-start)
    for vs in occupancy.values():lp+=pulp.lpSum(vs)<=1
    lp+=pulp.lpSum(v*c for v,c in terms)
    solver=pulp.PULP_CBC_CMD(mip=False,threads=0,msg=False,timeLimit=max(.01,end-time.monotonic()));solver.tmpDir=str(HERE/'tmp');lp.solve(solver)
    xs={v:F(str(v.value() or 0)).limit_denominator(10000) for v,_ in terms}
    valid=all(v>=0 for v in xs.values())
    for row in lp.constraints.values():
        val=row.constant+sum(xs[v]*c for v,c in row.items());valid &= (val==0 if row.sense==0 else val<=0)
    support=[[*meta[v],str(w)] for v,w in xs.items() if w] if valid else []
    dual=[F(str(row.pi or 0)).limit_denominator(252000) for row in lp.constraints.values()]
    var_dual=defaultdict(F); lower=F()
    for row,q in zip(lp.constraints.values(),dual):
        if row.sense==-1:q=min(q,0)
        lower-=int(row.constant)*q
        for v,coef in row.items():var_dual[v]+=coef*q
    dual_ok=all(var_dual[v]<=c for v,c in terms)
    return dict(status=pulp.LpStatus[lp.status],support=support,dual=[str(q) for q in dual],exact_dual=str(lower) if dual_ok else None,primal=str(sum(xs[v]*c for v,c in terms)) if valid else None,columns=len(terms),seconds=time.monotonic()-start)
if __name__=='__main__':
    for row in manifest():
        res=explicit(get(row['name']));save(row['name']+'.mode',res);print(row['name'],res['status'],flush=True)

