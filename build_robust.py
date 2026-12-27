"""Create a checked working build for new inputs. Never modify the frozen suites.

Use an empty, new destination outside benchmarks. Requires Python 3.10+, make,
a C++20 compiler and Boost.JSON. --cbc also tests the PuLP baseline.
"""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from check_pairs import Suite, require


def replace(path, old, new):
    text = path.read_text(encoding="utf-8")
    require(text.count(old) == 1, f"Review upstream change in {path.name}")
    path.write_text(text.replace(old, new), encoding="utf-8")


def prepare(suite, dest):
    src = dest / "src"
    engine = src / "engine"
    dest.mkdir(parents=True, exist_ok=False)
    (src / "cpp").mkdir(parents=True)
    engine.mkdir()
    for folder, names in [
        ("cpp", ("model.hpp", "cut.hpp", "oracle.hpp", "forest.hpp")),
        ("engine", ("mission.hpp", "epigraph.hpp", "threshold.hpp", "minimax.hpp",
                    "robust_rf.cpp", "wide_headers.py", "Makefile", "baseline.py")),
    ]:
        for name in names:
            (src / folder / name).write_bytes(suite.read(f"src/{folder}/{name}"))
    # Normalize marks the entire instance infeasible if a skill has no provider.
    # The archived positive-budget threshold path overlooked this flag.
    mark = "    if (!gamma)\n        return r1(input, 0);"
    replace(engine / "threshold.hpp", mark,
            '    if (!m.coverable)\n        return result(m, {"INFEASIBLE"}, 0);\n' + mark)
    mark = '            require(int(bars.size()) == m.P, "kbar size");'
    replace(engine / "mission.hpp", mark, mark + """
            for (int p = 0; p < m.P; ++p)
                require(0 <= bars[p] && bars[p] <= int(m.copies[p].size()), "kbar range");""")
    # The explicit-horizon comparator uses integer objective units.
    start = "def solve(data,gamma,kind,limit=30):"
    replace(engine / "baseline.py", start, start + '''
    def integer_fees(x):
        return all(integer_fees(t) for t in x) if isinstance(x, list) else type(x) is int
    if any(not integer_fees(data[key]) for key in ("d", "alpha", "beta")):
        raise ValueError("Scale all fees to common integer units for CBC")
    if any(c.isspace() for c in os.environ.get("TMPDIR", tempfile.gettempdir())):
        raise ValueError("PuLP 3.3.2 requires a TMPDIR without whitespace")
    if "kbar" in data and len(data["kbar"]) != len(data["masks"]):
        raise ValueError("kbar size")''')
    # Use the same profile-specific loss caps as the C++ solver on new data.
    replace(engine / "baseline.py", '        kmax=min(m,gamma if kind!="r2" else min(gamma,1))',
            '''        cap=data["kbar"][p] if "kbar" in data else m
        if type(cap) is not int or not 0<=cap<=m:
            raise ValueError("kbar range")
        kmax=min(cap,gamma,1 if kind=="r2" else m)''')
    replace(engine / "baseline.py", 'dir=os.environ["TMPDIR"]', 'dir=os.environ.get("TMPDIR")')
    # The wide-price executable must be next to the standard one.
    replace(engine / "robust_rf.cpp", 'filesystem::canonical("/proc/self/exe")',
            'filesystem::canonical(filesystem::exists("/proc/self/exe") ? "/proc/self/exe" : argv[0])')
    replace(engine / "Makefile", "$(if $(wildcard ../../cpp/model.hpp),../../cpp,../../cpp)", "../cpp")
    return engine


def check_inputs(suite):
    inspected = 0
    for path in sorted(suite.digest):
        if path.startswith(("src/engine/inputs/", "managerial_inputs/")) and path.endswith(".json"):
            x = json.loads(suite.read(path))
            cover = 0
            for mask in x["masks"]:
                cover |= mask
            require(all(not (r & ~cover) for r in x["needs"]), path)
            require("kbar" not in x or x["kbar"] == list(map(len, x["beta"])), path)
            inspected += 1
    require(inspected == 150, "Unexpected input inventory")
    print(f"All {inspected} original inputs have skill coverage and default caps.")


