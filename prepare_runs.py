"""Prepare fresh Linux run directories without modifying the archived suites.

Copy manifest-verified inputs and source files only. No programs are executed,
no previous results are carried into an output directory and no files are removed.
The small reference cases of the failure study remain inputs to its regression gate.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath

from check_pairs import Suite, require

PATCHED = {
    "python/baselines.py", "verify_suite_f.py", "h1/diagnostics/root_lp.py",
    "h1/diagnostics/dual.py", "h1/diagnostics/branch.py", "results/scripts/benchmark.py",
}
COUNTS = {"core_ae": 2199, "bp_eg": 1576, "robust_r": 2229}
EMPTY = ("results", "wall_results", "wall_verified", "wall_recovery",
         "wall_target", "wall_raw_witness", "audits")


def source(group, name):
    path = PurePosixPath(name)
    require(not path.is_absolute() and ".." not in path.parts, "unexpected path")
    code = path.suffix in {".py", ".cpp", ".hpp", ".sh"} or path.name == "Makefile"
    if group == "core_ae":
        if name in PATCHED:
            return "campaign/original/" + name
        if name.startswith("campaign/original/"):
            return None
        if code or name.startswith(("fixtures/", "results/inputs/")) or name == "results/benchmark_manifest.json":
            return name
    if group == "bp_eg":
        if name.startswith(("frozen/", "inputs/")) or (code and len(path.parts) == 1):
            return name
        if name in {"source_manifest.json", "registration.time", "g4_preregistered.json",
                    "g5_preregistered.json", "g5_preregistered.sha256", "r2a_fixtures.json"}:
            return name
    if group == "robust_r":
        if name.startswith(("src/cpp/", "src/h3_gamma_robust/", "src/engine/inputs/", "protocol/")):
            return name
        if path.parent == PurePosixPath("src/engine") and (
                code or path.name in {"preregistered.json", "preregistration.sha256"}):
            return name
    return None


def prepare(base, dest, groups):
    base, dest = base.resolve(), dest.resolve()
    require(not dest.is_relative_to(base), "Use a new directory outside benchmarks")
    dest.mkdir(parents=True, exist_ok=False)
    for group in groups:
        suite = Suite(base / group)
        folder = dest / group
        n = 0
        require(len(suite.digest) == COUNTS[group], "Unexpected inventory: " + group)
        for name in sorted(suite.digest):
            original = source(group, name)
            if original is None:
                continue
            file = folder / name
            data = suite.read(original)
            file.parent.mkdir(parents=True, exist_ok=True)
            with file.open("xb") as f:
                f.write(data)
            n += 1
        if group == "core_ae":
            require(not (folder / "campaign/original").exists() and
                    all((folder / item).is_file() for item in PATCHED), "restore")
            require("--fresh" in (folder / "python/analyze_results.py").read_text(encoding="utf-8"),
                    "wrong collector")
            manifest = json.loads((folder / "results/benchmark_manifest.json").read_bytes())
            require(len(manifest["instances"]) == 895, "core design")
            for item in manifest["instances"]:
                raw = (folder / "results" / item["input_file"]).read_bytes()
                require(hashlib.sha256(raw).hexdigest() == item["input_sha256"], item["id"])
        elif group == "bp_eg":
            for sub in EMPTY:
                (folder / sub).mkdir(exist_ok=False)
            manifest = json.loads((folder / "source_manifest.json").read_bytes())
            for row in manifest["inputs"] + manifest["frozen_sources"]:
                file = folder / (row["path"] if "path" in row else "inputs/" + row["input"])
                require(hashlib.sha256(file.read_bytes()).hexdigest() == row["sha256"], file)
        else:
            require(not (folder / "tmp").exists() and not (folder / "managerial_inputs").exists(),
                    "R runners must create their own directories")
            manifest = json.loads((folder / "src/engine/preregistered.json").read_bytes())
            for name, digest in manifest["h3"].items():
                data = (folder / "src/h3_gamma_robust" / name).read_bytes()
                require(hashlib.sha256(data).hexdigest() == digest, name)
            for row in manifest["matrix"]:
                data = (folder / "src/engine/inputs" / (row["id"] + ".json")).read_bytes()
                require(hashlib.sha256(data).hexdigest() == row["sha256"], row["id"])
        print(f"{n} files prepared in {folder}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path, help="A new working directory outside benchmarks")
    parser.add_argument("--benchmarks", type=Path, default=Path(__file__).resolve().parent/"benchmarks")
    parser.add_argument("--suite", choices=sorted(COUNTS), help="Copy only one suite")
    args = parser.parse_args()
    prepare(args.benchmarks, args.dest, [args.suite] if args.suite else COUNTS)
