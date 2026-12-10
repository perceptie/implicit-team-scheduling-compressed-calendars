from collections import defaultdict
from itertools import combinations
def partition(p,level):
    rows=p['robot_skills'];req=p['requirements'];n=len(req)
    profiles=sorted(set(rows));eligible=[];width=[]
    for need in req:
        bits=[1<<k for k in range(need.bit_length()) if need>>k&1]
        # Exact private witness test via union of all suppliers avoiding bit.
        live=set()
        for bit in bits:
            union=0
            for q in profiles:
                if not q&bit:union|=q
            live.update(q for q in profiles if q&bit and (q|union)&need==need)
        clauses={frozenset(q for q in live if q&bit) for bit in bits}
        forced=set().union(*(s for s in clauses if len(s)==1))
        remain={s for s in clauses if not s&forced}
        eligible.append(live);width.append(sum(not any(b<a for b in remain) for a in remain))
    def forest(g):
        parents={}
        def root(x):
            while x in parents:x=parents[x]
            return x
        for u in g:
            roots=[root(x) for x in eligible[u]]
            if len(roots)!=len(set(roots)):return False
            if roots:
                for x in roots[1:]:parents[x]=roots[0]
        return True
    def witness(g,k):
        if forest(g):return []
        for cut in combinations(sorted(g,key=lambda u:(width[u],u)),k):
            if sum(width[u] for u in cut)<=3 and forest([u for u in g if u not in cut]):return list(cut)
        return None
    if level==2 and n<=4:return [(list(range(n)),witness(list(range(n)),2))],width
    shared=defaultdict(set)
    for u in range(n):
        for q in eligible[u]:shared[q].add(u)
    neigh=[set.union(set(),*(shared[q] for q in e))-{u} for u,e in enumerate(eligible)]
    candidates=set()
    for u in range(n):
        for v in neigh[u]:
            if v<=u:continue
            if len(eligible[u]&eligible[v])>=2:candidates.add((u,v))
            for w in neigh[u]&neigh[v]:
                if w>v and not forest([u,v,w]):candidates.add((u,v,w))
    groups=[];todo=set(range(n))
    for c in sorted(candidates,key=lambda x:(-len(x),x)):
        if set(c)<=todo and witness(c,1) is not None:
            groups.append(list(c));todo.difference_update(c)
    for u in sorted(todo):
        choices=sorted(((len(set(g)&neigh[u]),i) for i,g in enumerate(groups) if len(g)<6 and set(g)&neigh[u]),key=lambda a:(-a[0],a[1]))
        for _,i in choices:
            if witness(groups[i]+[u],1) is not None:groups[i].append(u);break
        else:groups.append([u])
    if level==0:
        forests=[]
        for g in groups:
            fragments=[]
            for u in g:
                for b in fragments:
                    if forest(b+[u]):b.append(u);break
                else:fragments.append([u])
            forests+=fragments
        groups=forests
    return [(g,witness(g,level)) for g in groups],width

