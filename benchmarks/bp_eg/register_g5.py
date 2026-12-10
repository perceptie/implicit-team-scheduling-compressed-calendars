"""Freeze coupled ER pairs with structural witnesses. No scheduling solver is used."""
import gzip
import hashlib
import itertools
import json
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent
def pack(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':')).encode()

def connected(adj, live):
    if not live:
        return True
    seen = {min(live)}
    stack = list(seen)
    while stack:
        new = (adj[stack.pop()] & live) - seen
        seen.update(new)
        stack.extend(new)
    return seen == live

def has_clique_separator(adj):
    vertices = set(range(len(adj)))
    def grow(clique, candidates):
        if not connected(adj, vertices - clique):
            return True
        return any(grow(clique | {v}, {w for w in candidates & adj[v] if w > v})
                   for v in candidates)
    return grow(set(), vertices)

def forest(adj, live):
    parent = list(range(len(adj)))
    def root(v):
        while parent[v] != v:
            v = parent[v]
        return v
    for u in live:
        for v in adj[u] & live:
            if u < v:
                i, j = root(u), root(v)
                if i == j:
                    return False
                parent[i] = j
    return True

def backbone(i):
    n = 15+3*i
    k = (n-2)//2
    rng = random.Random(734902+i)
    for attempt in itertools.count(1):
        edges = [pair for pair in itertools.combinations(range(n),2) if rng.random() < 5.8/(n-1)]
        adj = [set() for _ in range(n)]
        for u,v in edges:
            adj[u].add(v)
            adj[v].add(u)
        if min(map(len,adj))<3 or has_clique_separator(adj):
            continue
        colors = {}
        while len(colors)<n:
            u = max(set(range(n))-colors.keys(), key=lambda v:(len({colors[w] for w in adj[v] if w in colors}),len(adj[v]),v))
            used = {colors[w] for w in adj[u] if w in colors}
            colors[u] = next(c for c in itertools.count() if c not in used)
        if max(colors.values())!=3:
            continue
        for _ in range(100):
            order = list(range(n)); rng.shuffle(order)
            keep = set()
            for u in order:
                if len(keep)<n-k and forest(adj,keep|{u}):
                    keep.add(u)
            if len(keep)!=n-k:
                continue
            deleted = sorted(set(order)-keep)
            match = {}
            def augment(u,seen):
                for v in sorted(adj[u]&keep-seen):
                    seen.add(v)
                    if v not in match or augment(match[v],seen):
                        match[v] = u
                        return True
                return False
            if all(augment(u,set()) for u in deleted):
                return edges, sorted((min(v,u),max(v,u)) for v,u in match.items()), deleted, colors, attempt

def make(i,wide,graph):
    edges,matching,deleted,colors,attempt = graph
    n=len(colors); name=f"G5{'W' if wide else 'N'}-{i:02}"
    labels=['0','0','1','2' if i%2==0 else '1']
    types=sorted(set(labels)); rng=random.Random(101621+i)
    rows=[]; wear=[]; need=[0]*n; teams=[[] for _ in need]; menu=[]; next_bit=0
    def clause(users,number,distinct):
        nonlocal next_bit
        bit=1<<next_bit; next_bit+=1; first=len(rows)
        for j in range(number):
            rows.append(bit|((j+1)<<(12*n+64)) if distinct else bit)
            wear.append(j%4)
        for u in users:
            need[u]|=bit; teams[u].append(first)
    for e in edges:
        clause(e,1,False)
    for e in matching:
        clause(e,2,False)
    for u in range(n):
        counts=(17,18,17) if wide and u%3==0 else (2,)*(1+u%2)
        for c in counts:
            clause((u,),c,True)
        menu.append(math.prod(counts))
    d=[]; c=[]
    for u in range(n):
        step=rng.randint(7,14); base=rng.randint(-3,3); intercept=rng.randint(-2,1)
        d.append({a:base+step*int(a) for a in types})
        c.append([{a:intercept+w for a in types} for w in wear])
    runs=[dict(type=a,length=len(list(g))) for a,g in itertools.groupby(labels)]
    p=dict(requirements=need,robot_skills=rows,c=c,d=d,runs=runs,availability=[dict.fromkeys(types,True) for _ in need])
    plan=[dict(task=u,slot=colors[u],robots=teams[u],type=labels[colors[u]]) for u in range(n)]
    cost=sum(d[u][v['type']]+sum(c[u][r][v['type']] for r in v['robots']) for u,v in enumerate(plan))
    return dict(name=name,family=name[:3],n=n,h=4,seed=734902+i,graph_attempt=attempt,edges=edges,
                doubled_matching=matching,forest_deletion=deleted,tau=len(deleted),menu_counts=menu,problem=p,
                plant=dict(plan=plan,cost=str(cost),makespan=4,status='FEASIBLE'))

def freeze(path,data):
    if path.exists():
        assert path.read_bytes()==data, path
    else:
        path.write_bytes(data)
if __name__=='__main__':
    rows=[]
    for i in range(6):
        graph=backbone(i)
        for wide in (False,True):
            x=make(i,wide,graph)
            data=bytearray(gzip.compress(pack(x),mtime=0));data[9]=255
            freeze(ROOT/'inputs'/(x['name']+'.json.gz'),data)
            rows.append(dict(name=x['name'],seed=x['seed'],n=x['n'],edges=len(x['edges']),tau=x['tau'],
                             lambda_types=len(x['problem']['runs']),graph_attempt=x['graph_attempt'],
                             max_profile_menus=max(x['menu_counts']),sha256=hashlib.sha256(data).hexdigest()))
    manifest=dict(protocol='All twelve retained. ER Bernoulli p=5.8/(n-1), conditioned on minimum degree 3, no clique separator, greedy four-colorability and a structural tau witness. Matched edge profiles have a second two-copy mandatory profile. Disjoint incidence four-cycles lower-bound tau and deletion to a forest attains it. Identical graph, calendar and base costs within each narrow/wide pair. Level-0 gaps are measured outcomes. All integer methods 60 seconds from input to model/search including setup, 90 s outer watchdog. Native TI, matched plant TI start and identical RF plant. Offline 300 s TI-start on narrow G5 lacking a 60 s optimum. No structural optimum solver on G5.', instances=rows)
    path=ROOT/'g5_preregistered.json';freeze(path,pack(manifest))
    freeze(ROOT/'g5_preregistered.sha256',(hashlib.sha256(path.read_bytes()).hexdigest()+'  '+path.name+'\n').encode())
    print([(x['name'],x['edges'],x['tau']) for x in rows])

