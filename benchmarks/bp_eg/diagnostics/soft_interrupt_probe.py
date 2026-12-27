"""Interrupt stock CBC at the shared wall deadline and export its incumbent for audit."""
import os,re,signal,subprocess,time
from fractions import Fraction
from pathlib import Path
from cbc_clock import ClockedCBC,CBCDeadline
import pulp

class ExternalCBC(ClockedCBC):
    def actualSolve(self,lp,**_):
        mps,sol,mst=self.create_tmp_files(lp.name,'mps','sol','mst')
        vs,variables,constraints,_=lp.writeMPS(mps,rename=1)
        args=[self.path,mps]
        if self.optionsDict['warmStart']:
            self.writesol(mst,lp,vs,variables,constraints)
            args+=['-mipstart',mst]
        remaining=self.deadline-time.monotonic()
        if remaining<=0:raise CBCDeadline()
        args+=['-threads','0','-timeMode','elapsed','-ratio','0','-allow','0','-randomSeed',str(self.seed),
               '-solve','-printingOptions','all','-solution',sol]
        self.audit['cbc_allocated_s']=remaining
        stopped=False;prefix=0
        with open(self.log,'wb') as log:
            proc=subprocess.Popen(['stdbuf','-oL',*args],stdout=log,stderr=subprocess.STDOUT)
            try:
                proc.wait(timeout=max(0,self.deadline-time.monotonic()))
            except subprocess.TimeoutExpired:
                if proc.poll() is None:
                    stopped=True
                    prefix=os.fstat(log.fileno()).st_size
                    self.audit['clock_stop_delta_s']=time.monotonic()-self.deadline
                    self.audit['cbc_log_cutoff_bytes']=prefix
                    proc.send_signal(signal.SIGINT)
                    try:proc.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        proc.kill();proc.wait()
            if proc.returncode and not stopped:
                raise RuntimeError(f'CBC exit {proc.returncode}')
        self.audit['external_clock_stopped']=stopped
        if not Path(sol).is_file():raise CBCDeadline()
        status,values,rc,duals,slacks,sol_status=self.readsol_MPS(sol,lp,vs,variables,constraints)
        lp.assignVarsVals(values)
        if stopped:
            # Only retain an exported plan when its objective had already been acknowledged
            # by the original search before the cutoff. The unmodified raw verifier follows.
            lines=Path(self.log).read_bytes()[:prefix].decode(errors='replace')
            earlier=set()
            for pattern in (r'Cbc00(?:04|12|16)I Integer solution of ([-+\d.Ee]+)',
                            r'Cbc0045I MIPStart provided solution with cost ([-+\d.Ee]+)'):
                earlier.update(Fraction(v) for v in re.findall(pattern,lines))
            self.audit['logged_incumbent_costs_at_cutoff']=sorted(map(str,earlier))
            val=pulp.value(lp.objective)
            if sol_status<=0 or val is None or not lp.valid(1e-6) or Fraction(round(val)) not in earlier or abs(val-round(val))>1e-6:
                raise CBCDeadline()
            sol_status=pulp.LpSolutionIntegerFeasible
        lp.assignStatus(status,sol_status)
        return status

