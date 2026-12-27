"""Full serial repeat of the preselected 25 root LPs after parallel external-watchdog limits."""
from pathlib import Path
import json, os, sys, time, subprocess, signal
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
HERE=ROOT/'h1/diagnostics'
sys.path.insert(0,str(HERE))
from common import IDS,write
def main():
    core,=os.sched_getaffinity(0)
    assert core==0
    backup=ROOT/'campaign/root_lp_parallel'
    if not backup.exists():
        assert len(list(HERE.glob('lp_E-*.json')))==25
        backup.mkdir()
        for name in IDS:
            (HERE/f'lp_{name}.json').rename(backup/f'lp_{name}.json')
        for file in ('audit.json','suite_e_bounds.csv','paired_lns.csv'):
            # Retain the complete audit of the first cohort.
            (backup/file).write_bytes((HERE/file).read_bytes())
    for name in reversed(IDS):
        dest=HERE/f'lp_{name}.json'
        if dest.exists():continue
        start=time.monotonic()
        proc=subprocess.Popen(['taskset','-c',str(core),sys.executable,'-B',str(HERE/'root_lp.py'),'--one',name],
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True)
        try:
            out,err=proc.communicate(timeout=65)
            if proc.returncode:raise RuntimeError(err[-2000:])
            res=json.loads(out)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid,signal.SIGKILL);proc.communicate()
            res=dict(status='WALL_LIMIT',wall_s=time.monotonic()-start)
        res.update(instance=name,worker_cpu=core,process_s=time.monotonic()-start)
        write(dest.name,res)
        print(name,res['status'],round(res['process_s'],3),flush=True)
    for folder in (backup,HERE):
        statuses=Counter(json.loads(p.read_text())['status'] for p in folder.glob('lp_E-*.json'))
        print(folder.name,dict(statuses),flush=True)
if __name__=='__main__':main()

