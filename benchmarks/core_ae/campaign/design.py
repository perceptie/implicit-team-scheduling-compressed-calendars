"""Run the published core design audit with the fresh manifest and the combined (300-event) summary."""
from pathlib import Path
import sys
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'results/scripts'))
source=root/'results/scripts/audit_publication.py'
code=source.read_text()
for old,new in [('OUT/"benchmark_summary.json"','OUT/"benchmark_summary_v2.json"'),
                ('OUT/"benchmark_manifest.json"','OUT/"fresh_benchmark_manifest.json"'),
                ('summary["incremental"]["optimal_matches"]==250','summary["incremental"]["optimal_matches"]==300')]:
    assert code.count(old)==1
    code=code.replace(old,new)
exec(compile(code,str(source),'exec'),{'__name__':'__main__','__file__':str(source)})

