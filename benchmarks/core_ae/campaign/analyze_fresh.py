"""Fresh-run entry for python/analyze_results.py --fresh. Use existing paired estimators."""
import collections, hashlib, json, os, platform, subprocess, sys
from fractions import Fraction
from pathlib import Path
from statistics import median
import numpy, pulp
from benchmark import cached, configurations, budget, methods
from primary_replay import audit_instance, enrich
from round1_reports import family_table

def environment(a):
    root=a.ROOT
    paths=[*sorted((root/'cpp').glob('*')), *sorted((root/'build/core_source').glob('*')),
           root/'build/rf_its',root/'h1/diagnostics/h1_engine',*sorted((root/'python').glob('*.py')),
           *sorted((a.OUT/'scripts').glob('*.py')),*sorted((root/'h1/diagnostics').glob('*.py')),
           *sorted((root/'h1/diagnostics').glob('*.hpp')),*sorted((root/'h1/diagnostics').glob('*.cpp')),
           *sorted((root/'campaign').glob('*.py')),*sorted((root/'campaign').glob('*.sh')),
           root/'Makefile',root/'verify_suite_f.py',*sorted((root/'fixtures').glob('*.json'))]
    jobs=[json.loads(line) for line in (root/'campaign/core_jobs.jsonl').read_text().splitlines()]
    assert len(jobs)==895 and len({j['iid'] for j in jobs})==895 and all(j['returncode']==0 for j in jobs)
    for cpu in range(16):
        group=sorted((j for j in jobs if j['core']==cpu),key=lambda j:j['started'])
        assert group and all(first['ended']<=second['started'] for first,second in zip(group,group[1:]))
    command=lambda args:subprocess.check_output(args,text=True).strip()
    exe=Path(pulp.PULP_CBC_CMD().path)
    return dict(host='linux-workstation',platform=platform.platform(),cpu=command(['lscpu']),
                started=(root/'campaign/started.txt').read_text().strip(),core_finished=(root/'campaign/core_finished.txt').read_text().strip(),
                python=sys.version,python_executable=sys.executable,numpy=numpy.__version__,pulp=pulp.__version__,
                compiler=command(['g++','--version']).splitlines()[0],flags=['-O3','-std=c++20'],
                cbc_version=command([str(exe),'-stop']).splitlines()[:4],cbc_sha256=a.sha(exe),cbc_threads=0,
                core_binary='build/rf_its',h1_binary='h1/diagnostics/h1_engine',logical_cpus=list(range(16)),
                physical_core_ids={str(i):(Path('/sys/devices/system/cpu')/f'cpu{i}/topology/core_id').read_text().strip() for i in range(16)},
                threads={k:os.environ[k] for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')},
                slot_limit=100000,menu_cap=5000,cbc_process_memory_limit_mib=1700,
                frozen_manifest_sha256=a.sha(a.OUT/'benchmark_manifest.json'),verifier_replay='Raw input, Fraction costs, individual robot IDs; physical schedules plus D event prefixes.',
                core_source='Original cpp with shipped prepare_counter.py neighborhood-size diagnostic in build/core_source. One core executable for all A–F methods.',
                source_sha256={str(p.relative_to(root)):a.sha(p) for p in paths})

def run(a):
    root,out=a.ROOT,a.OUT
    manifest=a.read_json(out/'benchmark_manifest.json')
    frozen={s['id']:s for s in manifest['instances']}
    specs=configurations()
    allrows=[]; specs_out={}; cbc=collections.defaultdict(collections.Counter)
    counts=collections.defaultdict(collections.Counter); micro=collections.Counter(); inc=collections.Counter()
    numcores=collections.Counter()
    for s in specs:
        iid=s['id'];reg=s['regime'];suite=reg[0];old=frozen[iid];rpath=out/old['raw_file'];ipath=out/old['input_file']
        assert a.sha(ipath)==old['input_sha256']
        raw,p=cached(rpath),cached(ipath)
        assert raw['spec']==s and all(s[k]==old[k] for k in s)
        assert raw['structure']==old['structure'],iid
        assert old['methods']=={m:budget(s,m) for m in methods(s)}
        cpu,=raw['worker_cpu'];assert cpu in range(16); numcores[cpu]+=1
        ok,bad=audit_instance(s,raw,p)
        assert bad==0,(iid,bad)
        counts[suite].update(instances=1,verified_plans=ok,verification_failures=bad,rows=len(raw['rows']))
        blocks=collections.defaultdict(list)
        for r in raw['rows']:
            r['worker_cpu']=cpu
            assert r['status'] not in ('PROCESS_ERROR','BASELINE_ERROR','ERROR'),(iid,r)
            if reg=='C2_e2e':
                assert r['cut_size']==1 and all(run['length']>=2 for run in p['runs'])
                r['active_buckets']=1+r['lambda_count']
            if reg=='A3':
                exact=raw['replies']['RF-ITS']
                r['w_F']=max(w for u,w in enumerate(exact['widths']) if u not in exact['cut'])
            if reg=='E' and r['method'] in ('RF-LNS','MS-LS'):
                r['anytime_trajectory']=[[v['seconds'],v['cost']] for v in r['anytime']]
            if reg=='B1':r['replicate']=s['replicate']
            blocks[r['event']].append(r)
        for block in blocks.values():
            enrich(block); by={r['method']:r for r in block}
            ref=by.get('Full' if reg=='D' else 'RF-ITS')
            if ref and ref['status']=='OPTIMAL':
                for m in ('MILP-TI','MILP-ET'):
                    other=by.get(m)
                    if other and other['status']=='OPTIMAL':
                        cbc[suite].update(pairs=1,matches=int(Fraction(ref['cost'])==Fraction(other['cost'])))
            if reg=='D':
                inc.update(events=1,optimal_matches=int(by['Incremental']['status']==by['Full']['status']=='OPTIMAL' and by['Incremental']['exact_match']))
            if reg=='C2_micro':
                micro.update(tables=1,unanimous_optima=int(all(r['status']=='OPTIMAL' and r['oracle_witness_verified'] for r in block) and len({r['cost'] for r in block})==1))
            allrows.extend(block)
        specs_out[iid]=dict(old,raw_sha256=a.sha(rpath),worker_cpu=cpu)
    assert [counts[k]['instances'] for k in 'ABCDE']==[120,450,225,50,50] and len(allrows)==3615
    assert inc['optimal_matches']==250 and micro['unanimous_optima']==120
    assert all(c['matches']==c['pairs'] for c in cbc.values())
    env=environment(a)
    a.write(root/'environment.json',env,1)
    a.write(out/'fresh_benchmark_manifest.json',dict(environment='../environment.json',frozen_manifest_sha256=env['frozen_manifest_sha256'],instances=list(specs_out.values())),1)
    for suite,name in a.SUITES.items():
        rows=[r for r in allrows if r['regime'][0]==suite]
        a.write(out/(name+'.json'),rows,1);a.csv_save(out/(name+'.csv'),rows)
    b,d=a.read_supplement(specs_out)
    for name,rows in [('suite_b1_compressed',b),('suite_d_active_absorption',d)]:
        a.write(out/(name+'.json'),rows,1);a.csv_save(out/(name+'.csv'),rows)
    for r in b:r.update(speedup=r['solve_ms']/r['rf_solve_ms'],delta_cost_float=0.,normalized_gap=0.)
    ds=a.d_methods(d)
    counts['B'].update(verified_plans=len(b),rows=len(b));counts['D'].update(verified_plans=len(ds),rows=len(ds))
    cbc['B'].update(pairs=len(b),matches=len(b));inc.update(events=len(d),optimal_matches=len(d))
    grouped=collections.defaultdict(list)
    for r in [*allrows,*b,*ds]:
        for k in a.groups(specs_out[r['instance']],r):grouped[k].append(r)
    desc={};tests=[]
    for (kind,tag),rows in grouped.items():
        label=f'{kind}/{tag}'
        desc[label]={m:a.describe([r for r in rows if r['method']==m]) for m in sorted({r['method'] for r in rows})}
        if kind in ('regime','event') or (kind=='cell' and rows[0]['regime']=='E'):
            tests.extend(a.comparisons(label,rows))
    family=a.holm(tests)
    assert len(tests)==110 and (a.REPS,a.BS)==(10000,421733)
    report=dict(suites=counts,verified_plans=sum(c['verified_plans'] for c in counts.values()),verification_failures=0,
                rf_cbc=dict(sum(cbc.values(),collections.Counter())),rf_cbc_by_suite=cbc,incremental=inc,local_oracle=micro,
                supplemental=dict(b1_pairs=len(b),b1_verified=len(b),active_events=len(d),active_verified_schedules=len(ds),
                   additional_active_swap_base_followup_checks=2*len(d),twins_added=sum(x['twin_added'] for x in d)),
                statistics=desc,paired_tests=tests,holm_family_size=family,
                provenance=dict(run_environment='../environment.json',fresh_manifest='fresh_benchmark_manifest.json',bootstrap_resamples=a.REPS,bootstrap_seed_base=a.BS,
                   missing_comparisons=[{k:t[k] for k in ('group','first','second','metric','design_pairs','usable_pairs')} for t in tests if t['p'] is None]))
    a.write(out/'benchmark_summary_v2.json',report,1)
    lines = [
        '# Core Benchmark Re-Run Summary',
        '',
        f"Across 895 frozen inputs (3,615 primary records plus 80 compressed MILP and 100 active-swap records), independent verification passed {report['verified_plans']} primary schedules and {2*len(d)} controlled active-swap base/maintenance schedules.",
        '',
        '| Suite | Inputs | Records | Verified Schedules |',
        '|---|---:|---:|---:|',
    ]
    lines.extend(f"| {k} | {v['instances']} | {v['rows']} | {v['verified_plans']} |" for k, v in counts.items())
    lines.extend(['', '## Method Performance', '', '| Condition | Method | Attempts | Verified | Median Wall (ms) | Status Counts |', '|---|---|---:|---:|---:|---|'])
    for label, group in desc.items():
        if not label.startswith('regime/'):
            continue
        for m, v in group.items():
            status = ', '.join(f'{k} {n}' for k, n in v['statuses'].items() if n)
            lines.append(f"| {label[7:]} | {m} | {v['attempts']} | {v['verified_plans']} | {v['metrics']['solve_ms'].get('median', '--')} | {status} |")
    lines.extend([
        '',
        '## Paired Inference',
        '',
        f"Across {len(tests)} prespecified comparisons, {family} have jointly usable observations and enter the global Holm correction (10,000-draw paired bootstrap 95% CIs, seed base {a.BS}).",
        '',
        *family_table(tests),
    ])
    (out / 'benchmark_summary_v2.md').write_text('\n'.join(lines) + '\n')
    print('Fresh primary and supplemental analysis', report['verified_plans'], len(tests), family, flush=True)
