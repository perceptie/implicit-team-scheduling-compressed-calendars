"""
Editorial Data Figures Builder (Figs. 4, 5, 6, 7).
Format: 468.0 pt = 6.50 in width, Times New Roman (embedded TrueType fonttype=42, min 8.0 pt).
Palette: Classic OR (#1B3457 Navy, #404852 Slate, #BF842F Ochre, #298981 Teal, #A64A59 Crimson).
Reads directly from the archived benchmark outputs in ../benchmarks/ (override via ITS_DATA_ROOT).
"""
import json
import os
from fractions import Fraction
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.colors as mcolors
from matplotlib import font_manager
from matplotlib.gridspec import GridSpec

from pathlib import Path
SCRIPT_DIR = Path(__file__).resolve().parent
DATA_ROOT = os.environ.get("ITS_DATA_ROOT", str(SCRIPT_DIR.parent / "benchmarks"))
OUT_DIR = str(SCRIPT_DIR / "pdf")
os.makedirs(OUT_DIR, exist_ok=True)

# Verify Times New Roman is cleanly resolvable
tnr_path = font_manager.findfont("Times New Roman", fallback_to_default=False)
print("Resolved Times New Roman:", tnr_path)

# P1 Unified Editorial Palette
C_NAVY = "#1B3457"
C_SLATE = "#404852"
C_OCHRE = "#BF842F"
C_TEAL = "#298981"
C_CRIMSON = "#A64A59"
C_INK = "#202124"
C_GRID = "#DADDE0"
C_LIGHT_FILL = "#EDF1F5"

RC_COR = {
    "font.family": "serif",
    "font.serif": ["Times New Roman"],
    "mathtext.fontset": "custom",
    "mathtext.rm": "Times New Roman",
    "mathtext.it": "Times New Roman:italic",
    "mathtext.bf": "Times New Roman:bold",
    "text.usetex": False,
    "font.size": 8.0,
    "axes.titlesize": 9.0,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "axes.labelsize": 8.5,
    "xtick.labelsize": 8.0,
    "ytick.labelsize": 8.0,
    "legend.fontsize": 8.0,
    "legend.frameon": False,
    "axes.linewidth": 0.60,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "xtick.direction": "out",
    "ytick.direction": "out",
    "xtick.top": False,
    "ytick.right": False,
    "xtick.major.size": 2.6,
    "ytick.major.size": 2.6,
    "xtick.major.width": 0.60,
    "ytick.major.width": 0.60,
    "xtick.minor.visible": False,
    "ytick.minor.visible": False,
    "axes.grid": False,
    "axes.axisbelow": True,
    "grid.color": C_GRID,
    "grid.linewidth": 0.35,
    "lines.linewidth": 1.10,
    "lines.markersize": 4.2,
    "lines.markeredgewidth": 0.75,
    "hatch.linewidth": 0.55,
    "errorbar.capsize": 1.6,
    "text.color": C_INK,
    "axes.labelcolor": C_INK,
    "xtick.color": C_INK,
    "ytick.color": C_INK,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "savefig.bbox": None,
    "savefig.pad_inches": 0.0,
    "savefig.transparent": False,
}


def save_fig(fig, stem):
    pdf_path = os.path.join(OUT_DIR, f"{stem}.pdf")
    png_path = os.path.join(OUT_DIR, f"{stem}_preview.png")
    fig.savefig(pdf_path, format="pdf", bbox_inches=None, metadata={"CreationDate": None})
    fig.savefig(png_path, format="png", dpi=300, bbox_inches=None)
    plt.close(fig)
    print(f"Saved {stem}.pdf and {stem}_preview.png")


def parse_exact_num(val):
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if "/" in s:
        return float(Fraction(s))
    return float(s)


