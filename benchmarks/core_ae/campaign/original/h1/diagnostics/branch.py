from dual import *
import itertools
def derived(p,ub,tau):
    masks=sorted(set(p['robot_skills'])); groups=defaultdict(list); leaves=[]
    elig={q:set(j for t in minimal_menus(masks,q,10000) for j in t) for q in set(p['requirements'])}
    for i,q in enumerate(p['requirements']):
        if len(elig[q])>1: groups[q].append(i)
        else: leaves.append(i)
    # A pair of tasks in one group gives a physical K2,2. Distinct zones have
    # a single shared relay; incidence of the surviving one-per-zone tasks is a tree.
    assert all(len(elig[q])>=2 for q in groups)
    core=[v[0] for v in groups.values()]
    for q in groups:
        for t in groups:
            if t!=q: assert len(elig[t]&elig[q])<=1
    edges=set();verts=set()
    for q in groups:
        for j in elig[q]:
            edges.add((q,j));verts.add(('q',q));verts.add(('p',j))
    # Verify acyclicity directly even if there are several components.
    parent={x:x for x in verts}
    def root(x):
        while x!=parent[x]:x=parent[x]
        return x
    for q,j in edges:
        x,y=root(('q',q)),root(('p',j));assert x!=y;parent[x]=y
    rest=sorted(set(sum(groups.values(),[]))-set(core))
    assert tau<=len(rest)
    keep=sorted(leaves+core+rest[:tau]);new={**p}
    for field in ('requirements','availability','c','d'):new[field]=[p[field][u] for u in keep]
    old={e['task']:e for e in ub['plan']};plan=[{**old[u],'task':i} for i,u in enumerate(keep)]
    cost=sum(new['d'][i][e['type']]+sum(new['c'][i][r][e['type']] for r in e['robots']) for i,e in enumerate(plan))
    init=dict(status='FEASIBLE',plan=plan,makespan=max(e['slot']+1 for e in plan),cost=str(cost))
    return new,init,keep
def challenge():
    p=dict(robot_skills=[1,2,4],requirements=[3,6,5],runs=[dict(type='0',length=2),dict(type='1',length=1)],
           c=[[{'0':0,'1':0} for r in range(3)] for u in range(3)],availability=[{'0':True,'1':True} for _ in range(3)],d=[{'0':0,'1':1} for _ in range(3)])
    seq=[(0,0,[0,1]),(1,1,[1,2]),(2,2,[0,2])]
    return p,dict(status='FEASIBLE',cost='1',makespan=3,plan=[dict(task=u,slot=s,type=str(int(s==2)),robots=rs) for u,s,rs in seq])
def search(p,h,c,lb,inc,deadline):
    """Complete DFS over minimal physical calls, with conditional singleton forest dual bounds."""
    start=time.monotonic();upper=int(inc['cost']);best=inc;nodes=0;cut=0;gen=0;timed=False
    if ceil(lb)>=upper:return dict(proven=True,nodes=1,pruned=1,generated=0,inc=inc,search_s=time.monotonic()-start,branching=False)
    caps=Counter(a for _,a in c['reps']);prices=c['prices'];idx={a:j for j,a in enumerate(c['labels'])}
    offset=sum(row[idx[a]]*cap for row in prices for a,cap in caps.items()); opts=[]
    for u,q in enumerate(p['requirements']):
        dom=[]
        for t in c['patterns'][q]:
            for s,a in c['reps']:
                if not p['availability'][u][a]:continue
                for rs in product(*(c['copies'][j] for j in t)):
                    fee=p['d'][u][a]+sum(p['c'][u][r][a] for r in rs)
                    reduced=PRICE_SCALE*fee+sum(prices[r][idx[a]] for r in rs)
                    dom.append((reduced,s,sum(1<<r for r in rs),rs,a,fee))
        opts.append(sorted(dom))
    busy=[0]*h;partial={}
    def visit(rem,fixed):
        nonlocal nodes,cut,best,upper,gen
        if time.monotonic()>=deadline:raise TimeoutError
        nodes+=1
        if not rem:
            cost=sum(e[-1] for e in partial.values())
            if cost<upper:
                plan=[dict(task=u,slot=e[1],robots=list(e[3]),type=e[4]) for u,e in sorted(partial.items())]
                best=dict(cost=str(cost),status='FEASIBLE',plan=plan,makespan=max(x['slot'] for x in plan)+1)
                assert verify(p,h,best)['valid'];upper=cost
            return
        domains={};base=fixed-offset
        for u in rem:
            cand=[v for v in opts[u] if not(v[2]&busy[v[1]])]
            if not cand:cut+=1;return
            base+=cand[0][0];domains[u]=cand
        slack=(upper-1)*PRICE_SCALE-base
        if slack<0:cut+=1;return
        def surviving(u):
            ds=domains[u];bestred=ds[0][0];fresh=set()
            for e in ds:
                if e[0]>bestred+slack:break
                # Quotient unused identical-label slots; retain one per (label,team).
                tag=(e[4],e[3])
                if busy[e[1]]==0:
                    if tag in fresh:continue
                    fresh.add(tag)
                yield e
        choices={u:list(surviving(u)) for u in rem}
        # Resolve high-incidence tasks in ties.
        u=min(rem,key=lambda u:(len(choices[u]),-max(len(t) for t in c['patterns'][p['requirements'][u]]),u))
        future=rem-{u}
        for e in choices[u]:
            gen+=1;busy[e[1]]|=e[2];partial[u]=e
            visit(future,fixed+e[0])
            busy[e[1]]^=e[2];del partial[u]
            if ceil(lb)>=upper:return
    try:visit(set(range(len(opts))),0)
    except TimeoutError:timed=True
    return dict(proven=not timed or ceil(lb)>=upper,nodes=nodes,generated=gen,pruned=cut,inc=best,search_s=time.monotonic()-start,branching=gen>0)
