"""Publish first timings for the final executable after comparing every deterministic solver output."""
import hashlib,json,os
from pathlib import Path
root=Path(__file__).resolve().parent
first=root/"results_cpp";new=root/"results_cpp_release";old=root/"results_cpp_initial"
assert not old.exists()
def get(path):return {f.name:json.loads(f.read_text()) for f in path.glob("*.json")}
a,b=get(first),get(new)
assert len(a)==len(b)==633 and a.keys()==b.keys()
errors=[]
for name in sorted(a):
    previous=dict(a[name]);current=dict(b[name]);previous.pop("sec");current.pop("sec")
    if previous!=current:errors.append(name)
result=dict(rows=len(b),exactly_equal_except_timing=len(b)-len(errors),different=errors,
            official="First run of final 128-bit executable with automatic arbitrary-precision fallback; previous executable and timings superseded.",
            previous_timings_sha256=hashlib.sha256(json.dumps(sorted((k,r["sec"]) for k,r in a.items())).encode()).hexdigest())
(root/"release_comparison.json").write_text(json.dumps(result,indent=1)+"\n")
assert not errors
first.rename(old);new.rename(first)
