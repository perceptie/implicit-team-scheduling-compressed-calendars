"""Single-core remote benchmark. One gzip checkpoint per instance. Original and instrumented binaries are fingerprinted."""
import argparse, collections, copy, csv, ctypes, datetime, gzip, hashlib, json, math, multiprocessing as mp
import os, platform, random, re, resource, signal, subprocess, sys, tempfile, time, traceback
from fractions import Fraction
from pathlib import Path
from instances import configurations, mission, micro
from structure import structure

HERE=Path(__file__).resolve().parent
OUT=HERE.parent
ROOT=OUT.parent
sys.path.insert(0,str(ROOT/"python"))
from verifier import verify
from baselines import solve
import pulp
BIN=ROOT/"build/rf_its"
COUNT_BIN=ROOT/"tmp/w4_counters/build/rf_its"
BASE={"MILP-TI","MILP-ET","TF-SS"}
ORACLES=["adaptive","general_pruned","general_unpruned"]
SUITES={"A":"suite_a_exact","B":"suite_b_scaling","C":"suite_c_ablation","D":"suite_d_repair","E":"suite_e_largescale"}


def dumpgz(path,data):
    path.parent.mkdir(exist_ok=True,parents=True)
    tmp=path.with_suffix(".part")
    with open(tmp,"wb") as f, gzip.GzipFile(fileobj=f,mode="wb",mtime=0,compresslevel=3) as g:
        g.write(json.dumps(data,separators=(",",":")).encode())
    tmp.replace(path)


def cached(path):
    with gzip.open(path,"rt") as f: return json.load(f)


def methods(s):
    r=s["regime"]
    if r[0]=="A": return ["RF-ITS","MILP-TI","MILP-ET","TF-SS","Greedy-MRTA","Auction-CF","MS-LS"]
    if r=="B1": return ["RF-ITS","MILP-TI"]
    if r=="B2_cost": return ["RF-ITS"]+(["MILP-TI"] if s["n"]<=200 else [])
    if r=="B2_forest": return ["RF-ITS"]
    if r.startswith("B3"): return ["RF-ITS","MILP-TI","MILP-ET"]
    if r=="C1": return ["exact_weighted","mga_weighted","mga_unweighted"]
    if r.startswith("C2"): return ORACLES
    if r=="D": return ["Incremental","Full","Greedy Local Repair"]+(["MILP-TI"] if s["n"]<=120 else [])
    return ["RF-LNS","MS-LS","Auction-CF","Greedy-MRTA","MILP-TI"]


def budget(s,m):
    if s["regime"]=="E":
        return (30 if s["n"]<=100 else 60) if m=="MILP-TI" else (15 if s["n"]<=100 else 30)
    if s["regime"].startswith("B3") or s["regime"]=="D" and m=="MILP-TI": return 30
    if m=="MS-LS": return 1
    return 60


def request(s,p,m):
    if s["regime"]=="C2_micro": return dict(p,oracle_mode=m)
    mode={"A3":"arbitrary_zero_choice","B2_forest":"forest_feasibility"}.get(s["regime"],"additive")
    if m in ("RF-LNS","MS-LS","Auction-CF","Greedy-MRTA"): mode=m
    return dict(problem=p,deadline=s["H"],mode=mode,seed=s["solver_seed"],seconds=budget(s,m),
                objective="lexicographic" if s["regime"]=="B2_forest" else "deadline",
                oracle_mode=m if m in ORACLES else "adaptive",cut_mode=m if m.endswith("weighted") else "exact_weighted")


def run_cpp(q,limit,bin=BIN):
    payload=json.dumps(q,separators=(",",":")).encode()+b"\n"
    start=time.perf_counter()
    try:
        res=subprocess.run([str(bin),"--jsonl"],input=payload,capture_output=True,timeout=limit)
        ans=json.loads(res.stdout) if res.returncode==0 else dict(status="PROCESS_ERROR",detail=res.stderr[-2000:].decode())
    except subprocess.TimeoutExpired: ans=dict(status="TIME_LIMIT",watchdog=True)
    elapsed=(time.perf_counter()-start)*1000
    return ans,elapsed


