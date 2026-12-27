import gzip,hashlib,json,os,sys,time
from fractions import Fraction as F
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'frozen/python'),str(HERE/'frozen/r2')]
from verifier import verify

def names():
    g=[(r['name'],r['input_sha256']) for r in json.loads((HERE/'frozen/r2/preregistered.json').read_bytes()) if r['family'] in ('G1','G2','G3')]
    for key in ('g4','g5'):
        g += [(r['name'],r['sha256']) for r in json.loads((HERE/(key+'_preregistered.json')).read_bytes())['instances']]
    for n,h in g:
        assert hashlib.sha256((HERE/'inputs'/(n+'.json.gz')).read_bytes()).hexdigest()==h
    assert len(set(n for n,_ in g))==54
    return [n for n,_ in g]

def load(n):
    if n.startswith('q'):
        from menu_scaling import example
        return dict(example(int(n[1:])),name=n,suiteE=False,seed=19)
    raw=json.loads(gzip.decompress((HERE/'inputs'/(n+'.json.gz')).read_bytes()))
    if n.startswith('E-'):
        return dict(problem=raw,name=n,h=sum(r['length'] for r in raw['runs']),suiteE=True,seed=int(n[2:]))
    return dict(raw,suiteE=False)
def save(path,data):
    tmp=path.with_suffix('.part')
    tmp.write_text(json.dumps(data,separators=(',',':')))
    tmp.replace(path)
def start_hash(x):
    return hashlib.sha256(json.dumps(x['plant'],sort_keys=True,separators=(',',':')).encode()).hexdigest()

