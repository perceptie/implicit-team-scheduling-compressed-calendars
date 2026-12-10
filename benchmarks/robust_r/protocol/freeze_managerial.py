"""Freeze hypothetical four-zone facility service fleets, tariffs and estimands."""
import hashlib
import json
import random
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPREADS = [("low", 12), ("moderate", 20), ("high", 35), ("steep", 50)]
MATRIX = []


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def mission(rep, family, depth, spread):
    seed = (73600 if family == "m1" else 84600) + rep
    rng = random.Random(seed)
    profile_count = 10 + rep % 3
    zones = [[z + 4 * k for k in range(3) if z + 4 * k < profile_count] for z in range(4)]
    masks = [(1 << (p % 4)) | (1 << (p + 4)) for p in range(profile_count)]
    needs, allowed, base, alpha = [], [], [], []
    # Tasks cover routine zone inspection, equipment-specific service, and one joint service.
    for z, profiles in enumerate(zones):
        primary = profiles[(rep + z) % len(profiles)]
        for j in range(7 + (z < 2)):
            if j == 0:
                need = 1 << z
            elif j == 1 and z == 0:
                need = sum(1 << (p + 4) for p in profiles[:2])
            else:
                p = primary if j <= 4 else rng.choice(profiles)
                need = 1 << (p + 4)
            needs.append(need)
            # Periodic day-only or evening-only service windows generate capacity bottlenecks.
            window = rng.randrange(8)
            allowed.append([window != 7, window > 1])
            common = rng.randint(28, 55)
            base.append([common + rng.randrange(8), common + rng.randrange(8)])
            alpha.append([[rng.randint(1, 9), rng.randint(1, 9)] for _ in masks])
    rates = []
    for p in range(profile_count):
        basic = [10 * rng.randint(1, 3), 10 * rng.randint(1, 3)]
        # The two crews exchange day/evening wear ranks, later reserves retain physical identity.
        rates.append([[basic[a] + (1 - r if a == 1 and r < 2 else r)
                       * (basic[a] * (spread - 10) // 10) for a in range(2)] for r in range(depth)])
    return dict(needs=needs, masks=masks, runs=[[0, 2 + (rep % 3 == 2)], [1, 2 + (rep % 3 != 0)]],
                allowed=allowed, d=base, alpha=alpha, beta=rates, seed=seed,
                design=dict(family=family, replicate=rep, zones=zones, depth=depth, second_to_first_tenths=spread))


def write_case(directory, ident, mission_data, **meta):
    p = directory / (ident + ".json")
    p.write_text(json.dumps(dict(id=ident, **mission_data), sort_keys=True, separators=(",", ":")) + "\n")
    MATRIX.append(dict(id=ident, sha256=digest(p), **meta))


def main():
    directory = ROOT / "managerial_inputs"
    directory.mkdir(exist_ok=False)
    for rep in range(10):
        for depth in [2, 3, 4, 5]:
            ident = f"M1-{rep:02d}-m{depth}"
            write_case(directory, ident, mission(rep, "m1", depth, 20), suite="m1", replicate=rep, depth=depth,
                       budgets=list(range(6)), models=["r2", "multi"])
        for regime, spread in SPREADS:
            ident = f"M2-{rep:02d}-{regime}"
            write_case(directory, ident, mission(rep, "m2", 3, spread), suite="m2", replicate=rep, depth=3,
                       regime=regime, spread=spread/10, budgets=[1, 2, 3, 5], models=["r2"])
    spec = dict(frozen_utc=datetime.now(timezone.utc).isoformat(), generator_sha256=digest(Path(__file__)),
                frozen_core_sha256=digest(ROOT/"src/engine/preregistered.json"),
                cores=list(range(32, 48)), cbc_total_seconds=60, cbc_threads=0, cpp_seconds=120, horizon_guard=200,
                provenance="Synthetic four-zone facility maintenance with routine inspection, specialist service and a two-specialist task. Seeds 73600-73609 and 84600-84609. No field cost calibration.",
                operating_unit="Integer wear/service cost per physical call, no acquisition or standby charge.",
                depth_design="Each replicate has identical jobs, prices, calendars and original copy IDs across depths. M1 uses 2x second/first and equal price steps. Each new unit costs no less per call than existing units in either shift.",
                spread_design="Within replicate the only changed field in the optimization input is beta. In each profile and shift, the second rank costs 1.2,2,3.5,5 times first-rank price, third is an equal additive step above second. First two physical IDs reverse across shifts.",
                m1_denominator="All 10 missions for each survival percentage. Finite plans only for unweighted mission-mean percentages; compare own nominal and worst cost to same-depth Gamma=0 nominal optimum. Also report worst vs own nominal.",
                marginal="For each adjacent depth, compute 100*(old_worst-new_worst)/old_worst on jointly finite same-mission pairs, arithmetic mean. Report newly feasible separately. Elbow is smallest tested depth for which EVERY later increment adds no survivors and mean paired reduction <1%, with at least one joint finite pair at each increment. A fifth copy gives no observation of subsequent returns; do not declare an elbow at five.",
                m2_comparison="R1(1) and R2(P) solved once per replicate/spread, all 3 plans repriced independently against the identical R2 actual budget. Savings = 100*(heuristic_worst-aware_worst)/heuristic_worst. Report paired count, mean, median and range. No infeasible or unresolved plans treated as zero.",
                comparison_timing="Same-core serial C++ and CBC solves for each frozen core cell, fresh processes. Elapsed end-to-end wall time (boot, input, solve, output). Use ratio only for matching finite optimal tuples; median and inclusive quartiles.",
                matrix=MATRIX)
    manifest=ROOT/"preregistered_managerial.json"
    manifest.write_text(json.dumps(spec, indent=2) + "\n")
    (ROOT/"preregistration_managerial.sha256").write_text(digest(manifest) + "  preregistered_managerial.json\n")


if __name__ == "__main__":
    main()
