"""Render sensitivity panels from the archived summaries on the benchmark host."""
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    a=json.loads((ROOT/"audit.json").read_text())["managerial"]
    fig,axes=plt.subplots(2,2,figsize=(9.0,7.2),layout="constrained")
    fig.set_constrained_layout_pads(h_pad=.14,w_pad=.18,hspace=.08,wspace=.08)
    cmap=LinearSegmentedColormap.from_list("survival",["#f0f4f3","#86b6b0","#12575a"])
    for ax,m,title in zip(axes[0],["r2","multi"],["A   One loss per profile","B   Concentrated losses"]):
        grid=[[a["m1_sizing"][f"{m}_{g}"]["depths"][str(d)]["survival_pct"] for g in range(6)] for d in [2,3,4,5]]
        ax.imshow(grid,aspect="auto",cmap=cmap,vmin=0,vmax=100)
        ax.set(xticks=range(6),yticks=range(4),yticklabels=[2,3,4,5],xlabel="Failure budget Γ",ylabel="Copies per profile")
        ax.set_xticks([i-.5 for i in range(1,6)],minor=True)
        ax.set_yticks([i-.5 for i in range(1,4)],minor=True)
        ax.grid(which="minor",color="white",linewidth=1)
        ax.tick_params(which="both",length=0)
        for i,row in enumerate(grid):
            for j,value in enumerate(row):
                ax.text(j,i,f"{value:.0f}%",ha="center",va="center",color="white" if value>65 else "#152d30",fontsize=10)
        ax.set_title(title,loc="left",fontsize=12,fontweight="semibold",pad=9)
        for s in ax.spines.values():
            s.set_visible(False)
    spreads=[1.2,2,3.5,5]
    for ax,base,title in zip(axes[1],["naive","allfail"],["C   Savings over uniform reserve","D   Savings over all-fail pricing"]):
        for g,col,mark in zip([1,2,3,5],["#34558b","#009688","#af5e16","#85295f"],["o","s","^","D"]):
            ys=[a["m2_pricing"][f"{s:g}_{g}"][base]["mean"] for s in spreads]
            ax.plot(spreads,ys,color=col,marker=mark,ms=4.5,lw=1.7,label=f"Γ={g}")
        ax.spines[["right","top"]].set_visible(False)
        ax.set(xticks=spreads,xticklabels=["1.2×","2×","3.5×","5×"],xlabel="Backup / primary wear rate",ylabel="Mean worst-cost saving (%)",
               ylim=(-.06,3.05),yticks=[0,1,2,3])
        ax.grid(axis="y",color="#d9dfe1",lw=.6)
        ax.set_axisbelow(True)
        ax.legend(loc="upper left",frameon=False,ncols=2,fontsize=8,handlelength=1.5,columnspacing=.8)
        ax.set_title(title,loc="left",fontsize=12,fontweight="semibold",pad=8)
    fig.savefig(ROOT/"managerial_sensitivity.png",dpi=180,facecolor="white")
    plt.close(fig)

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as cache:
        os.environ["MPLCONFIGDIR"]=cache
        main()
