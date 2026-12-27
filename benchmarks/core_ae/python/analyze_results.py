"""Recompute the archived inference and the two round-one supplements without rewriting inputs or primary tables."""
import collections
import csv
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import shutil
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
if ROOT.name=="results": ROOT=ROOT.parent
OUT=ROOT/"results"
sys.path.insert(0,str(OUT/"scripts"))
from benchmark import SUITES
from round1_audit import read_supplement, d_methods
from round1_reports import checksums, publish
from round1_runs import B_METHOD

BS=421733
REPS=10000
STATUS=["OPTIMAL","FEASIBLE","TIME_LIMIT","HORIZON_LIMIT","MENU_OVERFLOW","FIXED_TEAMS_INFEASIBLE","NO_INCUMBENT","INFEASIBLE","MEMORY_LIMIT","ERROR"]
def sha(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        while b:=f.read(2**20):h.update(b)
    return h.hexdigest()

def write(path,data,indent=None):
    with open(path,"w") as f:json.dump(data,f,indent=indent,ensure_ascii=False,allow_nan=False);f.write("\n")

def stats(data):
    if not data:return {"n":0}
    a=np.asarray(data,dtype=float);q1,mid,q3=np.percentile(a,[25,50,75])
    return dict(n=len(a),median=mid,q1=q1,q3=q3,mean=float(a.mean()),sd=float(a.std(ddof=1)) if len(a)>1 else None)

def wilcoxon(d):
    """Conditional two-sided sign-randomization distribution for tied nonzero ranks."""
    v=np.asarray(d,dtype=float);v=v[v!=0]
    if not len(v):return 0.,1.,"all differences zero"
    x=np.abs(v); unique,inv,count=np.unique(x,return_inverse=True,return_counts=True)
    rank=(2*np.cumsum(count)-count+1)[inv]
    W=int(rank[v>0].sum());total=int(rank.sum());small=min(W,total-W)
    if len(v)<=55:
        ways=[0]*(small+1);ways[0]=1
        for z in rank:
            for t in range(small,int(z)-1,-1):ways[t]+=ways[t-int(z)]
        p=min(1.,2*sum(ways)/2**len(v));mode="exact conditional sign permutation with midranks"
    else:
        sigma=math.sqrt(float(rank@rank))/2
        p=math.erfc(max(0.,abs(W-total/2)-1)/(sigma*math.sqrt(2)));mode="tie-adjusted normal, continuity correction"
    return small/2,p,mode

def boot(d,seed):
    if not len(d):return None
    a=np.asarray(d,dtype=float)
    if np.all(a==a[0]):return [float(a[0])]*2
    rng=np.random.default_rng(seed);draw=[]
    for i in range(0,REPS,500):
        draw.append(np.median(a[rng.integers(0,len(a),(min(500,REPS-i),len(a)))],axis=1))
    return np.percentile(np.concatenate(draw),[2.5,97.5]).tolist()

def csv_save(file,rows):
    cols=list(dict.fromkeys(k for r in rows for k in r))
    with open(file,"w",newline="") as f:
        out=csv.DictWriter(f,fieldnames=cols);out.writeheader()
        for r in rows:out.writerow({k:json.dumps(v,separators=(",",":")) if isinstance(v,(dict,list)) else v for k,v in r.items()})

def groups(s,r):
    reg=r["regime"];out=[("suite",reg[0]),("regime",reg)]
    if reg=="B1": cell=f"H={s['H']}"
    elif reg=="B2_cost":cell=f"n={s['n']},tau={r['tau']}"
    elif reg.startswith("B3"):cell=f"level={s['level']}"
    elif reg=="C2_e2e":cell=f"D={s['D']},B={s['B']}"
    elif reg=="C2_micro":cell=f"N={s['N']},U={s['U']},r={s['r']},affine={s['affine']}"
    elif reg=="E": cell=s["scale"]
    elif reg=="D":cell=f"n={s['n']},tau={r['tau']}"
    else:cell=f"n={s['n']}"
    out.append(("cell",reg+"/"+cell))
    if reg=="D":out.append(("event",f"D/{r['event']}/{r['disruption']}"))
    return out

def describe(rows):
    status=collections.Counter(r["status"] for r in rows)
    return dict(attempts=len(rows),statuses={k:status[k] for k in dict.fromkeys([*STATUS,*status])},
                verified_plans=sum(r["verifier_passed"] is True for r in rows),
                verification_failures=sum(r["verifier_passed"] is False for r in rows),
                metrics={k:stats([r[k] for r in rows if r.get(k) is not None]) for k in
                         ("solve_ms","speedup","delta_cost_float","normalized_gap","makespan","cost_float","repair_ms","cache_refresh_ms","speedup_with_cache_refresh","nodes_updated","tasks_slot_changed","tasks_any_changed","central_width","flow_networks","neighborhoods_solved","neighborhood_mean")})

def comparisons(tag,rows):
    reg=rows[0]["regime"]
    if reg[0] in "AB": pairs=[("RF-ITS",k) for k in ["MILP-TI","MILP-TI-Comp","MILP-ET","TF-SS"] if any(r["method"]==k for r in rows)]
    elif reg=="C1":pairs=[("exact_weighted","mga_unweighted"),("exact_weighted","mga_weighted")]
    elif reg.startswith("C2"):pairs=[("adaptive","general_pruned"),("adaptive","general_unpruned")]
    elif reg in ("D", "D_active_abs"):pairs=[("Incremental","Full")]
    else:pairs=[("RF-LNS",k) for k in ("MS-LS","MILP-TI","Auction-CF","Greedy-MRTA")]
    by=collections.defaultdict(dict)
    for r in rows:by[(r["instance"],r["event"])][r["method"]]=r
    result=[]
    for a,b in pairs:
        for metric in (("runtime","cost") if reg!="B2_forest" else ("runtime",)):
            ds=collections.defaultdict(list);ratios=collections.defaultdict(list);n_pair=0;n_design=0
            for (iid,event),z in by.items():
                if a not in z or b not in z:continue
                x,y=z[a],z[b];n_design+=1
                if metric=="runtime":
                    # Compression/menu cutoffs are immediate rejection, not comparable solved runtimes.
                    if x["status"] not in ("OPTIMAL","FEASIBLE") or y["status"] not in ("OPTIMAL","FEASIBLE"):continue
                    v1=x["repair_ms"] if a=="Incremental" else x["solve_ms"]
                    v2=y["engine_solve_ms"] if b=="Full" else y["solve_ms"]
                else:
                    if x["cost"] is None or y["cost"] is None:continue
                    v1=Fraction(x["cost"]);v2=Fraction(y["cost"])
                unit = x["replicate"] if reg == "B1" else iid
                n_pair+=1;ds[unit].append(float(v2-v1))
                if metric=="runtime" and v1>0:ratios[unit].append(v2/v1)
            diffs=[float(np.median(v)) for v in ds.values()]
            ratio=[float(np.median(v)) for v in ratios.values()]
            seed=BS+int(hashlib.sha256(repr((tag,a,b,metric)).encode()).hexdigest()[:8],16)
            w,p,how=wilcoxon(diffs) if diffs else (None,None,"no common observations")
            result.append(dict(group=tag,first=a,second=b,metric=metric,design_pairs=n_design,
                               usable_pairs=n_pair,paired_units=len(diffs),excluded_pairs=n_design-n_pair,
                               zero_differences=sum(x==0 for x in diffs),median_difference=stats(diffs).get("median"),
                               difference_ci95=boot(diffs,seed),median_speedup=stats(ratio).get("median"),
                               speedup_ci95=boot(ratio,seed+1),w=w,p=p,test=how,bootstrap_seed=seed))
            if reg == "B1":
                result[-1]["aggregation"] = "median of eligible paired horizon differences within base-mission replicate"
                result[-1]["replicates"] = {str(k): {"usable_horizons":len(v), "median_difference":float(np.median(v))}
                                            for k,v in ds.items()}
    return result

def read_json(path):
    return json.loads(path.read_text())


def v1_snapshots():
    backups = OUT / "round1_v1"
    backups.mkdir(exist_ok=True)
    for filename, digest in {
        "benchmark_summary.json": "e450403fe368a36768cb9f402890812b7e3589d0d8d7348ddf8875fb82ee92f5",
        "benchmark_summary.md": "b6d3799d1c5a40971aae5cb35d88ec7ce9b3e9375cac00458b915c6a6c448cce",
        "SHA256SUMS": "cb02547195800a761b817db8b6079b8668a05ebae8015d1e84bb25ea3b93d526",
    }.items():
        archived = backups / filename
        if not archived.exists():
            assert sha(OUT/filename) == digest, f"Unrecognized original {filename}"
            shutil.copyfile(OUT/filename, archived)
        assert sha(archived) == digest
    return backups


def holm(tests):
    active = sorted((t for t in tests if t["p"] is not None),key=lambda t:t["p"])
    adj = 0.
    for i,t in enumerate(active):
        adj = min(1., max(adj,(len(active)-i)*t["p"]))
        t["p_holm"] = adj
    for t in tests:
        t.setdefault("p_holm", None)
    # Independently verify every adjusted value using the closed-form expression
    # over distinct thresholds, including all ties at each threshold.
    ps = [t["p"] for t in active]
    for t in active:
        expected = min(1., max(q*sum(p >= q for p in ps) for q in set(ps) if q <= t["p"]))
        assert t["p_holm"] == expected
    return len(active)


def main():
    backups = v1_snapshots()
    v1 = read_json(backups/"benchmark_summary.json")
    old_hashes = {line.split("  ", 1)[1].removeprefix("./"):line.split("  ", 1)[0]
                  for line in (backups/"SHA256SUMS").read_text().splitlines()}
    names = ["benchmark_manifest.json", *(v+".json" for v in SUITES.values())]
    assert all(sha(OUT/name) == old_hashes[name] for name in names)
    manifest = read_json(OUT/"benchmark_manifest.json")
    specs = {s["id"]:s for s in manifest["instances"]}
    source_rows = [r for name in SUITES.values() for r in read_json(OUT/(name+".json"))]
    b_rows, d_events = read_supplement(specs)
    for name, rows in (("suite_b1_compressed", b_rows), ("suite_d_active_absorption", d_events)):
        write(OUT/(name+".json"), rows, 1)
        csv_save(OUT/(name+".csv"), rows)
    # The source RF-ITS row is shared by the literal and compressed comparisons.
    for r in source_rows:
        if r["regime"] == "B1":
            r["replicate"] = specs[r["instance"]]["replicate"]
    for r in b_rows:
        r.update(speedup=r["solve_ms"]/r["rf_solve_ms"], delta_cost_float=0., normalized_gap=0.)
    d_rows = d_methods(d_events)
    group_rows = collections.defaultdict(list)
    for r in [*source_rows, *b_rows, *d_rows]:
        for kind,tag in groups(specs[r["instance"]],r):
            group_rows[kind,tag].append(r)
    desc, tests = {}, []
    for (kind,tag),rows in group_rows.items():
        name = f"{kind}/{tag}"
        desc[name] = {m:describe([r for r in rows if r["method"] == m]) for m in sorted({r["method"] for r in rows})}
        if kind in ("regime","event") or (kind == "cell" and rows[0]["regime"] == "E"):
            tests.extend(comparisons(name, rows))
    family = holm(tests)
    old = {(t["group"], t["first"], t["second"], t["metric"]):t for t in v1["paired_tests"]}
    for t in tests:
        key = tuple(t[k] for k in ("group","first","second","metric"))
        if key in old and t["group"] != "regime/B1":
            for field in ("p","w","paired_units","usable_pairs","median_difference","difference_ci95","speedup_ci95"):
                assert t[field] == old[key][field], (key, field)
        if t["group"] in ("regime/B1", "regime/D_active_abs"):
            units = 10 if t["group"] == "regime/B1" else 50
            assert t["paired_units"] == units
            if t["metric"] == "cost":
                assert t["p"] == 1. and t["zero_differences"] == units
            elif t["w"] == 0. and t["zero_differences"] < units:
                # Under the null the two one-sided extremes each have a single
                # sign assignment, irrespective of ties in absolute magnitude.
                assert t["p"] == 2**(1-(units-t["zero_differences"]))
    assert family == v1["holm_family_size"]+4 and len(tests) == len(old)+4
    for comparison in ("MILP-TI",B_METHOD):
        ts = [t for t in tests if t["group"]=="regime/B1" and t["second"]==comparison]
        assert all(t["usable_pairs"] == (80 if comparison == B_METHOD else 35) for t in ts)
    env = read_json(OUT/"round1_run_environment.json")
    assert env["pulp"] == "3.3.2" and any("2.10.3" in line for line in env["cbc_version"])
    assert env["binary_sha256"] == manifest["files"]["build/rf_its"]
    assert all(sha(ROOT/p) == digest for p,digest in env["method_sources"].items())
    provenance = dict(version=2, primary_manifest_sha256=sha(OUT/names[0]),
                      v1_summary_sha256=sha(backups/"benchmark_summary.json"),
                      primary_tables={f:sha(OUT/f) for f in names[1:]},
                      run_environment=env, bootstrap_resamples=REPS, bootstrap_seed_base=BS,
                      analysis_sources={str(p.relative_to(ROOT)):sha(p) for p in (
                          ROOT/"python/analyze_results.py", OUT/"scripts/analyze_results.py",
                          OUT/"scripts/round1_audit.py", OUT/"scripts/round1_reports.py")},
                      extra_checked_base_and_followup=2*len(d_events),
                      verification_scope="Primary plan counts retained from v1. Added counts include only 80 compressed and 100 post-failure answers. Base and follow-up checks excluded.")
    counts = {k:dict(v) for k,v in v1["suites"].items()}
    for suite,number in (("B",len(b_rows)),("D",len(d_rows))):
        counts[suite]["rows"] += number
        counts[suite]["verified_plans"] += number
    cbc = {k:v+len(b_rows) for k,v in v1["rf_cbc"].items()}
    by_suite = {k:dict(v) for k,v in v1["rf_cbc_by_suite"].items()}
    for k in by_suite["B"]:
        by_suite["B"][k] += len(b_rows)
    original = {k:v1[k] for k in ("suites","verified_plans","verification_failures","rf_cbc","incremental","holm_family_size")}
    summary = dict(suites=counts, verified_plans=sum(v["verified_plans"] for v in counts.values()),
                   verification_failures=v1["verification_failures"], rf_cbc=cbc, rf_cbc_by_suite=by_suite,
                   incremental={k:v+len(d_events) for k,v in v1["incremental"].items()},
                   local_oracle=v1["local_oracle"], statistics=desc, paired_tests=tests, holm_family_size=family,
                   original_archive=original, provenance=provenance,
                   supplemental=dict(b1_pairs=len(b_rows), b1_verified=len(b_rows), active_events=len(d_events),
                                     active_verified_schedules=len(d_rows), twins_added=sum(r["twin_added"] for r in d_events),
                                     active_pre_failure_calls=stats([e["pre_failure_calls"] for e in d_events])))
    publish(summary, v1, backups, b_rows, d_events, OUT, ROOT)
    checksums(OUT, ROOT)
    print(json.dumps(dict(verified=summary["verified_plans"], tests=len(tests), holm_family=family,
                          supplemental=summary["supplemental"])))

if __name__=="__main__":
    if sys.argv[1:]==["--fresh"]:
        sys.path.insert(0,str(ROOT/"campaign"))
        from analyze_fresh import run
        run(sys.modules[__name__])
    else:
        main()

