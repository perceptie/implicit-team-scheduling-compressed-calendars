"""Capture H3 process, affinity, and dependency metadata; do not touch other workloads."""
import datetime
import hashlib
import json
import os
import platform
import subprocess
from pathlib import Path
import pulp

root=Path.cwd().resolve()
proc=Path("/proc")
excluded=set()
pid=os.getpid()
while pid>0:
    excluded.add(pid)
    status=(proc/str(pid)/"status").read_text()
    pid=int(next(row.split()[1] for row in status.splitlines() if row.startswith("PPid:")))
others=[]
for entry in proc.iterdir():
    if not entry.name.isdecimal() or int(entry.name) in excluded:
        continue
    try:
        if entry.stat().st_uid!=os.getuid():
            continue
        cwd=(entry/"cwd").resolve(strict=True)
        raw=(entry/"cmdline").read_bytes().decode(errors="replace")
        if cwd==root or root in cwd.parents or str(root) in raw:
            others.append(dict(pid=int(entry.name),name=(entry/"comm").read_text().strip()))
    except (OSError,StopIteration):
        continue
cpu=next(iter(os.sched_getaffinity(0)))
top=Path("/sys/devices/system/cpu")/f"cpu{cpu}"/"topology"
cbc=Path(pulp.PULP_CBC_CMD().path)
info=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),host=platform.node(),
          user=os.environ.get("USER"),python=platform.python_version(),kernel=platform.release(),
          pulp=pulp.__version__,cbc=subprocess.run([str(cbc),"-stop"],capture_output=True,text=True).stdout.splitlines()[:3],
          cbc_sha256=hashlib.sha256(cbc.read_bytes()).hexdigest(),
          affinity=sorted(os.sched_getaffinity(0)),socket=(top/"physical_package_id").read_text().strip(),
          core=(top/"core_id").read_text().strip(),siblings=(top/"thread_siblings_list").read_text().strip(),
          native_threads=len(list((proc/str(os.getpid())/"task").iterdir())),workers=1,active_compute_threads=1,
          cbc_parallel_threads=0,env={k:os.environ[k] for k in ["OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS","TMPDIR"]},
          load_average=os.getloadavg(),temporary_files=[p.name for p in (root/"tmp").iterdir()],
          remaining_h3_processes=others,
          code_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.glob("*.py"))},
          phase1_binary_sha256=hashlib.sha256(Path("../../build/rf_its").read_bytes()).hexdigest())
Path("resource_audit.json").write_text(json.dumps(info,indent=2)+"\n")
assert info["affinity"]==[52] and not others and not info["temporary_files"]
print("remaining H3 processes",len(others),"temporary files",len(info["temporary_files"]))

