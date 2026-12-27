"""Post-registration mechanism control, excluded from Suite G rates: grow the number of choice clauses."""
from cg import *
import subprocess,signal
def example(q):
    rows=[1,2,4];req=[3,6,5];teams=[[0,1],[1,2],[0,2]];fees=[0,0,0]
    tag=3+2*q
    for t in (1,2):
        for j in range(q):
            bit=1<<(3+(t-1)*q+j);req[t]|=bit
            for k in range(3):
                rows.append(bit|((k+1)<<tag));fees.append(k)
                if k==2:teams[t].append(len(rows)-1)
    labels=['0','1']
    p=dict(robot_skills=rows,requirements=req,availability=[dict.fromkeys(labels,True) for t in req],d=[{'0':0,'1':1} for t in req],c=[[dict.fromkeys(labels,k) for k in fees] for t in req],runs=[dict(type='0',length=2),dict(type='1',length=1)])
    plan=[dict(task=t,slot=t,type=str(int(t==2)),robots=teams[t]) for t in range(3)]
    a=dict(plan=plan,cost=str(1+4*q),makespan=3);check(p,3,a)
    return dict(problem=p,h=3,plant=a)
def one(q,k):
    inst=example(q);start=time.monotonic();m=Master(inst,k)
    try:
        c,pi,priced=m.root(start+24)
        if c['status']=='EXACT':assert F(c['lb'])==k
        # Verify each column in the upper certificate against the raw problem restricted to its tasks.
        num=0;weights=Counter();use=Counter();obj=0
        for i,w,calls in c['basis']:
            b=m.blocks[i];rr=inst['problem'];sub={**rr,**{key:[rr[key][u] for u in b.g] for key in ('requirements','c','d','availability')}}
            fee,occ,_=b.column(calls);a=[dict(task=u,slot=s,robots=rs) for u,(s,rs) in enumerate(calls)]
            check(sub,3,dict(plan=a,cost=str(fee),makespan=max(e['slot'] for e in a)+1));num+=1
            weights[i]+=F(w);obj+=F(w)*fee
            for key,v in occ.items():use[key]+=F(w)*v
        assert all(weights[i]==1 for i in range(len(m.blocks))) and all(v<=Counter(m.labels)[key[1]] for key,v in use.items()) and obj==F(c['upper'])
        c.update(q=q,level=k,menus_per_wide_task=3**q,robots=len(inst['problem']['robot_skills']),seconds=time.monotonic()-start,basis_verified=num)
        return c
    finally:m.close()
if __name__=='__main__':
    if len(sys.argv)>1:
        print(json.dumps(one(int(sys.argv[1]),int(sys.argv[2]))));sys.exit()
    data=[]
    for q in (4,8,12,14):
        for k in (0,1):
            start=time.monotonic()
            try:
                out=subprocess.run([sys.executable,'-B',__file__,str(q),str(k)],capture_output=True,text=True,check=True,timeout=30)
                a=json.loads(out.stdout)
            except subprocess.TimeoutExpired:a=dict(q=q,level=k,menus_per_wide_task=3**q,status='WALL_LIMIT',seconds=time.monotonic()-start)
            except subprocess.CalledProcessError as e:a=dict(q=q,level=k,menus_per_wide_task=3**q,status='ERROR',error=e.stderr[-800:],seconds=time.monotonic()-start)
            data.append(a);print(q,k,a['status'],a.get('lb'),a['seconds'],flush=True)
            (HERE/'menu_scaling.json').write_text(json.dumps(data,separators=(',',':')))

