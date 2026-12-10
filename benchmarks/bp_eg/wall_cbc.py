"""External 60 s cutoff. CBC's acknowledged integer objective is read before any offline witness recovery."""
from bench_common import *
import re,subprocess,tempfile
from cbc_clock import ClockedCBC,CBCDeadline
from matched_milp import solve
import pulp

def acknowledged(raw):
    vals=[]
    for line in raw.splitlines():
        match=re.search(r'Cbc00(?:04|12|16)I Integer solution of ([-+\d.Ee]+)',line)
        if not match:match=re.search(r'Cbc0045I MIPStart provided solution with cost ([-+\d.Ee]+)',line)
        if match:vals.append(F(match.group(1)))
    return vals

class WallCBC(ClockedCBC):
    def actualSolve(self,lp,**_):
        mps,sol,mst=self.create_tmp_files(lp.name,'mps','sol','mst')
        vs,variables,constraints,_=lp.writeMPS(mps,rename=1)
        args=[self.path,mps]
        if self.optionsDict['warmStart']:
            self.writesol(mst,lp,vs,variables,constraints);args+=['-mipstart',mst]
        args+=['-threads','0','-timeMode','elapsed','-ratio','0','-allow','0','-randomSeed',str(self.seed)]
        if 'replay_solution_limit' in self.audit:
            args+=['-maxSolutions',str(self.audit['replay_solution_limit'])]
        if 'replay_node_limit' in self.audit:args+=['-maxNodes',str(self.audit['replay_node_limit'])]
        args+=['-solve','-printingOptions','all','-solution',sol]
        left=self.deadline-time.monotonic()
        if left<=0:raise CBCDeadline()
        self.audit['cbc_allocated_s']=left
        with open(self.log,'wb') as log:
            proc=subprocess.Popen(['stdbuf','-oL',*args],stdout=log,stderr=subprocess.STDOUT)
            try:proc.wait(timeout=max(0,self.deadline-time.monotonic()))
            except subprocess.TimeoutExpired:
                if proc.poll() is None:
                    prefix=os.fstat(log.fileno()).st_size
                    self.audit['cutoff_log_bytes']=prefix
                    self.audit['clock_stop_delta_s']=time.monotonic()-self.deadline
                    proc.kill();proc.wait()
                    raise CBCDeadline()
            if proc.returncode:raise RuntimeError(f'CBC exit {proc.returncode}')
        status,values,_,_,_,sol_status=self.readsol_MPS(sol,lp,vs,variables,constraints)
        lp.assignVarsVals(values);lp.assignStatus(status,sol_status)
        return status

def run(n,m,replay=None,nodes=None):
    import matched_milp
    matched_milp.ClockedCBC=WallCBC
    x=load(n);p=x['problem'];h=x['h'];warm=m=='start'
    assert verify(p,h,x['plant'])['valid']
    root=HERE/('wall_results' if replay is None and nodes is None else 'wall_recovery')
    root.mkdir(exist_ok=True)
    audit={} if replay is None else {'replay_solution_limit':replay}
    if nodes is not None:audit['replay_node_limit']=nodes
    stem=f'{n}.{m}'+(f'.nodes{nodes}' if nodes is not None else '' if replay is None else f'.k{replay}')
    log=root/(stem+'.log')
    t=time.monotonic()
    budget=82 if nodes is not None else 60
    a=solve(p,h,'MILP-ET' if m=='et' else 'MILP-TI',seconds=budget,threads=0,seed=x['seed'],log=log,audit=audit,plant=x['plant'] if warm else None,start=t)
    wall=time.monotonic()-t
    raw=log.read_bytes() if log.is_file() else b''
    clipped=raw[:audit.get('cutoff_log_bytes',len(raw))].decode(errors='replace')
    ack=acknowledged(clipped)
    a.update(audit,method=m,instance=n,cpu=sorted(os.sched_getaffinity(0)),budget_s=budget,wall_s=wall,input_plant_sha256=start_hash(x),
             cbc_result=next(iter(re.findall(r'Result - ([^\n]+)',clipped)),None),
             logged_incumbents=[str(v) for v in ack],clock_cutoff='cutoff_log_bytes' in audit)
    if warm:
        a.update(initial_sha256=start_hash(x),mipstart_loaded='MIPStart values read for' in clipped and audit.get('start_feasible_in_model',False),
                 cbc_start_cost=next(iter(re.findall(r'MIPStart provided solution with cost ([-+\d.Ee]+)',clipped)),None))
        assert a['mipstart_loaded'] and F(a['cbc_start_cost'])==F(x['plant']['cost'])
    if a.get('plan'):
        assert verify(p,h,a)['valid'];a['schedule_verified']=True
        if a['status']=='OPTIMAL' and not (a['cbc_result'] or '').startswith('Optimal solution found'):a['status']='FEASIBLE'
    elif warm:
        a.update(cost=x['plant']['cost'],makespan=x['plant']['makespan'],plan=x['plant']['plan'],incumbent_source='input_plant',schedule_verified=True)
    if a['status']=='INFEASIBLE':a['status']='CBC_INFEASIBILITY_CONTRADICTED'
    save(root/(stem+'.json'),a)
if __name__=='__main__':
    if len(sys.argv)>3 and sys.argv[3].startswith('nodes='):run(sys.argv[1],sys.argv[2],nodes=int(sys.argv[3].split('=')[1]))
    else:run(sys.argv[1],sys.argv[2],int(sys.argv[3]) if len(sys.argv)>3 else None)

