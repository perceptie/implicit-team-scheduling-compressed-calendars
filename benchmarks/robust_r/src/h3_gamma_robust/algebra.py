"""Finite exhaustive checks; analytical statements and scopes are in the report."""
import json
from collections import Counter
from fractions import Fraction
from itertools import combinations, combinations_with_replacement, permutations, product
from math import inf
from pathlib import Path
from robust_rf import profile_fee

counts=Counter()
examples={}
def verify(name,condition):
    counts[name]+=1
    if not condition:
        raise AssertionError(name)

def raw_cost(rates,load,fail=()):
    pool=[r for i,r in enumerate(rates) if i not in fail]
    return min((sum(chosen) for chosen in combinations(pool,load)),default=inf)

# Single-slot wear economics, including signed, tied and irregular spacings.
for m in range(2,6):
    for beta in combinations_with_replacement(range(-1,4),m):
        for g in (1,2,3):
            b=[(0,list(range(g)))]
            rate=[[v] for v in beta]
            nom=[profile_fee(rate,(k,),b) for k in range((m-1)*g+1)]
            post=[profile_fee(rate,(k,),b,(0,)) for k in range((m-1)*g+1)]
            gap=[p-n for p,n in zip(post,nom)]
            for k in range(len(nom)):
                q,r=divmod(k,g)
                expected=(g-r)*(beta[q]-beta[0])+(r*(beta[q+1]-beta[0]) if r else 0)
                verify("single_bucket_delta",gap[k]==expected)
            for th in (0,1,2,3,5,9):
                vals=[max(n,p-th) for n,p in zip(nom,post)]
                verify("univariate_max_convex",all(x+z>=2*y for x,y,z in zip(vals,vals[1:],vals[2:])))
            if all(beta[i]+beta[i+2]>=2*beta[i+1] for i in range(m-2)):
                verify("convex_gaps_sufficient_for_delta",all(x+z>=2*y for x,y,z in zip(gap,gap[1:],gap[2:])))

# Two types, two slots per type. One failure set across every physical slot.
for flat in product(range(3),repeat=6):
    rate=list(zip(flat[:3],flat[3:]))
    b=[(0,[0,1]),(1,[2,3])]
    orders=[all(rate[i][a]<=rate[j][a] for a in (0,1)) for i in range(3) for j in range(i+1,3)]
    for k in (1,2):
        losses=list(combinations(range(3),k))
        table={}
        for F in [()]+losses:
            for a in range(2):
                fees=[raw_cost([row[a] for row in rate],q,F) for q in range(4)]
                for x in range(2*(3-k)+1):
                    q,s=divmod(x,2)
                    actual=sum(fees[w] for w in [q,q+s])
                    alt=min(fees[y]+fees[x-y] for y in range(max(0,x-3),min(3,x)+1))
                    verify("balanced_simultaneous_optimum",actual==alt)
                    table[F,a,x]=actual
        for xa,xb in product(range(2*(3-k)+1),repeat=2):
            fixed=[sum(table[F,a,x] for a,x in enumerate([xa,xb])) for F in losses]
            if all(orders):
                verify("common_order_prefix_is_worst",fixed[0]==max(fixed))
            nom=sum(table[(),a,x] for a,x in enumerate([xa,xb]))
            delta=max(sum(table[F,a,x]-table[(),a,x] for a,x in enumerate([xa,xb])) for F in losses)
            verify("common_physical_loss_identity",max(fixed)-nom==delta)
            verify("bucket_formula_vs_physical",all(profile_fee(rate,(xa,xb),b,F)==v for F,v in zip(losses,fixed)))

# Independent fleet enumeration, dual thresholds, schedule/threshold order and gamma above P.
def adv(v,g):
    return max(sum(v[i] for i,t in enumerate(bits) if t)
               for bits in product((0,1),repeat=len(v)) if sum(bits)<=g)
def dual(v,g,t):
    return g*t+sum(max(x-t,0) for x in v)
for p in range(1,5):
    for v in product(range(4),repeat=p):
        for g in range(p+3):
            verify("bs_top_dual",adv(v,g)==sum(sorted(v,reverse=True)[:g])==min(dual(v,g,t) for t in (0,*v)))
