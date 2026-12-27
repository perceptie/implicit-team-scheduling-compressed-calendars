from pathlib import Path
import hashlib, json, os, shutil, sys
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
OUT = Path('results')
manifest = json.loads((OUT/'benchmark_manifest.json').read_text())
specs = manifest['instances']
assert len(specs) == len(set(s['id'] for s in specs)) == 895
assert sorted(p.name for p in (OUT/'inputs').glob('*.json.gz')) == sorted(s['id']+'.json.gz' for s in specs)
for s in specs:
    assert hashlib.sha256((OUT/s['input_file']).read_bytes()).hexdigest() == s['input_sha256'], s['id']
    (OUT/s['input_file']).chmod(0o444)
sys.path.insert(0,str(ROOT/'results/scripts'))
from benchmark import configurations, methods, budget
assert all(all(s[k]==v for k,v in x.items()) and s['methods']=={m:budget(x,m) for m in methods(x)} for s,x in zip(specs,configurations(),strict=True))
print('Frozen input hashes, design, seeds and budgets verified:',len(specs),flush=True)

def edit(path, replacements):
    p=Path(path)
    backup=Path('campaign/original')/p
    backup.parent.mkdir(exist_ok=True,parents=True)
    assert not backup.exists()
    shutil.copy2(p,backup)
    code=p.read_text()
    for old,new in replacements:
        assert old in code, (p,old)
        code=code.replace(old,new)
    p.write_text(code)
edit('python/baselines.py',[('threads=1','threads=0'),('type=int, default=1)','type=int, default=0)')])
edit('verify_suite_f.py',[('ThreadPoolExecutor(max_workers=4)','ThreadPoolExecutor(max_workers=1)'),('-O3 -march=native -std=c++20','-O3 -std=c++20')])
for target in ('root_lp','dual','branch'):
    edit('h1/diagnostics/'+target+'.py',[('threads=1','threads=0')])
edit('results/scripts/benchmark.py',[
    ('seconds=seconds,threads=1','seconds=seconds,threads=0'),
    ('        p=micro(s);extras={};meta=', '        p=cached(OUT/"inputs"/(s["id"]+".json.gz"));extras={};meta='),
    ('        p,extras=mission(s);meta=structure(p)', '''        p=cached(OUT/"inputs"/(s["id"]+".json.gz"))
        extras={}
        if s["regime"]=="D":
            regenerated,extras=mission(s)
            assert regenerated==p
        meta=structure(p)'''),
    ('inputpath=OUT/"inputs"/(s["id"]+".json.gz");dumpgz(inputpath,p)', 'assert len(os.sched_getaffinity(0))==1 and next(iter(os.sched_getaffinity(0))) in range(16)'),
    ('binary=COUNT_BIN if s["regime"]=="E" and method in ("RF-LNS","MS-LS") else BIN', 'binary=BIN'),
    ('dict(spec=s,structure=meta,rows=rows', 'dict(worker_cpu=sorted(os.sched_getaffinity(0)),spec=s,structure=meta,rows=rows')])
print('Isolated run-specific harness prepared.')

