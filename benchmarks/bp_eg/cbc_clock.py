"""PuLP's MPS/mipstart IO with a shared elapsed deadline enforced at the CBC process."""
import os
import subprocess
import time
from pathlib import Path
import pulp
class CBCDeadline(Exception):
    pass

class ClockedCBC(pulp.PULP_CBC_CMD):
    def __init__(self,deadline,log,audit,seed,warmStart):
        super().__init__(msg=False,threads=0,gapAbs=0,gapRel=0,warmStart=warmStart,timeMode="elapsed")
        self.deadline,self.log,self.audit,self.seed=deadline,log,audit,seed

    def actualSolve(self,lp,**_):
        mps,sol,mst=self.create_tmp_files(lp.name,"mps","sol","mst")
        vs,variables,constraints,_=lp.writeMPS(mps,rename=1)
        args=[self.path,mps]
        if self.optionsDict["warmStart"]:
            self.writesol(mst,lp,vs,variables,constraints)
            args+=["-mipstart",mst]
        remaining=self.deadline-time.monotonic()
        if remaining<=0:
            raise CBCDeadline()
        args+=["-sec",str(remaining),"-threads","0","-timeMode","elapsed","-ratio","0","-allow","0",
               "-randomSeed",str(self.seed),"-solve","-printingOptions","all","-solution",sol]
        self.audit["cbc_allocated_s"]=remaining
        with open(self.log,"w") as log:
            proc=subprocess.Popen(["stdbuf","-oL",*args],stdout=log,stderr=subprocess.STDOUT)
            try:
                proc.wait(timeout=max(0,self.deadline-time.monotonic()))
            except subprocess.TimeoutExpired:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                    raise CBCDeadline()
            if proc.returncode:
                raise RuntimeError(f"CBC exit {proc.returncode}")
        self.audit["cbc_finished_monotonic"]=time.monotonic()
        status,values,rc,duals,slacks,sol_status=self.readsol_MPS(sol,lp,vs,variables,constraints)
        lp.assignVarsVals(values)
        lp.assignStatus(status,sol_status)
        return status

