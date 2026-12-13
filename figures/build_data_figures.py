"""Rebuild Figs. 6--9 from the released inputs and the exact post hoc audit."""
import io
import os
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from check_pairs import Suite, index, require

DATA = Path(os.environ.get("ITS_DATA_ROOT", HERE.parent / "benchmarks"))
OUT = HERE / "pdf" if (HERE / "pdf").is_dir() else HERE
AUDIT = Path(os.environ.get("ITS_PROJECTION", HERE.parent / "analysis/projection.csv"))
INK, BLUE, SEA, FIRE = "#192C44", "#305CA6", "#007C72", "#BE4F21"
DIM, FADE, LINE = "#506075", "#F0F3F8", "#C3D0DF"
ICE, FOAM, ROSE = "#E0EAF9", "#D1F0E9", "#FCE2D1"
plt.rcParams.update({
    "font.family":"sans-serif", "font.sans-serif":["Arial","Liberation Sans","DejaVu Sans"],
    "font.size":9, "axes.labelsize":9.5, "xtick.labelsize":9, "ytick.labelsize":9,
    "axes.edgecolor":DIM, "axes.labelcolor":INK, "text.color":INK, "axes.axisbelow":True,
    "axes.spines.top":False, "axes.spines.right":False, "axes.linewidth":.65,
    "xtick.color":INK, "ytick.color":INK, "xtick.major.size":2.5,"ytick.major.size":2.5,
    "pdf.fonttype":42, "ps.fonttype":42, "mathtext.fontset":"stix",
    "legend.frameon":False,"legend.fontsize":9, "hatch.linewidth":.5
})


def df(folder, name):
    return pd.read_csv(io.BytesIO(Suite(DATA/folder).read(name+".csv")))


def finish(fig, stem):
    fig.savefig(OUT/(stem+".pdf"), metadata={"CreationDate":None,"ModDate":None})
    plt.close(fig)


def scaling():
    a = df("core_ae","suite_a_exact")
    b = df("core_ae","suite_b_scaling").query("regime == 'B1'")
    comp = df("core_ae","suite_b1_compressed")
    raw = b[b.method=="MILP-TI"]
    require(set(a.H)=={16} and set(b.n)=={30}, "scaling design")
    status = raw.groupby(["H","status"]).size().unstack(fill_value=0)
    require(status.HORIZON_LIMIT.tolist()==[0]*5+[10]*3 and
            status.TIME_LIMIT.tolist()==[0,0,0,4,10,0,0,0], "raw TI censoring")
    require(status.index.tolist()==[16,64,256,1000,10**4,10**6,10**9,10**12], "horizons")
    fig,(l,r) = plt.subplots(1,2,figsize=(520/72,168/72),sharey=True,
        gridspec_kw={"width_ratios":[4,8],"left":.115,"right":.981,"bottom":.205,
                     "top":.758,"wspace":.10})
    key = {}
    style = {"RF-ITS":(SEA,"o","-"),"TI":(BLUE,"s","--"),"ET":(FIRE,"^","-."),
             "Compressed TI":(DIM,"D",":")}
    def series(ax, frame, col, method, counts, shift=0):
        group = frame.loc[frame.status=="OPTIMAL"].groupby(col).solve_ms
        require(group.size().tolist()==counts,method)
        mid = group.median()
        errors = [mid-group.quantile(.25),group.quantile(.75)-mid]
        c,m,ls = style[method]
        key[method] = ax.errorbar(np.arange(len(counts))+shift,mid,yerr=errors,
            color=c,marker=m,ms=4.4,ls=ls,lw=1.25,capsize=2,elinewidth=.85,mew=.95,
            mfc=c if method=="RF-ITS" else "white", label=method)
    for m,t,shift in [("RF-ITS","RF-ITS",0),("MILP-TI","TI",-.085),("MILP-ET","ET",.085)]:
        series(l,a[a.method==m],"n",t,[30]*4,shift)
    series(r,b[b.method=="RF-ITS"],"H","RF-ITS",[10]*8)
    series(r,raw,"H","TI",[10,10,10,6],-.095)
    series(r,comp,"H","Compressed TI",[10]*8,.095)
    for ax,head in [(l,"(a)  Task count"),(r,"(b)  Calendar length")]:
        ax.set_yscale("log")
        ax.set_title(head,loc="left",fontsize=10.5,fontweight="bold",pad=6)
        ax.minorticks_off()
        ax.grid(axis="y",lw=.5,c=LINE)
    l.set_ylim(5,1.45e5)
    l.set_yticks([10,100,1000,10000,100000],["10","100","1,000","10,000","100,000"])
    l.set_ylabel("Elapsed time (ms)")
    l.set_xticks(range(4),[str(v) for v in sorted(a.n.unique())])
    r.set_xticks(range(8),["16","64","256",r"$10^{3}$",r"$10^{4}$",r"$10^{6}$",r"$10^{9}$",r"$10^{12}$"])
    l.set_xlim(-.3,3.3)
    r.set_xlim(-.36,7.36)
    l.set_xlabel("Tasks")
    r.set_xlabel("Slots")
    fig.legend(list(key.values()),list(key),loc="upper center",bbox_to_anchor=(.52,1.02),
               handlelength=2.35,columnspacing=2.6,ncol=4)
    finish(fig,"fig6_scaling")


