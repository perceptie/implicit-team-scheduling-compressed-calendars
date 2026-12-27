"""Offline feasibility recovery in the same TI model at exactly CBC's logged objective."""
from bench_common import *
from wall_cbc import WallCBC,acknowledged
import matched_milp
class FixedObjective(WallCBC):
    def actualSolve(self,lp,**kw):
        lp.addConstraint(lp.objective==self.target)
        return super().actualSolve(lp,**kw)
def one(n,m):
    x=load(n);src=HERE/'wall_results'/f'{n}.{m}.json';a=json.loads(src.read_bytes())
    raw=src.with_suffix('.log').read_bytes()[:a['cutoff_log_bytes']].decode()
    target=min(acknowledged(raw));assert target.denominator==1
    dst=HERE/'wall_target';dst.mkdir(exist_ok=True);FixedObjective.target=int(target)
    matched_milp.ClockedCBC=FixedObjective
    audit={};log=dst/f'{n}.{m}.log'
    z=matched_milp.solve(x['problem'],x['h'],mode='MILP-TI',seconds=60,threads=0,seed=x['seed'],log=log,audit=audit)
    if z.get('plan'):assert F(z['cost'])==target and verify(x['problem'],x['h'],z)['valid']
    save(dst/f'{n}.{m}.json',dict(z,fix_objective=str(target),cpu=sorted(os.sched_getaffinity(0)),offline=True))
if __name__=='__main__':one(*sys.argv[1:])

