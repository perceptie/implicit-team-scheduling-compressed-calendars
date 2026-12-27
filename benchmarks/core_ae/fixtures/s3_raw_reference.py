"""Small original-input exhaustive reference; imports only the standard library.

The optimizer enumerates actual robot subsets and actual integer slots. It has
no normalization, forest messages, flow, or profile-load dynamic program. The
separate structure report uses raw legal menus to check the candidate's domain.
"""
from fractions import Fraction
from itertools import combinations


def ratio(x):
    return None if x is None else {"numerator": x.numerator, "denominator": x.denominator}


def skills(mask):
    return frozenset(k for k in range(mask.bit_length()) if (mask >> k) & 1)


def robot_menus(problem):
    rows = [skills(x) for x in problem["robot_skills"]]
    menus = []
    for raw_need in problem["requirements"]:
        need = skills(raw_need)
        legal = []
        for size in range(1, len(rows) + 1):
            for ids in combinations(range(len(rows)), size):
                if not need <= frozenset().union(*(rows[r] for r in ids)):
                    continue
                # Delete one actual member, then recheck original coverage.
                if all(not need <= frozenset().union(*(rows[q] for q in ids if q != r))
                       for r in ids):
                    legal.append(ids)
        menus.append(legal)
    return menus


def literal_slots(problem, horizon):
    if horizon > 12:
        raise ValueError("literal reference is intentionally limited to H <= 12")
    answer, at = [], 0
    for run in problem["runs"]:
        end = at + run["length"]
        for slot in range(at, min(end, horizon)):
            answer.append((slot, str(run["type"])))
        at = end
        if at >= horizon:
            break
    return answer


def _enumerate(problem, slots, mode):
    menus = robot_menus(problem)
    options = []
    for u, menu in enumerate(menus):
        row = []
        for slot, label in slots:
            if not problem["availability"][u].get(label, False):
                continue
            for ids in menu:
                fee = Fraction(problem["d"][u].get(label, 0))
                fee += sum((Fraction(problem["c"][u][r][label]) for r in ids), Fraction(0))
                row.append((slot, label, ids, fee))
        options.append(row)
    incumbent, best, leaves, branches = None, None, 0, 0
    occupied, chosen = set(), []

    def visit(u, cost, makespan):
        nonlocal incumbent, best, leaves, branches
        if u == len(options):
            leaves += 1
            key = (makespan, cost) if mode == "lexicographic" else (cost,)
            if incumbent is None or key < incumbent:
                incumbent = key
                best = (cost, makespan, list(chosen))
            return
        for slot, label, ids, fee in options[u]:
            branches += 1
            seats = {(r, slot) for r in ids}
            if occupied & seats:
                continue
            occupied.update(seats)
            chosen.append({"task": u, "slot": slot, "type": label, "robots": list(ids)})
            visit(u + 1, cost + fee, max(makespan, slot + 1))
            chosen.pop()
            occupied.difference_update(seats)

    visit(0, Fraction(0), 0)
    return {"status": "OPTIMAL" if best is not None else "INFEASIBLE",
            "decision": best is not None, "cost": None if best is None else ratio(best[0]),
            "makespan": None if best is None else best[1],
            "plan": [] if best is None else best[2],
            "reference_mode": mode, "raw_actual_id_menu_sizes": list(map(len, menus)),
            "enumerated_complete_feasible_schedules": leaves,
            "examined_options": branches, "enumerated_actual_slots": slots}


def solve(problem, horizon, mode="deadline_cost"):
    result = _enumerate(problem, literal_slots(problem, horizon), mode)
    result["slot_reference"] = "literal_actual_slots"
    return result


def one_late_slot(problem, horizon, mode="deadline_cost"):
    """Analytic calendar case, not the candidate's type-representative rule.

    Every task is forbidden in the whole first run and only the last single
    slot is available. Thus the feasible slot set is literally empty or {L}.
    We still exhaust all actual-ID allocations in that one available slot.
    """
    first, second = problem["runs"]
    assert len(problem["runs"]) == 2 and second["length"] == 1
    a, b = str(first["type"]), str(second["type"])
    assert all(not row[a] and row[b] for row in problem["availability"])
    late = first["length"]
    result = _enumerate(problem, [] if horizon <= late else [(late, b)], mode)
    result["slot_reference"] = "analytic_single_late_available_slot"
    result["calendar_argument"] = "all tasks unavailable before L; only slot L remains"
    return result


def forest_after(n, q, edges, removed):
    # Independent degree peeling rather than the candidate's union-find.
    remaining = set(range(n + q)) - set(removed)
    neighbors = {v: set() for v in remaining}
    for u, p in edges:
        if u in remaining:
            neighbors[u].add(n + p)
            neighbors[n + p].add(u)
    queue = [v for v in remaining if len(neighbors[v]) <= 1]
    while queue:
        v = queue.pop()
        if v not in remaining:
            continue
        remaining.remove(v)
        for z in neighbors[v]:
            neighbors[z].remove(v)
            if len(neighbors[z]) <= 1:
                queue.append(z)
    return not remaining


def structure(problem):
    menus = robot_menus(problem)
    profile_rows = sorted(set(problem["robot_skills"]))
    profile_of = [profile_rows.index(x) for x in problem["robot_skills"]]
    teams = [sorted({tuple(sorted({profile_of[r] for r in ids})) for ids in menu}) for menu in menus]
    eligible = [{p for team in row for p in team} for row in teams]
    edges = [(u, p) for u, ps in enumerate(eligible) for p in sorted(ps)]
    widths = []
    for u, requirement in enumerate(problem["requirements"]):
        clauses = {frozenset(p for p in eligible[u] if skill in skills(profile_rows[p]))
                   for skill in skills(requirement)}
        forced = set().union(*(x for x in clauses if len(x) == 1))
        residual = {x for x in clauses if x and not x & forced}
        widths.append(sum(not any(y < x for y in residual) for x in residual))
    zero = [u for u, ts in enumerate(teams) if len(ts) == 1]
    n, q = len(menus), len(profile_rows)
    allowed = [list(c) for size in range(len(zero) + 1) for c in combinations(zero, size)
               if forest_after(n, q, edges, c)]
    additive = True
    for p, row in enumerate(profile_rows):
        ids = [r for r, value in enumerate(problem["robot_skills"]) if value == row]
        users = [u for u, ps in enumerate(eligible) if p in ps]
        for a in {str(run["type"]) for run in problem["runs"]}:
            for r in ids:
                differences = {Fraction(problem["c"][u][r][a]) - Fraction(problem["c"][u][ids[0]][a])
                               for u in users}
                if len(differences) > 1:
                    additive = False
    return {"all_coverable": all(menus), "forest": forest_after(n, q, edges, []),
            "profile_skill_rows": profile_rows, "edges": edges, "widths": widths,
            "zero_width_by_unique_profile_team": zero,
            "tau0": len(allowed[0]) if allowed else None,
            "minimum_zero_choice_cut": allowed[0] if allowed else None,
            "all_zero_choice_cuts": allowed, "additive_on_eligible_entries": additive,
            "raw_profile_teams": teams}
