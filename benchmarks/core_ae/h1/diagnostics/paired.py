from dual import *
def one(name):
    outfile='pd_'+name+'.json'
    if (HERE/outfile).exists():return
    p=archive('inputs',name);raw=archive('raw',name);s=raw['spec'];h=s['H'];seed=s['solver_seed'];budget=30
    res=dict(instance=name,seed=seed,budget_s=budget)
    for arm in (['pd','base'] if int(name[2:])%2 else ['base','pd']):
        st=time.monotonic();oracle=Oracle(p,h)
        try:
            if arm=='pd':
                c=compact(p,h,seed);cert=oracle.query(dict(kind='agg',prices=c['prices']))
                request=dict(guide=guide(p,c,cert));res['lb']=cert['lb']
            else:request=dict(unguided=True)
            prep=time.monotonic()-st;remaining=budget-prep
            if remaining<=0:
                res[arm]=dict(status='PREPARATION_EXCEEDED_BUDGET',prep_s=prep);continue
            got=oracle.query(dict(request,seconds=remaining,seed=seed))
            tm=time.monotonic()-st
            if got.get('cost') is not None:assert verify(p,h,got)['valid']
            res[arm]=dict(status=got['status'],prep_s=prep,total_s=tm,cost=got.get('cost'),plan=got['plan'],
                         makespan=got['makespan'],neighborhoods=got['neighborhoods_solved'],anytime=got['anytime'])
        finally:oracle.close()
    if res['pd'].get('cost') is not None:assert F(res['pd']['cost'])>=F(res['lb'])
    res['archive']=raw['replies']['RF-LNS']['cost']
    write(outfile,res);print(name,res['base'].get('cost'),res['pd'].get('cost'),res['lb'],flush=True)
if __name__=='__main__':
    for name in IDS[10:]:one(name)

