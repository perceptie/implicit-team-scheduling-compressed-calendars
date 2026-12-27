import ctypes,itertools,math
from collections import Counter,defaultdict
from shared import *
from partition import partition
import pulp
lib=ctypes.CDLL(str(HERE/'libvl1.so'))
lib.vl_open.argtypes=[ctypes.c_char_p];lib.vl_open.restype=ctypes.c_void_p
lib.vl_price.argtypes=[ctypes.c_void_p,ctypes.c_char_p];lib.vl_price.restype=ctypes.c_char_p
lib.vl_last.restype=ctypes.c_char_p;lib.vl_close.argtypes=[ctypes.c_void_p]
def enc(x):return json.dumps(x,separators=(',',':')).encode()
class Block:
    def __init__(self,p,labels,g,cut):
        self.p=p;self.g=g;self.labels=labels
        union=0
        for u in g:union|=p['requirements'][u]
        ids=self.robots=[r for r,s in enumerate(p['robot_skills']) if s&union]; self.index={r:i for i,r in enumerate(ids)}
        def split(row):return {str(s):row[a] for s,a in enumerate(labels)}
        b=dict(robot_skills=[p['robot_skills'][r] for r in ids],requirements=[p['requirements'][u] for u in g],
               runs=[dict(type=str(s),length=1) for s in range(len(labels))],
               c=[[split(p['c'][u][r]) for r in ids] for u in g],d=[split(p['d'][u]) for u in g],availability=[split(p['availability'][u]) for u in g],
               disabled=[i for i,r in enumerate(ids) if r in p.get('disabled',[])],
               disabled_types={str(i):[str(s) for s,a in enumerate(labels) if a in p.get('disabled_types',{}).get(str(r),[])] for i,r in enumerate(ids) if str(r) in p.get('disabled_types',{})})
        self.ptr=lib.vl_open(enc(dict(problem=b,cut=[g.index(v) for v in cut])))
        if not self.ptr:raise ValueError(lib.vl_last().decode())
    def close(self):
        if self.ptr:lib.vl_close(self.ptr);self.ptr=None
    def column(self,calls):
        fee=0;occ=Counter()
        for u,(s,rr) in zip(self.g,calls):
            a=self.labels[s];fee+=F(self.p['d'][u][a])
            for r in rr:fee+=F(self.p['c'][u][r][a]);occ[r,a]+=1
        return (fee,occ,calls)
    def price(self,pi,off=(),slot_prices=False):
        entries=[(self.index[r],s,v) for (r,a),v in pi.items() if r in self.index and v for s,t in enumerate(self.labels) if (s if slot_prices else t)==a]
        den=math.lcm(*(v.denominator for _,_,v in entries))
        q=dict(den=str(den),pi=[(r,s,str(int(v*den))) for r,s,v in entries],off=[(self.index[r],s) for r,s in off])
        ans=json.loads(lib.vl_price(self.ptr,enc(q)))
        if ans['status']=='INFEASIBLE':return None
        if ans['status']!='OPTIMAL':raise ValueError(ans)
        calls=[(s,[self.robots[i] for i in rr]) for s,rr in ans['calls']]
        col=self.column(calls);minimum=F(ans['minimum'])
        calls_surcharge=sum(pi.get((r,s if slot_prices else self.labels[s]),0) for s,rr in calls for r in rr)
        assert minimum==col[0]+calls_surcharge
        return minimum,col
class Master:
    def __init__(self,inst,level):
        p=self.p=inst['problem'];self.h=inst['h'];self.level=level
        self.labels=[str(r['type']) for r in p['runs'] for _ in range(r['length'])][:self.h]
        self.groups,self.width=partition(p,level)
        self.blocks=[Block(p,self.labels,g,c) for g,c in self.groups]
        owners=Counter(r for b in self.blocks for r in b.robots)
        self.caps={(r,a):count for r,k in owners.items() if k>1 and r not in p.get('disabled',[]) for a,count in Counter(self.labels).items() if a not in p.get('disabled_types',{}).get(str(r),[])}
        self.cols=[[] for b in self.blocks];self.seen=[set() for b in self.blocks]
        entries={e['task']:e for e in inst['plant']['plan']}
        for i,b in enumerate(self.blocks):
            self.add(i,b.column([(entries[u]['slot'],entries[u]['robots']) for u in b.g]))
    def close(self):
        for b in self.blocks:b.close()
    def add(self,i,col):
        key=(col[0],tuple(sorted((k,v) for k,v in col[1].items() if k in self.caps)))
        if key in self.seen[i]:return False
        self.seen[i].add(key);self.cols[i].append(col);return True
    def rmp(self):
        lp=pulp.LpProblem('restricted_master',pulp.LpMinimize)
        x=[[pulp.LpVariable(f'x_{i}_{j}',lowBound=0) for j in range(len(cols))] for i,cols in enumerate(self.cols)]
        obj=[];use=defaultdict(list)
        for i,cols in enumerate(self.cols):
            lp+=pulp.lpSum(x[i])==1
            for j,(fee,occ,_) in enumerate(cols):
                v=x[i][j];obj.append(float(fee)*v)
                for k,a in occ.items():
                    if k in self.caps:use[k].append(a*v)
        lp+=pulp.lpSum(obj)
        rows={}
        for idx,(k,ts) in enumerate(use.items()):
            rows[k]=pulp.lpSum(ts)<=self.caps[k];lp+=rows[k],f'cap{idx}'
        solver=pulp.PULP_CBC_CMD(msg=False,mip=False,threads=0);solver.tmpDir=str(HERE/'tmp')
        lp.solve(solver)
        if lp.status!=1:raise ValueError('restricted master infeasible')
        pi={k:F(str(max(0,-row.pi))).limit_denominator(1000) for k,row in rows.items() if row.pi<0}
        weights=[[F(str(v.value() or 0)).limit_denominator(10000) for v in group] for group in x]
        used=Counter();upper=0;basis=[]
        for i,ws in enumerate(weights):
            if sum(ws)!=1 or min(ws)<0:return pi,None,[]
            for j,w in enumerate(ws):
                if not w:continue
                fee,occ,calls=self.cols[i][j];upper+=w*fee
                for k,a in occ.items():used[k]+=w*a
                basis.append([i,str(w),calls])
        if any(used[k]>cap for k,cap in self.caps.items()):return pi,None,[]
        return pi,F(upper),basis
    def root(self,deadline):
        best=None;up=None;basis=[];it=0;pi={};bestpi={};minima=[];bestpriced=[];status='TIME_LIMIT'
        while True:
            priced=[b.price(pi) for b in self.blocks]
            charge=sum(v*self.caps[k] for k,v in pi.items())
            lower=sum(x[0] for x in priced)-charge
            if best is None or lower>best:
                best=lower;bestpi=pi;minima=[str(x[0]) for x in priced];bestpriced=priced
            added=sum(self.add(i,x[1]) for i,x in enumerate(priced))
            it+=1
            if up==best:status='EXACT';break
            if time.monotonic()>=deadline:break
            pi2,new,weights=self.rmp()
            if new is not None and (up is None or new<up):up=new;basis=weights
            if up==best:status='EXACT';break
            if it>1 and not added and pi==pi2:status='NUMERICAL_STALL';break
            pi=pi2
        cert=dict(status=status,lb=str(best),upper=str(up) if up is not None else None,iterations=it,columns=sum(map(len,self.cols)),groups=self.groups,width=self.width,
                  prices=[[r,a,str(v)] for (r,a),v in bestpi.items()],block_min=minima,basis=basis)
        return cert,bestpi,bestpriced

