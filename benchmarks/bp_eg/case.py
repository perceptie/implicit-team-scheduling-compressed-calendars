import re,subprocess
from bench_common import *
def one(n,mode,budget):
    x=load(n); p=x['problem']; h=x['h']
    common={}
    if 'plant' in x:
        assert verify(p,h,x['plant'])['valid']
        common['input_plant_sha256']=start_hash(x)
    if mode in ('ti','start','et','extended'):
        from matched_milp import solve
        audit={};warm=mode in ('start','extended')
        log=HERE/'results'/f'{n}.{mode}.log'
        begin=time.monotonic()
        a=solve(p,h,'MILP-ET' if mode=='et' else 'MILP-TI',seconds=budget,threads=0,seed=x['seed'],
                plant=x['plant'] if warm else None,log=log,audit=audit,start=begin)
        elapsed=time.monotonic()-begin
        raw=log.read_text() if log.is_file() else ''
        a.update(audit,wall_s=elapsed)
        a.pop('cbc_finished_monotonic',None)
        a['mipstart_read']=bool(re.search(r'MIPStart values read for \d+ variables',raw))
        match=re.search(r'MIPStart provided solution with cost ([-+.\dEe]+)',raw)
        a['cbc_start_cost']=match.group(1) if match else None
        a['mipstart_loaded']=warm and a.get('start_feasible_in_model',False) and a['mipstart_read']
        a['cbc_result']=next(iter(re.findall(r'Result - ([^\n]+)',raw)),None)
        if a['status']=='INFEASIBLE':
            a['status']='CBC_INFEASIBILITY_CONTRADICTED'
        if a['status']=='OPTIMAL' and ('Optimal solution found' not in raw or 'Stopped on time' in raw):
            a['status']='FEASIBLE'
        if warm:
            a['initial_sha256']=start_hash(x)
            if not a.get('plan') or F(a['cost'])>F(x['plant']['cost']):
                a.update(plan=x['plant']['plan'],makespan=x['plant']['makespan'],cost=x['plant']['cost'],incumbent_source='input_plant')
    elif mode=='mode':
        from mode_lp import explicit
        begin=time.monotonic();a=explicit(x);a['wall_s']=time.monotonic()-begin
    else:
        raw=json.dumps(x,separators=(',',':')).encode()
        begin=time.monotonic()
        cmd=[str(HERE/'rf_bp'),mode,str(budget)]
        pr=subprocess.run(cmd,input=raw,capture_output=True,check=False)
        elapsed=time.monotonic()-begin
        if pr.returncode:raise RuntimeError(pr.stderr.decode()[-2000:])
        a=json.loads(pr.stdout);a['wall_s']=elapsed
        if 'plant' in x:a['initial_sha256']=start_hash(x)
    inc=a.get('inc') or (a if a.get('plan') else None)
    if inc:
        assert verify(p,h,inc)['valid']
        a['schedule_verified']=True
    return dict(a,**common,instance=n,method=mode,budget_s=budget,cpu=sorted(os.sched_getaffinity(0)))
if __name__=='__main__':
    n,mode,sec=sys.argv[1:]
    save(HERE/'results'/f'{n}.{mode}.json',one(n,mode,int(sec)))

