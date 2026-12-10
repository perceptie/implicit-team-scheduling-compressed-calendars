"""Audit physical commitments on raw skills, signed prices and original run order."""
from collections import defaultdict,Counter
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from bisect import bisect_right
from math import comb
import json
ROOT=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text())
def write(p,v):p.write_text(json.dumps(v,indent=2)+"\n")
class Physical:
    def __init__(self,d,plan,copies=None):
        self.d=d;self.plan=plan;self.base=0;self.jobs=defaultdict(dict)
        ends=[];types=[];H=0
        for a,g in d["runs"]:
            H+=g;ends.append(H);types.append(a)
        self.types={}
        index=[]
        for p,rate in enumerate(d["beta"]):index.extend((p,r) for r in range(len(rate)))
        assert len(plan)==len(d["needs"]) and (copies is None or len(copies)==len(plan))
        caller={}
        for u,(h,team) in enumerate(plan):
            assert 0<=h<H and len(team)==len(set(team))
            a=types[bisect_right(ends,h)];self.types[h]=a
            assert d["allowed"][u][a]
            masks=[d["masks"][p] for p in team];need=d["needs"][u]
            def cover(rows):
                v=0
                for mask in rows:v|=mask
                return v&need==need
            assert cover(masks) and all(not cover(masks[:j]+masks[j+1:]) for j in range(len(masks)))
            self.base+=d["d"][u][a]+sum(d["alpha"][u][p][a] for p in team)
            if copies is not None:
                assert all(0<=r<len(index) for r in copies[u]) and len(copies[u])==len(team)
                physical=[index[r] for r in copies[u]];assert sorted(team)==sorted(p for p,r in physical)
                for p,r in physical:caller[u,p]=r
            for p in team:self.jobs[p].setdefault(h,[]).append(u)
        self.original={};self.nominal=self.base
        for p,slots in self.jobs.items():
            rates=d["beta"][p]
            for h,us in slots.items():
                a=self.types[h];order=sorted(range(len(rates)),key=lambda r:(rates[r][a],r))
                orig=order[:len(us)] if copies is None else [caller[u,p] for u in us]
                assert len(orig)==len(us)==len(set(orig))
                nominal=sum(rates[r][a] for r in orig)
                assert nominal==sum(rates[r][a] for r in order[:len(us)])
                self.original[p,h]=orig;self.nominal+=nominal
    @lru_cache(maxsize=256)
    def local(self,p,k):
        rates=self.d["beta"][p];slots=self.jobs.get(p,{});m=len(rates)
        total=comb(m,k)
        if any(len(us)>m-k for us in slots.values()):return total,0,None,()
        best=None;arg=()
        for lost in combinations(range(m),k):
            value=0
            for h,us in slots.items():
                a=self.types[h];remaining=sorted(row[a] for r,row in enumerate(rates) if r not in lost)
                value+=sum(remaining[:len(us)])
            if best is None or value>best:best=value;arg=lost
        return total,total,best,arg
    def risk(self,g,single,make_witness=False):
        worst={0:(self.base,())};counts={0:(1,1)}
        for p,rates in enumerate(self.d["beta"]):
            cap=min(g,1 if single else len(rates));nxt={};cnt={}
            for k in range(cap+1):
                qty,valid,fee,lost=self.local(p,k)
                for j,(tot,ok) in counts.items():
                    if j+k>g:continue
                    t,v=cnt.get(j+k,(0,0));cnt[j+k]=(t+qty*tot,v+valid*ok)
                if fee is None:continue
                for j,(val,prior) in worst.items():
                    if j+k<=g and (j+k not in nxt or val+fee>nxt[j+k][0]):
                        nxt[j+k]=(val+fee,prior+tuple((p,r) for r in lost))
            worst,counts=nxt,cnt
        total=sum(t for t,v in counts.values());safe=sum(v for t,v in counts.values());crash=total-safe
        price,lost=max(worst.values(),key=lambda r:(r[0],-len(r[1])))
        obj=dict(total=total,crash=crash,worst=None if crash else price)
        if make_witness:
            assert crash==0
            lost=set(lost);calls=[];reprice=self.base
            for p,slots in self.jobs.items():
                rates=self.d["beta"][p];reserve=min(g,1 if single else len(rates))
                for h,us in sorted(slots.items()):
                    assert len(us)<=len(rates)-reserve
                    a=self.types[h];old=self.original[p,h];keep={r for r in old if (p,r) not in lost}
                    spare=iter(sorted((r for r in range(len(rates)) if (p,r) not in lost and r not in keep),key=lambda r:(rates[r][a],r)))
                    new=[r if (p,r) not in lost else next(spare) for r in old]
                    assert len(set(new))==len(us) and all((p,r) not in lost for r in new)
                    for u,r,s in zip(us,old,new):
                        assert (p,r) in lost or r==s
                        calls.append([u,h,p,r,s]);reprice+=rates[s][a]
            assert len(lost)<=g and reprice==price
            obj.update(failed=sorted(lost),calls=calls,nominal=self.nominal)
        return obj

def main():
    output={};errors=[];counter=Counter()
    with (ROOT/"physical_witnesses.jsonl").open("w") as stream:
        for suite in read(ROOT/"preregistered.json")["matrix"]:
            ident=suite["id"];d=read(ROOT/"inputs"/(ident+".json"))
            for method in ["cpp","cbc"]:
                for f in sorted((ROOT/("results_"+method)).glob(ident+"__*.json")):
                    r=read(f);model=r["model"];g=r["g"];key=(method,ident,model,g)
                    if r["status"]!="optimal":continue
                    try:
                        audit=Physical(d,r["plan"],r.get("copies"));single=model=="r2";w=audit.risk(g,single,True)
                        assert w["nominal"]==r["nominal"] and (w["nominal"] if model=="r1" else w["worst"])==r["objective"],(w["nominal"],w["worst"],r["nominal"],r["objective"])
                        stream.write(json.dumps(dict(method=method,id=ident,model=model,g=g,**w),separators=(",",":"))+"\n")
                        counter[method]+=1;measured={k:w[k] for k in ["nominal","worst","total","crash"]}
                        if method=="cpp" and suite["suite"]=="full":
                            if g==0 or (model=="r1" and g==1) or (model=="r2" and g==len(d["masks"])):
                                for q in [0,1,2,3,5]:
                                    for kind in ["single","multi"]:
                                        if g and kind=="multi":continue
                                        measured[f"{kind}_{q}"]=audit.risk(q,kind=="single")
                        output["|".join(map(str,key))]=measured
                    except Exception as e:errors.append(dict(key=key,error=repr(e)))
                    finally:Physical.local.cache_clear()
    write(ROOT/"physical_metrics.json",output)
    return dict(finite_audited=counter,errors=errors,witness_schema=["task","physical_slot","profile","nominal_local_copy","surviving_local_copy"])
if __name__=="__main__":write(ROOT/"physical_audit.json",main())
