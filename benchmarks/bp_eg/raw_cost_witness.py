"""Check a logged integer cost while holding all task slots and shared seats fixed.
Private calls can exchange copies with the same raw skill contribution. This constructs
an offline feasibility witness; its cost is fixed by the clipped CBC log.
"""
import copy
from bench_common import *
from wall_cbc import acknowledged
def adjusted(p,h,init,target):
    assert verify(p,h,init)['valid']
    R=p['robot_skills'];req=p['requirements'];owner=[{u for u,q in enumerate(req) if row&q} for row in R]
    plan=copy.deepcopy(init['plan']);groups=[];initial=int(F(init['cost']))
    for j,e in enumerate(plan):
        u=e['task'];t=e['type']
        for k,r in enumerate(e['robots']):
            if owner[r]!={u}:continue
            impact=req[u]&R[r];options={}
            for rr,mask in enumerate(R):
                if owner[rr]=={u} and (mask&req[u])==impact:
                    delta=p['c'][u][rr][t]-p['c'][u][r][t]
                    options.setdefault(delta,rr)
            if len(options)>1:groups.append((j,k,options))
    goal=target-initial
    low=[0]*(len(groups)+1);high=list(low)
    for i in reversed(range(len(groups))):
        low[i]=low[i+1]+min(groups[i][2]);high[i]=high[i+1]+max(groups[i][2])
    if not low[0]<=goal<=high[0]:return None
    history=[];states={0}
    for i,(j,k,choices) in enumerate(groups):
        nxt={}
        for delta,r in choices.items():
            for prev in states:
                z=prev+delta
                if low[i+1]<=goal-z<=high[i+1]:nxt.setdefault(z,(prev,r))
        history.append(nxt);states=nxt.keys()
        if not states:return None
    if goal not in states:return None
    for (j,k,_),hist in zip(reversed(groups),reversed(history)):
        goal,r=hist[goal];plan[j]['robots'][k]=r
    assert goal==0
    ans=dict(status='FEASIBLE',cost=str(target),makespan=init['makespan'],plan=plan)
    assert verify(p,h,ans)['valid']
    return ans

def one(n,m):
    x=load(n);f=HERE/'wall_results'/f'{n}.{m}.json';a=json.loads(f.read_bytes())
    target=min(acknowledged(f.with_suffix('.log').read_bytes()[:a['cutoff_log_bytes']].decode()))
    assert target.denominator==1
    srcs=[HERE/'results'/f'{n}.{m}.json',*sorted((HERE/'wall_recovery').glob(f'{n}.{m}.k*.json')),
          *[HERE/'results'/f'{n}.{key}.json' for key in ('start','ti','et','cg0','cg1','bb','bp','cc')]]
    for src in dict.fromkeys(srcs):
        if not src.is_file():continue
        z=json.loads(src.read_bytes());initial=z.get('inc') or z
        if not initial.get('plan'):continue
        ans=adjusted(x['problem'],x['h'],initial,int(target))
        if ans:
            ans.update(offline=True,fixed_objective=str(target),starting_schedule=str(src.relative_to(HERE)),fixed_slots_and_shared_seats=True)
            dest=HERE/'wall_raw_witness';dest.mkdir(exist_ok=True);save(dest/f'{n}.{m}.json',ans)
            return
    raise ValueError(f'No private-call witness for {n} {m} at {target}')
if __name__=='__main__':one(*sys.argv[1:])

