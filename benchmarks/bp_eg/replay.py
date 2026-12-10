"""Independent replay from raw data via the frozen V-L1 ABI (H1 ABI for type-aggregated E)."""
import collections
import ctypes
import functools
import itertools
import math
from fractions import Fraction as F
from bench_common import *
from partition import partition
from cg import lib,enc
from verifier import verify

def primal(x,a,support,cert,mode):
    restrictions=set(map(tuple,cert['off']))
    p=x['problem'];h=x['h'];D=a['D'];mass=collections.Counter();occ=collections.Counter();total=0
    for i,w,calls in support:
        assert w>0
        g=a['parts'][i][0];mass[i]+=w
        sub={**p,**{k:[p[k][u] for u in g] for k in ('requirements','availability','c','d')}}
        plan=[dict(task=j,slot=s,robots=rs) for j,(s,rs) in enumerate(calls)]
        labels=[z['type'] for z in p['runs'] for _ in range(z['length'])]
        cost=sum(p['d'][u][labels[s]]+sum(p['c'][u][r][labels[s]] for r in rs) for u,(s,rs) in zip(g,calls))
        assert verify(sub,h,dict(plan=plan,cost=str(cost),makespan=max(e['slot'] for e in plan)+1))['valid']
        total+=w*cost
        for u,(s,rr) in zip(g,calls):
            for r in rr:
                assert (i,r,s) not in restrictions
                occ['seat',r,labels[s]]+=w
                occ['physical',r,s]+=w
            occ['task',u,s]+=w
    assert all(mass[i]==D for i in range(len(a['parts'])))
    types=list(dict.fromkeys(labels))
    split={(r,labels[s]) for _,r,s in restrictions} if mode!='bb' else set()
    for r,t,s,cap,cl in a['rows']:
        if r>=0 and ((r,types[t]) in split)!=(s>=0):continue
        use=(occ['physical',r,s] if s>=0 else occ['seat',r,types[t]]) if r>=0 else sum(occ['task',u,s] for u in cl)
        assert use<=cap*D
    assert total==cert['lb']

