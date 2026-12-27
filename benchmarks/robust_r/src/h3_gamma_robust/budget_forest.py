"""Multiple physical losses per profile: exact Pareto-label/max-plus forest DP."""
from functools import lru_cache
from itertools import combinations
from math import inf
from robust_rf import Engine, profile_fee

def retain(front, vector, assignment):
    if any(all(a<=b for a,b in zip(old,vector)) for old in front):
        return
    for old in list(front):
        if all(a<=b for a,b in zip(vector,old)):
            del front[old]
    front[vector]=assignment

def solve(data,gamma):
    E=Engine(data)
    B0=(0,)*(gamma+1)
    answer=(inf,inf)
    witness=None
    # A physically unavailable mandatory incidence already rules out the outer problem.
    if any(not any(all(len(data["beta"][p])>gamma for p in team) for team in options)
           for options in E.teams):
        return dict(objective=None,nominal=None,plan=None)
    @lru_cache(maxsize=50000)
    def conv(x,y):
        return tuple(max(x[k]+y[j-k] for k in range(j+1)) for j in range(gamma+1))
    def combine(first,second):
        front={}
        for v,s in first.items():
            for w,t in second.items():
                retain(front,conv(v,w),s+t)
        return front
    for outer in E.outer():
        named=sorted({h for h,t in outer.values()})
        buckets=[(E.types[h],[h]) for h in named]
        for a in sorted(set(E.types)):
            slots=[h for h,t in enumerate(E.types) if t==a and h not in named]
            if slots:
                buckets.append((a,slots))
        B=len(buckets)
        fixed=[[0]*B for _ in data["masks"]]
        constant=0
        for u,(h,t) in outer.items():
            a=E.types[h]
            constant+=data["d"][u][a]+sum(data["alpha"][u][p][a] for p in t)
            for p in t:
                fixed[p][named.index(h)]+=1
        @lru_cache(None)
        def local(p,x):
            rate=data["beta"][p]
            worst=[]
            for j in range(gamma+1):
                k=min(len(rate),j)
                worst.append(max(profile_fee(rate,x,buckets,F) for F in combinations(range(len(rate)),k)))
            return tuple(worst)
        @lru_cache(None)
        def visit(v,z):
            out={}
            if v<E.n:
                parent=E.parents[v]
                for t in E.teams[v]:
                    if parent is not None and ((parent-E.n in t)!=(z>=0)):
                        continue
                    for b,(a,ss) in enumerate(buckets):
                        if not data["allowed"][v][a] or (z>=0 and b!=z):
                            continue
                        cost=data["d"][v][a]+sum(data["alpha"][v][p][a] for p in t)
                        cur={(cost,)*(gamma+1):((v,b,t),)}
                        for child in E.children[v]:
                            cur=combine(cur,visit(child,b if child-E.n in t else -1))
                        for score,plan in cur.items():
                            retain(out,score,plan)
            else:
                p=v-E.n
                caps=[max(0,len(data["beta"][p])-gamma)*len(ss) for _,ss in buckets]
                x=fixed[p][:]
                if z>=0:
                    x[z]+=1
                if any(k>c for k,c in zip(x,caps)):
                    return out
                states={tuple(x):{B0:()}}
                for child in E.children[v]:
                    nxt={}
                    for loads,front in states.items():
                        for b in range(-1,B):
                            if b>=0 and loads[b]>=caps[b]:
                                continue
                            new=loads if b<0 else loads[:b]+(loads[b]+1,)+loads[b+1:]
                            merged=combine(front,visit(child,b))
                            if merged:
                                dest=nxt.setdefault(new,{})
                                for score,plan in merged.items():
                                    retain(dest,score,plan)
                    states=nxt
                for loads,front in states.items():
                    for score,plan in front.items():
                        retain(out,conv(score,local(p,loads)),plan)
            return out
        allfront={(constant,)*(gamma+1):()}
        for root in E.roots:
            allfront=combine(allfront,visit(root,-1))
        for score,records in allfront.items():
            if (score[-1],score[0])>=answer:
                continue
            abstract={u:(b,t) for u,b,t in records}
            plan=dict(outer)
            def lift(v,h=None):
                if v<E.n:
                    b,t=abstract[v]
                    slot=buckets[b][1][0] if h is None else h
                    plan[v]=(slot,t)
                    for c in E.children[v]:
                        lift(c,slot if c-E.n in t else None)
                else:
                    p=v-E.n
                    slots_for={}
                    for b,(_,slots) in enumerate(buckets):
                        kids=[c for c in E.children[v] if abstract[c][0]==b and p in abstract[c][1]]
                        uses_parent=(h in slots)
                        ss=([h]+[s for s in slots if s!=h]) if uses_parent else slots
                        qty=len(kids)+int(uses_parent)+fixed[p][b]
                        seats=[ss[j%len(ss)] for j in range(qty)]
                        if uses_parent:
                            seats.remove(h)
                        for _ in range(fixed[p][b]):
                            seats.remove(slots[0])
                        slots_for.update(zip(kids,seats))
                    for c in E.children[v]:
                        lift(c,slots_for.get(c))
            for root in E.roots:
                lift(root)
            witness=[plan[u] for u in range(E.n)]
            answer=(score[-1],score[0])
        visit.cache_clear()
        local.cache_clear()
    return dict(objective=answer[0] if witness else None,nominal=answer[1] if witness else None,plan=witness)

if __name__=="__main__":
    import json
    from pathlib import Path
    import time
    from audit import evaluate
    from run import G, log
    file=Path("multi_dp.jsonl")
    file.write_text("")
    for path in sorted(Path("missions").glob("*.json")):
        d=json.loads(path.read_text())
        for g in G:
            start=time.perf_counter()
            # Single loss is R2, including on missions with six copies per profile.
            if g<=1 and d["id"].endswith("-full"):
                result=Engine(d).solve(g)
                method="threshold"
            else:
                result=solve(d,g)
                method="pareto"
            elapsed=time.perf_counter()-start
            if result["plan"] is not None:
                costs=evaluate(d,result["plan"],g,"multi",False)
                assert result["objective"]==max(costs) and result["nominal"]==costs[0]
            log(file,dict(id=d["id"],model="multi",g=g,method=method,sec=elapsed,**result))
    print("multi_dp",len(file.read_text().splitlines()))

