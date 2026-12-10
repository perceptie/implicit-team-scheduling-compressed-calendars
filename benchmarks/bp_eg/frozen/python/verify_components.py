"""Independent component checks complement the end-to-end Suite F comparisons."""
import argparse
import itertools
import json
import random
import subprocess
import sys
import time
from collections import Counter
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "fixtures"))
from s1_task_only_forest_deletion import find_task_forest_deletion
from s3_raw_reference import structure, forest_after
from verifier import verify
from baselines import solve


def check(ok, *details):
    if not ok:
        raise AssertionError(details)


class Client:
    def __init__(self):
        self.proc = subprocess.Popen([ROOT/"build/rf_its", "--jsonl"], text=True,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def __call__(self, **request):
        self.proc.stdin.write(json.dumps(request, separators=(",", ":")) + "\n")
        self.proc.stdin.flush()
        answer = json.loads(self.proc.stdout.readline())
        check(answer["status"] != "ERROR", answer, request.get("mode"))
        return answer

    def close(self):
        self.proc.stdin.close()
        self.proc.wait()


def selectors(cli):
    source = json.loads((ROOT/"fixtures/or3_inputs.json").read_text())
    cases = source["fixed_cases"] + source["seeded_cases"]
    cases += json.loads((ROOT/"fixtures/s3_inputs.json").read_text())["cases"]
    count = Counter()
    for case in cases:
        p = case["problem"]
        # A zero-price copy of each input preserves the exact raw graph and
        # permits all three cut modes irrespective of the original prices.
        p["c"] = [[{str(run["type"]):0 for run in p["runs"]} for _ in p["robot_skills"]]
                  for _ in p["requirements"]]
        desc = structure(p)
        n, q, edges = len(p["requirements"]), len(desc["profile_skill_rows"]), desc["edges"]
        weights = [1+w for w in desc["widths"]]
        if not desc["all_coverable"]:
            ret = cli(problem=p, deadline=0)
            check(ret["status"] == "INFEASIBLE" and ret["widths"] == desc["widths"])
            count["uncoverable"] += 1
            continue
        for mode in ("mga_weighted", "mga_unweighted"):
            actual = cli(problem=p, deadline=0, cut_mode=mode)
            expect = find_task_forest_deletion(range(n), range(q), edges, task_weights={
                u: weights[u] if mode=="mga_weighted" else 1 for u in range(n)})
            check(actual["cut"]==expect["deletion_tasks"],case["id"],mode,actual,expect)
            check(actual["widths"]==desc["widths"],case["id"])
            count[mode] += 1
        best = min(sum(weights[u] for u in cut) for size in range(n+1)
                   for cut in itertools.combinations(range(n),size) if forest_after(n,q,edges,cut))
        exact = cli(problem=p,deadline=0)
        check(exact["stats"]["bb_closed"] and best==exact["cut_weight"],case["id"],exact,best)
        budget = cli(problem=p,deadline=0,node_budget=0)
        check(forest_after(n,q,edges,budget["cut"]) and budget["cut_weight"]<=2*best)
        count["exact_exhaustive"] += 1
        count["zero_budget"] += 1
    return dict(count)


def local_oracles(cli):
    rng = random.Random(98719)
    count = Counter()
    for case in range(70):
        B = 1 + case % 4
        N = 1 + case % 5
        width = case % 4
        target = (1<<width)-1
        fixed = rng.randrange(target+1) if case % 3 else 0
        private = rng.randrange(target+1)
        marg = [sorted(Fraction(rng.randrange(-5,6),3) for _ in range(rng.randrange(N+1))) for b in range(B)]
        if case%7==0:
            marg = [[Fraction(b-2,3)]*N for b in range(B)]
        row_maps = []
        for i in range(N):
            row_maps.append({(rng.randrange(-1,B),rng.randrange(target+1)):Fraction(rng.randrange(-9,10),3)
                             for _ in range(1+rng.randrange(5))})
        def value(states):
            union = fixed
            loads = [0]*B
            cost = 0
            for row,(b,mask) in zip(row_maps,states):
                if union & mask & private:
                    return None
                union |= mask
                cost += row[b,mask]
                if b!=-1:
                    if loads[b] == len(marg[b]):
                        return None
                    cost += marg[b][loads[b]]
                    loads[b]+=1
            return cost if union==target else None
        attained = [v for pick in itertools.product(*row_maps) if (v:=value(pick)) is not None]
        expected = min(attained, default=None)
        for oracle in ("adaptive","general_pruned","general_unpruned"):
            result = cli(mode="local_oracle",oracle_mode=oracle,target=target,fixed=fixed,private=private,
                         rows=[[[b,m,str(v)] for (b,m),v in row.items()] for row in row_maps],
                         marginals=[[str(c) for c in row] for row in marg])
            check(result["status"] == ("INFEASIBLE" if expected is None else "OPTIMAL"),case,result,expected)
            if expected is not None:
                states = [(b,int(m)) for b,m in result["choices"]]
                check(len(states)==N and value(states)==expected==Fraction(result["cost"]),case,states,result)
            count[oracle] += 1
            for tier in ("tier1","tier2","tier3"):
                count[tier] += result["stats"][tier]
    check(all(count[t]>0 for t in ("tier1","tier2","tier3")))
    return dict(count)


def boundary(cli):
    w=75
    rows=[(1<<s)|(1<<(w+2*s+k)) for s in range(w) for k in range(2)]
    p=dict(robot_skills=rows, requirements=[(1<<w)-1],
           runs=[dict(type="off",length=10**15-1),dict(type="on",length=1)],
           availability=[dict(off=False,on=True)],c=[[dict(off=0,on=("-1/7" if i%2 else "1/6"))
                                                    for i in range(len(rows))]])
    a=cli(problem=p, mode="forest_feasibility", objective="lexicographic")
    check(a["widths"]==[w] and a["makespan"]==10**15 and verify(p,10**15,a)["valid"],a)
    # Thirteen independent private requirements have 8192 profile teams.
    cap_problem=dict(robot_skills=rows[:26], requirements=[(1<<13)-1],
                     runs=[dict(type="a",length=1)],c=[[dict(a=0) for _ in rows[:26]]])
    cap=solve(cap_problem,1,"MILP-ET")
    check(cap["status"]=="MENU_OVERFLOW",cap)
    return {"unrestricted_forest_width":w,"robot_profiles":len(rows),"verified_makespan":a["makespan"],
            "menu_overflow":cap}


def scale(cli):
    # 50 cyclic components, with 10 jobs and three eligible profiles each.
    groups = 50
    rows = [(1<<g) | (1<<(groups+3*g+i)) for g in range(groups) for i in range(3)]
    req = [1<<(u%groups) for u in range(500)]
    labels = ["day","late","night"]
    p=dict(robot_skills=rows,requirements=req,runs=[dict(type=a,length=3) for a in labels],
           c=[[{a:(u*7+r*5+k)%17-8 for k,a in enumerate(labels)} for r in range(len(rows))]
              for u in range(len(req))])
    report={}
    for mode in ("RF-LNS","MS-LS","Auction-CF","Greedy-MRTA"):
        ans=cli(problem=p,mode=mode,seconds=3,seed=71)
        check(ans["status"]=="FEASIBLE" and verify(p,9,ans)["valid"],mode,ans["status"])
        report[mode]={k:ans[k] for k in ("cost","makespan","elapsed_seconds","neighborhoods_solved",
                                         "neighborhood_min","neighborhood_max","swaps_evaluated")}
        if mode=="RF-LNS":
            check(ans["neighborhoods_solved"]>0 and ans["neighborhood_max"]>=12,ans)
        if mode=="MS-LS":
            check(ans["swaps_evaluated"]>0,ans)
    return {"tasks":500,"robots":150,"deadline":9,"budget_seconds":3,"methods":report}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,default=ROOT/"component_verification.json")
    args=parser.parse_args()
    cli=Client()
    try:
        report={"cut_selector":selectors(cli),"local_oracle":local_oracles(cli),"boundaries":boundary(cli),
                "scale_smoke":scale(cli),"passed":True}
        args.output.write_text(json.dumps(report,indent=2)+"\n")
        print(json.dumps(report))
    finally:
        cli.close()

if __name__=="__main__":
    main()