class Replay:
    def __init__(self,x):
        self.x=x
        self.labels=[str(r['type']) for r in x['problem']['runs'] for _ in range(r['length'])][:x['h']]
        self.types=list(dict.fromkeys(self.labels))
        self.ptrs={}
        self.values={}
        self.task_robots={}
        self.calls=0
    def check_rows(self,rows):
        p=self.x['problem']
        for r,t,s,cap,cl in rows:
            if r>=0:
                assert (cap==1 and self.labels[s]==self.types[t]) if s>=0 else cap==self.labels.count(self.types[t])
            else:
                assert cap==1 and 0<=s<len(self.labels)
                for u,v in itertools.combinations(cl,2):
                    key=tuple(sorted((u,v)))
                    if key not in self.task_robots:
                        def forced(u):
                            ids=set();need=p['requirements'][u]
                            while need:
                                bit=need&-need;need-=bit
                                rs=[r for r,z in enumerate(p['robot_skills']) if z&bit]
                                if len(rs)==1:ids.add(rs[0])
                            return ids
                        self.task_robots[key]=bool(forced(u)&forced(v))
                    assert self.task_robots[key]
    def minimum(self,g,cut,local_price,fees,off):
        model_key=(tuple(g),tuple(cut),tuple(fees))
        key=(model_key,tuple(local_price),tuple(off))
        if key in self.values:return self.values[key]
        p=self.x['problem'];labels=self.labels
        if model_key not in self.ptrs:
            mask=0
            for u in g:mask|=p['requirements'][u]
            rr=[r for r,z in enumerate(p['robot_skills']) if z&mask];idx={r:i for i,r in enumerate(rr)}
            fee=collections.Counter({(u,s):v for u,s,v in fees})
            b=dict(requirements=[p['requirements'][u] for u in g],robot_skills=[p['robot_skills'][r] for r in rr],
                   c=[[{str(s):p['c'][u][r][a] for s,a in enumerate(labels)} for r in rr] for u in g],
                   d=[{str(s):str(F(p['d'][u][a])+F(fee[u,s],252000)) for s,a in enumerate(labels)} for u in g],
                   availability=[{str(s):p['availability'][u][a] for s,a in enumerate(labels)} for u in g],
                   runs=[dict(type=str(s),length=1) for s in range(len(labels))])
            assert not p.get('disabled') and not p.get('disabled_types')
            ptr=lib.vl_open(enc(dict(problem=b,cut=[g.index(u) for u in cut])))
            if not ptr:raise RuntimeError(lib.vl_last().decode())
            if len(self.ptrs)>=96:
                old=next(iter(self.ptrs));lib.vl_close(self.ptrs.pop(old)[0])
            self.ptrs[model_key]=(ptr,idx)
        ptr,idx=self.ptrs[model_key]
        q=dict(den='252000',pi=[(idx[r],s,str(v)) for r,s,v in local_price],off=[(idx[r],s) for r,s in off])
        v=json.loads(lib.vl_price(ptr,enc(q)))
        assert v['status'] in ('INFEASIBLE','OPTIMAL'),v
        val=None if v['status']=='INFEASIBLE' else F(v['minimum'])*252000
        self.values[key]=val;self.calls+=1
        return val
    def close(self):
        for ptr,_ in self.ptrs.values():lib.vl_close(ptr)
    def audit(self,a,mode):
        x=self.x;p=x['problem'];D=a['D']
        assert D==252000
        part,_=partition(p,0 if mode=='cg0' else 1)
        assert list(map(list,part))==a['parts']
        assert verify(p,x['h'],a['inc'])['valid']
        self.check_rows(a['rows'])
        gsets=[set(g) for g,_ in a['parts']]
        rsets=[]
        for g in gsets:
            mask=functools.reduce(int.__or__,(p['requirements'][u] for u in g))
            rsets.append({r for r,z in enumerate(p['robot_skills']) if z&mask})
        for cert in a['ledger']:
            off=collections.defaultdict(list)
            for i,r,s in cert['off']:off[i].append((r,s))
            base=[];cliques=[];charge=0
            for k,v in cert['pi']:
                r,t,s,cap,cl=a['rows'][k]
                assert type(v) is int and v>=0
                charge+=v*cap
                if r>=0:
                    split={(rr,self.labels[ss]) for _,rr,ss in cert['off']} if mode!='bb' else set()
                    assert ((r,self.types[t]) in split)==(s>=0)
                    base.extend((r,ss,v) for ss,tt in enumerate(self.labels) if (ss==s if s>=0 else tt==self.types[t]))
                else:cliques.append((cl,s,v))
            acc=-charge;infeas=False
            for i,(g,cut) in enumerate(a['parts']):
                local=[(r,a,v) for r,a,v in base if r in rsets[i]]
                fees=collections.Counter()
                for cl,s,v in cliques:
                    for u in gsets[i].intersection(cl):fees[u,s]+=v
                val=self.minimum(g,cut,local,sorted((u,s,v) for (u,s),v in fees.items()),off[i])
                if val is None:
                    assert i==len(cert['min'])-1 and cert['infeasible'];infeas=True;break
                assert val==cert['min'][i]
                acc+=val
            assert (None if infeas else acc)==cert['lb']
            if 'lp_basis' in cert:primal(x,a,cert['lp_basis'],cert,mode)
            if 'lp_inc' in cert:
                sol=cert['lp_inc'];assert verify(p,x['h'],sol)['valid'] and F(sol['cost'])*D==cert['lb']
                calls={call['task']:call for call in sol['plan']}
                for i,r,s in cert['off']:
                    assert all(calls[u]['slot']!=s or r not in calls[u]['robots'] for u in a['parts'][i][0])
        ub=int(a['inc']['cost'])
        if a['root_num'] is not None:
            rc=a['ledger'][a['root_cert']];assert rc['off']==[] and rc['lb']==a['root_num']
        if a['root_lp_exact']:
            assert 'lp_basis' in rc or 'lp_inc' in rc
        ts=a['tree'];visited=set();counts=collections.Counter()
        def walk(i,restr,parent):
            assert i not in visited;visited.add(i)
            n=ts[i];low=parent
            if 'cert' in n:
                c=a['ledger'][n['cert']];assert set(map(tuple,c['off']))==restr
                if c['lb'] is not None:low=max(low,c['lb'])
                if i:
                    assert n.get('child_lp_closed')==('lp_basis' in c or 'lp_inc' in c)
            if 'zero' in n:
                z=a['ledger'][n['zero']];assert not z['pi'] and set(map(tuple,z['off']))==restr
                low=max(low,z['lb'])
            action=n['action']
            if i:
                counts['closed']+=bool(n.get('child_lp_closed'))
                counts['pruned']+=bool(n.get('child_fathomed_ub'))
                assert bool(n.get('child_fathomed_ub'))==(action in ('bound','inherited_bound'))
            if action=='open':return False,low
            if action=='infeasible':assert c['infeasible'];return True,ub*D
            if action in ('bound','inherited_bound'):
                assert math.ceil(F(low,D))>=n['ub_at_fathom']>=ub
                return True,low
            assert action=='split';r,s,l,h=n['branch']
            assert l!=h and 0<=s<x['h'] and r in rsets[l]&rsets[h]
            assert (l,r,s) not in restr and (h,r,s) not in restr
            done=True;children=[]
            for side,b in [('left',l),('right',h)]:
                assert n[side]>i
                complete,bound=walk(n[side],restr|{(b,r,s)},low)
                done=done and complete;children.append(bound)
            return done,max(low,min(children))
        bound=a['root_num'];complete=False
        if ts:complete,bound=walk(0,set(),bound)
        assert len(visited)==len(ts)
        assert a['child_lp_closed']==counts['closed'] and a['child_fathomed_ub']==counts['pruned']
        assert a['global_dual_num']==(None if bound is None else min(ub*D,bound))
        if a['integer_optimal']:assert (bound is not None and math.ceil(F(bound,D))>=ub) or complete
        return dict(method=mode,certificates=len(a['ledger']),root_exact=a['root_lp_exact'],proof=bool(a['integer_optimal']),tree_checked=len(ts),verified=True)

