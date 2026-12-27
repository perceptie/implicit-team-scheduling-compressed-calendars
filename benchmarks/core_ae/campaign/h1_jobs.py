from pathlib import Path
from queue import Queue, Empty
from concurrent.futures import ThreadPoolExecutor
import os,sys,time,subprocess,json,signal,threading
ROOT=Path(__file__).resolve().parents[1]
HERE=ROOT/'h1/diagnostics'
sys.path.insert(0,str(HERE))
from common import IDS,archive,write
from dual import run_a
from paired import one as paired
def run(name):
    only,=os.sched_getaffinity(0);assert only in range(16)
    raw=archive('raw',name)
    if not (HERE/('a_'+name+'.json')).exists():
        run_a(name,archive('inputs',name),raw['spec'],raw['replies']['RF-LNS'])
    if name in IDS and not (HERE/('lp_'+name+'.json')).exists():
        st=time.monotonic()
        child=subprocess.Popen([sys.executable,'-B',str(HERE/'root_lp.py'),'--one',name],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True)
        try:
            stdout,stderr=child.communicate(timeout=65)
            if child.returncode:raise RuntimeError(stderr[-2000:])
            res=json.loads(stdout)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid,signal.SIGKILL);child.communicate()
            res=dict(status='WALL_LIMIT',wall_s=time.monotonic()-st)
        res.update(instance=name,worker_cpu=only,process_s=time.monotonic()-st)
        write('lp_'+name+'.json',res)
    if name in IDS[10:]:paired(name)

def main():
    if len(sys.argv)>1:
        run(sys.argv[1]);return
    queue=Queue()
    # Begin the largest jobs first. Paired arm order stays as specified in paired.py.
    for i in reversed(range(845,895)):queue.put(f'E-{i:04}')
    lock=threading.Lock()
    def worker(cpu):
        while True:
            try:name=queue.get_nowait()
            except Empty:return
            st=time.time()
            job=subprocess.run(['taskset','-c',str(cpu),sys.executable,'-B',__file__,name],capture_output=True,text=True)
            with lock:
                with (ROOT/'campaign/h1_jobs.jsonl').open('a') as f:
                    print(json.dumps(dict(iid=name,core=cpu,started=st,ended=time.time(),returncode=job.returncode,stderr=job.stderr[-4000:])),file=f,flush=True)
            if job.returncode:print('FAILED',name,job.stderr[-1200:],flush=True)
    with ThreadPoolExecutor(max_workers=16) as pool:list(pool.map(worker,range(16)))
    for stem,n in (('a',50),('lp',25),('pd',15)):
        assert len(list(HERE.glob(stem+'_E-*.json')))==n
if __name__=='__main__':main()

