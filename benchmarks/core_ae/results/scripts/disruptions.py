"""Paired replay from the same base schedule, including an independent affected-task greedy baseline."""
import copy
import time
from collections import defaultdict
from fractions import Fraction
from benchmark import methods, project, run_cbc, run_cpp, request, verify_result
from baselines import minimal_menus


def apply(p,event):
    kind=event["kind"]
    if kind=="copy_failure": p.setdefault("disabled",[]).append(event["robot"])
    elif kind=="surcharge":
        for row in p["c"]: row[event["robot"]][event["type"]]+=event["delta"]
    else: p["d" if kind=="task_cost" else "availability"][event["task"]][event["type"]]=event["value"]


def local(p,old,event):
    start=time.perf_counter()
    robots=p["robot_skills"];types=[x["type"] for x in p["runs"] for _ in range(x["length"])]
    profiles=sorted(set(robots));per=defaultdict(list)
    for r,mask in enumerate(robots):
        if r not in p.get("disabled",[]): per[mask].append(r)
    prev={x["task"]:x for x in old}
    def changed(x):
        if "task" in event: return x["task"]==event["task"]
        return event["robot"] in x["robots"] and ("type" not in event or x["type"]==event["type"])
    plan={u:x for u,x in prev.items() if not changed(x)}
    blocked={(x["slot"],r) for x in plan.values() for r in x["robots"]}
    gap=set(range(len(p["requirements"])))-plan.keys()
    for u in sorted(gap,key=lambda j:(sum(p["availability"][j].values()),-p["requirements"][j].bit_count(),j)):
        best=None;menus=minimal_menus(profiles,p["requirements"][u],5000)
        for slot,a in enumerate(types):
            if not p["availability"][u][a]:continue
            fees={pid:min(((p["c"][u][r][a],r) for r in per[profiles[pid]] if (slot,r) not in blocked),default=None) for team in menus for pid in team}
            for team in menus:
                if any(fees[pid] is None for pid in team):continue
                val=p["d"][u][a]+sum(fees[pid][0] for pid in team)
                proposal=(val,slot,sorted(fees[pid][1] for pid in team))
                if best is None or proposal<best:best=proposal
        if best is None:continue
        _,slot,crew=best
        plan[u]=dict(task=u,slot=slot,type=types[slot],robots=crew);blocked.update((slot,r) for r in crew)
    state=[plan[u] for u in sorted(plan)]
    if len(state)!=len(p["requirements"]): res=dict(status="NO_INCUMBENT")
    else:
        cost=sum(p["d"][u][x["type"]]+sum(p["c"][u][rr][x["type"]] for rr in x["robots"]) for u,x in plan.items())
        res=dict(status="FEASIBLE",plan=state,cost=str(cost),makespan=max(x["slot"]+1 for x in state))
    return res,(time.perf_counter()-start)*1000,state


def run_disruptions(s,p,meta,extras):
    raw={};checks={};rows=[]
    base,ms=run_cpp(request(s,p,"RF-ITS"),75);raw["base_full"]=base
    checks["base_full"]=verify_result(p,s,base)
    assert base["status"]=="OPTIMAL" and checks["base_full"]["valid"],base.get("status")
    plan=base["plan"]
    target=next(x for x in plan if sum(p["availability"][x["task"]].values())>1)
    hits=[x for x in plan if extras["primary"] in x["robots"]];active=hits[0] if hits else target
    events=[dict(kind="copy_failure",robot=extras["spare"]),dict(kind="copy_failure",robot=extras["primary"]),
            dict(kind="surcharge",robot=extras["backup"],type=active["type"],delta=14),
            dict(kind="task_cost",task=active["task"],type=active["type"],value=23),
            dict(kind="availability",task=target["task"],type=target["type"],value=False)]
    raw["events"]=events
    inc,inc_ms=run_cpp(dict(request(s,p,"RF-ITS"),mode="incremental_repair",events=events),300)
    raw["incremental_stream"]=inc;raw["stream_wall_ms"]=inc_ms
    checks["base_incremental"]=verify_result(p,s,inc)
    working=copy.deepcopy(p);state=plan;previous={"Full":plan,"Greedy Local Repair":plan,"MILP-TI":plan}
    for j,ev in enumerate(events):
        apply(working,ev);answers={}
        for m in methods(s):
            if m=="Incremental":
                ans=inc["repairs"][j] if "repairs" in inc else {"status":inc["status"]}
                wall=ans.get("repair_ms")
            elif m=="Full": ans,wall=run_cpp(request(s,working,"RF-ITS"),72)
            elif m=="MILP-TI": ans,wall=run_cbc(working,s,m)
            else: ans,wall,state=local(working,state,ev)
            check=verify_result(working,s,ans)
            if check is not None: checks[f"{j}-{m}"]=check
            row=project(s,meta,m,ans,wall,check,event=j+1)
            row["disruption"]=ev["kind"]
            if m=="Incremental":
                row.update(repair_ms=ans.get("repair_ms"),cache_refresh_ms=ans.get("cache_refresh_ms"),
                           nodes_updated=ans.get("nodes_updated"),total_nodes=ans.get("total_nodes"),
                           fast_path_used=ans.get("local_absorption"),tasks_slot_changed=ans.get("tasks_rescheduled"),
                           tasks_any_changed=ans.get("assignments_changed"))
            elif ans.get("plan"):
                old={x["task"]:x for x in previous[m]}
                row["tasks_slot_changed"]=sum(x["task"] not in old or old[x["task"]]["slot"]!=x["slot"] for x in ans["plan"])
                row["tasks_any_changed"]=sum(x["task"] not in old or old[x["task"]]["slot"]!=x["slot"] or
                                             set(old[x["task"]]["robots"])!=set(x["robots"]) for x in ans["plan"])
                previous[m]=ans["plan"]
            rows.append(row);answers[m]=ans
        raw[f"event_{j+1}"]={m:v for m,v in answers.items() if m!="Incremental"}
    return raw,rows,checks

