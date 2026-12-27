"""Seal a completed remote run after the batch processes have exited."""
import datetime,subprocess
from bench_common import *
def process_scan():
    ignored={os.getpid()};pid=os.getppid()
    while pid>1 and pid not in ignored:
        ignored.add(pid)
        pid=int(next(l.split()[1] for l in Path(f'/proc/{pid}/status').read_text().splitlines() if l.startswith('PPid:')))
    live=[]
    for d in Path('/proc').iterdir():
        if not d.name.isdigit() or int(d.name) in ignored:continue
        try:
            if d.stat().st_uid!=os.getuid():continue
            cwd=(d/'cwd').resolve(strict=True);exe=(d/'exe').resolve(strict=True)
            if cwd==HERE or HERE in cwd.parents or HERE in exe.parents:
                live.append(dict(pid=int(d.name),comm=(d/'comm').read_text().strip()))
        except (OSError,PermissionError,ValueError):continue
    return live
scratch=HERE/'tmp';contents=list(scratch.iterdir())
assert not contents, contents
lingering=process_scan()
save(HERE/'cleanup.json',dict(scope='Owned processes whose cwd or executable is within this dedicated experiment root; excludes inspection process and its parent chain.',lingering_count=len(lingering),processes=lingering,tmp_files=len(contents),utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
assert not lingering,lingering
from summarize import summarize
summarize()
with (HERE/'SHA256SUMS').open('w') as out:
    for p in sorted(HERE.rglob('*')):
        if not p.is_file() or p==HERE/'SHA256SUMS':continue
        digest=hashlib.sha256(p.read_bytes()).hexdigest()
        out.write(f"{digest}  {p.relative_to(HERE)}\n")

