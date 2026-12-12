"""Build Figures 5-8 from the published records. No solving or data mutation."""
from fractions import Fraction
from pathlib import Path
import os
import sys
import io
import gzip
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle, Patch
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from check_pairs import Suite, eliminate, require, timed

DATA = Path(os.environ.get("ITS_DATA_ROOT", HERE.parent / "benchmarks"))
OUT = HERE / "pdf" if (HERE / "pdf").exists() else HERE
INK, BLUE, TEAL, RUST, GREY, RULE = "#192D40","#203F5A","#00736F","#AF431E","#506578","#CBD6DE"
plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Arial","Liberation Sans","DejaVu Sans"], "font.size":9,
    "mathtext.fontset":"stixsans", "axes.labelsize":9, "legend.fontsize":8.5,
    "xtick.labelsize":8.5, "ytick.labelsize":8.5,"axes.edgecolor":GREY,
    "text.color":INK,"axes.labelcolor":INK,"xtick.color":INK,"ytick.color":INK,
    "axes.linewidth":.65, "axes.spines.top":False,"axes.spines.right":False,
    "axes.axisbelow":True, "xtick.major.size":2.5, "ytick.major.size":2.5,
    "pdf.fonttype":42,"ps.fonttype":42,"legend.frameon":False,"hatch.linewidth":.52,
})


def save(fig,name):
    fig.savefig(OUT/(name+".pdf"), metadata={"CreationDate":None,"ModDate":None})
    plt.close(fig)


def title(ax,t):
    ax.set_title(t,fontsize=10,color=BLUE,fontweight="bold",loc="left",pad=8)


def grid(ax,axis="y"):
    ax.grid(axis=axis,color=RULE,linewidth=.45)


def record(suite,name):
    return pd.read_csv(io.BytesIO(Suite(DATA/suite).read(name+".csv")))


def scaling():
    a=record("core_ae","suite_a_exact")
    b=record("core_ae","suite_b_scaling")
    b=b[b.regime=="B1"]
    comp=record("core_ae","suite_b1_compressed")
    h=np.sort(b.H.unique())
    fig,(ax,ay)=plt.subplots(1,2,figsize=(6.5,3.07),sharey=True,
        gridspec_kw={"left":.106,"right":.956,"top":.735,"bottom":.272,
                     "wspace":.14,"width_ratios":[.8,1.35]})
    key={}
    styles={"RF-ITS":(TEAL,"o","-"),"TI":(BLUE,"s","--"),
            "ET":(RUST,"^","-."),"Compressed TI":(GREY,"D",":")}
    def series(plot,frame,column,label,n,offset=1):
        vals=frame[frame.status=="OPTIMAL"].groupby(column).solve_ms
        require(vals.size().tolist()==n,label)
        m=vals.median()
        y=np.array([m-vals.quantile(.25),vals.quantile(.75)-m])
        c,marker,ls=styles[label]
        key[label]=plot.errorbar(m.index.to_numpy()*offset,m,yerr=y,
            marker=marker,ms=4,mec=c,mfc=c if label=="RF-ITS" else "white",
            ls=ls,color=c,label=label,capsize=1.8,lw=1.15,elinewidth=.75,mew=.85)
    for m,label,off in [("RF-ITS","RF-ITS",1),("MILP-TI","TI",.946),("MILP-ET","ET",1.057)]:
        series(ax,a[a.method==m],"n",label,[30]*4,off)
    raw=b[b.method=="MILP-TI"]
    series(ay,b[b.method=="RF-ITS"],"H","RF-ITS",[10]*8)
    series(ay,comp,"H","Compressed TI",[10]*8)
    series(ay,raw,"H","TI",[10,10,10,6])
    for p in (ax,ay):
        p.set_yscale("log")
        p.set_xscale("log")
        p.minorticks_off()
        grid(p)
    title(ax,"(a)   More tasks")
    title(ay,"(b)   Longer calendar")
    ax.set_ylabel("Process time (ms)")
    ax.set_ylim(5,120000)
    ax.set_yticks([10,100,1000,10000,100000],["10","100","1,000","10,000","100,000"])
    ax.set_xlim(8.2,99)
    ax.set_xticks([10,20,40,80],["10","20","40","80"])
    ax.set_xlabel("Tasks")
    ay.set_xlim(8,2.2e12)
    ticks=[16,256,1e4,1e6,1e9,1e12]
    ay.set_xticks(ticks,["16","256",r"$10^4$",r"$10^6$",r"$10^9$",r"$10^{12}$"])
    ay.set_xlabel("Slots in the prefix")
    groups=raw.groupby(["H","status"]).size().unstack(fill_value=0)
    require(groups.index.tolist()==h.tolist() and groups.sum(axis=1).eq(10).all(),"raw TI")
    require(groups.HORIZON_LIMIT.tolist()==[0]*5+[10]*3,"guard")
    require(groups.TIME_LIMIT.tolist()==[0,0,0,4,10,0,0,0],"timeout")
    fig.legend(key.values(),key.keys(),loc="upper center",bbox_to_anchor=(.527,1.01),
               ncol=4,handlelength=2.45,columnspacing=1.9)
    fig.text(.51,.047,r"Raw TI     16–256 (10/10 each)      $10^3$ (6/10)      $10^4$ (10 timeouts)      $10^6$–$10^{12}$ (guard)",
             ha="center",fontsize=8.5,color=GREY)
    save(fig,"fig5_scalability")


