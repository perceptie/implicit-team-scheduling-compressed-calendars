"""Independent checks and reproducibility manifest. No optimizer is called for the replay."""
from common import *
from collections import Counter, defaultdict
from fractions import Fraction as F
import platform, socket, itertools, shutil
def eligibility(p):
    masks=sorted(set(p['robot_skills']));tab={}
    for q in set(p['requirements']):
        hits=set()
        for bit in range(q.bit_length()):
            if not q>>bit&1:continue
            others=0
            for m in masks:
                if not m>>bit&1:others|=m
            for m in masks:
                if m>>bit&1 and (m|others)&q==q:hits.add(m)
        tab[q]=hits
    return [tab[q] for q in p['requirements']]
def isforest(eligible,group):
    parents={}
    def root(x):
        while parents.get(x,x)!=x:x=parents[x]
        return x
    for u in group:
        reps=[root(p) for p in eligible[u]]
        if len(set(reps))!=len(reps):return False
        for r in reps:parents[r]=reps[0]
    return True
def partition(eligible):
    groups=[]
    for u in sorted(range(len(eligible)),key=lambda u:len(eligible[u])):
        for g in groups:
            if isforest(eligible,g+[u]):g.append(u);break
        else:groups.append([u])
    return groups
def audit(name,p,a):
    e=eligibility(p);groups=partition(e)
    assert groups==a['groups'] and all(isforest(e,g) for g in groups)
    H=a['spec']['H'];time_types=[str(row['type']) for row in p['runs'] for _ in range(row['length'])][:H]
    labels=list(dict.fromkeys(time_types));prices=a['prices'];den=a['price_scale']
    used_all=set();cost=0
    for g,col in zip(groups,a['certificate_columns'],strict=True):
        calls=col['calls'];assert set(g)=={u for u,s,rs in calls} and len(calls)==len(g)
        seen=set();shifted=F(0)
        for u,s,rs in calls:
            assert u not in used_all;used_all.add(u);t=time_types[s]
            assert p['availability'][u][t] and all((r,s) not in seen for r in rs)
            masks=[p['robot_skills'][r] for r in rs];need=p['requirements'][u]
            def union(seq):
                v=0
                for j in seq:v|=j
                return v
            assert len(set(masks))==len(masks) and union(masks)&need==need
            assert all(union(masks[:i]+masks[i+1:])&need!=need for i in range(len(masks)))
            seen.update((r,s) for r in rs)
            shifted+=p['d'][u][t]+sum(p['c'][u][r][t]+F(prices[r][labels.index(t)],den) for r in rs)
        assert shifted==F(col['cost']);cost+=shifted
    assert len(used_all)==len(e)
    charge=sum(F(sum(row[labels.index(t)] for row in prices),den) for t in time_types)
    assert cost-charge==F(a['agg_lb'])
    # Replay the slot certificate independently at the recorded symmetric price, or
    # reconstruct the one deterministic asymmetric perturbation from warm columns.
    # Suite E uses the symmetric optimum (tie goes to the symmetric witness).
    slot_prices=a.get('slot_prices')
    if slot_prices is None:
        assert F(a['slot_lb'])==F(a['slot_warm']) and a['prices']==a['warm_prices']
        slot_prices=[[row[labels.index(t)] for t in time_types] for row in prices]
    slot_total=F(0)
    for g,col in zip(groups,a['slot_certificate_columns'],strict=True):
        projected={**p}
        for field in ('requirements','c','d','availability'):projected[field]=[p[field][u] for u in g]
        local={u:i for i,u in enumerate(g)};plan=[];raw=0;markup=0
        for u,s,rs in col['calls']:
            t=time_types[s];plan.append(dict(task=local[u],slot=s,type=t,robots=rs))
            raw+=p['d'][u][t]+sum(p['c'][u][r][t] for r in rs)
            markup+=sum(slot_prices[r][s] for r in rs)
        sol=dict(plan=plan,cost=str(raw),makespan=max(e['slot'] for e in plan)+1)
        assert verify(projected,H,sol)['valid']
        assert F(raw)+F(markup,den)==F(col['cost']);slot_total+=F(col['cost'])
    assert slot_total-F(sum(sum(row) for row in slot_prices),den)==F(a['slot_lb'])
    masks=sorted(set(p['robot_skills']));copygroups=[[i for i,x in enumerate(p['robot_skills']) if x==m] for m in masks]
    demand=Counter();total=F(0);weights=Counter();beta={}
    for u,team,t,weight in a['pattern_primal']:
        v=F(weight);weights[u]+=v;assert v>0 and p['availability'][u][t]
        ms=[masks[g] for g in team];need=p['requirements'][u]
        assert union(ms)&need==need and all(union(ms[:i]+ms[i+1:])&need!=need for i in range(len(ms)))
        total+=v*(p['d'][u][t]+sum(p['c'][u][copygroups[g][0]][t] for g in team))
        for g in team:
            demand[g,t]+=v
            for r in copygroups[g]:
                b=p['c'][u][r][t]-p['c'][u][copygroups[g][0]][t];assert beta.setdefault((r,t),b)==b
    assert all(weights[u]==1 for u in range(len(e)))
    supplied=Counter()
    for r,t,weight in a['copy_primal']:
        v=F(weight);assert 0<v<=time_types.count(t)
        supplied[masks.index(p['robot_skills'][r]),t]+=v;total+=v*beta.get((r,t),0)
    assert supplied==demand and total==F(a['fd_primal'])
    if a['recovered']:assert verify(p,H,a['recovered'])['valid']
    # Independent exact singleton pricing: enumerate subsets of eligible profiles,
    # check raw coverage/minimality, then choose cheapest shifted copy per member.
    menus={}
    for need,es in zip(p['requirements'],e):
        if need in menus:continue
        teams=[]
        for k in range(1,min(len(es),need.bit_count())+1):
            for team in itertools.combinations(sorted(es),k):
                if union(team)&need==need and all(union(team[:j]+team[j+1:])&need!=need for j in range(k)):teams.append(team)
        menus[need]=teams
    indep=-charge
    for u,need in enumerate(p['requirements']):
        indep+=min(p['d'][u][t]+sum(min(p['c'][u][r][t]+F(prices[r][labels.index(t)],den) for r in copygroups[masks.index(k)]) for k in team) for team in menus[need] for t in labels if p['availability'][u][t])
    assert indep<=F(a['agg_lb']) and indep<=total
    return dict(K=len(groups),exact_fd=F(a['agg_lb'])==total,independent_singleton_lb=str(indep),independent_proof=indep==total)