def audit_e(x,a):
    name=a['instance'];p=x['problem'];D=a['D'];types=list(dict.fromkeys(str(t['type']) for t in p['runs']))
    oracle=HERE/'frozen/h1/h1_engine'
    frames=[dict(problem=p,deadline=x['h'])]
    for cert in a['ledger']:
        assert not cert['off'] and not cert['infeasible']
        prices=[[0]*len(types) for _ in p['robot_skills']]
        for k,v in cert['pi']:
            r,t,s,cap,cl=a['rows'][k];assert r>=0 and not cl and v>=0;prices[r][t]=v
        frames.append(dict(kind='agg',prices=prices))
    import subprocess
    o=subprocess.run([str(oracle)],input=''.join(json.dumps(z,separators=(',',':'))+'\n' for z in frames),text=True,capture_output=True,check=True)
    head,*results=map(json.loads,o.stdout.splitlines())
    assert head['groups']==[g for g,_ in a['parts']]
    for cert,res in zip(a['ledger'],results,strict=True):
        assert all(F(c['cost'])*D==v for c,v in zip(res['columns'],cert['min'],strict=True))
        assert F(res['lb'])*D==cert['lb']
    assert verify(p,x['h'],a['inc'])['valid'] and a['integer_optimal']
    assert F(a['root_num'],D)==F(a['inc']['cost'])
    single=raw_singleton(x,a)
    return dict(verified=True,certificates=len(a['ledger']),root_numerator=a['root_num'],singleton_lb=str(single),singleton_proof=(single==F(a['inc']['cost'])),pricing_calls=len(a['parts'])*len(a['ledger']))

def raw_singleton(x,a):
    p=x['problem'];h=x['h'];den=a['D'];raw=p['robot_skills']
    labels=[str(z['type']) for z in p['runs'] for _ in range(z['length'])][:h]
    types=list(dict.fromkeys(labels));copies=collections.defaultdict(list)
    for r,mask in enumerate(raw):copies[mask].append(r)
    prices=collections.Counter();charge=0
    for k,v in a['ledger'][a['root_cert']]['pi']:
        r,t,s,cap,cl=a['rows'][k];prices[r,types[t]]=v;charge+=cap*v
    menus={}
    def union(team):
        v=0
        for mask in team:v|=mask
        return v
    total=-charge
    for u,need in enumerate(p['requirements']):
        if need not in menus:
            relevant=[mask for mask in copies if mask&need]
            # Enumerate raw covers by branching on an uncovered bit. A post-check enforces minimality.
            stack=[((),0)];seen=set();ans=set()
            while stack:
                team,covered=stack.pop()
                if team in seen:continue
                seen.add(team);missing=need&~covered
                if not missing:
                    if all((union(team[:j]+team[j+1:])&need)!=need for j in range(len(team))):ans.add(team)
                    continue
                bit=missing&-missing
                for mask in relevant:
                    if mask&bit:stack.append((tuple(sorted((*team,mask))),covered|mask))
            menus[need]=ans
        total+=min(den*p['d'][u][t]+sum(min(den*p['c'][u][r][t]+prices[r,t] for r in copies[k] if t not in p.get('disabled_types',{}).get(str(r),[]) and r not in p.get('disabled',[])) for k in team)
                   for team in menus[need] for t in types if p['availability'][u][t])
    return F(total,den)

def one(n):
    x=load(n)
    if x['suiteE']:return audit_e(x,json.loads((HERE/'results'/f'{n}.cg0.json').read_bytes()))
    obj=Replay(x);out={}
    try:
        for m in (('cg0','cg1','bp') if n=='clique4' or n.startswith('q') else ('cg0','cg1','bb','bp','cc')):
            a=json.loads((HERE/'results'/f'{n}.{m}.json').read_bytes());out[m]=obj.audit(a,m)
        if n=='clique4':
            out['cg2_full_block']=str(F(obj.minimum(list(range(4)),[0,1],[],[],[]),252000))
            assert out['cg2_full_block']=='4'
        return dict(out,distinct_repricing_calls=obj.calls)
    finally:obj.close()
if __name__=='__main__':
    n=sys.argv[1];save(HERE/'audits'/(n+'.json'),one(n))
