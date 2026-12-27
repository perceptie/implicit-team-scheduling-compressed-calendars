"""Targeted Round 1 runs on immutable archived B1 and D inputs (Linux)."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import signal
import subprocess
import sys
import time

from benchmark import BIN, OUT, ROOT, cached, dumpgz, project, request, run_cbc, run_cpp, verify
import pulp

B_METHOD = "MILP-TI-Comp"
D_EVENT = "copy_active_absorbed"
RAW = {"B1": "raw_b1_compressed", "D": "raw_d_active_absorption"}
THREAD_ENV = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checked(p, h, reply):
    assert reply["status"] == "OPTIMAL", reply.get("status")
    check = verify(p, h, reply)
    assert check["valid"], check
    return check


def equal_cost(*answers):
    return len({Fraction(a["cost"]) for a in answers}) == 1


def b_run(p, archive):
    spec = archive["spec"]
    h, n = spec["H"], spec["n"]
    rf = archive["replies"]["RF-ITS"]
    result, wall = run_cbc(p, spec, B_METHOD)
    check = checked(p, h, result)
    assert result.get("cbc_termination") == "Optimal solution found", result.get("cbc_termination")
    assert rf["status"] == "OPTIMAL" and equal_cost(rf, result)
    # Independent prefix scan and exact dense-index to original-slot map.
    counts, expected, offset = Counter(), [], 0
    for run in p["runs"]:
        a = str(run["type"])
        length = min(run["length"], max(0, h - offset))
        keep = min(length, max(0, n - counts[a]))
        expected.extend([offset + j, a] for j in range(keep))
        counts[a] += length
        offset += run["length"]
    assert expected == [list(pair) for pair in result["representatives"]]
    assert len(expected) == (16 if h == 16 else 34)
    assert {(x["slot"], x["type"]) for x in result["plan"]} <= {tuple(x) for x in expected}
    rfrow = next(row for row in archive["rows"] if row["method"] == "RF-ITS")
    row = project(spec, {}, B_METHOD, result, wall, check)
    row.update(H=h, n=n, replicate=spec["replicate"], representative_slots=len(expected),
               prefix_counts=dict(counts), rf_cost=rf["cost"], rf_solve_ms=rfrow["solve_ms"],
               exact_cost_match=True)
    return dict(row=row, reply=result, verification=check)


def calls_for(plan):
    calls = defaultdict(list)
    occupied = set()
    for entry in plan:
        for robot in entry["robots"]:
            calls[robot].append(entry)
            occupied.add((entry["slot"], robot))
    return calls, occupied


def spares(p, robot, calls, occupied):
    """A single copy of the same profile can replace all specified calls."""
    for other, mask in enumerate(p["robot_skills"]):
        if robot == other or mask != p["robot_skills"][robot] or other in p.get("disabled", ()):
            continue
        for entry in calls:
            u, a = entry["task"], entry["type"]
            if ((entry["slot"], other) in occupied or a in p.get("disabled_types", {}).get(str(other), ())
                    or Fraction(p["c"][u][other][a]) != Fraction(p["c"][u][robot][a])):
                break
        else:
            yield other


def choose_copy(p, plan):
    calls, occupied = calls_for(plan)
    by_usage = sorted(calls, key=lambda r: (-len(calls[r]), r))
    for robot in by_usage:
        spare = next(spares(p, robot, calls[robot], occupied), None)
        if spare is not None:
            return robot, spare, False
    # With one eligible task an identical twin cannot change the attainable
    # teams or relax any binding capacity. Ascending physical ID breaks ties.
    for robot in sorted(calls):
        mask = p["robot_skills"][robot]
        if sum(bool(req & mask) for req in p["requirements"]) == 1:
            spare = len(p["robot_skills"])
            p["robot_skills"].append(mask)
            for fees in p["c"]:
                fees.append(fees[robot].copy())
            return robot, spare, True
    raise ValueError("No structurally isolated active copy for a controlled twin")


def d_run(p, archive):
    spec = archive["spec"]
    base = archive["replies"]["base_full"]
    checked(p, spec["H"], base)
    robot, spare, added = choose_copy(p, base["plan"])
    event = {"kind": "copy_failure", "robot": robot}
    # The existing engine defers the final maintenance when the stream ends.
    # A same-value follow-up requests that maintenance without changing the model.
    a = str(p["runs"][0]["type"])
    followup = {"kind": "task_cost", "task": 0, "type": a, "value": p["d"][0][a]}
    query = request(spec, p, "RF-ITS")
    stream, stream_ms = run_cpp(dict(query, mode="incremental_repair", events=[event, followup]), 72)
    base_check = checked(p, spec["H"], stream)
    assert equal_cost(base, stream)
    pre = stream["plan"]
    calls, occupied = calls_for(pre)
    assert calls[robot] and spare in spares(p, robot, calls[robot], occupied)
    inc, sentinel = stream["repairs"]
    post = dict(p, disabled=[*p.get("disabled", []), robot])
    full, full_wall = run_cpp(request(spec, post, "RF-ITS"), 72)
    checks = {key: checked(post, spec["H"], ans) for key, ans in
              (("incremental", inc), ("full", full), ("followup", sentinel))}
    assert equal_cost(stream, inc, full, sentinel)
    prev = {e["task"]: e for e in pre}
    changes = []
    for e in inc["plan"]:
        old = prev[e["task"]]
        assert old["slot"] == e["slot"]
        gone = set(old["robots"]) - set(e["robots"])
        new = set(e["robots"]) - set(old["robots"])
        if robot in old["robots"]:
            assert gone == {robot} and len(new) == 1
            substitute = next(iter(new))
            assert substitute in spares(p, robot, [old], occupied)
            changes.append({"task": e["task"], "slot": e["slot"], "to": substitute})
        else:
            assert not gone and not new
    k = len(calls[robot])
    assert inc["local_absorption"] is True and inc["nodes_updated"] == inc["tasks_rescheduled"] == 0
    assert len(changes) == inc["assignments_changed"] == k >= 1
    assert len({c["slot"] for c in changes}) == k
    assert inc["repair_ms"] >= 0 and inc["cache_refresh_ms"] >= 0
    row = dict(instance=spec["id"], regime="D_active_abs", event=D_EVENT, replicate=spec["replicate"],
               n=spec["n"], H=spec["H"], seed=spec["seed"], solver_seed=spec["solver_seed"],
               profile_mask=p["robot_skills"][robot], failed_copy=robot, spare_copy=spare,
               twin_added=added, pre_failure_calls=k, substitutions_made=len(changes),
               fast_path_used=inc["local_absorption"], nodes_updated=inc["nodes_updated"],
               tasks_slot_changed=inc["tasks_rescheduled"], repair_ms=inc["repair_ms"],
               cache_refresh_nodes=inc["cache_refresh_nodes"], cache_refresh_ms=inc["cache_refresh_ms"],
               full_engine_solve_ms=full["stats"]["solve_ms"], full_solve_ms=full_wall,
               stream_wall_ms=stream_ms, incremental_cost=inc["cost"], full_cost=full["cost"],
               base_cost=stream["cost"], exact_cost_match=True, incremental_verifier_passed=True,
               full_verifier_passed=True, incremental_status=inc["status"], full_status=full["status"])
    return dict(row=row, base_input=p, failure=event, maintenance_followup=followup,
                stream=stream, full=full, checks=dict(base=base_check, **checks), substitutions=changes)


def execute(iid):
    suite = iid.split("-")[0]
    name = iid + ".json.gz"
    dest = OUT / RAW[suite] / name
    if dest.exists():
        raise FileExistsError(dest)
    inp, raw = (OUT / folder / name for folder in ("inputs", "raw"))
    archive = cached(raw)
    result = (b_run if suite == "B1" else d_run)(cached(inp), archive)
    result.update(spec=archive["spec"], input_path=str(inp.relative_to(OUT)), input_sha256=sha(inp),
                  archive_path=str(raw.relative_to(OUT)), archive_sha256=sha(raw),
                  cpu=sorted(os.sched_getaffinity(0)))
    dumpgz(dest, result)


def thread_sample():
    """Per-thread CPU ticks, state and observed CPU over a one-second interval."""
    samples = {}
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            if proc.stat().st_uid != os.getuid():
                continue
            for thread in (proc / "task").iterdir():
                fields = (thread / "stat").read_text().rsplit(") ", 1)[1].split()
                samples[int(thread.name)] = (int(fields[11]) + int(fields[12]), fields[0], int(fields[36]))
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
    return samples


def sample_account():
    before = thread_sample()
    time.sleep(1)
    after = thread_sample()
    # Count runnable or I/O-active threads and those consuming CPU during
    # the sample. Sleeping service and orchestrator threads are reported apart.
    busy = {tid: value[2] for tid, value in after.items() if value[1] in ("R", "D")
            or value[0] > before.get(tid, (0, None, None))[0]}
    return len(after), len(busy), set(busy.values())


def cores(busy):
    by_physical = defaultdict(list)
    for cpu in sorted(os.sched_getaffinity(0)):
        path = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology")
        key = tuple((path / k).read_text().strip() for k in ("physical_package_id", "core_id"))
        by_physical[key].append(cpu)
    return [min(cpus) for cpus in by_physical.values() if busy.isdisjoint(cpus)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", action="store_true", help="consume complete checkpoints without retiming")
    args = parser.parse_args()
    assert all(os.environ.get(k) == "1" for k in THREAD_ENV)
    nlwp, active, busy = sample_account()
    if active >= 40:
        raise SystemExit(f"Account has {active} active threads; no benchmark started")
    workers = 1 if active >= 38 else 2
    cpus = cores(busy)[:workers]
    assert len(cpus) == workers
    jobs = [f"B1-{i:04d}" for i in range(120, 200)] + [f"D-{i:04d}" for i in range(795, 845)]
    random.Random(911073).shuffle(jobs)
    for folder in RAW.values():
        (OUT / folder).mkdir(exist_ok=True)
    if args.resume:
        jobs = [x for x in jobs if not (OUT / RAW[x.split("-")[0]] / (x + ".json.gz")).exists()]
    else:
        for folder in RAW.values():
            if any((OUT / folder).glob("*.gz")):
                raise FileExistsError(folder)
    start = time.time()
    children = []
    def stop_subtree(pid):
        try:
            os.kill(pid, signal.SIGSTOP)
            for child in Path(f"/proc/{pid}/task/{pid}/children").read_text().split():
                stop_subtree(int(child))
            os.kill(pid, signal.SIGKILL)
        except (ProcessLookupError, FileNotFoundError):
            pass

    def stop_run(signum, frame):
        for child in children:
            stop_subtree(child)
        raise SystemExit("Supplemental workload interrupted at the two-minute budget")

    for i, cpu in enumerate(cpus):
        pid = os.fork()
        if pid == 0:
            os.sched_setaffinity(0, {cpu})
            try:
                for iid in jobs[i::workers]:
                    execute(iid)
            except BaseException:
                import traceback
                traceback.print_exc()
                os._exit(1)
            os._exit(0)
        children.append(pid)
    print(f"active={active}, nlwp={nlwp}, pinned={cpus}, jobs={len(jobs)}", flush=True)
    signal.signal(signal.SIGALRM, stop_run)
    signal.signal(signal.SIGTERM, stop_run)
    signal.alarm(119)
    statuses = [os.waitpid(pid, 0)[1] for pid in children]
    signal.alarm(0)
    if any(statuses):
        raise RuntimeError(f"Worker exit statuses {statuses}")
    cbc = pulp.PULP_CBC_CMD().path
    evidence = dict(host=platform.node(), platform=platform.platform(), started_unix=start,
                    wall_seconds=time.time()-start, processes=children, workers=workers, cpus=cpus,
                    threads=1, env={k:os.environ[k] for k in THREAD_ENV}, nlwp=nlwp, active_threads=active,
                    python=sys.version, python_executable=sys.executable, pulp=pulp.__version__,
                    cbc_version=subprocess.check_output([cbc, "-stop"], text=True).splitlines()[:4],
                    cbc_sha256=sha(Path(cbc)), binary_sha256=sha(BIN), resumed=args.resume, jobs=len(jobs),
                    method_sources={str(f.relative_to(ROOT)):sha(f) for f in
                                    (Path(__file__).resolve(), ROOT/"python/baselines.py",
                                     ROOT/"python/verifier.py", OUT/"scripts/benchmark.py")})
    (OUT/"round1_run_environment.json").write_text(json.dumps(evidence, indent=2)+"\n")
    print(json.dumps(evidence), flush=True)


if __name__ == "__main__":
    main()

