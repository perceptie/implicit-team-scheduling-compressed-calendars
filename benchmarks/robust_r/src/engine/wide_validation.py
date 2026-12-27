"""Force the automatic multiprecision dispatch with exact 147-digit denominators and numerators."""
from fractions import Fraction as Q
import json,os,subprocess
from pathlib import Path
root=Path(__file__).resolve().parent
def run(f,mode,budget=None):
    cmd=[str(root/"robust_rf"),str(f),mode]
    if budget is not None:cmd.append(str(budget))
    return json.loads(subprocess.check_output(cmd,timeout=60))
assert len(os.sched_getaffinity(0))==1
folder=root/"diagnostic_fixtures";folder.mkdir(exist_ok=True)
results=[]
scale=10**147+123
for stem in ["short","long"]:
    f=folder/(stem+".json");original=json.loads(f.read_text())
    for label,factor in [("huge",Q(scale)),("tiny",Q(1,scale))]:
        raw=json.loads(f.read_text())
        def convert(v):return [convert(x) for x in v] if isinstance(v,list) else str(Q(v)*factor)
        for key in ["d","alpha","beta"]:raw[key]=convert(raw[key])
        path=folder/(stem+"_"+label+".json");path.write_text(json.dumps(raw)+"\n")
        for mode in ["r1","r2","r2-mip","multi"]:
            small=run(f,mode,1);big=run(path,mode,1)
            ok=all(Q(big[k])==Q(small[k])*factor for k in ["objective","nominal"])
            # Multiplying every price by the same small fraction can cancel in scaling.
            results.append(dict(fixture=path.name,mode=mode,arithmetic=big.get("arithmetic","128-bit"),match=ok))
# A small price beside an unscaled one produces a genuinely large common integer scale.
local=json.loads((root/"local_fixtures"/"rational.json").read_text())
for label in ["tiny","huge"]:
    coef=Q(1,scale) if label=="tiny" else Q(scale)
    f=folder/("wide_local_"+label+".json");d=json.loads(json.dumps(local))
    d["theta"]=str(Q(d["theta"])*coef)
    d["rates"]=[[str(Q(x)*coef) for x in row] for row in d["rates"]]
    for row in d["rows"]:
        for e in row:
            for j in range(2,len(e)):e[j]=str(Q(e[j])*coef)
    # Seed an unreachable (zero-length) bucket with an unrelated unit price.
    for row in d["rates"]:row.append("1")
    d["lengths"].append(0);d["fixed"].append(0);f.write_text(json.dumps(d)+"\n")
    for mode in ["local-dp","local-mip"]:
        small=run(root/"local_fixtures"/"rational.json",mode);big=run(f,mode)
        ok=all(Q(big[k])==Q(small[k])*coef for k in ["objective","nominal"])
        results.append(dict(fixture=f.name,mode=mode,arithmetic=big.get("arithmetic","128-bit"),match=ok))
(root/"wide_validation.json").write_text(json.dumps(results,indent=1)+"\n")
assert all(r["match"] for r in results)