def gaps():
    suite=Suite(DATA/"bp_eg")
    bounds,runs=timed(suite)
    def fields(pair):
        tag=f"G5{pair}"
        core,fee=eliminate(json.loads(gzip.decompress(suite.read("inputs/"+tag+".json.gz"))))
        low,up=map(int,[bounds[tag]["LB"],bounds[tag]["UB"]])
        vals=[runs[tag,f"RF-CG({k})"] for k in (0,1)]
        require(all(r["root_lp_closed"]=="True" for r in vals),tag)
        z0,z1=[Fraction(r["root_lb"]) for r in vals]
        return core,fee,low,up,z0,z1
    pairs=[f"{i:02d}" for i in range(6)]
    gains,left,right=[],[],[]
    for pair in pairs:
        n,cn,ln,un,n0,n1=fields("N-"+pair)
        w,cw,lw,uw,w0,w1=fields("W-"+pair)
        require(n==w and ln==un and n0+cw-cn==w0 and n1+cw-cn==w1,pair)
        star=ln+cw-cn
        require(lw<=star<=uw and w1>=w0,pair)
        gains.append(float(n1-n0))
        left.append(star-lw)
        right.append(uw-star)
    fig,(ax,ay)=plt.subplots(1,2,sharey=True,figsize=(6.5,2.83),
        gridspec_kw={"left":.093,"right":.97,"top":.817,"bottom":.242,"wspace":.18,
                     "width_ratios":[.89,1.19]})
    y=np.arange(6)
    title(ax,"(a)   Root gain in both menus")
    title(ay,"(b)   Wide-menu gap at the cutoff")
    ax.barh(y,gains,.53,color=BLUE)
    ax.set_yticks(y,pairs)
    ax.set_ylim(5.63,-.63)
    ax.set_xlim(0,71)
    ax.set_ylabel("G5 pair")
    ay.barh(y,-np.array(left),.53,color=RUST)
    ay.barh(y,right,.53,color=TEAL,hatch="////",edgecolor="white",lw=0)
    ay.axvline(0,lw=.8,color=INK)
    ay.spines["left"].set_visible(False)
    ay.tick_params(axis="y",length=0)
    ay.set_xlim(-42,38)
    ay.set_xticks([-30,-20,-10,0,10,20,30],["30","20","10","0","10","20","30"])
    for i,(gain,a,b) in enumerate(zip(gains,left,right)):
        ax.text(gain+1.5,i,f"{gain:g}",ha="left",va="center",fontsize=8.5)
        if a: ay.text(-a-1.1,i,str(a),va="center",ha="right",fontsize=8.5)
        if b: ay.text(b+1.1,i,str(b),va="center",ha="left",fontsize=8.5)
        if not b: ay.text(1.4,i,"0" if a else "Closed",color=GREY,va="center",fontsize=8.5)
    for p in ax,ay:
        grid(p,"x")
    fig.text(.28,.064,r"Increase in lower bound  $L_1-L_0$",ha="center",fontsize=9)
    fig.legend([Patch(color=RUST),Patch(facecolor=TEAL,hatch="////",edgecolor="white")],
               [r"Bound  $z^*-L$",r"Schedule  $U-z^*$"],ncol=2,loc="center",
               bbox_to_anchor=(.742,.083),columnspacing=1.1,handlelength=1.5)
    save(fig,"fig6_g5_gaps")


