"""Write the COR report from the verified raw results and prespecified aggregates."""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def read(p):
    return json.loads((ROOT/p).read_text())
def fmt(x,digits=2):
    return "—" if x is None else f"{x:.{digits}f}"
def table(head,rows):
    return "\n".join("| "+" | ".join(map(str,row))+" |" for row in [head,["---"]*len(head),*rows])


def main():
    a=read("audit.json")
    e=read("environment.json")
    f=read("freeze_verified_before_solving.json")
    mgr=a["managerial"]
    sizing=mgr["m1_sizing"]
    pricing=mgr["m2_pricing"]
    physical=a["physical"]
    pooled=a["full_pooled_speedup"]
    parts=[
        "# Fleet redundancy and backup wear pricing under persistent failures",
        "A fresh single-host rerun recovered all 300 full-mission C++ and CBC comparisons, including 208 finite optimum pairs and 92 infeasibilities. Across the 208 pairs, the median ratio of CBC to C++ end-to-end time was **"+fmt(pooled["median"])+"×**.",
        "On ten synthetic facility-service missions, increasing from two to three units per profile raised survival from **30% to 100%** at every positive tested budget under the one-loss-per-profile model. With concentrated losses, full survival required **four units at Γ=2 and five at Γ=3**. At Γ=4 only three missions survived with five units, and at Γ=5 none did.",
        "On a separate ten-mission cohort, the largest mean gain over a uniform reserve was **2.747%**, at a 5× backup wear rate and Γ=5. Against all-fail pricing, the largest mean gain was **1.425%**, at the same wear spread and Γ=1. These are reductions in the worst operating cost of a physically executable plan at the stated budget.",
        "![Fleet survival across redundancy depths and mean savings against both procurement policies](managerial_sensitivity.png)",
        "Figure 1. Panels A and B show the share of ten missions with a feasible plan. Panels C and D show arithmetic means of ten paired budget-specific savings. Each curve reuses the same ten missions across wear spreads.",
        "## Benchmark evidence",
        "The production sources and frozen Phase-1 headers were compiled in a fresh directory on "+e["host"]+" as account "+e["account"]+". Both binaries were built with GCC 13.3.0, C++20, -O3 and Boost.JSON. The host used an Intel Xeon Platinum 8280L, Python "+e["python_version"]+", PuLP "+e["pulp"]+", NumPy "+e["numpy"]+" and CBC 2.10.3. Each solve ran on one of logical CPUs 32–47, with at most 16 solves active. CBC used threads=0, and the OMP, OpenBLAS and MKL thread settings were one. [Environment and binary hashes](environment.json)",
        "Before the first solve, the host verified all 70 core inputs and all 80 managerial variants against their manifests at "+f["utc"]+". The original core manifest retains its historical resource settings. The dated rerun protocol applies the new 16-core pool, a 60-second end-to-end CBC budget and the original 120-second C++ limit. The H3 regression oracle retained its original 30-second limit. [Core manifest](src/engine/preregistered.json) · [Frozen managerial design](preregistered_managerial.json) · [Pre-solve receipt](freeze_verified_before_solving.json)",
        "The fresh H3 brute-force, reference dynamic programming and CBC computations agreed with production C++ in 105/105 model cells. All 90 original and four additional local oracle comparisons passed on both transition implementations. Independent enumeration recovered all 35 multi-copy Pareto frontiers. The four end-to-end rational probes and all 20 wide-arithmetic checks passed. [Regression gate](regression_gate.json)",
        "### Full missions",
        "Each of 20 missions used Γ ∈ {0, 1, 2, 3, 5} under all three models. A match requires the same certified status and, for a finite optimum, the same primary and tie-breaking nominal objective. R1 minimizes nominal cost subject to spare capacity for concentrated failures. R2 minimizes worst cost with at most one loss per profile. MULTI permits several losses in the same profile.",
    ]
    rows=[]
    for m in ["r1","r2","multi"]:
        x=a["metrics"]["full_"+m]
        s=x["paired_speedup"]
        rows.append([m.upper(),x["cpp"]["optimal"],x["cpp"]["infeasible"],x["match"],fmt(s["median"])+"×",
                     f"{s['q1']:.2f}–{s['q3']:.2f}×"])
    parts.append(table(["Model","Finite pairs","Infeasible pairs","Exact matches","Median CBC/C++","Q1–Q3"],rows))
    parts.extend([
        f"The pooled quartiles were {pooled['q1']:.2f}× and {pooled['q3']:.2f}×. Each matched pair was run serially on the same logical CPU. The clock includes process startup, JSON parsing, model construction, solving and output, including Python and PuLP startup for CBC. Each timing is one observation on a shared host. [Full paired results](suite_r_full.csv)",
        "### Horizon and scale",
        "All 100 horizon C++ solves were optimal. Each of the 20 replicate–budget–model groups preserved the exact objective, nominal cost and audited worst cost across H ∈ {16, 64, 1,000, 1,000,000, 10¹²}. CBC matched 39 of the 40 eligible solves and reached the 60-second limit on RH-3-64, R2, Γ=3. The other 60 CBC entries carry the preregistered H>200 guard. [Horizon results](suite_r_horizon.csv)",
        "Across the 108 scale cells, C++ returned 90 finite optima and 18 infeasibilities. CBC matched 89 finite optima and all 18 infeasibilities. It reached the 60-second limit on RS-200-2-3, R2, Γ=5. Both watchdog timeouts retain their measured elapsed times and contribute no speed ratio. [Scale results](suite_r_scale.csv)",
        "## M1. How much redundancy restores service?",
        "Each seeded mission has 30 service tasks across four facility zones, 10–12 skill profiles and two shifts. Routine inspections can use alternative profiles, specialist tasks require a particular capability, and one task needs two specialists. Crews have shift-dependent service windows and wear rates. The two least costly physical units switch order across shifts. Every depth shares its mission, calendar and original copy prices. Added units incur wear only when used.",
        "The cells below give **survival percentage / mean nominal premium / mean worst-cost increase**, all in percent. Survival uses all ten missions. Each cost change uses the same mission’s optimum at Γ=0 and the same depth as denominator, then averages the individual percentages among feasible missions. A dash marks an empty cost comparison.",
    ])
    rows=[]
    for m in ["r2","multi"]:
        for g in range(6):
            ds=sizing[f"{m}_{g}"]["depths"]
            vals=[]
            for d in range(2,6):
                v=ds[str(d)]
                vals.append(f"{v['survival_pct']:.0f} / {fmt(v['nominal_premium_pct']['mean'])} / {fmt(v['worst_increase_pct']['mean'])}")
            rows.append([m.upper(),g,*vals])
    parts.append(table(["Model","Γ","2 copies","3 copies","4 copies","5 copies"],rows))
    parts.extend(["For example, at Γ=3 with three copies, R2 restored service in all ten missions, with mean nominal premium 0.11% and worst-cost increase 9.84%. Under concentrated losses, all ten missions became feasible at five copies. Their means were 0.22% and 17.69%, respectively. [Mission-level costs and scenario counts](suite_r_managerial_m1.csv)",
                  "### Marginal value of the third, fourth and fifth unit",
                  "Each increment adds one physical unit to **every** profile. Entries give the mean percentage reduction in worst cost on jointly feasible pairs, the number of such pairs in parentheses, and the number of newly feasible missions after +. The operating-cost savings denominator is the previous depth’s worst cost. A newly feasible mission contributes only to the survival count for that increment."])
    rows=[]
    for m in ["r2","multi"]:
        for g in range(6):
            c=sizing[f"{m}_{g}"]
            vals=[]
            for d in [3,4,5]:
                v=c["depths"][str(d)]
                q=v["marginal_reduction_pct"]
                vals.append(f"{fmt(q['mean'],3)} ({q['n']}) +{v['newly_feasible']}")
            rows.append([m.upper(),g,*vals,c["elbow"] if c["elbow"] else "Undetermined"])
    parts.append(table(["Model","Γ","2 → 3","3 → 4","4 → 5","Elbow depth"],rows))
    parts.extend([
        "The preregistered elbow is the smallest observed depth after which every later observed addition saves less than 1% on average, adds no feasible missions and has at least one finite matched pair. R2 reaches that threshold at three copies for Γ=1–5. A fourth copy then saves 0.074–0.081% on average, and a fifth saves zero. Under concentrated losses, the elbow moves to four at Γ=2. At Γ≥3, the observed grid cannot establish a plateau. At Γ=5, the allowed failure set can remove all five units of any committed profile.",
        "Acquisition and standby charges were outside the objective. For an investment comparison over one mission, the raw-cost reduction on a jointly feasible pair is the highest incremental charge for the fleet-wide depth increase that these operating savings alone cover. The CSV contains that cost difference for each pair. Assigning a monetary value to newly restored service requires a separate missed-service cost. [Paired increments](suite_r_managerial_m1.csv)",
        "## M2. When does pricing the actual failure budget pay?",
        "A second set of ten missions has three units per profile and the same four-zone, two-shift service design. Only wear prices change within each mission’s sweep. If the first-rank wear price is b and the spread is s, the three rank prices in each shift are b, sb and (2s−1)b. The first two physical units exchange ranks across shifts. R1(1) reserves one unit everywhere and minimizes nominal cost. R2(|P|) optimizes against one possible loss in every profile. Each of these policies was solved once per mission and spread, then repriced under the same actual one-loss-per-profile failure budget as the budget-aware R2 plan.",
        "Each row contains ten matched missions. Savings are 100 × (heuristic worst cost − budget-aware worst cost) / heuristic worst cost. The table gives **mean / median [minimum, maximum]** in percent.",
    ])
    rows=[]
    for spread in [1.2,2,3.5,5]:
        for g in [1,2,3,5]:
            x=pricing[f"{spread:g}_{g}"]
            def summary(s):
                return f"{s['mean']:.3f} / {s['median']:.3f} [{s['min']:.3f}, {s['max']:.3f}]"
            rows.append([f"{spread:g}×",g,summary(x["naive"]),summary(x["allfail"])])
    parts.append(table(["Wear spread","Γ","Savings over uniform reserve (%)","Savings over all-fail pricing (%)"],rows))
    parts.extend([
        "Across four budgets at 1.2× wear, mean savings were 0.017% over uniform reserve and 0.041% over all-fail pricing. At 5× wear the corresponding means rose to 1.336% and 1.056%. With steep wear and Γ=5, uniform reserve left the largest mean conditional saving, with a 1.874% median and an 8.610% maximum. With the same spread and Γ=1, all-fail pricing left a 1.425% mean saving across missions. Wear spread and the credible concentration of failures therefore change which simplified planning policy leaves the larger operating-cost gap. [All 160 matched policy comparisons](suite_r_managerial_m2.csv)",
        "These are exact model comparisons on two prespecified cohorts of synthetic service missions. The reported percentages describe these ten-mission cohorts. Field failure frequencies, acquisition prices and penalty costs would be additional inputs to a deployment decision.",
        "## Physical replacement evidence",
        f"The release auditor independently checked skill coverage, inclusion minimality, calendar eligibility, physical capacity and persistent failure sets. It enumerated local failed-copy subsets, combined them across profiles under the budget and priced surviving-copy replacements in each occupied slot. It audited **{physical['returned_plans']:,}** finite returned plans across all backends, including regression and auxiliary policies. It also repriced **{physical['additional_policy_revaluations']}** heuristic plans at their actual budgets. A separate replay reconstructed nominal and replacement costs from all **{physical['witnesses']:,}** serialized slot-by-slot records with zero missing plans and zero replay errors. Each witness identifies the failed physical units and each call’s task, slot, profile, nominal local copy and surviving local copy. [Physical witnesses](physical_witnesses.jsonl) · [Coverage by suite and backend](physical_coverage.json)",
        "All five CSVs, raw solver JSON, frozen inputs, reference code, compiler log and Linux executables accompany the report. The standalone verification script checks raw cell identities, outcomes, matched cores, treatment isolation, input hashes and witness coverage. The checksum manifest covers every delivered file other than itself. [Machine-readable audit](audit.json) · [Verification script](protocol/verify.py) · [Remote cleanup](cleanup.json) · [SHA-256 manifest](SHA256SUMS)",
    ])
    (ROOT/"cor_robust_r_report.md").write_text("\n\n".join(parts)+"\n")

if __name__=="__main__":
    main()