def smoke(engine, cbc):
    if cbc:
        sys.path.insert(0, str(engine))
        import baseline
    n = 0
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "fixture.json"
        for need in (1, 2, 3):
            for cap in (0, 1, 2):
                x = dict(needs=[need], masks=[1], allowed=[[True]], runs=[[0, 1]], d=[[1]],
                         alpha=[[[2]]], beta=[[[1], [3]]], kbar=[cap])
                f.write_text(json.dumps(x), encoding="utf-8")
                for mode in ("r1", "r2", "r2-mip", "multi"):
                    for budget in (0, 1, 2):
                        lost = min(budget, cap, 1 if mode.startswith("r2") else 2)
                        feasible = need == 1 and lost < 2
                        objective = 6 if lost and mode != "r1" else 4
                        for exe in ("robust_rf", "robust_rf_wide", "cbc"):
                            if exe == "cbc":
                                if not cbc or mode == "r2-mip":
                                    continue
                                z = baseline.solve(x, budget, mode)
                            else:
                                z = json.loads(subprocess.check_output(
                                    [engine / exe, f, mode, str(budget)], timeout=30))
                            msg = (need, cap, mode, budget, exe, z)
                            require(z["status"] == ("optimal" if feasible else "infeasible"), msg)
                            if feasible:
                                require((z["objective"], z["nominal"], z["plan"]) ==
                                        (objective, 4, [[0, [0]]]), msg)
                            n += 1
        x.update(needs=[1], runs=[[0, 10**12]], d=[[str(10**130)]])
        f.write_text(json.dumps(x), encoding="utf-8")
        z = json.loads(subprocess.check_output([engine / "robust_rf", f, "r2", "1"], timeout=30))
        require(z.get("arithmetic") == "multiprecision" and
                Fraction(z["objective"]) == 10**130 + 5, z)
        x = dict(needs=[3], masks=[1, 2], allowed=[[True]], runs=[[0, 1]], d=[[1]],
                 alpha=[[[0], [0]]], beta=[[[1], [10]], [[2], [6]]])
        for pair, bill in [([0, 1], 8), ([1, 0], 13), ([1, 1], 13), ([0, 0], 4)]:
            x["kbar"] = pair
            f.write_text(json.dumps(x), encoding="utf-8")
            for mode in ("r1", "r2", "multi"):
                for exe in ("robust_rf", "robust_rf_wide", "cbc"):
                    if exe == "cbc":
                        if not cbc:
                            continue
                        v = baseline.solve(x, 1, mode)
                    else:
                        v = json.loads(subprocess.check_output(
                            [engine / exe, f, mode, "1"], timeout=30))
                    require(v["status"] == "optimal" and v["nominal"] == 4 and
                            v["objective"] == (4 if mode == "r1" else bill), (pair, mode, v))
                    n += 1
        x["d"] = [["1/2"]]
        f.write_text(json.dumps(x), encoding="utf-8")
        z = json.loads(subprocess.check_output([engine / "robust_rf", f, "r2", "1"], timeout=30))
        require(Fraction(z["objective"]) == Fraction(7, 2), z)
        if cbc:
            for fee in ("1/2", 0.5):
                x["d"] = [[fee]]
                try:
                    baseline.solve(x, 1, "r2")
                except ValueError as err:
                    require("integer units" in str(err), str(err))
                else:
                    raise ValueError("noninteger CBC comparison")
        print(f"{n} skill, capacity and cost checks passed. Wide and rational paths passed.")


def replay(suite, engine):
    """Compare the checked solver to all C++ end states without recording times."""
    counts = {"optimal": 0, "infeasible": 0}
    same = 0
    for file in sorted(suite.digest):
        if not file.startswith(("managerial/results_cpp/", "src/engine/results_cpp/")):
            continue
        row = json.loads(suite.read(file))
        parent = "managerial_inputs/" if file.startswith("managerial/") else "src/engine/inputs/"
        raw = parent + row["id"] + ".json"
        suite.read(raw)
        result = json.loads(subprocess.check_output(
            [engine / "robust_rf", suite.path / raw, row["model"], str(row["g"])], timeout=300))
        require(result["status"] == row["status"], file)
        counts[row["status"]] += 1
        if row["status"] == "optimal":
            for key in ("objective", "nominal"):
                require(Fraction(result[key]) == Fraction(row[key]), f"{file} {key}")
            same += row["plan"] == result["plan"] and row["copies"] == result["copies"]
    require(sum(counts.values()) == 1353, "Incomplete solver outputs")
    print("Checked C++ results", counts, "identical optimal plans with copy IDs", same)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path, help="New working directory outside benchmarks")
    parser.add_argument("--benchmarks", type=Path, default=Path(__file__).resolve().parent / "benchmarks")
    parser.add_argument("--recheck", action="store_true", help="Re-solve all archived C++ cases untimed")
    parser.add_argument("--cbc", action="store_true", help="Also test PuLP/CBC")
    args = parser.parse_args()
    dest = args.dest.resolve()
    root = args.benchmarks.resolve()
    require(not dest.is_relative_to(root), "Use a destination outside benchmarks")
    suite = Suite(root / "robust_r")
    check_inputs(suite)
    engine = prepare(suite, dest)
    subprocess.run(["make", "-j2"], cwd=engine, check=True)
    smoke(engine, args.cbc)
    if args.recheck:
        replay(suite, engine)
    print("Checked executable:", engine / "robust_rf")


if __name__ == "__main__":
    main()
