from pathlib import Path
import csv, gzip, hashlib, json, os, sys, time, subprocess
HERE=Path(__file__).resolve().parent
PHASE=HERE.parents[1]
PY=Path(sys.executable)
ENGINE=PHASE/'build/rf_its'
sys.path.insert(0,str(PHASE/'python'))
from verifier import verify
IDS=[f'E-{845+10*s+i:04}' for s in range(5) for i in range(5)]
def archive(which,name):
    with gzip.open(PHASE/'results'/which/(name+'.json.gz'),'rt') as f: return json.load(f)
def write(name,obj):
    path=HERE/name
    tmp=path.with_suffix('.part')
    tmp.write_text(json.dumps(obj,separators=(',',':')))
    tmp.replace(path)
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def cmd_json(binary, request, watchdog):
    p=subprocess.run([str(binary),'--jsonl'],input=json.dumps(request),capture_output=True,text=True,timeout=watchdog)
    if p.returncode: raise RuntimeError(p.stderr[-500:])
    return json.loads(p.stdout)
def witness(m):
    return dict(robot_skills=[7,11,19],requirements=[3],runs=[dict(type='0',length=1)],
                d=[{'0':2*m+1}],c=[[{'0':-m} for _ in range(3)]])

