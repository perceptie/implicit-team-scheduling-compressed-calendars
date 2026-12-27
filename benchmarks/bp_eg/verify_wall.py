"""Accept CBC objectives only with pre-cutoff evidence and an independently verified raw schedule."""
from bench_common import *
from wall_cbc import acknowledged
from collections import Counter
import re
def results_for(n,m):
    x=load(n);p=x['problem'];h=x['h']
    src=HERE/'wall_results'/f'{n}.{m}.json';a=json.loads(src.read_bytes())
    log=src.with_suffix('.log')
    recorded=log.read_bytes() if log.exists() else b''
    cutoff=a.get('cutoff_log_bytes',len(recorded))
    assert cutoff<=len(recorded)
    raw=recorded[:cutoff].decode(errors='replace')
    goals=acknowledged(raw);assert list(map(F,a['logged_incumbents']))==goals
    if m=='start':
        assert a['initial_sha256']==start_hash(x) and a['start_feasible_in_model'] and a['mipstart_loaded']
        assert F(a['cbc_start_cost'])==F(x['plant']['cost']) and 'MIPStart values read for' in raw
    if a['clock_cutoff']:
        assert a['clock_stop_delta_s']<0.25 and a['clock_stop_delta_s']>=0
        assert a['status']!='OPTIMAL'
    elif a['status']=='OPTIMAL':
        assert 'Result - Optimal solution found' in raw and a.get('plan')
    if a.get('plan'):assert verify(p,h,a)['valid']
    label='native_export' if a.get('plan') and not a['clock_cutoff'] else 'input_plant' if a.get('plan') else None
    recovery=None;target=min(goals) if goals else None
    if a['clock_cutoff'] and target is not None and not(a.get('plan') and F(a['cost'])==target):
        # Prefer the same CBC binary/seed with a native stop-on-incumbent counter.
        candidates=list(sorted((HERE/'wall_recovery').glob(f'{n}.{m}.k*.json')))
        candidates += sorted((HERE/'wall_recovery').glob(f'{n}.{m}.nodes*.json'))
        candidates += [HERE/'results'/f'{n}.{m}.json']
        candidates += list((HERE/'wall_target').glob(f'{n}.{m}.json'))
        candidates += list((HERE/'wall_raw_witness').glob(f'{n}.{m}.json'))
        for path in candidates:
            b=json.loads(path.read_bytes())
            if not b.get('plan') or F(b['cost'])!=target:continue
            assert verify(p,h,b)['valid']
            a.update(cost=b['cost'],makespan=b['makespan'],plan=b['plan'],schedule_verified=True)
            recovery=str(path.relative_to(HERE))
            label=('same_seed_node_limit_replay' if '.nodes' in path.name else 'same_seed_solution_limit_replay') if path.parent.name=='wall_recovery' else 'same_method_native_clock_cost_witness' if path.parent.name=='results' else 'fixed_objective_TI_witness' if path.parent.name=='wall_target' else 'private_call_fixed_cost_witness'
            break
        if recovery is None:raise RuntimeError(f'{n} {m} missing raw witness of logged {target}')
    if a['clock_cutoff']:
        a['status']='TIME_LIMIT_FEASIBLE' if a.get('plan') else 'TIME_LIMIT_NO_INCUMBENT'
        if target is not None:assert a.get('plan') and F(a['cost'])==target
    a.update(incumbent_provenance=label,recovery_path=recovery,precutoff_best_log_cost=str(target) if target is not None else None)
    return a
if __name__=='__main__':
    dst=HERE/'wall_verified';dst.mkdir(exist_ok=True);missing=[]
    for n in names():
        for m in ('ti','start','et'):
            try:a=results_for(n,m)
            except RuntimeError as e:
                missing.append(str(e));continue
            save(dst/f'{n}.{m}.json',a)
    if missing:raise RuntimeError(' | '.join(missing))

