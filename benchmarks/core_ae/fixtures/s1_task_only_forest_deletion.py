"""A polynomial task-only forest modulator using a published 2-approximation.

This implements Becker--Geiger's MGA, not a new feedback vertex set algorithm.
The source is the authors' UAI 1994 paper, printed pp. 64--65, Algorithm MGA
and Theorem 3: https://dang.cs.technion.ac.il/conf_papers/BeckerG94.pdf .

The graph remains simple throughout: no contraction or degree-two suppression
is performed. Every edge removed during an MGA iteration, including subsequent
degree-zero/one peeling, is charged at that iteration's exact rational ratio.
Reverse deletion is essential for the 2-approximation guarantee.

For task weights of total W, assign profiles weight 2W+1. Deleting all tasks is
a weighted FVS of cost W. Thus weighted OPT equals the task-only optimum, and
MGA's final cost is at most twice that optimum and cannot include a profile.
No minimum deletion-set size is claimed. No historical or experiment input is
read, and no scheduler or prepare function is imported.
"""
from __future__ import annotations

from collections import deque
from fractions import Fraction


SOURCE = "https://dang.cs.technion.ac.il/conf_papers/BeckerG94.pdf"


def _ids(values, name):
    values = tuple(values)
    if any(not isinstance(v, int) or isinstance(v, bool) or v < 0 for v in values):
        raise ValueError(f"{name} must contain nonnegative integer IDs")
    if len(set(values)) != len(values):
        raise ValueError(f"{name} must not repeat IDs")
    return tuple(sorted(values))


def _forest(nodes, edges, deleted):
    """Iterative union-find; edge identities remain those of the simple input."""
    parent = {node: node for node in nodes if node not in deleted}
    rank = dict.fromkeys(parent, 0)

    def find(node):
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    for a, b in edges:
        if a in deleted or b in deleted:
            continue
        x, y = find(a), find(b)
        if x == y:
            return False
        if rank[x] < rank[y]:
            x, y = y, x
        parent[y] = x
        if rank[x] == rank[y]:
            rank[x] += 1
    return True


def _weighted_mga(nodes, edges, initial_weights):
    """Published MGA using exact rationals and a transparent polynomial scan."""
    adjacent = {node: set() for node in nodes}
    for a, b in edges:
        adjacent[a].add(b)
        adjacent[b].add(a)
    active = set(nodes)
    weights = {node: Fraction(initial_weights[node]) for node in nodes}
    counters = {"phase1_iterations": 0, "edge_charges": 0,
                "initial_peeled_vertices": 0, "charged_peeled_vertices": 0,
                "reverse_forest_checks": 0, "reverse_removed_vertices": 0}

    def remove(node, charge=None):
        neighbors = tuple(sorted(adjacent[node]))
        for other in neighbors:
            if charge is not None:
                # Charge each removed undirected edge once, at both endpoints.
                weights[node] -= charge
                weights[other] -= charge
                counters["edge_charges"] += 1
            adjacent[other].remove(node)
        adjacent[node].clear()
        active.remove(node)
        return neighbors

    def peel(seeds, charge=None):
        queue = deque(sorted(seeds))
        removed = 0
        while queue:
            node = queue.popleft()
            if node not in active or len(adjacent[node]) > 1:
                continue
            queue.extend(remove(node, charge))
            removed += 1
        return removed

    counters["initial_peeled_vertices"] = peel(nodes)
    chosen = []
    phase1 = []
    while active:
        if any(len(adjacent[node]) < 2 or weights[node] < 0 for node in active):
            raise AssertionError("MGA core degree/remaining-weight invariant failed")
        node = min(active, key=lambda v: (weights[v] / len(adjacent[v]), v))
        degree = len(adjacent[node])
        ratio = weights[node] / degree
        before_edges = counters["edge_charges"]
        remaining_vertices = len(active)
        chosen.append(node)
        touched = remove(node, ratio)
        peeled = peel(touched, ratio)
        counters["charged_peeled_vertices"] += peeled
        counters["phase1_iterations"] += 1
        phase1.append({"chosen": [node[0], node[1]], "degree": degree,
                       "ratio": [ratio.numerator, ratio.denominator],
                       "core_vertices": remaining_vertices,
                       "edges_charged": counters["edge_charges"] - before_edges,
                       "peeled_vertices": peeled})

    selected = set(chosen)
    if not _forest(nodes, edges, selected):
        raise AssertionError("MGA first phase did not construct a feedback set")
    reverse = []
    for node in reversed(chosen):
        candidate = selected - {node}
        redundant = _forest(nodes, edges, candidate)
        counters["reverse_forest_checks"] += 1
        if redundant:
            selected = candidate
            counters["reverse_removed_vertices"] += 1
        reverse.append({"vertex": [node[0], node[1]], "removed_as_redundant": redundant})
    # Earlier selected vertices are still deleted in this reverse order. The
    # peeled vertices cannot lie on a cycle until an earlier selection returns;
    # therefore this full-graph test is equivalent to MGA's test in G_i.
    if not _forest(nodes, edges, selected):
        raise AssertionError("MGA reverse phase lost forest feasibility")
    return selected, {"phase1": phase1, "reverse_deletion": reverse}, counters


