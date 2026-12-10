import datetime,platform,socket,subprocess
from bench_common import *
import numpy,pulp
def sha(path):
    digest=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1<<20),b''):digest.update(block)
    return digest.hexdigest()
cbc=Path(pulp.PULP_CBC_CMD().path)
files=[p for p in (HERE/'results').glob('*.json') if p.name.split('.')[-2] not in ('ti','start','et')]+list((HERE/'wall_verified').glob('*.json'))
observed=set()
for p in files:
    a=json.loads(p.read_bytes());assert len(a['cpu'])==1 and 16<=a['cpu'][0]<=31
    observed.add(a['cpu'][0])
assert len(files)==551
env=dict(host=socket.gethostname(),account=os.getlogin() if os.isatty(0) else __import__('getpass').getuser(),os=platform.platform(),cpu_model=next(l.split(':',1)[1].strip() for l in Path('/proc/cpuinfo').read_text().splitlines() if l.startswith('model name')),host_logical_cpus=os.cpu_count(),
         python=sys.version,executable=sys.executable,numpy=numpy.__version__,pulp=pulp.__version__,cbc_path=str(cbc),cbc_sha256=sha(cbc),
         cbc_version=subprocess.check_output([str(cbc),'-version','-quit'],text=True).splitlines()[:4],
         compiler=subprocess.check_output(['g++','--version'],text=True).splitlines()[0],flags=['-O3','-std=c++20','-lboost_json'],
         libboost_json=subprocess.check_output(['ldd','rf_bp'],text=True).splitlines(),cbc_options=dict(threads=0,elapsed=True,gapAbs=0,gapRel=0,primary_limit='60s external monotonic wall from PuLP model construction; CBC native timer comparison retained separately'),
         native_timer_diagnostic_rows=len(list((HERE/'wall_results').glob('*.json'))),evidence_rows=len(files),observed_cpus=sorted(observed),omp_env={k:os.environ[k] for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')},
         input_freeze_timestamp=(HERE/'registration.time').read_text().strip(),g5_registration_sha256=sha(HERE/'g5_preregistered.json'),
         first_result_mtime_utc=datetime.datetime.fromtimestamp(min(p.stat().st_mtime for p in files),datetime.timezone.utc).isoformat(),
         binaries={str(f.relative_to(HERE)):sha(f) for f in (HERE/'rf_bp',HERE/'node_regression',HERE/'frozen/r2/libvl1.so',HERE/'frozen/h1/h1_engine',HERE/'rmp_bench')})
assert env['evidence_rows']==486+50+15 and env['pulp']=='3.3.2' and env['numpy']=='1.26.4'
assert datetime.datetime.fromisoformat(env['input_freeze_timestamp'])<datetime.datetime.fromisoformat(env['first_result_mtime_utc'])
src=json.loads((HERE/'source_manifest.json').read_bytes())
for item in src['inputs']:
    path=HERE/'inputs'/item['input']
    assert sha(path)==item['sha256'] and hashlib.sha256(gzip.decompress(path.read_bytes())).hexdigest()==item['uncompressed_sha256']
for item in src['frozen_sources']:assert sha(HERE/item['path'])==item['sha256']
from register_g5 import backbone,make,pack
for i in range(6):
    graph=backbone(i)
    for wide in (False,True):
        x=make(i,wide,graph);assert pack(x)==gzip.decompress((HERE/'inputs'/(x['name']+'.json.gz')).read_bytes())
env.update(frozen_inputs_verified=len(src['inputs']),frozen_source_files_verified=len(src['frozen_sources']),regenerated_g5_inputs=12,
           witness_input_sha256={n:hashlib.sha256(pack(load(n))).hexdigest() for n in ('q4','q8','q12','q14')})
offline_counts={}
for folder in ('wall_recovery','wall_target','wall_raw_witness'):
    total=with_plan=0
    for file in sorted((HERE/folder).glob('*.json')):
        z=json.loads(file.read_bytes());total+=1
        if z.get('plan'):
            x=load(file.name.split('.')[0]);assert verify(x['problem'],x['h'],z)['valid'];with_plan+=1
    offline_counts[folder]=dict(results=total,verified_schedules=with_plan)
env['offline_witness_audit']=offline_counts
save(HERE/'runtime.json',env)