def certificate_gaps():
    g = pd.read_csv(AUDIT).set_index("instance")
    b = df("bp_eg","certified_bounds").set_index("instance")
    require(g.index.is_unique and len(g)==len(b)==54 and set(g.index)==set(b.index),"G IDs")
    b = b.loc[g.index]
    require((g.pooled_L==b.LB).all() and (g.pooled_U==b.UB).all()
            and (b.LB<=g.audit_z).all() and (g.audit_z<=b.UB).all(), "pooled intervals")
    g = g[g.pooled_L<g.pooled_U].sort_index()
    require(g.family.tolist()==["G3"]*5+["G5W"]*4,"unclosed intervals")
    left = (g.audit_z-g.pooled_L).to_numpy()
    right = (g.pooled_U-g.audit_z).to_numpy()
    fig,(a,t) = plt.subplots(1,2,figsize=(520/72,184/72),
        gridspec_kw={"width_ratios":[2.52,1],"left":.106,"right":.984,
                     "bottom":.175,"top":.86,"wspace":.062})
    y = np.array([0,1,2,3,4,5.45,6.45,7.45,8.45])
    a.barh(y,-left,.58,color=FIRE)
    a.barh(y,right,.58,color=SEA,hatch="////",edgecolor="white",lw=0)
    a.axvline(0,lw=1,c=INK)
    for ax in (a,t):
        ax.set_ylim(9.06,-.61)
        ax.axhline(4.73,c=LINE,lw=.65)
    for j,v in enumerate(y):
        for val,sign in [(left[j],-1),(right[j],1)]:
            if val:
                a.text(sign*(val+1.1),v,str(val),ha="left" if sign==1 else "right",
                       va="center",fontsize=8.75)
    a.set_xlim(-39,39)
    a.set_xticks(np.arange(-30,31,10),[str(abs(k)) for k in range(-30,31,10)])
    a.set_yticks(y,g.index)
    a.spines["left"].set_visible(False)
    a.tick_params(axis="y",length=0)
    a.grid(axis="x",c=LINE,lw=.44)
    a.set_xlabel("Distance from the optimum (cost units)")
    a.legend(handles=[Patch(color=FIRE,label=r"Bound  $z^*-L$"),
                      Patch(facecolor=SEA,edgecolor="white",hatch="////",label=r"Schedule  $U-z^*$")],
             loc="lower center",bbox_to_anchor=(.5,1.015),ncol=2,columnspacing=3)
    t.axis("off")
    t.set_xlim(0,3)
    for j,(col,cap) in enumerate([("pooled_L",r"$L$"),("audit_z",r"$z^*$"),("pooled_U",r"$U$")]):
        t.text(j+.5,1.077,cap,transform=t.get_xaxis_transform(),fontsize=11,va="center",ha="center")
        for r,v in enumerate(y):
            t.text(j+.5,v,str(g.iloc[r][col]).replace("-","−"),va="center",ha="center",
                   fontweight="bold" if j==1 else "normal",color=INK if j==1 else DIM)
    t.axhline(-.55,c=DIM,lw=.6)
    t.axhline(9.02,c=DIM,lw=.6)
    finish(fig,"fig7_certificates")


