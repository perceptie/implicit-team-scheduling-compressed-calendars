"""Render the finite-budget empirical frontier from the saved CSV."""
import csv
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

def read(name):
    with open(name,newline="") as f:
        return list(csv.DictReader(f))
rows=read("frontier_summary.csv")
g=[int(r["g"]) for r in rows]
def vals(key):
    return [float(r[key]) for r in rows]
plt.rcParams.update({"font.family":"DejaVu Sans","font.size":9,"axes.spines.top":False,
                     "axes.spines.right":False,"pdf.fonttype":42,"svg.fonttype":"none"})
fig,axs=plt.subplots(1,3,figsize=(10.8,3.35),layout="constrained")
blue,orange="#17648a","#a54b22"
ax=axs[0]
ax.plot(g,vals("nominal_mean_crash"),"o-",color=blue,label="Distinct profiles (R2)")
ax.plot(g,vals("multi_mean_crash"),"s--",color=orange,label="Any physical copies")
ax.set(title="Failure exposure of nominal plans",ylabel="Mean infeasible scenario share (%)",ylim=(-2,46))
ax.legend(frameon=False,fontsize=8)
ax=axs[1]
ax.plot(g,vals("por_median"),"o-",color=blue,label="Nominal cost increase")
ax.plot(g,vals("worst_premium"),"s--",color=orange,label="Worst cost increase")
ax.set(title="Cost of R2 protection",ylabel="Median increase over nominal optimum (%)",ylim=(-1,18))
ax.legend(frameon=False,fontsize=8)
ax=axs[2]
ax.plot(g,vals("n_ok"),"o-",color=blue,label="Distinct profiles (R2)")
ax.plot(g,vals("survivable_r1"),"s--",color=orange,label="Any physical copies")
ax.set(title="Missions admitting a robust plan",ylabel="Feasible missions out of ten",ylim=(-.5,10.7))
ax.legend(frameon=False,fontsize=8,loc="center right")
for ax in axs:
    ax.set_xlabel("Failure budget Γ")
    ax.set_xticks(g)
    ax.grid(axis="y",color="#d9dddf",linewidth=.6)
    ax.set_axisbelow(True)
fig.savefig("robust_frontier.png",dpi=200)
plt.close(fig)

