import concurrent.futures,queue,signal,subprocess
from bench_common import *
from wall_cbc import run

def work(jobs,report):
    q=queue.Queue()
    for item in jobs:q.put(item)
    def lane(cpu):
        while True:
            try:job=q.get_nowait()
            except queue.Empty:return
            t=time.monotonic()
            p=subprocess.Popen(['taskset','-c',str(cpu),sys.executable,'-B','wall_cbc.py',*map(str,job)],cwd=HERE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True)
            try:msg=p.communicate(timeout=90)[0].decode()
            except subprocess.TimeoutExpired:
                os.killpg(p.pid,signal.SIGKILL);p.communicate();raise RuntimeError(f'90 s watchdog {job}')
            if p.returncode:raise RuntimeError(f'{job}: {msg}')
            print(*job,cpu,round(time.monotonic()-t,3),file=report,flush=True)
    with concurrent.futures.ThreadPoolExecutor(16) as pool:list(pool.map(lane,range(16,32)))
if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='main':
        jobs=[(n,m) for n in reversed(names()) for m in ('ti','start','et')]
    else:
        jobs=[]
        for path in sorted((HERE/'wall_results').glob('*.json')):
            a=json.loads(path.read_bytes());n,m=a['instance'],a['method']
            goals=list(map(F,a['logged_incumbents']))
            if not a['clock_cutoff'] or not goals or (a.get('cost') is not None and F(a['cost'])==min(goals)):continue
            from verify_wall import results_for
            try:
                results_for(n,m)
                continue
            except RuntimeError:pass
            # The offline native solution limit changes only when search stops.
            count=len({z for z in goals if z>=min(goals)})
            for k in sorted(set([max(1,count-1),count,count+1])):jobs.append((n,m,k))
    if mode=='main' and any((HERE/'wall_results').glob('*.json')):
        raise FileExistsError('fresh primary CBC run needs an empty wall_results directory')
    with (HERE/f'wall_{mode}.log').open('w') as f:work(jobs,f)

