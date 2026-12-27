"""Complete post-cutoff feasibility checks in independent single-core lanes on a fresh or resumed run."""
import concurrent.futures,queue,signal,subprocess
from bench_common import *
from verify_wall import results_for

def missing(n,m):
    try:results_for(n,m);return False
    except RuntimeError:return True

def recover(n,m,core):
    src=HERE/'wall_results'/f'{n}.{m}.json'
    a=json.loads(src.read_bytes())
    if not missing(n,m):return
    txt=src.with_suffix('.log').read_bytes()[:a['cutoff_log_bytes']].decode(errors='replace')
    import re
    candidate_nodes=re.findall(r'Integer solution of [-+.\dEe]+ found[^\n]*? after \d+ iterations and (\d+) nodes',txt)
    limit=int(candidate_nodes[-1])+1 if candidate_nodes and int(candidate_nodes[-1]) else -1
    attempts=[('wall_cbc.py',[n,m,f'nodes={limit}'],HERE/'wall_recovery'/f'{n}.{m}.nodes{limit}.json'),
              ('target_witness.py',[n,m],HERE/'wall_target'/f'{n}.{m}.json'),
              ('raw_cost_witness.py',[n,m],HERE/'wall_raw_witness'/f'{n}.{m}.json')]
    for script,args,dest in attempts:
        if not dest.exists():
            proc=subprocess.Popen(['taskset','-c',str(core),sys.executable,'-B',script,*args],cwd=HERE,start_new_session=True)
            try:proc.wait(timeout=90)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL);proc.wait()
                raise RuntimeError(f'witness timeout {n} {m} {script}')
        if not missing(n,m):return
    raise RuntimeError(f'No physical witness at logged cost: {n} {m}')
if __name__=='__main__':
    jobs=queue.Queue()
    for n in names():
        for m in ('ti','start','et'):
            if missing(n,m):jobs.put((n,m))
    def lane(core):
        while True:
            try:n,m=jobs.get_nowait()
            except queue.Empty:return
            recover(n,m,core)
    with concurrent.futures.ThreadPoolExecutor(16) as pool:list(pool.map(lane,range(16,32)))

