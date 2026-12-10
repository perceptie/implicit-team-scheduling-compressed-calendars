"""Read the current Linux user's /proc entries and verify this benchmark has no remaining processes."""
import datetime,json,os,socket
from pathlib import Path
root=Path(__file__).resolve().parent
excluded=set()
pid=os.getpid()
while pid and pid not in excluded:
    excluded.add(pid)
    try:pid=int(Path(f"/proc/{pid}/stat").read_text().split(") ",1)[1].split()[1])
    except (FileNotFoundError,IndexError):break
matches=[]
for d in Path("/proc").iterdir():
    if not d.name.isdigit() or int(d.name) in excluded:continue
    try:
        if d.stat().st_uid!=os.getuid():continue
        cmd=(d/"cmdline").read_bytes().replace(b"\0",b" ").decode(errors="replace")
        cwd=os.readlink(d/"cwd");exe=os.readlink(d/"exe")
        if str(root) in cmd or cwd==str(root) or cwd.startswith(str(root)+"/") or exe.startswith(str(root)+"/"):
            matches.append(dict(pid=int(d.name),exe=Path(exe).name))
    except (FileNotFoundError,PermissionError,ProcessLookupError):continue
out=dict(time_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),host=socket.gethostname(),uid=os.getuid(),
         directory=str(root),scope="own uid, command line / cwd / executable, excludes inspection process and its ancestors",
         lingering=len(matches),matches=matches)
(root/"cleanup.json").write_text(json.dumps(out,indent=2)+"\n")
print(json.dumps(out));raise SystemExit(bool(matches))