def survival():
    df=record("robust_r","suite_r_managerial_m1")
    fig,axes=plt.subplots(1,2,figsize=(6.5,2.9),sharey=True,
        gridspec_kw={"left":.095,"right":.99,"top":.846,"bottom":.235,"wspace":.16})
    cmap=LinearSegmentedColormap.from_list("survival",["#F3F5F7","#A1D5CC",BLUE])
    for i,(model,lab) in enumerate([("r2","(a)   One loss per profile (R2)"),("multi","(b)   Losses may cluster (MULTI)")]):
        ax=axes[i]
        title(ax,lab)
        view=df[df.model==model]
        require(len(view)==240 and not view.duplicated(["replicate","depth","gamma"]).any(),model)
        counts=view.assign(ok=view.status=="optimal").pivot_table(index="gamma",columns="depth",values="ok",aggfunc="sum")
        ax.set_xlim(-.5,3.5)
        ax.set_ylim(5.5,-.5)
        ax.set_xticks(range(4),counts.columns.astype(str))
        ax.set_yticks(range(6),counts.index.astype(str))
        for g,row in counts.iterrows():
            active=np.flatnonzero(row.to_numpy()==10)
            inc=view[(view.gamma==g)&(view.depth>2)].groupby("depth").marginal_reduction_pct.mean()
            elbow=next((d for d in range(2,5) if row.loc[d:].nunique()==1 and
                        inc.loc[d+1:].lt(1).all() and inc.loc[d+1:].notna().all()),None)
            for j,(depth,k) in enumerate(row.items()):
                ax.add_patch(Rectangle((j-.5,g-.5),1,1,fc=cmap(float(k)/10),ec="white",lw=1.35))
                if len(active) and j==active[0]:
                    ax.add_patch(Rectangle((j-.423,g-.39),.846,.78,fc="none",ec="#FFCA83",lw=1.3))
                ax.text(j,g,str(int(k))+("*" if elbow==depth else ""),ha="center",va="center",
                        color="white" if k>6 else INK,weight="bold",size=9.5)
        ax.tick_params(length=0)
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.set_xlabel("Copies per profile")
    axes[0].set_ylabel(r"Failure budget  $\Gamma$")
    fig.text(.52,.036,"Outline   First depth serving all ten missions           *   Operating elbow",
             ha="center",fontsize=8.5,color=GREY)
    save(fig,"fig7_m1_survival")


def wear():
    df=record("robust_r","suite_r_managerial_m2")
    fig,axes=plt.subplots(1,4,sharey=True,figsize=(6.5,2.48),
        gridspec_kw={"left":.088,"right":.986,"top":.685,"bottom":.255,"wspace":.19})
    for i,spread in enumerate((1.2,2,3.5,5)):
        q=df[df.spread==spread]
        ax=axes[i]
        title(ax,f"({chr(97+i)})   {spread:g}× wear")
        for key,label,c,marker,ls in [("naive","Uniform reserve",BLUE,"o","-"),
                                      ("allfail","All-loss pricing",RUST,"s","--")]:
            w=q[key+"_worst_at_gamma"]
            save_pct=100*(w-q.aware_worst)/w
            require(np.allclose(save_pct,q[key+"_saving_pct"]),label)
            m=save_pct.groupby(q.gamma)
            require(m.count().tolist()==[10]*4 and list(m.groups)==[1,2,3,5],key)
            ax.plot(m.mean(),label=label,lw=1.2,ls=ls,c=c,marker=marker,ms=4.2,
                    mfc=c if key=="naive" else "white",mew=1)
        if i == 0:
            maximum = q.groupby("gamma")[["naive_saving_pct","allfail_saving_pct"]].mean().max().max()
            ax.text(.5,.60,f"Maximum mean\nsaving {maximum:.3f}%",transform=ax.transAxes,
                    ha="center",va="center",color=BLUE,fontsize=8.5)
        ax.set_xticks([1,2,3,5])
        ax.set_xlim(.6,5.45)
        ax.set_yticks([0,1,2,3])
        ax.set_ylim(-.12,3.1)
        grid(ax)
    axes[0].set_ylabel("Mean saving (%)")
    fig.legend(*axes[0].get_legend_handles_labels(),ncol=2,loc="upper center",bbox_to_anchor=(.53,1.008))
    fig.text(.54,.05,r"Failure budget  $\Gamma$",ha="center")
    save(fig,"fig8_m2_wear_crossover")


if __name__ == "__main__":
    scaling()
    gaps()
    survival()
    wear()
