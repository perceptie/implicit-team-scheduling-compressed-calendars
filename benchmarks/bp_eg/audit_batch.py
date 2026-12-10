import concurrent.futures,queue,subprocess
from bench_common import *
def group(items,script,cores,log):
    work=queue.Queue()
    for n in items:work.put(n)
    def lane(cpu):
        while True:
            try:n=work.get_nowait()
            except queue.Empty:return
            t=time.monotonic()
            pr=subprocess.run(['taskset','-c',str(cpu),sys.executable,'-B',script,n],capture_output=True,text=True)
            print(n,script,cpu,round(time.monotonic()-t,2),pr.returncode,pr.stderr[-1500:],file=log,flush=True)
            if pr.returncode:return False
        return True
    with concurrent.futures.ThreadPoolExecutor(len(cores)) as ex:
        states=list(ex.map(lane,cores))
    if False in states or not work.empty():raise RuntimeError('audit lane failed; see log')
if __name__=='__main__':
    if len(sys.argv)==2:
        from audit_baselines import audit
        n=sys.argv[1];save(HERE/'audits'/(n+'.baseline.json'),audit(n))
    else:
        stage=sys.argv[1];cores=list(range(int(sys.argv[2]),int(sys.argv[3])+1))
        cases=names()
        if stage=='replay':
            cases=sorted(cases,key=lambda n:-sum((HERE/'results'/f'{n}.{m}.json').stat().st_size for m in ('cg0','cg1','bb','bp','cc')))
            cases += [f'E-{j:04}' for j in range(845,895)]+['clique4','q4','q8','q12','q14']
        with open(HERE/(stage+'_audit.log'),'w') as log:
            group(cases,'replay.py' if stage=='replay' else 'audit_batch.py',cores,log)