# ==============================================================================
# FIG. 4: Core Scalability — Suite A (n=10..80) & Suite B1 (H=16..10^12)
# Option 4A extended cleanly across all 8 true H prefixes (16..10^12) + status strip
# ==============================================================================
def build_fig4():
    df_a = pd.read_csv(f"{DATA_ROOT}/core_ae/suite_a_exact.csv")
    df_b = pd.read_csv(f"{DATA_ROOT}/core_ae/suite_b_scaling.csv")
    df_b1c = pd.read_csv(f"{DATA_ROOT}/core_ae/suite_b1_compressed.csv")
    df_b1 = df_b[df_b["regime"] == "B1"].copy()

    with plt.rc_context(RC_COR):
        fig = plt.figure(figsize=(6.50, 2.86))
        gs = GridSpec(
            2, 2, figure=fig,
            width_ratios=[44, 56], height_ratios=[1.0, 0.23],
            left=0.095, right=0.985, bottom=0.145, top=0.835,
            wspace=0.15, hspace=0.22,
        )
        ax_a = fig.add_subplot(gs[0, 0])
        ax_b = fig.add_subplot(gs[0, 1], sharey=ax_a)
        ax_st = fig.add_subplot(gs[1, 1], sharex=ax_b)
        ax_blank = fig.add_subplot(gs[1, 0])
        ax_blank.axis("off")

        # Styles fixed across manuscript
        styles = {
            "RF-ITS": dict(color=C_NAVY, linestyle="-", marker="o", mfc=C_NAVY, mec=C_NAVY, label="RF-ITS", zorder=5),
            "MILP-TI": dict(color=C_SLATE, linestyle="--", marker="s", mfc="white", mec=C_SLATE, label="MILP-TI", zorder=4),
            "MILP-ET": dict(color=C_OCHRE, linestyle="-.", marker="^", mfc="white", mec=C_OCHRE, label="MILP-ET", zorder=3),
            "MILP-TI-Comp": dict(color=C_TEAL, linestyle=":", marker="D", mfc="white", mec=C_TEAL, label="MILP-TI-Comp", zorder=4),
        }

        # --- Panel (a): Suite A (n = 10, 20, 40, 80) ---
        ns = [10, 20, 40, 80]
        offsets = {"RF-ITS": 0.96, "MILP-TI": 1.00, "MILP-ET": 1.04}
        for meth in ["RF-ITS", "MILP-TI", "MILP-ET"]:
            sub = df_a[df_a["method"] == meth]
            meds, q25, q75 = [], [], []
            for n_val in ns:
                vals = sub[sub["n"] == n_val]["solve_ms"].to_numpy()
                assert len(vals) == 30, f"Expected 30 for {meth} n={n_val}, got {len(vals)}"
                meds.append(np.median(vals))
                q25.append(np.percentile(vals, 25))
                q75.append(np.percentile(vals, 75))
            xs = [n_val * offsets[meth] for n_val in ns]
            meds = np.array(meds)
            yerr = np.vstack([meds - np.array(q25), np.array(q75) - meds])
            st = styles[meth]
            ax_a.errorbar(
                xs, meds, yerr=yerr,
                color=st["color"], linestyle=st["linestyle"], marker=st["marker"],
                markerfacecolor=st["mfc"], markeredgecolor=st["mec"],
                elinewidth=0.72, capsize=1.8, label=st["label"], zorder=st["zorder"],
            )

        ax_a.set_xscale("log", base=2)
        ax_a.set_yscale("log")
        ax_a.set_xticks(ns)
        ax_a.set_xticklabels([str(x) for x in ns])
        ax_a.set_xlim(7.8, 102)
        ax_a.set_ylim(5.5, 9.5e4)
        ax_a.set_yticks([1e1, 1e2, 1e3, 1e4])
        ax_a.yaxis.grid(True)
        ax_a.set_xlabel("Number of tasks, $n$ (30 instances / point)", labelpad=3)
        ax_a.set_ylabel("End-to-end runtime (ms)")
        ax_a.set_title("(a) Task-count scaling (Suite A)", pad=5)

        # Speedup callout at n=80 placed cleanly in open white space above curve
        rf80 = np.median(df_a[(df_a["method"] == "RF-ITS") & (df_a["n"] == 80)]["solve_ms"])
        ti80 = np.median(df_a[(df_a["method"] == "MILP-TI") & (df_a["n"] == 80)]["solve_ms"])
        ax_a.annotate(
            f"{ti80/rf80:.0f}$\\times$ faster\nat $n=80$",
            xy=(80 * 0.96, rf80 * 1.18), xytext=(22, 72.0),
            fontsize=8.0, color=C_NAVY, ha="left", va="center",
            arrowprops=dict(arrowstyle="-|>", color=C_NAVY, lw=0.65, shrinkA=2, shrinkB=3),
        )

        # --- Panel (b): Suite B1 (all 8 true prefixes H = 16 .. 10^12) ---
        hs = sorted(df_b1["H"].unique())
        # Plot RF-ITS and MILP-TI-Comp across all 8 prefixes
        for meth, frame in [("RF-ITS", df_b1[df_b1["method"] == "RF-ITS"]), ("MILP-TI-Comp", df_b1c)]:
            meds, q25, q75 = [], [], []
            for h_val in hs:
                vals = frame[frame["H"] == h_val]["solve_ms"].to_numpy()
                assert len(vals) == 10
                meds.append(np.median(vals))
                q25.append(np.percentile(vals, 25))
                q75.append(np.percentile(vals, 75))
            meds = np.array(meds)
            yerr = np.vstack([meds - np.array(q25), np.array(q75) - meds])
            st = styles[meth]
            ax_b.errorbar(
                hs, meds, yerr=yerr,
                color=st["color"], linestyle=st["linestyle"], marker=st["marker"],
                markerfacecolor=st["mfc"], markeredgecolor=st["mec"],
                elinewidth=0.72, capsize=1.3, label=st["label"], zorder=st["zorder"],
            )

        # Plot raw MILP-TI only where 10/10 optimal (H=16, 64, 256)
        raw_ti = df_b1[df_b1["method"] == "MILP-TI"]
        opt_hs = [h for h in hs if (raw_ti[raw_ti["H"] == h]["status"] == "OPTIMAL").sum() == 10]
        meds_ti, q25_ti, q75_ti = [], [], []
        for h_val in opt_hs:
            vals = raw_ti[raw_ti["H"] == h_val]["solve_ms"].to_numpy()
            meds_ti.append(np.median(vals))
            q25_ti.append(np.percentile(vals, 25))
            q75_ti.append(np.percentile(vals, 75))
        meds_ti = np.array(meds_ti)
        yerr_ti = np.vstack([meds_ti - np.array(q25_ti), np.array(q75_ti) - meds_ti])
        st = styles["MILP-TI"]
        ax_b.errorbar(
            opt_hs, meds_ti, yerr=yerr_ti,
            color=st["color"], linestyle=st["linestyle"], marker=st["marker"],
            markerfacecolor=st["mfc"], markeredgecolor=st["mec"],
            elinewidth=0.72, capsize=1.3, zorder=st["zorder"],
        )
        # Indicate transition to partial timeouts at H=10^3 cleanly inside frame
        vals_1k = raw_ti[(raw_ti["H"] == 1000) & (raw_ti["status"] == "OPTIMAL")]["solve_ms"].to_numpy()
        ax_b.plot([opt_hs[-1], 1000], [meds_ti[-1], np.median(vals_1k)], color=C_SLATE, ls=":", lw=0.75, alpha=0.75)
        ax_b.scatter([1000], [np.median(vals_1k)], marker="x", s=26, color=C_CRIMSON, linewidths=1.05, zorder=6)
        ax_b.annotate(
            "6/10 opt, 4/10 TL",
            xy=(1000, np.median(vals_1k)), xytext=(1.2e4, 2.9e4),
            fontsize=8.0, color=C_CRIMSON, va="center",
            arrowprops=dict(arrowstyle="-|>", color=C_CRIMSON, lw=0.65, shrinkA=2, shrinkB=3),
        )
        ax_b.text(
            5.0e7, 2.7e3,
            "Raw MILP-TI: 10/10\nhorizon guard ($H > 10^5$)",
            fontsize=8.0, color=C_SLATE, ha="center", va="bottom",
        )
        ax_b.text(
            1.8e8, 38.0,
            "21–22 ms flat\nthrough $H = 10^{12}$",
            fontsize=8.0, color=C_NAVY, ha="center", va="bottom",
        )

        ax_b.set_xscale("log")
        ax_b.set_xlim(6.0, 5.5e12)
        ax_b.yaxis.grid(True)
        plt.setp(ax_b.get_yticklabels(), visible=False)
        plt.setp(ax_b.get_xticklabels(), visible=False)
        ax_b.tick_params(axis="x", length=0)
        ax_b.set_title("(b) Calendar-horizon invariance (Suite B1)", pad=5)

        # --- Panel (b) bottom status strip for Raw MILP-TI across all 8 prefixes ---
        ax_st.set_xscale("log")
        ax_st.set_ylim(0, 1)
        ax_st.set_yticks([0.5])
        ax_st.set_yticklabels(["Raw TI"], fontsize=8.0)
        ax_st.tick_params(axis="y", length=0)
        for sp in ("top", "right", "left"):
            ax_st.spines[sp].set_visible(False)

        # Place crisp uniform-log-width status blocks centered on each log10(H)
        log_half_w = 0.23
        for h_val in hs:
            sub_h = raw_ti[raw_ti["H"] == h_val]
            n_opt = int((sub_h["status"] == "OPTIMAL").sum())
            n_tl = int((sub_h["status"] == "TIME_LIMIT").sum())
            n_hg = int((sub_h["status"] == "HORIZON_LIMIT").sum())
            lx = np.log10(float(h_val))
            x0 = 10 ** (lx - log_half_w)
            x1 = 10 ** (lx + log_half_w)
            # Draw proportional stacked vertical segments (y in [0.14, 0.86])
            y_cur = 0.14
            h_tot = 0.72
            for cnt, fc, hatch in [
                (n_opt, "white", None),
                (n_tl, "#F5E8CE", "////"),
                (n_hg, "#E6E9ED", "xxxx"),
            ]:
                if cnt > 0:
                    dh = h_tot * (cnt / 10.0)
                    rect = mpatches.Rectangle(
                        (x0, y_cur), x1 - x0, dh,
                        facecolor=fc, edgecolor=C_SLATE, linewidth=0.55, hatch=hatch,
                    )
                    ax_st.add_patch(rect)
                    y_cur += dh

        ax_st.set_xticks([16, 256, 1e4, 1e6, 1e9, 1e12])
        ax_st.set_xticklabels(["16", "256", "$10^4$", "$10^6$", "$10^9$", "$10^{12}$"])
        ax_st.set_xlabel("Calendar horizon, $H$ (8 prefixes; 10 base missions)")

        # Compact status legend positioned cleanly in bottom-left below ax_a xlabel
        status_handles = [
            mpatches.Patch(facecolor="white", edgecolor=C_SLATE, lw=0.55, label="Opt."),
            mpatches.Patch(facecolor="#F5E8CE", edgecolor=C_SLATE, lw=0.55, hatch="////", label="Time lim."),
            mpatches.Patch(facecolor="#E6E9ED", edgecolor=C_SLATE, lw=0.55, hatch="xxxx", label="Horiz. guard"),
        ]
        ax_blank.legend(
            handles=status_handles, title="Raw MILP-TI status strip:", title_fontsize=8.0,
            loc="lower left", bbox_to_anchor=(-0.08, -0.58),
            ncol=3, columnspacing=0.60, handlelength=1.05, handletextpad=0.35, fontsize=8.0,
        )

        # Shared top legend across all 4 methods
        leg_handles = [
            plt.Line2D([], [], color=styles[m]["color"], ls=styles[m]["linestyle"],
                       marker=styles[m]["marker"], mfc=styles[m]["mfc"], mec=styles[m]["mec"],
                       lw=1.10, ms=4.2, mew=0.75, label=styles[m]["label"])
            for m in ["RF-ITS", "MILP-TI-Comp", "MILP-TI", "MILP-ET"]
        ]
        fig.legend(
            handles=leg_handles, loc="upper center", bbox_to_anchor=(0.54, 0.995),
            ncol=4, columnspacing=1.2, handlelength=2.0, handletextpad=0.45,
        )

        save_fig(fig, "fig4_scalability")


