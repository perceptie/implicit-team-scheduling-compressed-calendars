"""Compare the initial and final executable timings with the same frozen CBC results."""
from pathlib import Path
from statistics import median
import csv,json
root=Path(__file__).resolve().parent
rows=[]
for p in sorted((root/"results_cpp_initial").glob("*.json")):
    a=json.loads(p.read_text());b=json.loads((root/"results_cpp"/p.name).read_text())
    rows.append(dict(id=a["id"],model=a["model"],g=a["g"],core=a["core"],initial_sec=a["sec"],final_sec=b["sec"]))
with (root/"timing_sensitivity.csv").open("w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
result={}
for m in ["r1","r2","multi"]:
    data=[]
    for r in rows:
        if r["model"]!=m or not r["id"].startswith("RF-") or r["g"] not in [0,1,2,3,5]:continue
        c=json.loads((root/"results_cbc"/f"{r['id']}__{m}__{r['g']}.json").read_text())
        if c["status"]=="optimal":data.append([c["sec"]/r[key] for key in ["initial_sec","final_sec"]])
    result[m]=dict(n=len(data),initial=median(v[0] for v in data),final=median(v[1] for v in data))
(root/"timing_sensitivity.json").write_text(json.dumps(result,indent=2)+"\n")