def survival():
    rows = df("robust_r","suite_r_managerial_m1")
    group = rows.groupby(["model","gamma","depth"])
    require(len(rows)==480 and group.replicate.nunique().eq(10).all(), "M1")
    fig = plt.figure(figsize=(520/72,149/72))
    spec = fig.add_gridspec(1,2,width_ratios=[1.04,1],left=.063,right=.989,
                                  top=.805,bottom=.23,wspace=.28)
    axes = list(spec[0].subgridspec(1,2,wspace=.145).subplots(sharey=True))
    pal = ListedColormap([FADE,"#A9CFED",BLUE])
    for ax,m,title in zip(axes,["r2","multi"],["(a)  Dispersed","(b)  Concentrated"]):
        sub=rows[rows.model==m]
        counts=(sub.assign(ok=sub.status=="optimal").pivot_table(
            index="gamma",columns="depth",values="ok",aggfunc="sum"))
        v = counts.to_numpy(dtype=int)
        require(set(np.unique(v))<={0,3,10} and v.shape==(6,4),m)
        ax.pcolormesh(np.searchsorted([0,3,10],v),cmap=pal,vmin=0,vmax=2,
                      edgecolors="white",lw=1)
        for i,j in np.ndindex(v.shape):
            ax.text(j+.5,i+.5,str(v[i,j]),ha="center",va="center",
                color="white" if v[i,j]==10 else INK,fontsize=9,fontweight="bold")
        ax.set_xticks(np.arange(4)+.5,counts.columns)
        ax.set_yticks(np.arange(6)+.5,counts.index)
        ax.tick_params(length=0)
        ax.set_title(title,fontsize=10,fontweight="bold",pad=8)
        for spine in ax.spines.values():
            spine.set_visible(False)
    axes[0].set_ylabel(r"Budget $\Gamma$")
    fig.text(.268,.027,"Copies per profile",fontsize=9.5,ha="center")
    z = pd.read_csv(AUDIT.with_name("targeted.csv"))
    z = z[(z.model=="multi") & (z.budget==2)].sort_values("instance")
    require(z.instance.tolist()==[f"M1-{i:02d}-m4" for i in range(10)] and
            (z.feasible<=z.worst).all() and (z.worst==z.both).all(),"targeted upgrades")
    t = fig.add_subplot(spec[1])
    x = np.arange(10)
    t.vlines(x,z.feasible,z.worst,color=DIM,lw=1.15)
    t.plot(x,z.worst,ls="none",marker="D",ms=6.2,mfc="white",mec=FIRE,mew=1.18,label="Minimum bill")
    t.plot(x,z.feasible,ls="none",marker="o",ms=3.7,color=INK,label="Service")
    t.set_xlim(-.47,9.47)
    t.set_ylim(-.35,5.28)
    t.set_yticks(range(5))
    t.grid(axis="y",lw=.45,color=LINE)
    t.set_xticks(x,[f"{j:02d}" for j in x])
    t.set_xlabel("Mission")
    t.set_ylabel("Extra copies")
    t.set_title(r"(c)  Concentrated, $\Gamma=2$",fontsize=10,fontweight="bold",pad=8)
    handles,labels = t.get_legend_handles_labels()
    t.legend(handles[::-1],labels[::-1],ncol=2,loc="upper center",bbox_to_anchor=(.5,1.076),
             handlelength=1,columnspacing=1.4,handletextpad=.35)
    finish(fig,"fig8_survival")


