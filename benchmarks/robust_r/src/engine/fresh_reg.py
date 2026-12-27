"""Re-run all three frozen H3 independent references without writing into H3."""
import json,os,sys
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parent/"h3_gamma_robust"))
from audit import brute
from robust_milp import solve as milp
from robust_rf import Engine
from budget_forest import solve as multi
def main():
    cpu=int(sys.argv[1])
    assert os.sched_getaffinity(0)=={cpu} and cpu in [44,45,46,47]
    out=root/"fresh_regression";out.mkdir(exist_ok=True)
    rows=[r for r in json.loads((root/"preregistered.json").read_text())["matrix"] if r["suite"]=="reg"]
    for i,r in enumerate(rows):
        if 44+i%4!=cpu:continue
        ident=r["id"];d=json.loads((root/"inputs"/(ident+".json")).read_text());entries=[]
        for model in r["models"]:
            values,count=brute(d,max(r["budgets"]),model)
            for g in r["budgets"]:
                cpp=json.loads((root/"results_cpp"/f"{ident}__{model}__{g}.json").read_text())
                dp=multi(d,g) if model=="multi" else Engine(d).solve(g,model)
                c=milp(d,g,model,30);expected=tuple(values[g]);obs=cpp.get("objective"),cpp.get("nominal")
                match=obs==expected==(dp["objective"],dp["nominal"]) and c["status"]==cpp["status"] and c["objective"]==obs[0]
                entries.append(dict(id=ident,model=model,g=g,examined_plans=count,brute=expected,
                                    dp=[dp["objective"],dp["nominal"]],cbc=c["objective"],cbc_status=c["status"],cpp=obs,match=match,core=cpu))
        (out/(ident+".json")).write_text(json.dumps(entries,indent=1)+"\n")
if __name__=="__main__":main()