for v,w in product(product(range(3),repeat=2),repeat=2):
    for a,b,g in product(range(-1,2),range(-1,2),range(4)):
        verify("min_schedule_min_theta",min(a+adv(v,g),b+adv(w,g))==
               min(min(a+dual(v,g,t),b+dual(w,g,t)) for t in {0,*v,*w}))

# Exact global hard capacity, including arbitrary per-profile caps and empty slots.
for m,n in product(range(1,4),repeat=2):
    for a,b in product(range(m+1),range(n+1)):
        for x,y,g in product(range(m+1),range(n+1),range(5)):
            physical=all(x<=m-k and y<=n-j for k,j in product(range(a+1),range(b+1)) if k+j<=g)
            verify("hard_capacity",physical==(x<=m-min(a,g) and y<=n-min(b,g)))
# A fractional allocation in the multi-loss knapsack has a gap on a single profile.
beta=(0,1,10)
verify("multi_lp_gap",raw_cost(beta,1,(0,))-raw_cost(beta,1)==1 and
       Fraction(raw_cost(beta,1,(0,1))-raw_cost(beta,1),2)==5)
# Mathematically valid counterexamples.
rates=[(0,10),(10,0)]
loss=[sum(raw_cost([r[a] for r in rates],1,(f,)) for a in range(2)) for f in range(2)]
independent=sum(max(raw_cost([r[a] for r in rates],1,(f,)) for f in range(2)) for a in range(2))
verify("inconsistent_failure_counterexample",max(loss)==10 and independent==20)
examples["mixed_order"]=[max(loss),independent]
# Max of separable functions need not be separable or M-convex on a fixed-cardinality slice.
def hinge(w,x,t):
    return max(0,sum(a*b for a,b in zip(w,x))-t)
vals=[hinge([2,2],x,2) for x in product([0,1],repeat=2)]
verify("rectangle_counterexample",vals==[0,0,0,2])
examples["rectangle"]=vals
weights=[1,4,2,3]
x,y=[1,1,0,0],[0,0,1,1]
moves=[]
for j in [2,3]:
    u,v=x[:],y[:]
    u[0],u[j],v[0],v[j]=0,1,1,0
    moves.append(hinge(weights,u,5)+hinge(weights,v,5))
verify("exchange_counterexample",hinge(weights,x,5)+hinge(weights,y,5)==0 and min(moves)>0)
examples["exchange_sum_after"]=moves
# Exact weighted-sum dual bound by enumerating all affine-line intersections.
pairs=[(0,6),(4,4),(6,0)]
lines=[(a-b,b) for a,b in pairs]
critical={Fraction(0),Fraction(1)}
for (s,b),(t,c) in combinations(lines,2):
    if s!=t and 0<=(v:=Fraction(c-b,s-t))<=1:
        critical.add(v)
lo=max(min(s*t+b for s,b in lines) for t in critical)
verify("scalar_mixing_gap",lo==3 and min(max(a,b) for a,b in pairs)==4)
examples["weighted_bound_and_value"]=[int(lo),4]
# A two-tier surcharge has a nonconvex delta but its one-dimensional epigraph is convex.
two=[raw_cost((0,3,3),q,(0,))-raw_cost((0,3,3),q) for q in range(3)]
verify("two_tier_delta_nonconvex",two==[0,3,3])
examples["two_tier_delta"]=two
# A single two-skill task chooses team {p,q} with two losses of size four,
# or {r} with a fee of three and no exposure. Min over schedules need not be convex in theta.
outer=[t+min(2*max(0,4-t),3) for t in range(6)]
verify("outer_not_convex",outer==[3,4,5,5,4,5] and outer[1]+outer[3]<2*outer[2])
examples["theta_nonconvex"]=outer
for lam,d in product(range(1,5),range(1,5)):
    attainable={sum((d+1)**a*q for a,q in enumerate(load))
                for load in product(range(d+1),repeat=lam)}
    verify("threshold_alphabet_lower_bound",len(attainable)==(d+1)**lam)
Path("algebra.json").write_text(json.dumps(dict(checks=counts,total=sum(counts.values()),examples=examples),indent=2)+"\n")
print("algebra",sum(counts.values()))