# ==============================================================================
# FIG. 5: Option 5C — Matched G5N (4 teams) vs G5W (5,202 teams) 3-stage gap collapse
# ==============================================================================
def build_fig5():
    with open(f"{DATA_ROOT}/bp_eg/g5_preregistered.json") as f:
        g5_meta = json.load(f)["instances"]
    cb = pd.read_csv(f"{DATA_ROOT}/bp_eg/certified_bounds.csv").set_index("instance")
    gm = pd.read_csv(f"{DATA_ROOT}/bp_eg/suite_g_metrics.csv")
    cg1 = gm[gm["method"] == "RF-CG(1)"].set_index("instance")

    rows = []
    for item in g5_meta:
        name = item["name"]
        fam = "G5N" if name.startswith("G5N") else "G5W"
        ub = float(cb.loc[name, "UB"])
        lb = float(cb.loc[name, "LB"])
        z0 = parse_exact_num(cb.loc[name, "cg0_root"])
        z1 = parse_exact_num(cg1.loc[name, "root_lb"])
        rows.append(dict(
            name=name, family=fam, n=int(item["n"]), tau=int(item["tau"]),
            gap0=ub - z0, gap1=ub - z1, gap_int=ub - lb,
        ))
    df = pd.DataFrame(rows)

    with plt.rc_context(RC_COR):
        fig, (ax_n, ax_w) = plt.subplots(
            1, 2, figsize=(6.50, 2.55), sharey=True,
            gridspec_kw=dict(left=0.105, right=0.985, bottom=0.20, top=0.79, wspace=0.11),
        )

        for ax, fam, title, menu_note in [
            (ax_n, "G5N", "(a) G5N: narrow menus (max 4 teams/task)", "6/6 closed to 0 gap"),
            (ax_w, "G5W", "(b) G5W: wide menus (max 5,202 teams/task)", "2/6 closed; 4 residual gaps"),
        ]:
            sub = df[df["family"] == fam].sort_values("n")
            xs = np.arange(len(sub))
            ax.axhline(0, color=C_INK, lw=0.65, ls="-", zorder=1)
            ax.yaxis.grid(True)

            for i, (_, r) in enumerate(sub.iterrows()):
                # Vertical range bar from gap0 down to gap_int
                ax.vlines(i, r["gap_int"], r["gap0"], color=C_SLATE, lw=1.15, alpha=0.80, zorder=2)
                # Subtle emphasis segment from gap1 to gap_int (branch-price-cut tightening)
                ax.vlines(i, r["gap_int"], r["gap1"], color=C_NAVY, lw=1.85, zorder=3)

            # Three distinct grayscale-safe markers
            ax.scatter(xs, sub["gap0"], s=28, marker="o", facecolors="white", edgecolors=C_SLATE, linewidths=0.85, zorder=5, label=r"Level-0 root deficit ($UB - Z_0$)")
            ax.scatter(xs, sub["gap1"], s=32, marker="^", facecolors="white", edgecolors=C_TEAL, linewidths=0.90, zorder=6, label=r"Level-1 root deficit ($UB - Z_1$)")
            ax.scatter(xs, sub["gap_int"], s=26, marker="o", facecolors=C_NAVY, edgecolors=C_NAVY, linewidths=0.75, zorder=7, label=r"Combined final gap ($UB - LB$)")

            # Annotate non-zero residual integer gaps on G5W clearly
            if fam == "G5W":
                for i, (_, r) in enumerate(sub.iterrows()):
                    if r["gap_int"] > 0:
                        val = int(round(r["gap_int"]))
                        y_off = 3.0 if val <= 15 else 0.0
                        ax.text(
                            i + 0.15, r["gap_int"] + y_off, f"{val}",
                            fontsize=8.0, fontweight="bold", color=C_CRIMSON, ha="left", va="center",
                        )

            ax.set_xticks(xs)
            ax.set_xticklabels([f"{int(r['n'])}\n($\\tau$={int(r['tau'])})" for _, r in sub.iterrows()])
            ax.set_xlim(-0.55, len(sub) - 0.30)
            ax.set_ylim(-10, 174)
            ax.set_yticks([0, 40, 80, 120, 160])
            ax.set_xlabel("Matched unstructured instance ($n$, deletion distance $\\tau$)")
            ax.set_title(title, pad=5)
            ax.text(
                0.03, 0.94, menu_note, transform=ax.transAxes,
                fontsize=8.0, color=C_NAVY if fam == "G5N" else C_CRIMSON,
                ha="left", va="top",
                bbox=dict(boxstyle="square,pad=0.22", facecolor="white", edgecolor=C_GRID, lw=0.5),
            )

        ax_n.set_ylabel("Bound deficit relative to verified $UB$ (cost units)")

        # Shared top legend
        handles, labels = ax_n.get_legend_handles_labels()
        fig.legend(
            handles, labels, loc="upper center", bbox_to_anchor=(0.54, 0.995),
            ncol=3, columnspacing=1.0, handletextpad=0.35,
        )

        save_fig(fig, "fig5_g5_gaps")