def run_cbc(p,s,m):
    """Fork after data loading; protect complete model-build/solve wall time and clean child CBC process group."""
    seconds=budget(s,m);parent,child=mp.Pipe(False);pid=os.fork()
    if pid==0:
        os.setsid();parent.close()
        try:
            resource.setrlimit(resource.RLIMIT_AS,(1700*1024**2,1700*1024**2))
            base=pulp.PULP_CBC_CMD
            with tempfile.TemporaryDirectory(dir=ROOT/"tmp") as td:
                log=Path(td)/"cbc.log"
                def capture(*args,**kw):
                    kw["logPath"]=str(log)
                    return base(*args,**kw)
                pulp.PULP_CBC_CMD=capture
                ans=solve(p,s["H"],m,seconds=seconds,threads=0,menu_cap=5000,slot_limit=100000,seed=s["solver_seed"])
                if log.exists():
                    tail=log.read_bytes()[-7200:].decode(errors="replace")
                    for key,pat in [("cbc_gap",r"(?m)^Gap:\s*([-.+\deE]+)"),("cbc_lower_bound_scaled",r"(?m)^Lower bound:\s*([-.+\deE]+)"),("cbc_termination",r"(?m)^Result - (.*)")]:
                        hit=re.search(pat,tail)
                        if hit: ans[key]=hit.group(1)
                    if ans["status"]=="OPTIMAL": ans["cbc_gap"]="0"
                    elif "time limit" in ans.get("cbc_termination","").lower() and ans["status"]=="FEASIBLE":
                        ans["incumbent_status"]="FEASIBLE";ans["status"]="TIME_LIMIT"
            child.send(ans)
        except MemoryError: child.send(dict(status="MEMORY_LIMIT"))
        except Exception as exc: child.send(dict(status="BASELINE_ERROR",detail=repr(exc)))
        finally: os._exit(0)
    child.close();start=time.perf_counter()
    try:
        if parent.poll(seconds+.15):
            try: ans=parent.recv()
            except EOFError: ans=dict(status="PROCESS_ERROR",detail="CBC Python process ended without result")
        else:
            ans=dict(status="TIME_LIMIT",watchdog=True)
            try: os.killpg(pid,signal.SIGKILL)
            except ProcessLookupError: pass
    finally: parent.close();os.waitpid(pid,0)
    return ans,(time.perf_counter()-start)*1000


def verify_result(p,s,res):
    if res.get("plan") or res.get("status") in ("OPTIMAL","FEASIBLE"):
        return verify(p,s["H"],res)
    return None


def project(s,meta,method,res,ms,check,event=None):
    st=res.get("stats",{})
    row=dict(instance=s["id"],regime=s["regime"],method=method,event=event,seed=s["seed"],
             solver_seed=s["solver_seed"],budget_seconds=budget(s,method),threads=1,
             status=res["status"],solve_ms=ms,engine_solve_ms=st.get("solve_ms"),cost=res.get("cost"),
             cost_float=float(Fraction(res["cost"])) if res.get("cost") is not None else None,
             makespan=res.get("makespan"),verifier_passed=None if check is None else check["valid"],**meta)
    for k in ("tier1","tier2","tier3","outer_choices","bb_nodes","bb_closed"): row[k]=st.get(k)
    row["flow_networks"]=st.get("networks")
    if "cut" in res:
        row.update(cut_size=len(res["cut"]),central_width=res["central_width"],cut_weight=res["cut_weight"])
    for k in ("anytime","neighborhoods_solved","neighborhoods_attempted","neighborhood_mean","neighborhood_min","neighborhood_max","cbc_gap","cbc_termination","cbc_lower_bound_scaled","watchdog","detail","error"):
        if k in res: row[k]=res[k]
    return row


