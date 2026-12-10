"""Full preselected H1 root relaxation cohort with the separately approved 180/190 s budget."""
import json, os, resource, signal, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Empty, Queue
ROOT=Path(__file__).resolve().parents[1]
H1=ROOT/'h1/diagnostics'
OUT=ROOT/'campaign/root_lp_diagnostic_180'
SERIAL=ROOT/'campaign/root_lp_serial_65'
sys.path.insert(0,str(H1))
from common import IDS,archive,sha
from root_lp import solve_lp

def one(iid):
    core,=os.sched_getaffinity(0)
    assert core in range(4)
    resource.setrlimit(resource.RLIMIT_AS,(1700*1024**2,)*2)
    p=archive('inputs',iid)
    s=archive('raw',iid)['spec']
    started=time.monotonic()
    try:
        res=solve_lp(p,s['H'],s['solver_seed'],180)
    except MemoryError:
        res=dict(status='MEMORY_LIMIT')
    except Exception as exc:
        res=dict(status='ERROR',error=repr(exc))
    res.update(instance=iid,seed=s['solver_seed'],worker_cpu=core,wall_s=time.monotonic()-started)
    print(json.dumps(res),flush=True)

def main():
    assert {p.stem[3:] for p in H1.glob('lp_E-*.json')}==set(IDS)
    SERIAL.mkdir(exist_ok=True)
    for f in [*H1.glob('lp_E-*.json'),H1/'audit.json',H1/'suite_e_bounds.csv',H1/'paired_lns.csv']:
        backup=SERIAL/f.name
        if not backup.exists():shutil.copy2(f,backup)
        assert sha(backup)==sha(f)
    OUT.mkdir(exist_ok=True)
    tasks=Queue()
    for iid in reversed(IDS):tasks.put(iid)
    def worker(core):
        while True:
            try:iid=tasks.get_nowait()
            except Empty:return
            dest=OUT/f'lp_{iid}.json'
            if dest.exists():continue
            start=time.monotonic()
            p=subprocess.Popen(['taskset','-c',str(core),sys.executable,'-B',__file__,'--one',iid],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True)
            try:
                stdout,stderr=p.communicate(timeout=190)
                if p.returncode:raise RuntimeError(stderr[-2000:])
                row=json.loads(stdout)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid,signal.SIGKILL);p.communicate()
                row=dict(status='WALL_LIMIT',wall_s=time.monotonic()-start)
            row.update(instance=iid,process_s=time.monotonic()-start,worker_cpu=core,internal_budget_s=180,outer_watchdog_s=190)
            tmp=dest.with_suffix('.part');tmp.write_text(json.dumps(row)+'\n');tmp.replace(dest)
            print(iid,row['status'],round(row['process_s'],3),flush=True)
    with ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(worker,range(4)))
    assert len(list(OUT.glob('lp_E-*.json')))==25
if __name__=='__main__':
    if sys.argv[1:2]==['--one']:one(sys.argv[2])
    else:main()

