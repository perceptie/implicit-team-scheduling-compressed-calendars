import subprocess
from bench_common import *
from replay import Replay
def one(spec):
    x=load(spec['name']); assert verify(x['problem'],x['h'],spec['diagnostic_incumbent'])['valid']
    frame=dict(x,**{k:spec[k] for k in ('off','prices','diagnostic_incumbent')})
    p=subprocess.run([str(HERE/'node_regression')],input=json.dumps(frame),text=True,capture_output=True,check=True)
    a=json.loads(p.stdout); assert a['zero_num']==252000*spec['zero'] and a['tightened_num']==252000*spec['strong']
    obj=Replay(x); obj.check_rows(a['rows'])
    try:
        for c in a['ledger']:
            charge=0;totals=[]
            for i,(g,cut) in enumerate(a['parts']):
                relevant={r for r,mask in enumerate(x['problem']['robot_skills']) if any(mask&x['problem']['requirements'][u] for u in g)}
                prices=[]
                for k,v in c['pi']:
                    r,t,s,cap,cl=a['rows'][k];assert not cl
                    if i==0:charge+=cap*v
                    if r in relevant:prices.extend((r,j,v) for j,lab in enumerate(obj.labels) if (s==j if s>=0 else lab==obj.types[t]))
                totals.append(obj.minimum(g,cut,prices,[],[(r,s) for b,r,s in c['off'] if b==i]))
            assert totals==c['min'] and sum(totals)-charge==c['lb']
    finally:obj.close()
    return dict(a,fixture=spec['name'],verified=True)
save(HERE/'audits'/'r2a.json',[one(s) for s in json.loads((HERE/'r2a_fixtures.json').read_bytes())])

