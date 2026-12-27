"""Forest dual experiment on full physical copies. All certificate values are Fractions."""
from common import *
from fractions import Fraction as F
from collections import Counter, defaultdict
from math import ceil
from itertools import product
import random, pulp
from baselines import minimal_menus, calendar
PRICE_SCALE=252000
class Oracle:
    def __init__(self,p,h):
        self.p=subprocess.Popen([str(HERE/'h1_engine')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
        self.groups=self.query(dict(problem=p,deadline=h))['groups']
    def query(self,obj):
        self.p.stdin.write(json.dumps(obj,separators=(',',':'))+'\n');self.p.stdin.flush()
        line=self.p.stdout.readline()
        if not line: raise RuntimeError('pricing process ended')
        return json.loads(line)
    def close(self):
        self.p.stdin.close()
        if self.p.wait()!=0: raise RuntimeError('pricing process failed')
def compact(p,h,seed):
    """Singleton pattern master; copy-selection marginals are exact for additive pricing."""
    profiles=sorted(set(p['robot_skills']))
    copies=[[r for r,k in enumerate(p['robot_skills']) if k==mask] for mask in profiles]
    reps=calendar(p,h,len(p['requirements']));counts=Counter(a for s,a in reps);labels=list(counts)
    assert not p.get('disabled') and not p.get('disabled_types')
    patterns={need:minimal_menus(profiles,need,10000) for need in set(p['requirements'])}
    model=pulp.LpProblem('singleton',pulp.LpMinimize)
    usage=defaultdict(list);cost=[];z=defaultdict(list);beta={}; copy_vars={}
    for u,need in enumerate(p['requirements']):
        for j,t in enumerate(patterns[need]):
            for a in labels:
                if not p['availability'][u][a]: continue
                x=pulp.LpVariable(f'z_{u}_{j}_{a}',0,1)
                z[u].append((t,a,x));base=p['d'][u][a]
                for g in t:
                    c0=p['c'][u][copies[g][0]][a];base+=c0;usage[g,a].append(x)
                    for r in copies[g]:
                        b=p['c'][u][r][a]-c0
                        assert beta.setdefault((r,a),b)==b
                cost.append(base*x)
        model+=pulp.lpSum(x for _,_,x in z[u])==1
    capacities={}
    for (g,a),vs in usage.items():
        ys=[]
        for r in copies[g]:
            y=pulp.LpVariable(f'v_{r}_{a}',lowBound=0)
            copy_vars[r,a]=y
            capacities[r,a]=y<=counts[a];model+=capacities[r,a]
            cost.append(beta[r,a]*y);ys.append(y)
        model+=pulp.lpSum(ys)==pulp.lpSum(vs)
    model+=pulp.lpSum(cost)
    opt=pulp.PULP_CBC_CMD(msg=False,mip=False,threads=1,options=[f'randomSeed {seed}'])
    opt.tmpDir=str(HERE/'tmp');model.solve(opt)
    assert model.status==1 and model.sol_status==1
    prices=[[max(0,round(-PRICE_SCALE*F(str(capacities[r,a].pi)).limit_denominator(1000))) if (r,a) in capacities else 0 for a in labels] for r in range(len(p['robot_skills']))]
    chosen={u:[(t,a,x.value()) for t,a,x in vs if x.value()>1e-7] for u,vs in z.items()}
    # An exact primal DW upper bound: rationalize, then check every projected primal row.
    rat=lambda x:F(str(x)).limit_denominator(1000)
    demands=Counter(); primal=F(0); positive=[]
    for u,ls in chosen.items():
        assert sum(rat(v) for t,a,v in ls)==1
        for t,a,v in ls:
            v=rat(v);assert v>=0;positive.append([u,list(t),a,str(v)])
            primal+=v*(p['d'][u][a]+sum(p['c'][u][copies[g][0]][a] for g in t))
            for g in t:demands[g,a]+=v
    masses=[]
    for (g,a),xs in usage.items():
        supplies=0
        for r in copies[g]:
            v=rat(copy_vars[r,a].value());assert 0<=v<=counts[a]
            supplies+=v;primal+=beta[r,a]*v
            if v:masses.append([r,a,str(v)])
        assert demands[g,a]==supplies
    return dict(primal=str(primal),positive=positive,masses=masses,prices=prices,labels=labels,reps=reps,patterns=patterns,copies=copies,chosen=chosen,
                objective=pulp.value(model.objective),fractional=sum(len(v)>1 for v in chosen.values()))
def recover(p,h,c,seed,tries=20):
    """Round singleton patterns; place multi-profile calls first, then fill cheap remaining seats."""
    rng=random.Random(seed);best=None
    for iteration in range(tries):
        chosen={u:rng.choices(opts,weights=[e[2] for e in opts])[0][:2] for u,opts in c['chosen'].items()}
        uses={s:Counter() for s,_ in c['reps']}
        us=list(chosen);rng.shuffle(us);us.sort(key=lambda u:-len(chosen[u][0]))
        plan=[];cost=0
        for u in us:
            team,a=chosen[u];opts=[]
            for s,b in c['reps']:
                if b!=a or any(uses[s][g]>=len(c['copies'][g]) for g in team):continue
                robots=[sorted(c['copies'][g],key=lambda r:p['c'][u][r][a])[uses[s][g]] for g in team]
                fee=p['d'][u][a]+sum(p['c'][u][r][a] for r in robots)
                opts.append((fee,sum(uses[s][g] for g in team),rng.random(),s,robots))
            if not opts:break
            fee,_,_,s,robots=min(opts);cost+=fee
            for g in team:uses[s][g]+=1
            plan.append(dict(task=u,slot=s,robots=robots,type=a))
        if len(plan)==len(us) and (best is None or cost<int(best['cost'])):
            best=dict(status='FEASIBLE',cost=str(cost),plan=sorted(plan,key=lambda e:e['task']),makespan=max(e['slot'] for e in plan)+1)
            assert verify(p,h,best)['valid']
        if best and int(best['cost'])<=ceil(c['objective']-1e-6):break
    return best
def guide(p,c,ans):
    R=len(p['robot_skills']); labels=c['labels'];t=[labels.index(a) for _,a in c['reps']]
    cap=Counter(t);uses=Counter();slots=Counter();calls=[]
    for col in ans['columns']:
        for u,s,rs in col['calls']:
            calls.append((u,s,rs))
            for r in rs:uses[r,t[s]]+=1;slots[r,s]+=1
    weights=[0]*len(calls)
    for u,s,rs in calls:
        weights[u]=sum(c['prices'][r][t[s]]+PRICE_SCALE*max(0,uses[r,t[s]]-cap[t[s]])+(PRICE_SCALE//2)*max(0,slots[r,s]-1) for r in rs)
    return weights
def columns(ans,p,reps):
    out=[]
    for col in ans['columns']:
        usage=Counter();base=0
        for u,s,rs in col['calls']:
            a=reps[s][1];base+=p['d'][u][a]+sum(p['c'][u][r][a] for r in rs)
            for r in rs:usage[r,a]+=1
        out.append((base,usage))
    return out
def stabilize(p,c,pool,seed):
    """One boxed Kelley master. Its objective is never exported as a global lower bound."""
    m=pulp.LpProblem('boxed_Kelley',pulp.LpMaximize);lam={}
    capacities=Counter(a for _,a in c['reps'])
    for r,row in enumerate(c['prices']):
        for a,x in zip(c['labels'],row):
            lam[r,a]=pulp.LpVariable(f'pi_{r}_{a}',max(0,x/PRICE_SCALE-1),x/PRICE_SCALE+1)
    z=[pulp.LpVariable(f'z_{k}') for k in range(len(pool))]
    for k,cols in enumerate(pool):
        for base,counts in cols:m+=z[k]<=base+pulp.lpSum(v*lam[key] for key,v in counts.items())
    m+=pulp.lpSum(z)-pulp.lpSum(capacities[a]*x for (r,a),x in lam.items())
    solver=pulp.PULP_CBC_CMD(msg=False,mip=False,threads=1,options=[f'randomSeed {seed}']);solver.tmpDir=str(HERE/'tmp');m.solve(solver)
    assert m.status==1
    return [[max(0,round((lam[r,a].value() or 0)*PRICE_SCALE)) for a in c['labels']] for r in range(len(c['prices']))]
def run_a(name,p,spec,arch):
    h=spec['H'];seed=spec['solver_seed']
    start=time.monotonic();o=Oracle(p,h);init=time.monotonic()-start
    try:
        st=time.monotonic();c=compact(p,h,seed);warm=time.monotonic()-st
        archive_ub=int(arch['cost']);assert verify(p,h,arch)['valid']
        pr=c['prices'];zi=[[0]*len(c['labels']) for row in pr]
        def price(kind,pr):
            st=time.monotonic();v=o.query(dict(kind=kind,prices=pr));return v,time.monotonic()-st
        z,t0=price('agg',zi);a,ta=price('agg',pr)
        rep_types=[c['labels'].index(t) for _,t in c['reps']]
        uniform=[[row[j] for j in rep_types] for row in pr]
        slot,ts=price('slot',uniform)
        assert F(slot['lb'])==F(a['lb'])
        recst=time.monotonic();rec=recover(p,h,c,seed);rt=time.monotonic()-recst
        ub=min(archive_ub,int(rec['cost']) if rec else archive_ub)
        pool=[[q] for q in columns(z,p,c['reps'])]
        for k,q in enumerate(columns(a,p,c['reps'])):pool[k].append(q)
        hist=[dict(kind='zero',lb=z['lb'],s=t0),dict(kind='warm',lb=a['lb'],s=ta)]
        best=a;bp=pr
        # One deliberately nonsymmetric but valid slot price for a real symmetry check.
        lam=[row.copy() for row in uniform]
        counts=Counter((r,s) for col in slot['columns'] for u,s,rs in col['calls'] for r in rs)
        for r,row in enumerate(lam):
            for s in range(len(row)):row[s]=max(0,row[s]+(PRICE_SCALE//4)*(counts[r,s]-1))
        asy,tx=price('slot',lam)
        for i in range(5):
            if F(best['lb'])==F(c['primal']) or ceil(F(best['lb']))>=ub:break
            st=time.monotonic();test=stabilize(p,c,pool,seed); master=time.monotonic()-st
            v,t=price('agg',test); hist.append(dict(kind='Kelley',lb=v['lb'],s=t,master_s=master))
            for k,q in enumerate(columns(v,p,c['reps'])):pool[k].append(q)
            if F(v['lb'])>F(best['lb']):best,bp=v,test
            if all(pool[k][-1] in pool[k][:-1] for k in range(len(pool))):break
        slot_best,slot_prices=(asy,lam) if F(asy['lb'])>F(slot['lb']) else (slot,uniform)
        if bp!=pr:
            lifted=[[row[j] for j in rep_types] for row in bp]
            v,t=price('slot',lifted);ts+=t
            if F(v['lb'])>F(slot_best['lb']):slot_best,slot_prices=v,lifted
        sbest=F(slot_best['lb'])
        assert max(F(best['lb']),sbest)<=F(c['primal'])<=ub
        out=dict(instance=name,spec=spec,groups=o.groups,init_s=init,warm_s=warm,fd_primal=c['primal'],pattern_primal=c['positive'],copy_primal=c['masses'],singleton_lp=c['objective'],frac_tasks=c['fractional'],
                 agg_hist=hist,agg_lb=best['lb'],slot_lb=str(sbest),slot_warm=slot['lb'],slot_s=ts,slot_asym=asy['lb'],slot_asym_s=tx,
                 agg_conflicts=a['conflicts'],slot_conflicts=slot['conflicts'],archive_ub=archive_ub,recovered=rec,recover_s=rt,
                 prices=bp,warm_prices=pr,guide=guide(p,c,a),certificate_columns=best['columns'],slot_certificate_columns=slot_best['columns'],slot_prices=slot_prices,price_scale=PRICE_SCALE,
                 aggregate_first_cert_s=init+warm+ta,slot_first_cert_s=init+warm+ts,wall_s=time.monotonic()-start)
        write('a_'+name+'.json',out);print(name,'K',len(o.groups),'LP',round(c['objective'],4),'LB',best['lb'],'archive',archive_ub,'construct',rec and rec['cost'],flush=True)
    finally:o.close()
if __name__=='__main__':
    for name in IDS:
        if (HERE/('a_'+name+'.json')).exists():continue
        raw=archive('raw',name);run_a(name,archive('inputs',name),raw['spec'],raw['replies']['RF-LNS'])

