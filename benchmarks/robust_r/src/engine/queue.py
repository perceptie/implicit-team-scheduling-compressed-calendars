"""Single-core workers. Each child inherits affinity and has a wall-clock deadline."""
import hashlib,json,os,signal,subprocess,sys,time,resource
from pathlib import Path
ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)
def one(row,model,g):
    from baseline import solve
    data=json.loads((ROOT/"inputs"/(row+".json")).read_text())
    return solve(data,g,model)
if __name__=="__main__":
    if sys.argv[1]=="child":
        json.dump(one(sys.argv[2],sys.argv[3],int(sys.argv[4])),sys.stdout)
        sys.exit()
    backend=sys.argv[1]; core=int(sys.argv[2]); cores=list(map(int,sys.argv[3].split(",")))
    assert os.sched_getaffinity(0)=={core}
    assert all(os.environ[k]=="1" for k in ["OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"])
    directory=ROOT/("results_"+backend+os.environ.get("SUITE_R_SUFFIX","")); directory.mkdir(exist_ok=True)
    spec=json.loads((ROOT/"preregistered.json").read_text())
    assert set(cores)<=set(spec["cores"]) and len(set(cores))==len(cores)
    index=-1
    for row in spec["matrix"]:
        data=None
        if backend=="cbc" and row["suite"]=="reg": continue
        path=ROOT/"inputs"/(row["id"]+".json")
        assert hashlib.sha256(path.read_bytes()).hexdigest()==row["sha256"]
        if backend=="cpp":
            data=json.loads(path.read_text())
        cases=[(m,g) for g in row["budgets"] for m in row["models"]]
        if backend=="cpp" and row["suite"]=="full":
            cases.append(("r2",len(data["beta"])))
        for model,g in dict.fromkeys(cases):
            index+=1
            if cores[index%len(cores)]!=core: continue
            target=directory/(f"{row['id']}__{model}__{g}.json")
            if target.exists(): continue
            result=dict(id=row["id"],suite=row["suite"],model=model,g=g,core=core)
            if backend=="cbc" and not row["cbc"]:
                result.update(status="horizon_guard",sec=None)
            else:
                start=time.monotonic()
                cmd=[sys.executable,__file__,"child",row["id"],model,str(g)] if backend=="cbc" else [str(ROOT/"robust_rf"),str(path),model,str(g)]
                def limits():
                    resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,4*1024**3))
                proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True,preexec_fn=limits)
                try:
                    out,err=proc.communicate(timeout=spec["cbc_total_seconds"] if backend=="cbc" else spec["cpp_seconds"])
                    result.update(json.loads(out) if proc.returncode==0 else dict(status="error",error=err.decode()[-800:]))
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid,signal.SIGKILL); proc.communicate(); result.update(status="limit")
                result["sec"]=time.monotonic()-start
            temporary=target.with_suffix(".tmp");temporary.write_text(json.dumps(result,separators=(",",":"))+"\n"); temporary.replace(target)
