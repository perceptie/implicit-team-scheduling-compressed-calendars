import gzip,json,os,sys,time,hashlib
from fractions import Fraction as F
from pathlib import Path
HERE=Path(__file__).resolve().parent
PHASE=HERE.parents[1]
sys.path.insert(0,str(PHASE/'python'))
from verifier import verify
def get(name):return json.loads(gzip.decompress((HERE/'inputs'/(name+'.json.gz')).read_bytes()))
def manifest():return json.loads((HERE/'preregistered.json').read_bytes())
def save(name,data):
    dest=HERE/'results'/(name+'.json');temp=dest.with_suffix('.part')
    temp.write_text(json.dumps(data,separators=(',',':')));temp.replace(dest)
def check(p,h,a):
    result=verify(p,h,a)
    if not result['valid']:raise ValueError(result)
    return True

