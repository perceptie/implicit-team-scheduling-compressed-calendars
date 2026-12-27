"""Exact load-vector specialization of RF-ITS with fixed-threshold forest messages."""
from collections import defaultdict
from functools import lru_cache
from itertools import combinations, product
from math import inf


def minimal_teams(masks, need):
    suppliers = [[p for p,m in enumerate(masks) if m & bit]
                 for bit in (1 << i for i in range(need.bit_length())) if need & bit]
    partial = {frozenset()}
    for clause in suppliers:
        expanded = {team | {p} for team in partial for p in clause}
        partial = {s for s in expanded if not any(t < s for t in expanded)}
    return sorted(tuple(sorted(s)) for s in partial)


def profile_fee(rate, loads, buckets, lost=()):
    cost = 0
    for k,(a,slots) in zip(loads,buckets):
        if not k:
            continue
        survivors = sorted(row[a] for r,row in enumerate(rate) if r not in lost)
        q,s = divmod(k,len(slots))
        if q+(s>0)>len(survivors):
            return inf
        cost += len(slots)*sum(survivors[:q]) + (s*survivors[q] if s else 0)
    return cost


class Engine:
    def __init__(self, data):
        self.data = data
        self.teams = [minimal_teams(data["masks"],req) for req in data["needs"]]
        self.n,self.P = len(self.teams),len(data["masks"])
        self.types = [a for a,g in data["runs"] for _ in range(g)]
        self.graph = defaultdict(list)
        for u,teams in enumerate(self.teams):
            for p in sorted({p for team in teams for p in team}):
                self.graph[u].append(self.n+p)
                self.graph[self.n+p].append(u)
        self.cut = []
        while True:
            visited = set()
            def cycle(v, parent, path):
                visited.add(v)
                for w in self.graph[v]:
                    if w == parent or w in self.cut:
                        continue
                    if w in path:
                        return path[path.index(w):]
                    if w not in visited:
                        found = cycle(w,v,path+[w])
                        if found:
                            return found
            found = None
            for v in range(self.n+self.P):
                if v not in visited and v not in self.cut:
                    found = cycle(v,None,[v])
                    if found:
                        break
            if not found:
                break
            self.cut.append(min(v for v in found if v < self.n))
        self.children = {}
        self.parents = {}
        self.roots = []
        def orient(v,parent):
            self.parents[v] = parent
            self.children[v] = [w for w in self.graph[v] if w!=parent and w not in self.cut]
            for w in self.children[v]:
                orient(w,v)
        for v in range(self.n+self.P):
            if v not in self.parents and v not in self.cut:
                self.roots.append(v)
                orient(v,None)

    def outer(self):
        # Canonical representatives for a new distinguished slot of each type.
        def rec(i, fixed):
            if i == len(self.cut):
                yield fixed
                return
            u = self.cut[i]
            used = sorted({h for h,t in fixed.values()})
            fresh = {}
            for h,a in enumerate(self.types):
                if h not in used:
                    fresh.setdefault(a,h)
            for h in used+list(fresh.values()):
                if self.data["allowed"][u][self.types[h]]:
                    for team in self.teams[u]:
                        yield from rec(i+1,dict(fixed,**{}) | {u:(h,team)})
        yield from rec(0,{})

    def solve(self,gamma,kind="r2"):
        d=self.data
        best=(inf,inf)
        best_plan=None
        loops=0
        for fixed in self.outer():
            named = sorted({h for h,_ in fixed.values()})
            buckets=[(self.types[h],[h]) for h in named]
            for a in sorted(set(self.types)):
                slots=[h for h,b in enumerate(self.types) if b==a and h not in named]
                if slots:
                    buckets.append((a,slots))
            B=len(buckets)
            reserve=[min(len(rate), gamma if kind=="r1" else min(1,gamma)) for rate in d["beta"]]
            fixed_load=[[0]*B for p in range(self.P)]
            fixed_cost=0
            for u,(h,team) in fixed.items():
                a=self.types[h]
                fixed_cost+=d["d"][u][a]+sum(d["alpha"][u][p][a] for p in team)
                for p in team:
                    fixed_load[p][named.index(h)]+=1
            caps=[[len(slots)*(len(rate)-reserve[p]) for a,slots in buckets]
                  for p,rate in enumerate(d["beta"])]
            @lru_cache(None)
            def fee(p,loads):
                rate=d["beta"][p]
                nom=profile_fee(rate,loads,buckets)
                delta=0
                if kind=="r2" and gamma:
                    delta=max(profile_fee(rate,loads,buckets,(r,))-nom for r in range(len(rate)))
                return nom,delta
            points={0}
            if kind=="r2" and 0<gamma<self.P:
                for p in range(self.P):
                    deg=len(self.graph[self.n+p])
                    def collect(b,rest,x):
                        if b==B:
                            points.add(fee(p,tuple(x))[1])
                        else:
                            for k in range(fixed_load[p][b],min(rest,caps[p][b])+1):
                                collect(b+1,rest-k,x+[k])
                    collect(0,deg,[])
            for theta in sorted(points):
                loops+=1
                choices={}
                @lru_cache(None)
                def value(v,z):
                    parent=self.parents[v]
                    kids=self.children[v]
                    opt=(inf,inf)
                    if v<self.n:
                        for team in self.teams[v]:
                            if parent is not None and ((parent-self.n in team)!=(z>=0)):
                                continue
                            for b,(a,_) in enumerate(buckets):
                                if (z>=0 and z!=b) or not d["allowed"][v][a]:
                                    continue
                                c=d["d"][v][a]+sum(d["alpha"][v][p][a] for p in team)
                                val=(c,c)
                                for k in kids:
                                    rr,nn=value(k,b if k-self.n in team else -1)
                                    val=(val[0]+rr,val[1]+nn)
                                if val<opt:
                                    opt=val
                                    choices[v,z]=(b,team)
                    else:
                        p=v-self.n
                        init=fixed_load[p][:]
                        if z>=0:
                            init[z]+=1
                        if any(x>c for x,c in zip(init,caps[p])):
                            return opt
                        states={tuple(init):((0,0),())}
                        for k in kids:
                            options=[(b,value(k,b)) for b in range(-1,B)]
                            nxt={}
                            for loads,(old,path) in states.items():
                                for b,(rr,nn) in options:
                                    if rr==inf or (b>=0 and loads[b]>=caps[p][b]):
                                        continue
                                    new=loads if b<0 else loads[:b]+(loads[b]+1,)+loads[b+1:]
                                    val=(old[0]+rr,old[1]+nn)
                                    if new not in nxt or val<nxt[new][0]:
                                        nxt[new]=(val,path+(b,))
                            states=nxt
                        for loads,(old,path) in states.items():
                            nom,delta=fee(p,loads)
                            val=(old[0]+nom+max(0,delta-theta),old[1]+nom)
                            if val<opt:
                                opt=val
                                choices[v,z]=path
                    return opt
                val=(fixed_cost+(gamma*theta if kind=="r2" else 0),fixed_cost)
                for root in self.roots:
                    rr,nn=value(root,-1)
                    val=(val[0]+rr,val[1]+nn)
                if val<best:
                    best=val
                    plan=dict(fixed)
                    def lift(v,z,h):
                        if v<self.n:
                            b,team=choices[v,z]
                            slot=h if z>=0 else buckets[b][1][0]
                            plan[v]=(slot,team)
                            for child in self.children[v]:
                                on=child-self.n in team
                                lift(child,b if on else -1,slot if on else None)
                            return
                        path=choices[v,z]
                        seats={}
                        for b,(_,ss) in enumerate(buckets):
                            indices=[i for i,x in enumerate(path) if x==b]
                            # Fixed central incidences live only in named singleton buckets.
                            total=len(indices)+fixed_load[v-self.n][b]+int(b==z)
                            order=([h]+[s for s in ss if s!=h]) if b==z else ss
                            pool=[order[j%len(ss)] for j in range(total)]
                            if b==z:
                                pool.remove(h)
                            for _ in range(fixed_load[v-self.n][b]):
                                pool.remove(ss[0])
                            seats.update(zip(indices,pool))
                        for i,(child,b) in enumerate(zip(self.children[v],path)):
                            lift(child,b,seats.get(i))
                    for root in self.roots:
                        lift(root,-1,None)
                    best_plan=[plan[u] for u in range(self.n)]
                value.cache_clear()
            fee.cache_clear()
        return dict(objective=None if best[0]==inf else best[0],
                    nominal=None if best[0]==inf else best[1],plan=best_plan,
                    thresholds_evaluated=loops,cut=self.cut)