def cases():
    yield 'triangle',*challenge(),3,19,1,[],None
    for tau in (4,6,8,12):
        for i in range(5 if tau==8 else 3):
            name=f'E-{(855 if tau==12 else 845)+i:04}'
            raw=archive('raw',name);s=raw['spec'];p=archive('inputs',name);ub=raw['replies']['RF-LNS'];original=tau==8
            new,init,keep=derived(p,ub,tau)
            if original:assert keep==list(range(len(p['requirements'])))
            yield (name if original else f'{name}-tau{tau}'),new,init,s['H'],s['solver_seed'],tau,keep,name
def run_case(name,p,init,h,seed,tau,keep,parent,budget=15):
    import baselines
    out=HERE/('bb_'+name+'.json')
    if out.exists():return
    assert verify(p,h,init)['valid']
    st=time.monotonic();oracle=Oracle(p,h)
    try:
        c=compact(p,h,seed);a=oracle.query(dict(kind='agg',prices=c['prices']));lb=F(a['lb'])
    finally:oracle.close()
    dual_s=time.monotonic()-st;warm0=int(init['cost'])
    new=recover(p,h,c,seed);cand=min([v for v in (init,new) if v],key=lambda v:int(v['cost']))
    pre=time.monotonic()-st
    ans=search(p,h,c,lb,cand,st+budget)
    elapsed=time.monotonic()-st
    assert verify(p,h,ans['inc'])['valid'] and lb<=int(ans['inc']['cost'])
    # Independent reruns with the same cap. Phase-1's default internal node limit
    # affects cut selection only. Actual outer enumeration has a time limit.
    st=time.monotonic();rf=cmd_json(ENGINE,dict(problem=p,mode='additive',deadline=h,seconds=budget,seed=seed),budget+4)
    rft=time.monotonic()-st
    if rf['status'] in ('FEASIBLE','OPTIMAL'):assert verify(p,h,rf)['valid']
    assert not rf.get('cost') or rf['status']!='OPTIMAL' or int(rf['cost'])>=lb
    if rf['status']=='OPTIMAL' and ans['proven']:assert F(rf['cost'])==F(ans['inc']['cost'])
    # Keep CBC working files inside H1 even though the model source is read-only.
    baselines.ROOT=HERE
    cbc_start=time.monotonic()
    cb=baselines.solve(p,h,'MILP-TI',seconds=budget,threads=1,seed=seed);cbt=time.monotonic()-cbc_start
    if cb.get('plan'):assert verify(p,h,cb)['valid']
    if cb['status']=='OPTIMAL' and ans['proven']:assert F(cb['cost'])==F(ans['inc']['cost'])
    ans.update(instance=name,tau=tau,n=len(p['requirements']),h=h,seed=seed,parent=parent,retained=keep,initial_ub=warm0,
               recovered_ub=int(cand['cost']),root_lb=a['lb'],K=len(oracle.groups),dual_s=dual_s,prep_s=pre,bb_s=elapsed,
               rf_status=rf['status'],rf_cost=rf.get('cost'),rf_s=rft,rf_stats=rf.get('stats'),cbc_status=cb['status'],cbc_cost=cb.get('cost'),cbc_s=cbt)
    write(out.name,ans);print(name,'root',lb,'UB',warm0,'best',ans['inc']['cost'],'nodes',ans['nodes'],'proof',ans['proven'],rf['status'],cb['status'],flush=True)
if __name__=='__main__':
    for case in cases():run_case(*case)