def run_one(s):
    path=OUT/"raw"/(s["id"]+".json.gz")
    if path.exists(): return
    start=time.time();microcase=s["regime"]=="C2_micro"
    if microcase:
        p=cached(OUT/"inputs"/(s["id"]+".json.gz"));extras={};meta={k:s[k] for k in ("N","U","r","affine")}
    else:
        p=cached(OUT/"inputs"/(s["id"]+".json.gz"))
        extras={}
        if s["regime"]=="D":
            regenerated,extras=mission(s)
            assert regenerated==p
        meta=structure(p)
    for k in ("scale","D","B","level","t"):
        if k in s: meta["design_"+k]=s[k]
    assert len(os.sched_getaffinity(0))==1 and next(iter(os.sched_getaffinity(0))) in range(16)
    raw={};rows=[];checks={}
    if s["regime"]=="D":
        from disruptions import run_disruptions
        raw,rows,checks=run_disruptions(s,p,meta,extras)
    else:
        for method in methods(s):
            if method in BASE: res,ms=run_cbc(p,s,method)
            else:
                q=request(s,p,method)
                binary=BIN
                res,ms=run_cpp(q,budget(s,method)+(12 if s["regime"]!="C2_micro" else 0),binary)
            check=None if microcase else verify_result(p,s,res)
            if check is not None: checks[method]=check
            raw[method]=res
            rows.append(project(s,meta,method,res,ms,check))
        if microcase:
            for rr in rows:
                res=raw[rr["method"]]
                if res["status"]=="OPTIMAL":
                    picks=res["choices"]; target=p["fixed"]; cost=0;loads=[0]*len(p["marginals"])
                    assert len(picks)==len(p["rows"])
                    for (b,z),opts in zip(picks,p["rows"]):
                        z=int(z);assert not target&z&p["private"];target|=z
                        cost+=min(c for bb,zz,c in opts if (bb,zz)==(b,z))
                        if b>=0: cost+=p["marginals"][b][loads[b]];loads[b]+=1
                    assert cost==Fraction(res["cost"]) and target==p["target"]
                    rr["oracle_witness_verified"]=True
    dumpgz(path,dict(worker_cpu=sorted(os.sched_getaffinity(0)),spec=s,structure=meta,rows=rows,replies=raw,checks=checks,wall_seconds=time.time()-start))
    return s["id"]


def guarded(s):
    try: return run_one(s)
    except Exception:
        path=OUT/"diagnostics"/(s["id"]+".txt");path.parent.mkdir(exist_ok=True);path.write_text(traceback.format_exc())
        return "ERROR "+s["id"]


def bind(q):
    core=q.get();os.sched_setaffinity(0,{core})


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--workers",type=int,default=26)
    parser.add_argument("--suites",default="ABCDE");parser.add_argument("--pilot",action="store_true")
    parser.add_argument("--cpu-offset",type=int,default=0)
    parser.add_argument("--regimes",nargs="+")
    parser.add_argument("--replicates",type=int,nargs=2,default=[0,100]);args=parser.parse_args()
    specs=configurations();selected=[s for s in specs if s["regime"][0] in args.suites and args.replicates[0]<=s["replicate"]<args.replicates[1]]
    if args.regimes: selected=[s for s in selected if s["regime"] in args.regimes]
    if args.pilot:
        seen=set();selected=[s for s in selected if s["regime"] not in seen and not seen.add(s["regime"])]
    # Deterministic interleaving prevents seasonality of competing host load from tracking scale.
    random.Random(911073).shuffle(selected)
    bycore={}
    for cpu in sorted(os.sched_getaffinity(0)):
        topo=Path(f"/sys/devices/system/cpu/cpu{cpu}/topology")
        key=tuple((topo/k).read_text().strip() for k in ("physical_package_id","core_id"))
        bycore.setdefault(key,cpu)
    cpus=list(bycore.values())[args.cpu_offset:args.cpu_offset+args.workers];assert len(cpus)==args.workers
    q=mp.Queue()
    for core in cpus:q.put(core)
    print("Starting",len(selected),"cases on",cpus,flush=True)
    with mp.Pool(args.workers,initializer=bind,initargs=(q,)) as pool:
        for i,item in enumerate(pool.imap_unordered(guarded,selected,chunksize=1),1):
            if i%20==0 or item and item.startswith("ERROR"): print(i,item,flush=True)
    print("Done",len(selected),flush=True)


if __name__=="__main__": main()

