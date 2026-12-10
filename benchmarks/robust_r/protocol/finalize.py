"""Verify, clean only this run's CBC scratch, inspect processes, then seal the package."""
import hashlib
import json
import os
import socket
from datetime import datetime, timezone
from pathlib import Path

from verify import verify

ROOT=Path(__file__).resolve().parents[1]


def matching_processes():
    excluded=set()
    pid=os.getpid()
    while pid and pid not in excluded:
        excluded.add(pid)
        try:
            pid=int(Path(f"/proc/{pid}/stat").read_text().rsplit(") ",1)[1].split()[1])
        except FileNotFoundError:
            break
    matches=[]
    for d in Path("/proc").iterdir():
        if not d.name.isdigit() or int(d.name) in excluded:
            continue
        try:
            if d.stat().st_uid!=os.getuid():
                continue
            cwd=os.readlink(d/"cwd")
            exe=os.readlink(d/"exe")
            cmd=(d/"cmdline").read_bytes().replace(b"\0",b" ").decode(errors="replace")
            if str(ROOT) in cmd or any(p==str(ROOT) or p.startswith(str(ROOT)+"/") for p in (cwd,exe)):
                matches.append(dict(pid=int(d.name),exe=Path(exe).name))
        except (FileNotFoundError,PermissionError,ProcessLookupError):
            continue
    return matches


def main():
    verification=verify()
    for line in (ROOT/"source_custody.sha256").read_text().splitlines():
        digest,name=line.split("  ",1)
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest,name
    assert not matching_processes()
    tmp=ROOT/"tmp"
    assert tmp.is_dir() and not tmp.is_symlink()
    paths=list(tmp.rglob("*"))
    files=[p for p in paths if p.is_file()]
    assert all(not p.is_symlink() and (p.is_dir() or p.name=="cbc.log" or p.name.endswith("-pulp.mps")) for p in paths)
    removed=[dict(name=str(f.relative_to(tmp)),bytes=f.stat().st_size) for f in sorted(files)]
    for p in files:
        p.unlink()
    for p in sorted((p for p in paths if p.is_dir()),key=lambda p:len(p.parts),reverse=True):
        p.rmdir()
    tmp.rmdir()
    matches=matching_processes()
    assert not matches
    result=dict(utc=datetime.now(timezone.utc).isoformat(),host=socket.gethostname(),uid=os.getuid(),root=str(ROOT),
                scope="Current UID, cwd, executable or command referencing this run, excludes inspector and ancestors.",
                lingering=len(matches),matches=matches,tmp_removed=not tmp.exists(),scratch_files_removed=removed,
                residual_mps=len(list(ROOT.rglob("*.mps"))),source_files_verified=len((ROOT/"source_custody.sha256").read_text().splitlines()),
                verification=verification)
    assert result["residual_mps"]==0
    (ROOT/"cleanup.json").write_text(json.dumps(result,indent=2)+"\n")
    required=["cor_robust_r_report.md","environment.json","audit.json","physical_witnesses.jsonl","managerial_sensitivity.png",
              *[f"suite_r_{s}.csv" for s in ("full","horizon","scale","managerial_m1","managerial_m2")]]
    assert all((ROOT/n).stat().st_size>0 for n in required)
    manifest=ROOT/"SHA256SUMS"
    rows=[]
    for p in sorted(ROOT.rglob("*")):
        if p.is_file() and p!=manifest:
            rows.append(hashlib.sha256(p.read_bytes()).hexdigest()+"  "+p.relative_to(ROOT).as_posix())
    manifest.write_text("\n".join(rows)+"\n")
    print(f"sealed {len(rows)} files, {len(matches)} lingering processes, {result['residual_mps']} residual MPS files")

if __name__=="__main__":
    main()
