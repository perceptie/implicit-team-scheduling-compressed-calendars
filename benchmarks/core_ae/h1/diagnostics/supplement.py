"""Extension: remaining 25 Suite-E forest certificates and non-root-search stress controls."""
from branch import *
def disjoint(tau):
    n=3*tau
    p=dict(robot_skills=[1<<r for r in range(n)],requirements=[],runs=[dict(type='0',length=2),dict(type='1',length=1)],
           c=[[{'0':0,'1':0} for r in range(n)] for u in range(n)],availability=[{'0':True,'1':True} for _ in range(n)],d=[{'0':0,'1':1} for _ in range(n)])
    plan=[]
    for g in range(tau):
        for s,ids in enumerate([(0,1),(1,2),(0,2)]):
            rs=[3*g+r for r in ids];p['requirements'].append(sum(1<<r for r in rs))
            plan.append(dict(task=3*g+s,slot=s,type=str(int(s==2)),robots=rs))
    return p,dict(status='FEASIBLE',cost=str(tau),makespan=3,plan=plan)
if __name__=='__main__':
    for j in range(845,895):
        name=f'E-{j:04}'
        if (HERE/('a_'+name+'.json')).exists():continue
        raw=archive('raw',name);run_a(name,archive('inputs',name),raw['spec'],raw['replies']['RF-LNS'])
    for tau in (4,6,8,12):
        p,inc=disjoint(tau);run_case('cycles-'+str(tau),p,inc,3,19,tau,[],None)

