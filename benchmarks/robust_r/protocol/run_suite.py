"""Pinned, fresh Suite R run with a gate on all independently evaluated regressions."""
import hashlib
import json
import os
import platform
import queue
import signal
import socket
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "src/engine"
H3 = ROOT / "src/h3_gamma_robust"
CORES = list(range(32, 48))
PY = sys.executable


def read(p):
    return json.loads(p.read_text())


def save(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".new")
    tmp.write_text(json.dumps(data, separators=(",", ":")) + "\n")
    tmp.replace(p)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def utc():
    return datetime.now(timezone.utc).isoformat()


def backend_child(path, model, budget):
    from importlib.util import spec_from_file_location, module_from_spec
    spec = spec_from_file_location("physical_milp", ENGINE/"baseline.py")
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert len(os.sched_getaffinity(0)) == 1
    print(json.dumps(mod.solve(read(path), budget, model, limit=60)))


def run_case(index, core, case):
    backend, row, model, g, path = case
    outdir = ENGINE if row["suite"] in {"reg", "full", "horizon", "scale"} else ROOT/"managerial"
    target = outdir/("results_" + backend)/f"{row['id']}__{model}__{g}.json"
    assert not target.exists(), target
    result = dict(id=row["id"], suite=row["suite"], model=model, g=g, core=core, started_utc=utc())
    if backend == "cbc" and not row["cbc"]:
        result.update(status="horizon_guard", sec=None)
    else:
        cmd = ([PY, __file__, "cbc", str(path), model, str(g)] if backend == "cbc" else
               [str(ENGINE/"robust_rf"), str(path), model, str(g)])
        watchdog = 60 if backend == "cbc" else 120
        start = time.monotonic()
        proc = subprocess.Popen(["taskset", "-c", str(core), *cmd], start_new_session=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            stdout, stderr = proc.communicate(timeout=watchdog)
            if proc.returncode:
                result.update(status="error", error=stderr[-1200:], returncode=proc.returncode)
            else:
                result.update(json.loads(stdout))
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
            result.update(status="limit", limit_source="end_to_end_watchdog")
        result["sec"] = time.monotonic() - start
    save(target, result)


def run_groups(groups):
    pending = queue.Queue()
    for ix, group in enumerate(groups):
        pending.put((ix, group))
    def worker(core):
        os.sched_setaffinity(0, {core})
        while True:
            try:
                ix, group = pending.get_nowait()
            except queue.Empty:
                return
            for c in group:
                run_case(ix, core, c)
    with ThreadPoolExecutor(max_workers=16) as pool:
        list(pool.map(worker, CORES))


def source_check(core, script, *args):
    subprocess.run(["taskset", "-c", str(core), PY, str(ENGINE/script), *map(str, args)], check=True, cwd=ENGINE)


def regress(rows):
    groups = []
    for row in rows:
        if row["suite"] == "reg":
            path = ENGINE/"inputs"/(row["id"]+".json")
            for m in row["models"]:
                for g in row["budgets"]:
                    groups.append([("cpp", row, m, g, path)])
    run_groups(groups)
    calls = [(44+i, "fresh_reg.py", 44+i) for i in range(4)]
    calls += [(32, "regression.py", "local"), (33, "regression.py", "regression"), (34, "diagnostics.py")]
    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        list(pool.map(lambda args: source_check(*args), calls))
    source_check(32, "wide_validation.py")
    fresh = [r for p in (ENGINE/"fresh_regression").glob("*.json") for r in read(p)]
    diag = read(ENGINE/"diagnostics.json")
    local = read(ENGINE/"local_regression.json")
    checks = {"fresh_h3": [r["match"] for r in fresh], "frozen_h3": [r["match"] for r in read(ENGINE/"regression.json")],
              "local": [r["local-dp_match"] and r["local-mip_match"] for r in local],
              "pareto": [r["match"] for r in diag["pareto"]], "rational": [r["match"] for r in diag["rational"]],
              "wide": [r["match"] for r in read(ENGINE/"wide_validation.json")]}
    expected = dict(fresh_h3=105, frozen_h3=105, local=94, pareto=35, rational=4, wide=20)
    summary = {k: {"passed": sum(v), "count": len(v)} for k,v in checks.items()}
    save(ROOT/"regression_gate.json", summary)
    assert all(len(v) == sum(v) == expected[k] for k,v in checks.items()), summary
    print(utc(), "regression_gate", summary, flush=True)


def environment():
    import numpy
    import pulp
    cbc = Path(pulp.PULP_CBC_CMD().path).resolve()
    def cmd(*args):
        return subprocess.check_output(args, text=True).strip()
    return dict(start_utc=utc(), host=socket.gethostname(), account=cmd("id","-un"), kernel=platform.release(),
                cpu_model=next(s.split(":",1)[1].strip() for s in Path("/proc/cpuinfo").read_text().splitlines() if s.startswith("model name")),
                compiler=cmd("g++","--version").splitlines()[0], flags=["-O3","-std=c++20","-lboost_json"],
                boost_json=cmd("dpkg-query","-W","-f=${Version}","libboost-json1.83.0"), python=PY,
                python_version=platform.python_version(), numpy=numpy.__version__, pulp=pulp.__version__, cbc=str(cbc),
                cbc_version=cmd(str(cbc),"-version","-quit").splitlines()[:4], cbc_sha256=sha(cbc),
                solver_affinities=CORES, thread_env={k:os.environ[k] for k in ["OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS"]},
                cbc_threads=0, cbc_total_seconds=60, cpp_seconds=120, h3_reference_cbc_seconds=30, horizon_guard=200,
                cpu_siblings={c:Path(f"/sys/devices/system/cpu/cpu{c}/topology/thread_siblings_list").read_text().strip() for c in CORES},
                preflight_load=os.getloadavg(), robust_rf_sha256=sha(ENGINE/"robust_rf"), robust_rf_wide_sha256=sha(ENGINE/"robust_rf_wide"),
                headers={p.name:sha(p) for p in (ROOT/"src/cpp").glob("*.hpp")}, runner_sha256=sha(Path(__file__)),
                engine_sources={p.name:sha(p) for p in [*ENGINE.glob("*.hpp"), *ENGINE.glob("*.cpp"), ENGINE/"Makefile"]})


def main():
    assert set(CORES) == os.sched_getaffinity(0)
    assert all(os.environ[k] == "1" for k in ["OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS"])
    assert Path(os.environ["TMPDIR"]) == ROOT/"tmp"
    (ROOT/"tmp").mkdir(exist_ok=False)
    core = read(ENGINE/"preregistered.json")
    manager = read(ROOT/"preregistered_managerial.json")
    assert sha(ENGINE/"preregistered.json") == manager["frozen_core_sha256"] == (ENGINE/"preregistration.sha256").read_text().split()[0]
    assert sha(ROOT/"preregistered_managerial.json") == (ROOT/"preregistration_managerial.sha256").read_text().split()[0]
    assert sha(ROOT/"protocol/freeze_managerial.py") == manager["generator_sha256"]
    assert all(sha(H3/file) == value for file,value in core["h3"].items())
    for rows, directory in [(core["matrix"], ENGINE/"inputs"), (manager["matrix"], ROOT/"managerial_inputs")]:
        for row in rows:
            assert sha(directory/(row["id"]+".json")) == row["sha256"]
    save(ROOT/"environment.json", environment())
    save(ROOT/"freeze_verified_before_solving.json", dict(utc=utc(), core_sha256=sha(ENGINE/"preregistered.json"),
         managerial_sha256=sha(ROOT/"preregistered_managerial.json"), core_inputs=len(core["matrix"]), managerial_inputs=len(manager["matrix"])))
    regress(core["matrix"])
    groups = []
    for row in core["matrix"]:
        if row["suite"] == "reg":
            continue
        path = ENGINE/"inputs"/(row["id"]+".json")
        for g in row["budgets"]:
            for m in row["models"]:
                groups.append([(b, row, m, g, path) for b in ["cpp","cbc"]])
        if row["suite"] == "full":
            groups.append([("cpp",row,"r2",len(read(path)["masks"]),path)])
    for row in manager["matrix"]:
        path = ROOT/"managerial_inputs"/(row["id"]+".json")
        cases = [(m,g) for g in row["budgets"] for m in row["models"]]
        if row["suite"] == "m2":
            cases += [("r1",1), ("r2",len(read(path)["masks"]))]
        for m,g in dict.fromkeys(cases):
            groups.append([("cpp",row,m,g,path)])
    run_groups(groups)
    print(utc(), "completed", len(groups), "groups", flush=True)


if __name__ == "__main__":
    if len(sys.argv)>1 and sys.argv[1]=="cbc":
        backend_child(Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]))
    else:
        main()
