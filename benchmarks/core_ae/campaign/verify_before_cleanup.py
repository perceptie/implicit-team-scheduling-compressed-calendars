"""Fingerprint completed scientific outputs before deleting transient CBC files."""
from pathlib import Path
import hashlib,json
root=Path(__file__).resolve().parents[1]
results=root/'results'
h1=root/'h1/diagnostics'
assert (root/'campaign/analysis_finished.txt').exists()
audit=json.loads((h1/'audit.json').read_text())
assert audit['certificate_count']==50 and audit['paired_lns_verified_schedules']==30
assert len(audit['root_lp_pairs'])==25 and audit['root_gap_source'].startswith('diagnostic_180')
paths=set()
for folder in ('inputs','raw','raw_b1_compressed','raw_d_active_absorption'):
    paths.update((results/folder).glob('*.json.gz'))
for cohort in ('root_lp_parallel','root_lp_serial_65','root_lp_diagnostic_180'):
    lp=sorted((root/'campaign'/cohort).glob('lp_E-*.json'))
    assert len(lp)==25
    paths.update(lp)
for pattern in ('a_E-*.json','pd_E-*.json','lp_E-*.json'):
    paths.update(h1.glob(pattern))
for pattern in ('suite_*.csv','suite_*.json','benchmark_summary_v2.*','fresh_benchmark_manifest.json','benchmark_manifest.json','design_audit.json'):
    paths.update(results.glob(pattern))
paths.update(h1/f for f in ('audit.json','suite_e_bounds.csv','paired_lns.csv'))
ledger=root/'campaign/verified_outputs_SHA256SUMS'
ledger.write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(root)}\n' for p in sorted(paths)))
print(len(paths),'verified-output files fingerprinted before scratch removal.')

