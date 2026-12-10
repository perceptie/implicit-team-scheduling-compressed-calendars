"""Physical-slot audits and independent raw subset / physical-copy schedule enumeration."""
from collections import Counter
from functools import lru_cache
from itertools import combinations, product
from math import inf


@lru_cache(None)
def one_profile(rate, typed_load, k):
    # Each loss combination is a single physical set shared over the complete mission.
    ans=Counter()
    for lost in combinations(range(len(rate)),k):
        total=0
        for a,q in typed_load:
            survivors=[row[a] for r,row in enumerate(rate) if r not in lost]
            if q>len(survivors):
                total=inf
                break
            total+=sum(sorted(survivors)[:q])
        ans[total]+=1
    return ans


def evaluate(data,plan,limit,kind,distribution=True):
    types=[a for a,g in data["runs"] for _ in range(g)]
    loads=[Counter() for _ in data["beta"]]
    base=0
    assert len(plan)==len(data["needs"])
    for u,(h,team) in enumerate(plan):
        assert 0<=h<len(types) and data["allowed"][u][types[h]] and len(set(team))==len(team)
        need=data["needs"][u]
        def cover(chosen):
            mask=0
            for p in chosen:
                mask |= data["masks"][p]
            return mask&need==need
        assert cover(team) and all(not cover([p for p in team if p!=q]) for q in team)
        base+=data["d"][u][types[h]]+sum(data["alpha"][u][p][types[h]] for p in team)
        for p in team:
            loads[p][h]+=1
    dp=[Counter() for _ in range(limit+1)] if distribution else [-inf]*(limit+1)
    if distribution:
        dp[0][base]=1
    else:
        dp[0]=base
    for p,raw in enumerate(data["beta"]):
        rate=tuple(map(tuple,raw))
        occ=tuple(sorted((types[h],v) for h,v in loads[p].items()))
        local=[one_profile(rate,occ,k) for k in range(min(1 if kind=="r2" else len(rate),limit)+1)]
        if distribution:
            nd=[Counter() for _ in dp]
            for j,counts in enumerate(dp):
                for k,dc in enumerate(local[:limit-j+1]):
                    for c,qty in counts.items():
                        for price,mult in dc.items():
                            nd[j+k][c+price]+=qty*mult
        else:
            nd=[-inf]*len(dp)
            for j,prev in enumerate(dp):
                if prev != -inf:
                    for k,dc in enumerate(local[:limit-j+1]):
                        nd[j+k]=max(nd[j+k],prev+max(dc))
        dp=nd
    return dp


def raw_teams(data,u):
    need=data["needs"][u]
    elig=[i for i,m in enumerate(data["masks"]) if m&need]
    valid=[]
    for k in range(1,len(elig)+1):
        for tup in combinations(elig,k):
            if any(set(s)<=set(tup) for s in valid):
                continue
            union=0
            for p in tup:
                union|=data["masks"][p]
            if union&need==need:
                valid.append(tup)
    return valid


def brute(data,limit,kind):
    types=[a for a,g in data["runs"] for _ in range(g)]
    opts=[[(h,team) for h,a in enumerate(types) if data["allowed"][u][a] for team in raw_teams(data,u)]
          for u in range(len(data["needs"]))]
    best=[(inf,inf)]*(limit+1)
    count=0
    for plan in product(*opts):
        count+=1
        scores=evaluate(data,plan,limit,"r2" if kind=="r2" else "multi",False)
        nom=scores[0]
        for g in range(limit+1):
            worst=max(scores[:g+1])
            if worst<inf:
                best[g]=min(best[g],(nom if kind=="r1" else worst,nom))
    return [(None if w==inf else w,None if n==inf else n) for w,n in best],count

