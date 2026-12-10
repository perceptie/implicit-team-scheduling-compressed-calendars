"""Replay supplemental schedules against raw inputs and authenticate archived pairs."""
from collections import Counter
from fractions import Fraction
from benchmark import OUT, cached
from round1_runs import D_EVENT, RAW, sha
from verifier import verify


def verify_optimal(problem, horizon, result):
    assert result["status"] == "OPTIMAL"
    check = verify(problem, horizon, result)
    assert check == {"valid": True, "errors": []}, check
    return Fraction(result["cost"])


def audit_b1(problem, old, record):
    h, n = record["spec"]["H"], record["spec"]["n"]
    result, row = record["reply"], record["row"]
    cost = verify_optimal(problem, h, result)
    ref = old["replies"]["RF-ITS"]
    assert verify_optimal(problem, h, ref) == cost == Fraction(row["cost"]) == Fraction(row["rf_cost"])
    assert result["cbc_termination"] == "Optimal solution found" and result["cbc_gap"] == "0"
    counts = Counter()
    reps = []
    start = 0
    for run in problem["runs"]:
        a = str(run["type"])
        stop = min(start+run["length"], h)
        if stop > start:
            reps.extend([j, a] for j in range(start, min(stop, start + max(0, n-counts[a]))))
            counts[a] += stop-start
        start += run["length"]
    assert record["verification"]["valid"] and row["verifier_passed"] and row["exact_cost_match"]
    assert row["prefix_counts"] == dict(counts) and result["representatives"] == reps
    assert len(reps) == row["representative_slots"] == (16 if h == 16 else 34)
    assert all([x["slot"], x["type"]] in reps for x in result["plan"])
    archived = next(x for x in old["rows"] if x["method"] == "RF-ITS")
    assert row["rf_solve_ms"] == archived["solve_ms"]


def audit_d(source, old, record):
    row, base, stream = record["row"], record["base_input"], record["stream"]
    r, spare, h = row["failed_copy"], row["spare_copy"], row["H"]
    expected = dict(source)
    if row["twin_added"]:
        assert spare == len(source["robot_skills"])
        expected["robot_skills"] = [*source["robot_skills"], source["robot_skills"][r]]
        expected["c"] = [[*fees, fees[r]] for fees in source["c"]]
    assert base == expected
    assert record["failure"] == {"kind":"copy_failure", "robot":r}
    assert base["robot_skills"][r] == base["robot_skills"][spare] == row["profile_mask"]
    old_plan = old["replies"]["base_full"]
    base_cost = verify_optimal(source, h, old_plan)
    original_spare = old["replies"]["events"][0]
    assert original_spare["kind"] == "copy_failure"
    assert all(original_spare["robot"] not in call["robots"] for call in old_plan["plan"])
    assert any(r in e["robots"] for e in old_plan["plan"])
    assert base_cost == verify_optimal(base, h, stream) == Fraction(row["base_cost"])
    post = dict(base, disabled=[*base.get("disabled", ()), r])
    inc, tail = stream["repairs"]
    full = record["full"]
    assert verify_optimal(post, h, inc) == verify_optimal(post, h, full) == base_cost
    event = record["maintenance_followup"]
    assert event["kind"] == "task_cost" and event["value"] == base["d"][event["task"]][event["type"]]
    assert verify_optimal(post, h, tail) == base_cost
    assert inc["local_absorption"] is row["fast_path_used"] is True
    assert inc["nodes_updated"] == row["nodes_updated"] == row["tasks_slot_changed"] == inc["tasks_rescheduled"] == 0
    assert row["incremental_verifier_passed"] and row["full_verifier_passed"] and row["exact_cost_match"]
    assert Fraction(row["incremental_cost"]) == Fraction(row["full_cost"]) == base_cost
    assert row["full_engine_solve_ms"] == full["stats"]["solve_ms"]
    for field in ("repair_ms","cache_refresh_ms","cache_refresh_nodes"):
        assert inc[field] == row[field]
    assert inc["cache_refresh_nodes"] > 0 and inc["cache_refresh_ms"] > 0
    before = {e["task"]:e for e in stream["plan"]}
    occupied = {(e["slot"],q) for e in before.values() for q in e["robots"]}
    changes = []
    for e in inc["plan"]:
        u, a = e["task"], e["type"]
        prev = before[u]
        assert prev["slot"] == e["slot"]
        if r not in prev["robots"]:
            assert set(e["robots"]) == set(prev["robots"])
            continue
        old_ids, new_ids = set(prev["robots"]), set(e["robots"])
        assert old_ids - new_ids == {r} and len(new_ids - old_ids) == 1
        q, = new_ids - old_ids
        for candidate in (q, spare):
            assert (e["slot"], candidate) not in occupied
            assert base["robot_skills"][r] == base["robot_skills"][candidate]
            assert Fraction(base["c"][u][candidate][a]) == Fraction(base["c"][u][r][a])
        changes.append({"slot":e["slot"], "task":u, "to":q})
    assert changes == record["substitutions"]
    k = len(changes)
    assert k == len({e["slot"] for e in changes}) == row["pre_failure_calls"] == row["substitutions_made"] == inc["assignments_changed"] > 0


def read_supplement(specs):
    batches = {}
    for suite, indices in (("B1", range(120,200)), ("D", range(795,845))):
        rows, paths = [], []
        folder = OUT / RAW[suite]
        for index in indices:
            iid = f"{suite}-{index:04d}"
            raw = folder / (iid+".json.gz")
            record = cached(raw)
            spec = specs[iid]
            assert record["spec"] == {k:spec[k] for k in record["spec"]}
            for field in ("input", "raw"):
                prefix = "archive" if field == "raw" else field
                assert record[prefix+"_path"] == spec[field+"_file"]
                assert record[prefix+"_sha256"] == spec[field+"_sha256"] == sha(OUT/spec[field+"_file"])
            source, old = (cached(OUT/spec[k+"_file"]) for k in ("input","raw"))
            (audit_b1 if suite == "B1" else audit_d)(source, old, record)
            digest = sha(raw)
            row = dict(record["row"], raw_file=str(raw.relative_to(OUT)), raw_sha256=digest,
                       input_file=spec["input_file"], input_sha256=spec["input_sha256"],
                       archive_file=spec["raw_file"], archive_sha256=spec["raw_sha256"],
                       worker_cpu=record["cpu"][0])
            assert row["replicate"] == spec["replicate"] and row["instance"] == iid and row["H"] == spec["H"]
            rows.append(row)
            paths.append(f"{digest}  {raw.name}")
        assert len(list(folder.glob("*.json.gz"))) == len(rows)
        (folder / "SHA256SUMS").write_text("\n".join(paths)+"\n")
        batches[suite] = rows
    return batches["B1"], batches["D"]


def d_methods(events):
    rows = []
    for e in events:
        inc = dict(e, method="Incremental", status=e["incremental_status"], cost=e["incremental_cost"],
                   solve_ms=e["repair_ms"], verifier_passed=e["incremental_verifier_passed"],
                   speedup=e["full_engine_solve_ms"]/e["repair_ms"],
                   speedup_with_cache_refresh=e["full_engine_solve_ms"]/(e["repair_ms"]+e["cache_refresh_ms"]))
        full = dict(instance=e["instance"], regime="D_active_abs", event=D_EVENT, method="Full",
                    n=e["n"], status=e["full_status"], cost=e["full_cost"], solve_ms=e["full_solve_ms"],
                    engine_solve_ms=e["full_engine_solve_ms"], verifier_passed=e["full_verifier_passed"])
        rows.extend((inc,full))
    return rows

