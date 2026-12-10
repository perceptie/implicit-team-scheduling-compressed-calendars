"""Rebuild explicit columns and dual inequalities from the raw input. Reverify every CBC incumbent."""
from bench_common import *
from collections import Counter,defaultdict
from itertools import combinations,product
from math import prod
from baselines import minimal_menus,MenuOverflow
from register_g5 import has_clique_separator,forest

def structure(x):
    p=x['problem'];need=p['requirements'];n=len(need);adj=[set() for _ in need]
    profile_users=defaultdict(set); menus=[];width=[];doubled=set()
    for u,q in enumerate(need):
        grouped=defaultdict(list)
        for r,mask in enumerate(p['robot_skills']):
            bit=mask&q
            if bit:
                assert bit.bit_count()==1
                grouped[bit].append((r,mask))
                profile_users[mask].add(u)
        assert len(grouped)==q.bit_count()
        sizes=[len({mask for _,mask in rows}) for rows in grouped.values()]
        width.append(sum(i>1 for i in sizes));menus.append(prod(sizes))
    copies=Counter(p['robot_skills'])
    for mask,users in profile_users.items():
        if len(users)==1:continue
        assert len(users)==2
        u,v=sorted(users)
        if copies[mask]==1:
            assert v not in adj[u];adj[u].add(v);adj[v].add(u)
        else:
            assert copies[mask]==2;doubled.add((u,v))
    edges={(u,v) for u in range(n) for v in adj[u] if u<v}
    assert edges==set(map(tuple,x['edges']))
    assert doubled==set(map(tuple,x['doubled_matching'])) and doubled<=edges
    assert len({u for e in doubled for u in e})==2*len(doubled)
    assert not has_clique_separator(adj) and max(map(len,adj))>4
    delete=set(x['forest_deletion'])
    assert all(delete.intersection(e) for e in doubled) and forest(adj,set(range(n))-delete)
    assert len(delete)==len(doubled)==x['tau'] and menus==x['menu_counts']
    assert set(width)==({1,2,3} if x['name'].startswith('G5W') else {1,2})
    assert len(set(z['type'] for z in p['runs'])) in (2,3)
    return dict(n=n,tau=len(delete),edges=len(edges),max_degree=max(map(len,adj)),clique_separator=False,
                max_menu=max(menus),forced_two_copy_profiles=len(doubled),width=sorted(set(width)))

def mode_audit(x,a):
    p=x['problem'];needs=p['requirements'];raw=p['robot_skills']
    profiles=sorted(set(raw));copies=defaultdict(list)
    for r,mask in enumerate(raw):copies[mask].append(r)
    if a['status']=='MENU_OVERFLOW':
        for need in needs:
            try:minimal_menus(profiles,need,5000,float('inf'))
            except MenuOverflow:return dict(status='MENU_OVERFLOW',threshold=5000,verified=True)
        raise ValueError('unjustified menu limit')
    labels=[str(run['type']) for run in p['runs'] for _ in range(run['length'])][:x['h']]
    mass=Counter();used=Counter();primal=F()
    for u,s,rr,q in a['support']:
        weight=F(q);assert weight>0
        t=labels[s];cost=p['d'][u][t]+sum(p['c'][u][r][t] for r in rr)
        sub={**p,**{k:[p[k][u]] for k in ('requirements','c','d','availability')}}
        assert verify(sub,x['h'],dict(plan=[dict(task=0,slot=s,robots=rr)],cost=str(cost),makespan=s+1))['valid']
        mass[u]+=weight;primal+=weight*cost
        for r in rr:used[r,s]+=weight
    assert all(mass[u]==1 for u in range(len(needs))) and all(w<=1 for w in used.values()) and primal==F(a['primal'])
    dual=list(map(F,a['dual']));keys={};terms=0
    for u,need in enumerate(needs):
        menus=minimal_menus(profiles,need,5000,float('inf'))
        for s,t in enumerate(labels):
            if not p['availability'][u][t]:continue
            for team in menus:
                for rr in product(*(copies[profiles[j]] for j in team)):
                    for r in rr:keys.setdefault((r,s),len(keys)+len(needs))
                    fee=p['d'][u][t]+sum(p['c'][u][r][t] for r in rr)
                    assert dual[u]+sum(min(0,dual[keys[r,s]]) for r in rr)<=fee
                    terms+=1
    assert terms==a['columns'] and len(dual)==len(needs)+len(keys)
    lower=sum(dual[:len(needs)])+sum(min(0,k) for k in dual[len(needs):])
    assert lower==F(a['exact_dual'])==primal
    return dict(verified=True,columns=terms,exact_value=str(primal),positive_support=len(a['support']))
def audit(n):
    x=load(n);p=x['problem'];h=x['h'];out={}
    assert verify(p,h,x['plant'])['valid']
    for m in ('ti','start','et','extended','mode'):
        f=HERE/'results'/f'{n}.{m}.json'
        if m=='extended' and not f.exists():continue
        a=json.loads(f.read_bytes())
        if m=='mode':out[m]=mode_audit(x,a);continue
        log=HERE/'results'/f'{n}.{m}.log'
        raw=log.read_text() if log.exists() else ''
        if a.get('plan'):assert verify(p,h,a)['valid']
        if m in ('start','extended'):
            assert a['initial_sha256']==start_hash(x) and a['mipstart_loaded'] and F(a['cbc_start_cost'])==F(x['plant']['cost'])
            assert 'MIPStart values read for' in raw and 'MIPStart provided solution with cost' in raw
        if a['status']=='OPTIMAL':assert 'Result - Optimal solution found' in raw and a.get('plan')
        out[m]=dict(status=a['status'],schedule_verified=bool(a.get('plan')),mipstart=a.get('mipstart_loaded',False))
    if n.startswith('G5'):out['structure']=structure(x)
    return out

