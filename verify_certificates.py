"""Replay published pricing certificates in a disposable directory.

Run with Python 3.10+, PuLP, a C++20 compiler and Boost.JSON.
No solver search, time limits or CPU affinity settings are involved.
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ARCHIVE = Path(__file__).resolve().parent / "benchmarks" / "bp_eg"


def prepare(root):
    # Preserve the archive and exclude unlisted files such as old shared libraries.
    for row in (ARCHIVE / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, name = row.split(maxsplit=1)
        if Path(name).is_absolute() or ".." in Path(name).parts:
            raise ValueError(name)
        data = (ARCHIVE / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Digest mismatch for {name}")
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    # Use the original input registration and hash checks, including cycles-4 etc.
    cmd = "from bench_common import names; import json; print(json.dumps(names()))"
    names = json.loads(subprocess.check_output([sys.executable, "-B", "-c", cmd], cwd=root))
    names += [f"E-{j:04}" for j in range(845, 895)] + ["clique4", "q4", "q8", "q12", "q14"]
    if len(set(names)) != 109 or len(names) != 109:
        raise ValueError("Unexpected case registry")
    return names


def build(root, cases):
    base = [os.environ.get("CXX", "c++"), "-O3", "-std=c++20", "-Ifrozen/cpp"]
    subprocess.run(base + ["-shared", "-fPIC", "frozen/r2/pricing.cpp",
                           "-lboost_json", "-o", "frozen/r2/libvl1.so"], cwd=root, check=True)
    if any(name.startswith("E-") for name in cases):
        subprocess.run(base + ["frozen/h1/h1_engine.cpp", "-lboost_json",
                               "-o", "frozen/h1/h1_engine"], cwd=root, check=True)


def replay(root, name):
    audit = root / "audits" / (name + ".json")
    expected = json.loads(audit.read_bytes())
    audit.unlink()  # Only the disposable copy. Require a newly written report.
    subprocess.run([sys.executable, "-B", "replay.py", name], cwd=root, check=True)
    result = json.loads(audit.read_bytes())
    if result != expected:
        raise ValueError(f"Replay disagrees with the archived audit for {name}")
    rows = [result] if name.startswith("E-") else [v for v in result.values() if isinstance(v, dict)]
    if not rows or not all(r["verified"] for r in rows):
        raise ValueError(f"Incomplete verification for {name}")
    return sum(r["certificates"] for r in rows), sum(r.get("tree_checked", 0) for r in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=1, help="maximum parallel replay processes")
    parser.add_argument("--case", action="append", help="one registered ID, repeatable. Default is all")
    args = parser.parse_args()
    if not __debug__ or os.environ.get("PYTHONOPTIMIZE"):
        parser.error("The original verifier requires Python assertions. Unset PYTHONOPTIMIZE and omit -O.")
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    with tempfile.TemporaryDirectory(prefix="pricing-") as directory:
        root = Path(directory)
        names = prepare(root)
        cases = args.case or names
        if not set(cases) <= set(names) or len(cases) != len(set(cases)):
            parser.error("Use distinct case IDs from the archive")
        cases = sorted(cases, key=lambda n: -sum(p.stat().st_size for p in
                                                (root / "results").glob(n + ".*.json")))
        build(root, cases)
        certificates = nodes = 0
        with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
            pending = {pool.submit(replay, root, n): n for n in cases}
            for i, job in enumerate(concurrent.futures.as_completed(pending), 1):
                c, t = job.result()
                print(f"{i}/{len(cases)} {pending[job]}  certificates={c}  nodes={t}", flush=True)
                certificates += c
                nodes += t
        print(f"Matched {len(cases)} reports, {certificates} certificates and {nodes} tree nodes.")


if __name__ == "__main__":
    main()
