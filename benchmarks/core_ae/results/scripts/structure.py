"""Structural certificates from raw input. Exact formulas are checked on the measured graph."""
from collections import Counter
import itertools
import functools
import networkx as nx


def structure(p):
    req=p["requirements"];profiles=sorted(set(p["robot_skills"]));n=len(req)
    graph=nx.Graph();graph.add_nodes_from(range(n+len(profiles)));cache={};widths=[];forced=[]
    for u,need in enumerate(req):
        if need not in cache:
            bits=[];x=need
            while x:
                k=x&-x;x-=k;bits.append(k)
            elig=set()
            for bit in bits:
                outside=0
                for mask in profiles:
                    if not mask&bit: outside|=mask
                elig.update(j for j,mask in enumerate(profiles) if mask&bit and (mask|outside)&need==need)
            clauses={frozenset(j for j in elig if profiles[j]&b) for b in bits}
            assert all(clauses)
            fixed=set.union(set(),*(set(t) for t in clauses if len(t)==1))
            left=[t for t in clauses if t.isdisjoint(fixed)]
            w=sum(not any(q<t for q in left) for t in left)
            cache[need]=(elig,len(fixed),w)
        elig,f,w=cache[need]; widths.append(w);forced.append(f);graph.add_edges_from((u,n+j) for j in elig)
    # Deleting tasks in a cyclic block cannot affect another block when their task sets are disjoint.
    weights=[1+w for w in widths];covered=set();tau=tw=t0=0;finite=True
    for nodes in nx.biconnected_components(graph):
        if len(nodes)<4: continue
        block=graph.subgraph(nodes);tasks=sorted(v for v in nodes if v<n)
        assert covered.isdisjoint(tasks);covered.update(tasks)
        if block.number_of_edges()==len(tasks)*(len(nodes)-len(tasks)):
            tau+=len(tasks)-1;tw+=sum(weights[v] for v in tasks)-max(weights[v] for v in tasks)
            finite &= sum(widths[v]>0 for v in tasks)<=1;t0+=len(tasks)-1
        else:
            # Star-hub blocks: a single task hits every cycle. Lower bound for any
            # nonsingleton solution is the sum of the two cheapest task weights.
            singles=[v for v in tasks if block.degree(v)>1 and
                     nx.is_forest(block.subgraph(nodes-{v}))]
            assert singles
            best=min(weights[v] for v in singles)
            assert best<=sum(sorted(weights[v] for v in tasks)[:2])
            tau+=1;tw+=best
            zero={v for v in tasks if not widths[v]}
            if zero and nx.is_forest(block.subgraph(nodes-zero)):
                opt=next(k for k in range(1,len(zero)+1) if any(nx.is_forest(block.subgraph(nodes-set(c))) for c in itertools.combinations(zero,k)))
                t0+=opt
            else: finite=False
    return dict(n=n,P=len(profiles),R_tot=len(p["robot_skills"]),w=max(widths),tau=tau,tau_w=tw,
                tau_0=t0 if finite else None,tau_0_finite=finite,lambda_count=len(set(x["type"] for x in p["runs"])),
                H=sum(x["length"] for x in p["runs"]),max_forced=max(forced),
                max_multiplicity=max(Counter(p["robot_skills"]).values()),width_hist=dict(Counter(widths)),
                cycle_rank=graph.number_of_edges()-len(graph)+nx.number_connected_components(graph),
                skills=functools.reduce(int.__or__,profiles,0).bit_count())

