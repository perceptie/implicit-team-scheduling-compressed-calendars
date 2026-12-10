"""Instrument the verified W1 engine with one completed-neighborhood length accumulator."""
import shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
dst=ROOT/"tmp/w4_counters"
for name in ("cpp","python","fixtures"):
    shutil.copytree(ROOT/name,dst/name,dirs_exist_ok=True)
for name in ("Makefile","verify_suite_f.py"): shutil.copy2(ROOT/name,dst/name)
p=dst/"cpp/heuristics.hpp";code=p.read_text()
for old,new in [
    ("auto save = [&]() {","long long completed_size_sum = 0;\n    auto save = [&]() {"),
    ("++completed;","++completed;\n                    completed_size_sum += free.size();"),
    ('out["neighborhoods_solved"] = completed;', 'out["neighborhoods_solved"] = completed;\n    out["neighborhood_mean"] = completed ? j::value(double(completed_size_sum) / completed) : j::value(nullptr);')]:
    assert code.count(old)==1; code=code.replace(old,new)
p.write_text(code)

