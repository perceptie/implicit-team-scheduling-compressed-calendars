from pathlib import Path
from queue import Queue, Empty
from concurrent.futures import ThreadPoolExecutor
import os, sys, json, time, subprocess, random, threading
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'results/scripts'))
import benchmark as bench
from round1_runs import execute
from instances import configurations

def run_case(iid):
    spec=next(s for s in configurations() if s['id']==iid)
    path=bench.OUT/'raw'/(iid+'.json.gz')
    if not path.exists():
        bench.run_one(spec)
    if spec['regime'] in ('D','B1'):
        target=bench.OUT/('raw_d_active_absorption' if spec['regime']=='D' else 'raw_b1_compressed')/path.name
        if not target.exists():execute(iid)

def main():
    if len(sys.argv)>1:
        run_case(sys.argv[1])
        return
    specs=configurations()
    random.Random(911073).shuffle(specs)
    todo=Queue()
    for s in specs:todo.put(s['id'])
    lock=threading.Lock()
    def worker(cpu):
        while True:
            try:iid=todo.get_nowait()
            except Empty:return
            started=time.time()
            job=subprocess.run(['taskset','-c',str(cpu),sys.executable,'-B',__file__,iid],capture_output=True,text=True)
            with lock:
                with (ROOT/'campaign/core_jobs.jsonl').open('a') as f:
                    print(json.dumps(dict(iid=iid,core=cpu,started=started,ended=time.time(),returncode=job.returncode,stderr=job.stderr[-4000:])),file=f,flush=True)
            if job.returncode:print('FAILED',iid,job.stderr[-2000:],flush=True)
    with ThreadPoolExecutor(max_workers=16) as pool:list(pool.map(worker,range(16)))
    assert len(list((bench.OUT/'raw').glob('*.json.gz')))==895
    assert len(list((bench.OUT/'raw_b1_compressed').glob('*.json.gz')))==80
    assert len(list((bench.OUT/'raw_d_active_absorption').glob('*.json.gz')))==50

if __name__=='__main__':main()