def policies():
    suite = Suite(DATA/"robust_r")
    records = index(suite.rows("suite_r_managerial_m2.csv"),"spread","gamma","replicate")
    ranges = pd.read_csv(AUDIT.with_name("policy_ranges.csv"))
    require(len(ranges)==len(records)==160,"M2 grid")
    fig = plt.figure(figsize=(520/72,281/72))
    spec = fig.add_gridspec(4,2,width_ratios=[1.05,1],left=.094,right=.973,
                            top=.848,bottom=.116,wspace=.145,hspace=.40)
    labels = ["1","2","3","5"]
    y = np.arange(4)
    for j,(s,unit) in enumerate([(1.2,1),(2.,10),(3.5,50),(5.,80)]):
        a = fig.add_subplot(spec[j,0])
        b = fig.add_subplot(spec[j,1])
        rows = ranges[ranges.spread==s].sort_values(["budget","mission"])
        require(len(rows)==40 and all(r.recorded ==
            int(records[str(s),str(r.budget),str(r.mission)]["naive_worst_at_gamma"]) -
            int(records[str(s),str(r.budget),str(r.mission)]["allfail_worst_at_gamma"])
            for r in rows.itertuples()),"recorded policy costs")
        mu = rows.groupby("budget")[["lower","recorded","upper"]].mean()
        require((mu.lower<=mu.recorded).all() and (mu.recorded<=mu.upper).all()
                and mu.abs().max().max()<unit,"attainable endpoints")
        for ax in (a,b):
            ax.set_ylim(3.54,-.54)
            ax.spines["left"].set_visible(False)
        a.set_xlim(-.55,9.55)
        a.set_yticks(y,labels)
        a.tick_params(length=0)
        a.spines["bottom"].set_visible(False)
        a.text(-2.04,1.50,f"{s:g}",fontsize=9.3,ha="center",va="center",weight="bold")
        raw = rows.pivot(index="budget",columns="mission",values="recorded").to_numpy()
        for i,k in np.ndindex(raw.shape):
            v=raw[i,k]
            a.add_patch(plt.Rectangle((k-.475,i-.448),.95,.896,edgecolor="none",
                        facecolor=ICE if v<0 else ROSE if v>0 else FADE))
            a.plot(k,i,marker="<" if v<0 else ">" if v>0 else ".",
                   ms=4.2 if v else 3,ls="none",color=BLUE if v<0 else FIRE if v else DIM)
        if j==3:
            a.set_xticks(range(10),[f"{k:02d}" for k in range(10)])
            a.set_xlabel("Mission")
            a.get_xticklabels()[2].set_fontweight("bold")
        else:
            a.set_xticks([])
        b.set_xlim(-unit*1.03,unit*1.03)
        b.set_yticks([])
        b.set_xticks(np.linspace(-unit,unit,5))
        b.tick_params(axis="x",length=1.6,pad=1.1,labelsize=8.5)
        b.grid(axis="x",lw=.42,color=LINE)
        b.axvline(0,lw=.85,color=INK)
        b.hlines(y,mu.lower,mu.upper,color=SEA,lw=1.4)
        for edge in (mu.lower, mu.upper):
            b.plot(edge,y,marker="|",ms=6.7,mew=1.05,ls="none",color=SEA)
        b.plot(mu.recorded,y,marker="o",ms=3.85,ls="none",color=INK)
        if j==3:
            b.set_xlabel("Reserve − all-loss (cost units)")
        if j==0:
            a.text(-2.03,-1.50,r"$s$",ha="center",va="center",fontsize=11)
            a.text(-.97,-1.50,r"$\Gamma$",ha="center",va="center",fontsize=10.5)
            a.set_title("(a)  Lower-cost policy",fontweight="bold",fontsize=10.5,pad=22)
            b.set_title("(b)  Mean difference",fontweight="bold",fontsize=10.5,pad=22)
            a.legend(handles=[Line2D([],[],marker=m,ls="none",ms=z,color=c,label=t)
                for m,z,c,t in [("<",5,BLUE,"Reserve"),(".",4,DIM,"Equal"),(">",5,FIRE,"All-loss")]],
                loc="lower center",bbox_to_anchor=(.5,.998),handlelength=.8,ncol=3,columnspacing=1.6)
            b.legend(handles=[Line2D([],[],marker="o",ls="none",ms=4,color=INK,label="Recorded"),
                     Line2D([],[],color=SEA,lw=1.4,label="Range over ties")],ncol=2,
                     loc="lower center",bbox_to_anchor=(.5,.998),handlelength=1.4,columnspacing=1.6)
    finish(fig,"fig9_policies")


if __name__=="__main__":
    scaling()
    certificate_gaps()
    survival()
    policies()
