"""Record a live /proc sample for solver processes belonging to this study."""
import json, os, sys, time
from pathlib import Path
root=Path(__file__).resolve().parents[1]
records=[]
for d in Path('/proc').iterdir():
    if not d.name.isdigit():continue
    try:
        comm=(d/'comm').read_text().strip()
        if comm not in ('rf_its','h1_engine','cbc'):continue
        cwd=(d/'cwd').resolve(strict=True)
        if cwd!=root and root not in cwd.parents:continue
        args=(d/'cmdline').read_bytes().decode().strip('\x00').split('\x00')
        env=dict(kv.split('=',1) for kv in (d/'environ').read_bytes().decode().strip('\x00').split('\x00') if '=' in kv)
        cores=sorted(os.sched_getaffinity(int(d.name)))
        if not args or not cores:continue
        threads={k:env[k] for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')}
        assert len(cores)==1 and cores[0] in range(16) and set(threads.values())=={'1'},(comm,cores,threads)
        cbc=args[args.index('-threads')+1] if comm=='cbc' else None
        assert comm!='cbc' or cbc=='0', (comm,args)
        records.append(dict(pid=int(d.name),exe=comm,logical_cpu=cores[0],threads=threads,cbc_threads=cbc))
    except (FileNotFoundError,PermissionError,ProcessLookupError):continue
print(json.dumps(dict(time=time.time(),solver_processes=records),indent=1))

