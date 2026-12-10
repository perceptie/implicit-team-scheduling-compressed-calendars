"""Each pinned lane runs one child process group at a time. Fresh files are exclusive."""
import concurrent.futures,queue,signal,subprocess,traceback
from bench_common import *
def run(kind,cores):
    jobs=[]
    if kind in ('base','rf'):
        modes=('start','ti','et','mode') if kind=='base' else ('cc','bp','bb','cg0','cg1')
        for n in reversed(names()):
            jobs.extend((n,m,60) for m in modes)
    elif kind=='extra':
        jobs=[(f'E-{j:04}','cg0',60) for j in range(845,895)]
        jobs += [(n,m,60) for n in ['clique4','q4','q8','q12','q14'] for m in ('cg0','cg1','bp')]
    elif kind=='extended':
        for i in range(6):
            n=f'G5N-{i:02}'
            records=[json.loads(f.read_bytes()) for f in (HERE/'results').glob(n+'.*.json')]
            if not any(r.get('integer_optimal') or r.get('status')=='OPTIMAL' for r in records):
                jobs.append((n,'extended',300))
    else:raise ValueError(kind)
    q=queue.Queue()
    for j in jobs:q.put(j)
    def lane(core):
        while True:
            try:n,m,b=q.get_nowait()
            except queue.Empty:return
            dst=HERE/'results'/f'{n}.{m}.json'
            if dst.exists(): raise FileExistsError(dst)
            env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1',TMPDIR=str(HERE/'tmp'))
            cmd=['taskset','-c',str(core),sys.executable,'-B','case.py',n,m,str(b)]
            t=time.monotonic();proc=subprocess.Popen(cmd,cwd=HERE,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True)
            try:
                msg=proc.communicate(timeout=b+30)[0].decode()
                if proc.returncode:save(dst,dict(instance=n,method=m,status='EXEC_ERROR',error=msg[-3000:]))
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL);proc.communicate()
                save(dst,dict(instance=n,method=m,status='OUTER_WATCHDOG',outer_s=b+30))
            print(n,m,core,round(time.monotonic()-t,3),json.loads(dst.read_bytes())['status'],flush=True)
    with concurrent.futures.ThreadPoolExecutor(len(cores)) as pool:list(pool.map(lane,cores))
if __name__=='__main__':
    run(sys.argv[1],list(range(int(sys.argv[2]),int(sys.argv[3])+1)))