def main():
    import pulp
    allK={};aud={};hashes={};raw_hashes={}
    for j in range(845,895):
        name=f'E-{j:04}';file=PHASE/'results/inputs'/(name+'.json.gz')
        p=archive('inputs',name);hashes[name]=sha(file);raw_hashes[name]=sha(PHASE/'results/raw'/(name+'.json.gz'));allK[name]=len(partition(eligibility(p)))
        src=HERE/('a_'+name+'.json')
        if src.exists():aud[name]=audit(name,p,json.loads(src.read_text()))
    deps=[PHASE/'cpp'/f for f in ['model.hpp','forest.hpp','oracle.hpp','cut.hpp','heuristics.hpp']]+[ENGINE,PHASE/'python/baselines.py',PHASE/'python/verifier.py',HERE/'h1_engine',Path(pulp.PULP_CBC_CMD().path)]
    write('audit.json',dict(all_K=allK,certificates=aud,input_sha256=hashes,raw_sha256=raw_hashes,files={str(f):sha(f) for f in deps},host=socket.gethostname(),
                           uname=platform.platform(),python=sys.version,python_executable=sys.executable,pulp=pulp.__version__,affinity=sorted(os.sched_getaffinity(0)),
                           compiler=subprocess.check_output(['g++','-dumpfullversion'],text=True).strip(),environment={k:os.getenv(k) for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','TMPDIR']},
                           start_load=list(os.getloadavg()),script_hashes={f.name:sha(f) for f in HERE.iterdir() if f.suffix in ('.py','.sh','.cpp')}))
    print('audited',len(aud),'and counted',len(allK),flush=True)
if __name__=='__main__':main()

