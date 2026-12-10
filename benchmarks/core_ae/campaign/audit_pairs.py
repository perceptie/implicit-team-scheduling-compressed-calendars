"""Combine exact certificate replay with root bounds and independent physical-schedule checks."""
import csv,json,sys,math
from collections import Counter
from fractions import Fraction as F
from pathlib import Path
from statistics import median
ROOT=Path(__file__).resolve().parents[1]
H1=ROOT/'h1/diagnostics'
sys.path.insert(0,str(H1))
from common import IDS,archive,verify
def read(p):return json.loads(p.read_text())
def save(p,obj):p.write_text(json.dumps(obj,indent=1,allow_nan=False)+'\n')
def table(p,rows):
    with p.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def gap(ub,lb):return float(100*(F(ub)-F(lb))/max(1,abs(F(lb))))
def main():
    aud=read(H1/'audit.json');rows=[];pairs=[];roots={};proofs={}
    extended=sys.argv[1:]==['--diagnostic-180']
    batches={'parallel_65':ROOT/'campaign/root_lp_parallel','serial_65':ROOT/'campaign/root_lp_serial_65','diagnostic_180':ROOT/'campaign/root_lp_diagnostic_180'}
    if extended:
        assert all({p.stem[3:] for p in d.glob('lp_E-*.json')}==set(IDS) for d in batches.values())
    ids={f'E-{i:04}' for i in range(845,895)}
    assert set(aud['certificates'])==ids
    assert {p.stem[3:] for p in H1.glob('lp_E-*.json')}==set(IDS)
    assert {p.stem[3:] for p in H1.glob('pd_E-*.json')}==set(IDS[10:])
    for name in sorted(ids):
        raw=archive('raw',name); p=archive('inputs',name); spec=raw['spec'];h=spec['H']
        a=read(H1/('a_'+name+'.json')); check=aud['certificates'][name]; rec=a['recovered']
        assert a['spec']==spec and aud['input_sha256'][name]==__import__('hashlib').sha256((ROOT/'results/inputs'/(name+'.json.gz')).read_bytes()).hexdigest()
        assert rec and verify(p,h,rec)['valid'] and check['independent_proof'] and check['exact_fd']
        opt=F(rec['cost']);assert opt==F(a['agg_lb'])==F(a['slot_lb'])==F(a['fd_primal'])==F(check['independent_singleton_lb'])
        arch=raw['replies']['RF-LNS'];assert verify(p,h,arch)['valid'] and F(arch['cost'])==F(a['archive_ub'])>=opt
        proofs[name]=dict(independent_verifier=True,optimum=str(opt),aggregate_equals_slot=True,primal_dual_gap='0')
        chosen=batches['diagnostic_180'] if extended else H1
        lp=read(chosen/('lp_'+name+'.json')) if name in IDS else {}
        versions={k:(read(d/f'lp_{name}.json') if name in IDS else {}) for k,d in batches.items()} if extended else {}
        batch_fields={f'lp_{k}_{field}':v.get(field) for k,v in versions.items() for field in ('status','solution_status','process_s','wall_s','objective')}
        val=lp.get('objective');absolute=relative=None
        if name in IDS:
            if extended:
                assert lp['internal_budget_s']==180 and lp['outer_watchdog_s']==190 and lp.get('seed')==spec['solver_seed']
                for k,v in versions.items():
                    assert v['instance']==name and v['process_s']>0 and v['worker_cpu'] in range(16)
                    if v.get('objective') is not None:
                        assert v['status']=='Optimal' and v['solution_status']=='Optimal Solution Found'
                        if lp.get('objective') is not None:
                            assert abs(v['objective']-lp['objective'])<=1e-5 and v['variables']==lp['variables'] and v['constraints']==lp['constraints'],(name,k,v,lp)
            if val is not None:
                assert lp['status']=='Optimal' and lp['solution_status']=='Optimal Solution Found' and math.isfinite(val),lp
                assert lp['variables']>0 and lp['constraints']>0 and lp['worker_cpu'] in range(16)
                absolute=float(opt)-val
                assert absolute>=-1e-5,(name,lp,opt)
                relative=100*absolute/max(1,abs(float(opt)))
            roots[name]=dict(scale=spec['scale'],seed=spec['solver_seed'],cbc_status=lp.get('status'),
                             root_lp=val,verified_optimum=str(opt),optimum_minus_root=absolute,
                             root_gap_pct_of_abs_optimum=relative,objective_available=val is not None,**batch_fields)
        base=next(r for r in raw['rows'] if r['method']=='MILP-TI')
        rows.append(dict(instance=name,scale=spec['scale'],n=spec['n'],R=spec['R'],H=h,w=raw['structure']['w'],tau=raw['structure']['tau'],
                         K=len(a['groups']),fractional_tasks=a['frac_tasks'],lp_status=lp.get('status'),lp=val,lp_wall_s=lp.get('wall_s'),
                         lp_build_s=lp.get('build_s'),lp_solver_s=lp.get('solve_s'),lp_vars=lp.get('variables'),lp_rows=lp.get('constraints'),
                         zero_lb=a['agg_hist'][0]['lb'],singleton_exact=a['fd_primal'],agg_lb=a['agg_lb'],slot_lb=a['slot_lb'],
                         asym_lb=a['slot_asym'],init_s=a['init_s'],warm_s=a['warm_s'],agg_oracle_s=a['agg_hist'][1]['s'],
                         agg_s=a['aggregate_first_cert_s'],slot_s=a['slot_first_cert_s'],slot_oracle_s=a['slot_s'],rec_s=a['recover_s'],
                         archive_ub=a['archive_ub'],archive_gap_pct=gap(a['archive_ub'],opt),recovered=rec['cost'],
                         recovered_gap_pct=gap(rec['cost'],opt),cbc_status=base['status'],cbc_cost=base['cost'],cbc_s=base['solve_ms']/1000,
                         optimum_minus_root=absolute,root_gap_pct_of_abs_optimum=relative,**batch_fields))
        if name in IDS[10:]:
            d=read(H1/('pd_'+name+'.json'))
            assert d['seed']==spec['solver_seed'] and d['budget_s']==30 and F(d['lb'])==opt
            for arm in ('base','pd'):
                v=d[arm];assert v['prep_s']<d['budget_s'] and v['total_s']>=v['prep_s']
                assert v.get('cost') is not None and verify(p,h,v)['valid'] and F(v['cost'])>=opt
            b,pd=d['base'],d['pd']
            pairs.append(dict(instance=name,scale=spec['scale'],seed=d['seed'],archive=d['archive'],base=b['cost'],pd=pd['cost'],lb=d['lb'],
                              delta=int(pd['cost'])-int(b['cost']),pd_gap_pct=gap(pd['cost'],opt),prep_s=pd['prep_s'],
                              base_s=b['total_s'],pd_s=pd['total_s'],base_neighborhoods=b['neighborhoods'],pd_neighborhoods=pd['neighborhoods'],
                              base_prep_s=b['prep_s'],budget_s=d['budget_s'],first_arm='pd' if int(name[2:])%2 else 'base',
                              base_verifier_passed=True,pd_verifier_passed=True))
    assert Counter(v['scale'] for v in roots.values())=={f'S{i}':5 for i in range(1,6)}
    assert Counter(r['scale'] for r in pairs)=={f'S{i}':5 for i in range(3,6)}
    aud.update(primal_dual_replay=proofs,root_lp_pairs=roots,paired_lns_verified_schedules=2*len(pairs),
               root_numeric_tolerance=1e-5,root_gap_denominator='max(1, abs(verified integer optimum))',
               root_statuses=Counter(r['cbc_status'] for r in roots.values()),certificate_count=len(rows),zero_gap_optima=len(proofs))
    if extended:
        aud['root_gap_source']='diagnostic_180; CBC Optimal Solution Found; original parallel and serial 65 s records retained separately'
        aud['root_batch_statuses']={k:dict(Counter(r[f'lp_{k}_status'] for r in roots.values())) for k in batches}
    table(H1/'suite_e_bounds.csv',rows);table(H1/'paired_lns.csv',pairs);save(H1/'audit.json',aud)
    print('Certificates, root LPs, verified paired arms:',len(rows),aud['root_statuses'],2*len(pairs))
    assert all(r['objective_available'] for r in roots.values()),'Some root LPs are censored, see raw statuses'
if __name__=='__main__':main()