# ==============================================================================
# FIG. 6: Option 6A — Fleet Redundancy Depth & Survival Elbow (Suite R-Managerial M1)
# ==============================================================================
def build_fig6():
    df = pd.read_csv(f"{DATA_ROOT}/robust_r/suite_r_managerial_m1.csv")
    depths = [2, 3, 4, 5]
    gammas = [0, 1, 2, 3, 4, 5]

    # Preregistered elbow table verified directly from M1 data & preregistered_managerial.json
    elbows = {
        "r2": {0: 2, 1: 3, 2: 3, 3: 3, 4: 3, 5: 3},
        "multi": {0: 2, 1: 3, 2: 4},  # gamma >= 3 undetermined on [2..5] grid
    }

    # Custom sequential white -> light slate-blue -> P1 Navy colormap (print & grayscale safe)
    cmap = mcolors.LinearSegmentedColormap.from_list(
        "cor_navy_seq", ["#FFFFFF", "#DCE6F0", "#8DAAC4", "#3B628A", C_NAVY], N=256
    )

    with plt.rc_context(RC_COR):
        fig, (ax_r2, ax_mu) = plt.subplots(
            1, 2, figsize=(6.50, 2.52), sharey=True,
            gridspec_kw=dict(left=0.095, right=0.985, bottom=0.19, top=0.80, wspace=0.16),
        )

        for ax, model, title in [
            (ax_r2, "r2", "(a) Cross-profile single loss (R2)"),
            (ax_mu, "multi", "(b) Concentrated multi-loss (MULTI)"),
        ]:
            sub = df[df["model"] == model]
            mat = np.zeros((len(gammas), len(depths)), dtype=int)
            for ri, g_val in enumerate(gammas):
                for ci, d_val in enumerate(depths):
                    cell = sub[(sub["gamma"] == g_val) & (sub["depth"] == d_val)]
                    assert len(cell) == 10
                    mat[ri, ci] = int((cell["status"] == "optimal").sum())

            ax.imshow(mat, cmap=cmap, vmin=0, vmax=10, aspect="auto", interpolation="nearest")

            # Crisp white cell separators
            ax.set_xticks(np.arange(len(depths)))
            ax.set_xticklabels([str(d) for d in depths])
            ax.set_yticks(np.arange(len(gammas)))
            ax.set_yticklabels([str(g) for g in gammas])
            ax.set_xticks(np.arange(-0.5, len(depths), 1), minor=True)
            ax.set_yticks(np.arange(-0.5, len(gammas), 1), minor=True)
            ax.grid(which="minor", color="white", linestyle="-", linewidth=0.9)
            ax.tick_params(which="minor", length=0)
            for sp in ("top", "right", "bottom", "left"):
                ax.spines[sp].set_visible(True)
                ax.spines[sp].set_color(C_SLATE)
                ax.spines[sp].set_linewidth(0.55)

            # Cell annotations & preregistered elbow double-inset frame
            for ri, g_val in enumerate(gammas):
                for ci, d_val in enumerate(depths):
                    cnt = mat[ri, ci]
                    txt_col = "white" if cnt >= 6 else C_INK
                    ax.text(
                        ci, ri, f"{cnt}/10",
                        ha="center", va="center", fontsize=8.0,
                        fontweight="bold" if cnt == 10 else "normal",
                        color=txt_col,
                    )
                    if elbows[model].get(g_val) == d_val:
                        frame_col = "white" if cnt >= 6 else C_NAVY
                        # Crisp inset double-accent border for preregistered elbow
                        outer = mpatches.Rectangle(
                            (ci - 0.43, ri - 0.41), 0.86, 0.82,
                            fill=False, edgecolor=C_OCHRE, linewidth=1.35, zorder=5,
                        )
                        inner = mpatches.Rectangle(
                            (ci - 0.37, ri - 0.34), 0.74, 0.68,
                            fill=False, edgecolor=frame_col, linewidth=0.65, linestyle="--", zorder=6,
                        )
                        ax.add_patch(outer)
                        ax.add_patch(inner)

            ax.set_xlabel("Uniform copies per profile, $m_p$")
            ax.set_title(title, pad=5)

        ax_r2.set_ylabel("Failure budget, $\\Gamma$")

        # Compact legend explaining luminance scale + elbow frame at top
        leg_handles = [
            mpatches.Patch(facecolor="#FFFFFF", edgecolor=C_SLATE, lw=0.55, label="0/10 feasible"),
            mpatches.Patch(facecolor=cmap(0.3), edgecolor=C_SLATE, lw=0.55, label="3/10 feasible"),
            mpatches.Patch(facecolor=C_NAVY, edgecolor=C_SLATE, lw=0.55, label="10/10 feasible"),
            mpatches.Patch(facecolor="none", edgecolor=C_OCHRE, lw=1.35, label="Preregistered elbow"),
        ]
        fig.legend(
            handles=leg_handles, loc="upper center", bbox_to_anchor=(0.54, 0.995),
            ncol=4, columnspacing=1.0, handlelength=1.2, handletextpad=0.4,
        )

        save_fig(fig, "fig6_m1_survival")