def find_task_forest_deletion(task_ids, profile_ids, eligible_edges, *, task_weights=None):
    """Return a valid task-only S with weight(S) <= 2 OPT_task_weight.

    IDs on each side are distinct nonnegative integers; task and profile IDs
    may coincide because the sides are tagged. eligible_edges is the complete
    simple input graph as (task_id, profile_id) pairs, not selected-team edges.
    task_weights, if supplied, is a dict giving every task a positive integer.
    """
    tasks = _ids(task_ids, "task_ids")
    profiles = _ids(profile_ids, "profile_ids")
    task_set, profile_set = set(tasks), set(profiles)
    if task_weights is None:
        task_weights = dict.fromkeys(tasks, 1)
    elif (not isinstance(task_weights, dict) or set(task_weights) != task_set or
          any(not isinstance(t, int) or isinstance(t, bool) for t in task_weights)):
        raise ValueError("task_weights must map exactly the supplied task IDs")
    else:
        task_weights = dict(task_weights)
    if any(not isinstance(w, int) or isinstance(w, bool) or w <= 0
           for w in task_weights.values()):
        raise ValueError("task_weights must be positive integers")
    input_edges = []
    seen = set()
    for edge in eligible_edges:
        if not isinstance(edge, (list, tuple)) or len(edge) != 2:
            raise ValueError("eligible_edges must contain task/profile ID pairs")
        t, p = edge
        if (not isinstance(t, int) or isinstance(t, bool) or t not in task_set or
                not isinstance(p, int) or isinstance(p, bool) or p not in profile_set):
            raise ValueError("eligible edge endpoint is not a supplied task/profile ID")
        if (t, p) in seen:
            raise ValueError("parallel eligible edges are unsupported; graph must be simple")
        seen.add((t, p))
        input_edges.append((t, p))
    input_edges.sort()
    nodes = tuple([("t", t) for t in tasks] + [("q", p) for p in profiles])
    edges = tuple((("t", t), ("q", p)) for t, p in input_edges)
    total_weight = sum(task_weights.values())
    protection_weight = 2 * total_weight + 1
    initial_weights = {("t", t): task_weights[t] for t in tasks}
    initial_weights.update({("q", p): protection_weight for p in profiles})
    selected, trace, counters = _weighted_mga(nodes, edges, initial_weights)
    if any(node[0] != "t" for node in selected):
        raise AssertionError("published 2-approximation violated profile protection")
    deletion_tasks = sorted(node[1] for node in selected)
    cost = sum(task_weights[t] for t in deletion_tasks)
    if cost > 2 * total_weight or not _forest(nodes, edges, selected):
        raise AssertionError("invalid final task-only forest modulator")
    return {"status": "TASK_ONLY_FOREST_MODULATOR_2_APPROX",
            "deletion_tasks": deletion_tasks, "weighted_cost": cost,
            "task_weights": task_weights, "task_weight_sum": total_weight,
            "protection_weight": protection_weight,
            "task_optimum_lower_bound": (cost + 1) // 2,
            "forest_verified": True, "approximation_factor": 2,
            "minimum_modulator_claimed": False,
            "source": {"url": SOURCE, "algorithm": "MGA",
                       "printed_pages": "64-65", "theorem": 3,
                       "published_tool_application_not_new_algorithm": True},
            "trace": trace, "counters": counters}
