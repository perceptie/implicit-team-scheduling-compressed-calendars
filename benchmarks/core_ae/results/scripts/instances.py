"""Deterministic mission families. Each task clause describes a field capability's supplier set."""
import itertools
import math
import random
from collections import Counter, defaultdict


def configurations():
    specs = []
    def add(s, count, **kw):
        for i in range(count):
            seed = 314159 + len(specs) * 71
            specs.append(dict(id=f"{s}-{len(specs):04}", regime=s, seed=seed, replicate=i, solver_seed=seed+17, **kw))
    for r in ("A1","A2","A3"):
        for n in (10,20,40,80): add(r,10,n=n,H=16)
    for h in (16,64,256,1000,10000,10**6,10**9,10**12): add("B1",10,n=30,H=h)
    for s in specs:
        if s["regime"]=="B1":
            s["seed"]=314159+(120+s["replicate"])*71
            s["solver_seed"]=s["seed"]+17
    for n,t in itertools.product((20,50,100,200,350,500),(0,1,2)): add("B2_cost",10,n=n,t=t,H=16)
    for n in (50,100,250,500): add("B2_forest",10,n=n,H=32)
    for axis,values in [("forced",(1,4,8,16,32)),("copies",(2,8,20,50,100)),("rank",(4,16,40,80,160))]:
        for v in values: add("B3_"+axis,10,n=v+2 if axis=="rank" else 20,H=4,level=v)
    for n in (20,40,60): add("C1",20,n=n,H=12)
    for i in range(45): add("C2_e2e",1,n=18,H=12,D=2+i%4,B=2+(i//4)%3)
    for N,U in itertools.product((10,25,50),(2,3,4,5)):
        for i in range(10): add("C2_micro",1,N=N,U=U,r=2+i%2,affine=i in (8,9))
    for n in (30,60,120,200,300): add("D",10,n=n,H=16)
    for j,(n,R,P,S,H) in enumerate([(50,30,10,8,12),(100,50,14,10,16),(200,80,18,12,20),(350,120,22,14,24),(500,150,25,16,30)]):
        add("E",10,n=n,R=R,P=P,S=S,H=H,scale="S"+str(j+1))
    return specs


class Design:
    def __init__(self):
        self.masks=[]
        self.needs=[]
        self.index={}
    def profile(self):
        self.masks.append(0)
        return len(self.masks)-1
    def task(self,clauses):
        need=0
        for ids in clauses:
            key=tuple(sorted(ids))
            if key not in self.index:
                bit=1<<len(self.index)
                self.index[key]=bit
                for p in key: self.masks[p]|=bit
            need |= self.index[key]
        self.needs.append(need)
        return len(self.needs)-1
    def finish(self):
        # Unused diagnostic capabilities distinguish otherwise identical field platforms.
        return [mask|(1<<(len(self.index)+p)) for p,mask in enumerate(self.masks)], self.needs


def mission(s):
    r=s["regime"]; rng=random.Random(s["seed"]); n=s["n"]; H=s["H"]; i=s["replicate"]
    late=False; arbitrary=r=="A3"; primary=set(); role={}; special_av={}; rush=[]
    if r=="E":
        L=3
        # Zones share one cross-trained relay; all other profiles have distinct local capabilities.
        partitions={8:[2,3],10:[2,2,3],12:[2,3,3],14:[2,3,4],16:[2,3,3,4]}
        sizes=partitions[s["S"]]
        order=list(range(s["S"]));rng.shuffle(order)
        zones=[];start=0
        for k in sizes: zones.append(order[start:start+k]); start+=k
        masks=[sum(1<<z[0] for z in zones)]
        options=[]
        for z in zones:
            opts=[sum(1<<x for x in subset) for k in range(1,len(z)+1) for subset in itertools.combinations(z,k)]
            singles=opts[:len(z)]; rest=opts[len(z):];rng.shuffle(rest); options.append(singles+rest)
        while len(masks)<s["P"]:
            for opts in options:
                if opts and len(masks)<s["P"]: masks.append(opts.pop(0))
        # Zone-certified inspection platforms also perform jobs requiring their
        # unique sensor plus 1--3 local skills. These jobs attach as leaves.
        marked=[]
        for i,bit in enumerate(order[start:]):
            options=[j for j in range(1,len(masks)) if j not in marked]
            if i<len(zones): options=[j for j in options if masks[j]&(1<<zones[i][0])]
            pid=max(options,key=lambda j:(masks[j].bit_count(),-j))
            marked.append(pid);masks[pid]|=1<<bit
        target={50:8,100:16,200:28,350:44,500:60}[n]
        coupled=target+len(zones)
        needs=[sum(1<<b for b in zones[u%len(zones)]) for u in range(coupled)]
        for u in range(n-coupled):
            j=u%len(marked);marker=1<<order[start+j]
            local=[b for z in zones for b in z if masks[marked[j]]&(1<<b)]
            subset=rng.sample(local,rng.randint(1,min(3,len(local))))
            needs.append(marker|sum(1<<b for b in subset))
        rng.shuffle(needs)
        counts=[s["R"]//len(masks)+(p<s["R"]%len(masks)) for p in range(len(masks))]
    elif r.startswith("B3"):
        L=2; shape=Design(); N=n-1
        forced=s["level"] if r=="B3_forced" else 1
        candidates=[shape.profile() for _ in range(N)];escape=shape.profile()
        shape.task([candidates[:N//2],candidates[N//2:]])
        for p in candidates: shape.task([[escape,p]]+[[shape.profile()] for _ in range(forced)])
        masks,needs=shape.finish();counts=[1]*len(masks)
        if r=="B3_copies": counts[escape]=s["level"]
    else:
        L=3 if r in ("A1","B1","B2_cost") else (16 if r=="B2_forest" else (s["B"]-1 if r=="C2_e2e" else 2))
        t={"A1":0,"A2":1+i%3,"A3":1+i%2,"B1":1,"B2_cost":s.get("t",0),"B2_forest":0,
           "C1":1+(i%2),"C2_e2e":1,"D":0 if i<5 else 1+i%2}[r]
        regions=max(1,t,(n+17)//18)
        width=(2+i%2 if r.startswith("A") else 2)
        if r=="B2_forest": width=8
        shape=Design();previous=None
        for g in range(regions):
            size=n//regions+(g<n%regions)
            a=shape.profile();b=shape.profile();primary.add(a)
            W=5 if r=="C1" and g<t else (s["D"] if r=="C2_e2e" else width)
            hub=[[a,b]]+[[shape.profile(),shape.profile()] for _ in range(W-1)]
            if previous is not None: hub.append([previous])
            main=shape.task(hub); previous=hub[1][0]; roles=[main]
            if g<t:
                if arbitrary: connector=[[a],[b]]
                else:
                    cw=s["D"] if r=="C2_e2e" else (1+(g%3) if r=="C1" else 1)
                    connector=[[a,b]]+[[shape.profile(),shape.profile()] for _ in range(cw-1)]
                central=shape.task(connector);roles.append(central)
            forced_jobs=[];flex_jobs=[]
            for j in range(size-len(roles)):
                if j%4==0 or (r=="C1" and j<5):
                    k=(1+j%5) if r=="C1" else 1
                    job=shape.task([[a,shape.profile()]]+[[shape.profile(),shape.profile()] for _ in range(k-1)])
                    flex_jobs.append(job)
                else:
                    job=shape.task([[a if j%3 else b]])
                    if j%3: forced_jobs.append(job)
            rush.append((a,forced_jobs,flex_jobs))
            role[g]=(a,b,main)
        masks,needs=shape.finish()
        counts=[1]*len(masks)
        for a,b,main in role.values():
            counts[a]=2;counts[b]=2
            if r=="D": counts[b]=3
        if r=="B1": late=True
    labels=[str(k) for k in range(L)]
    lengths=[H//L+(k<H%L) for k in range(L)]
    if late: lengths=[H-4,3,1]
    if r.startswith("A"):
        early=1+i%3
        lengths=[early]+[(H-early)//(L-1)+(j<(H-early)%(L-1)) for j in range(L-1)]
    runs=[dict(type=a,length=h) for a,h in zip(labels,lengths)]
    ids=[p for p,m in enumerate(counts) for _ in range(m)]
    robots=[masks[p] for p in ids]
    offsets=[k for m in counts for k in range(m)]
    wear=[[rng.randint(0,2)+2*j for _ in labels] for p,m in enumerate(counts) for j in range(m)]
    c=[];d=[];avail=[]
    for u,req in enumerate(needs):
        alpha={p:[rng.randint(-7,7)-(3 if p in primary else 0) for _ in labels] for p,m in enumerate(masks) if m&req}
        zero=dict.fromkeys(labels,0);row=[]
        for robot,p in enumerate(ids):
            row.append({a:alpha[p][k]+wear[robot][k]+(offsets[robot]*(u%5) if arbitrary else 0)
                        for k,a in enumerate(labels)} if p in alpha else zero)
        c.append(row)
        d.append({a:rng.randint(-8,8)+(2 if k else 0) for k,a in enumerate(labels)})
        av=dict.fromkeys(labels,True)
        if L>1 and rng.random()<(.65 if r=="E" else .32):
            av[rng.choice(labels)]=False
        if late: av=dict.fromkeys(labels,True) if u else {a:k==L-1 for k,a in enumerate(labels)}
        avail.append(av)
    if r.startswith("A"):
        # A short inspection permit creates shared demand on the two primary copies.
        # Vary permit saturation by replicate. Calls outside the permit have
        # an eligible regular shift; this plants a feasible fallback window.
        for row in avail: row[labels[-1]]=True
        forced_quota=(2*early,early,0)[i%3]
        for a,forced,flex in rush:
            for u in forced[:forced_quota]+flex[:early+1]:
                avail[u]={label:(k==0) for k,label in enumerate(labels)}
            for u in flex[:early+1]:
                for pid in set(ids):
                    group=[j for j,v in enumerate(ids) if v==pid]
                    if not masks[pid]&needs[u]: continue
                    low=min(c[u][j]["0"] for j in group)
                    for j in group: c[u][j]["0"]+=(-7 if pid==a else -4)-low
    if r=="D":
        avail[0]=dict.fromkeys(labels,True)
        a,b,_=role[0]
        byp=[[j for j,p in enumerate(ids) if p==h] for h in (a,b)]
        # Mission has a high-wear spare for b and active, cheaper primary copy of a.
        for u in range(n):
            for k,label in enumerate(labels):
                for j,rr in enumerate(byp[1]): c[u][rr][label]=c[u][byp[1][0]][label]+10*j
                for j,rr in enumerate(byp[0]): c[u][rr][label]=c[u][byp[0][0]][label]+5*j
        special_av={"spare":byp[1][-1],"primary":byp[0][0],"backup":byp[0][1]}
    return dict(robot_skills=robots,requirements=needs,runs=runs,c=c,d=d,availability=avail),special_av


def micro(s):
    rng=random.Random(s["seed"]);N=s["N"];U=s["U"];r=s["r"];target=(1<<U)-1
    rows=[]
    for j in range(N):
        row=[[-1,0,rng.randrange(-4,5)]]
        for b in range(r):
            row.append([b,0,rng.randrange(-5,6)])
            # Sparse skill options, including a guaranteed assignment for each responsibility.
            subset={j%U,rng.randrange(U)}
            for bit in sorted(subset): row.append([b,1<<bit,rng.randrange(-8,8)])
            if j%7==0 and len(subset)>1: row.append([b,sum(1<<i for i in subset),rng.randrange(-8,8)])
        rows.append(row)
    cap=min(8,max(2,(U+1)//2+2))
    fees=[[rng.randrange(-2,3)]*N if s["affine"] else sorted(rng.randrange(-3,6) for _ in range(cap)) for b in range(r)]
    return dict(mode="local_oracle",rows=rows,marginals=fees,target=target,fixed=0,private=target)