# ==============================================================================
# FIG. 7: Option 7A — Backup Wear Spread & Budget-Aware Policy Crossover (M2)
# ==============================================================================
def build_fig7():
    df = pd.read_csv(f"{DATA_ROOT}/robust_r/suite_r_managerial_m2.csv")
    gammas = [1, 2, 3, 5]
    spreads = [1.2, 2.0, 3.5, 5.0]

    with plt.rc_context(RC_COR):
        fig, axes = plt.subplots(
            2, 2, figsize=(6.50, 3.30), sharex=True, sharey=True,
            gridspec_kw=dict(left=0.095, right=0.985, bottom=0.135, top=0.84, wspace=0.12, hspace=0.32),
        )
        axes_flat = axes.ravel()
        panel_tags = ["(a)", "(b)", "(c)", "(d)"]

        for idx, (ax, g_val, tag) in enumerate(zip(axes_flat, gammas, panel_tags)):
            sub = df[df["gamma"] == g_val]
            m_naive, m_allfail = [], []
            for s_val in spreads:
                c = sub[np.isclose(sub["spread"], s_val)]
                assert len(c) == 10
                m_naive.append(c["naive_saving_pct"].mean())
                m_allfail.append(c["allfail_saving_pct"].mean())

            ax.plot(
                spreads, m_naive, color=C_SLATE, ls="--", marker="s",
                mfc="white", mec=C_SLATE, lw=1.10, ms=4.2, mew=0.80,
                label="vs. uniform reserve R1(1)", zorder=4,
            )
            ax.plot(
                spreads, m_allfail, color=C_OCHRE, ls="-.", marker="^",
                mfc="white", mec=C_OCHRE, lw=1.10, ms=4.5, mew=0.80,
                label="vs. all-fail pricing R2($|P|$)", zorder=5,
            )

            # Direct 3-decimal endpoint callouts at s=5.0 matching Table 6B & prose
            y_n5, y_a5 = m_naive[-1], m_allfail[-1]
            if y_n5 >= y_a5:
                dy_n, dy_a = 0.25, -0.30
            else:
                dy_n, dy_a = -0.30, 0.25
            ax.text(4.92, y_n5 + dy_n, f"{y_n5:.3f}%", fontsize=8.0, color=C_SLATE, ha="right", va="center")
            ax.text(4.92, y_a5 + dy_a, f"{y_a5:.3f}%", fontsize=8.0, color=C_OCHRE, ha="right", va="center")

            ax.yaxis.grid(True)
            ax.set_xlim(0.95, 5.25)
            ax.set_xticks(spreads)
            ax.set_xticklabels(["1.2×", "2×", "3.5×", "5×"])
            ax.set_ylim(-0.14, 3.25)
            ax.set_yticks([0.0, 1.0, 2.0, 3.0])
            ax.set_title(f"{tag} Actual failure budget $\\Gamma = {g_val}$", pad=4)

            if idx >= 2:
                ax.set_xlabel("Backup wear-rate spread, $s$")

        # Single crisp shared figure-level y-axis label (zero vertical collision!)
        fig.supylabel("Mean worst-cost saving (%)", x=0.025, y=0.49, fontsize=8.5, color=C_INK)

        # Shared top legend
        handles, labels = axes_flat[0].get_legend_handles_labels()
        fig.legend(
            handles, labels, loc="upper center", bbox_to_anchor=(0.54, 0.992),
            ncol=2, columnspacing=1.5, handlelength=2.2, handletextpad=0.45,
        )

        save_fig(fig, "fig7_m2_wear_crossover")


if __name__ == "__main__":
    build_fig4()
    build_fig5()
    build_fig6()
    build_fig7()
    print("All four unified Matplotlib COR figures built cleanly.")
