"""English summary helpers for paired statistical tests."""


def num(v):
    return "--" if v is None else str(v)


def ci(t, key):
    return "--" if t[key] is None else "[" + ", ".join(map(str, t[key])) + "]"


def family_table(tests):
    lines = [
        "| Condition | First / Baseline | Metric | Usable / Design | Units | Median Diff | Paired 95% CI | Raw p | Holm p |",
        "|---|---|---|---:|---:|---:|---|---:|---:|",
    ]
    for t in tests:
        lines.append(
            f"| {t['group']} | {t['first']} / {t['second']} | {t['metric']} | "
            f"{t['usable_pairs']}/{t['design_pairs']} | {t['paired_units']} | "
            f"{num(t['median_difference'])} | {ci(t, 'difference_ci95')} | "
            f"{num(t['p'])} | {num(t['p_holm'])} |"
        )
    return lines
