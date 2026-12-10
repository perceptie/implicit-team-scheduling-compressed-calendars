"""Retain Phase-1 PuLP rows and original coefficient scaling. Solve the root relaxation only."""
from common import *
import inspect, signal, resource, traceback
import baselines, pulp

def solve_lp(problem,h,seed,budget):
    # Reuse exact archived builder. Stop immediately after solve, before its integer extractor.
    source=inspect.getsource(baselines.solve)
    source=source.replace('temp_root = ROOT / "tmp"','temp_root = HERE / "tmp"')
    source=source.replace('    lp.solve(solver)','    solve_start=time.monotonic()\n            solver.mip=False\n            solver.options.append("randomCbcSeed 1")\n            lp.solve(solver)\n            solve_end=time.monotonic()\n            return dict(status=pulp.LpStatus[lp.status], solution_status=pulp.LpSolution[lp.sol_status], objective=(float((pulp.value(lp.objective) or 0)*divisor/scale) if lp.status==1 and lp.sol_status==1 else None), variables=len(lp.variables()),constraints=len(lp.constraints),build_s=solve_start-start,solve_s=solve_end-solve_start)')
    env={**vars(baselines),'HERE':HERE}
    exec(source,env)
    return env['solve'](problem,h,seconds=budget,threads=0,seed=seed)

def one(name):
    resource.setrlimit(resource.RLIMIT_AS,(1700*1024**2,)*2)
    if name.startswith('W'):
        p=witness(int(name[1:])); h=1; seed=1
    else:
        p=archive('inputs',name);spec=archive('raw',name)['spec'];h=spec['H'];seed=spec['solver_seed']
    start=time.monotonic()
    try: res=solve_lp(p,h,seed,60)
    except MemoryError: res=dict(status='MEMORY_LIMIT')
    except Exception as exc: res=dict(status='ERROR',error=repr(exc))
    res.update(instance=name,wall_s=time.monotonic()-start)
    if name.startswith('W'):
        exact=cmd_json(ENGINE,dict(problem=p,deadline=1,mode='additive',cut_mode='supplied',cut=[]),5)
        assert verify(p,1,exact)['valid'];res.update(exact=exact['cost'],plan=exact['plan'])
    print(json.dumps(res),flush=True)
if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--one': one(sys.argv[2])
    else:
        for name in ['W1','W10','W100','W1000']+IDS:
            out=HERE/('lp_'+name+'.json')
            if out.exists(): continue
            start=time.monotonic()
            worker=subprocess.Popen([str(PY),'-B',__file__,'--one',name],stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True,text=True)
            try:
                s,e=worker.communicate(timeout=65)
                res=json.loads(s) if worker.returncode==0 else dict(status='ERROR',error=e[-1600:])
            except subprocess.TimeoutExpired:
                os.killpg(worker.pid,signal.SIGKILL);worker.communicate()
                res=dict(status='WALL_LIMIT',wall_s=time.monotonic()-start)
            res.update(instance=name,process_s=time.monotonic()-start)
            write(out.name,res); print(name,res['status'],res.get('objective'),flush=True)

