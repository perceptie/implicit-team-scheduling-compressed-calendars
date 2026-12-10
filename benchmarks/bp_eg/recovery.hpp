#pragma once
#include "master.hpp"
namespace bp {
// Compact singleton relaxation used only to initialize Suite E. Its optimum is
// never a reported lower bound. The common forest pricer certifies its prices.
inline void recoverE(Master& task,int seed) {
    auto &m=task.m;int n=m.n,L=m.L,P=m.P;auto counts=m.counts(task.h);
    vector<int> caps(P*L,0);Simplex lp(n+P*L,caps,10000);
    struct Pattern{int u,a;Ids team;};vector<Pattern> vars(lp.n,{-1,-1,{}});
    vector<vector<I>> cheapest(P,vector<I>(L));
    vector<vector<Ids>> ordered(P,vector<Ids>(L));
    for(int p=0;p<P;++p)for(int a=0;a<L;++a){
        auto& rs=ordered[p][a];rs=m.copies[p];
        require(!m.users[p].empty(),"unused E profile");
        int u=m.users[p][0];sort(rs.begin(),rs.end(),[&](int x,int y){return pair(m.c[u][x][a],x)<pair(m.c[u][y][a],y);});
        cheapest[p][a]=narrow(m.c[u][rs[0]][a]);
        int id=p*L+a, t=0;I surcharge=0;
        auto put=[&](){Sparse a{{n+id,1}};if(t)a.emplace_back(n+P*L+id,-t);lp.add(move(a),surcharge);vars.push_back({-1,-1,{}});};
        put();for(int r:rs){I beta=narrow(m.c[u][r][a])-cheapest[p][a];t+=counts[a];surcharge+=counts[a]*beta;put();}
    }
    for(int u=0;u<n;++u){
        auto &eligible=m.tasks[u].eligible;require(eligible.size()<=15,"compact seed requires small E menus");
        for(unsigned mask=1;mask<(1u<<eligible.size());++mask){
            Z cover=0;Ids ps;for(int i=0;i<int(eligible.size());++i)if(mask>>i&1){ps.push_back(eligible[i]);cover|=m.profiles[eligible[i]];}
            if((cover&m.req[u])!=m.req[u])continue;
            bool minimal=true;for(int p:ps){Z other=0;for(int q:ps)if(p!=q)other|=m.profiles[q];if((other&m.req[u])==m.req[u])minimal=false;}
            if(!minimal)continue;
            for(int a=0;a<L;++a)if(m.av[u][a]&&counts[a]){
                Sparse col{{u,1}};I fee=narrow(m.d[u][a]);
                for(int p:ps){fee+=narrow(m.c[u][ordered[p][a][0]][a]);col.emplace_back(n+P*L+p*L+a,1);}
                lp.add(move(col),fee);vars.push_back({u,a,ps});}
        }
    }
    lp.solve([&]{task.check();});require(!lp.artificial(),"compact seed artificial");
    for(int r=0;r<m.R;++r)for(int a=0;a<L;++a)if(task.rm[r][a]>=0){
        int p=m.profile[r],u=m.users[p][0];I beta=narrow(m.c[u][r][a])-cheapest[p][a];
        task.seedpi[task.rm[r][a]]=max(0LL,llround(D*(-lp.dual[n+P*L+p*L+a]-beta)));}
    vector<vector<pair<Pattern,double>>> choices(n);
    for(int i=0;i<lp.n;++i)if(lp.x[i]>1e-8&&vars[lp.basis[i]].u>=0){
        auto v=vars[lp.basis[i]];choices[v.u].emplace_back(v,lp.x[i]);}
    mt19937 rng(seed);
    for(int rep=0;rep<40;++rep){
        vector<Pattern> picks;for(int u=0;u<n;++u){
            vector<double> weights;for(auto& a:choices[u])weights.push_back(a.second);
            require(!weights.empty(),"compact seed lacks task");
            picks.push_back(choices[u][discrete_distribution<int>(weights.begin(),weights.end())(rng)].first);}
        shuffle(picks.begin(),picks.end(),rng);stable_sort(picks.begin(),picks.end(),[](auto&x,auto&y){return x.team.size()>y.team.size();});
        Plan a(n);vector<Ids> used(task.h,Ids(P));bool ok=true;
        for(auto& v:picks){int chosen=-1;tuple<I,int,unsigned> best;
            for(int s=0;s<task.h;++s)if(m.label(s)==v.a){
                I fee=0;int load=0;bool fits=true;
                for(int p:v.team){int k=used[s][p];if(k==int(ordered[p][v.a].size())){fits=false;break;}
                    fee+=narrow(m.c[v.u][ordered[p][v.a][k]][v.a]);load+=k;}
                tuple<I,int,unsigned> key{fee,load,rng()};if(fits&&(chosen<0||key<best)){best=key;chosen=s;}}
            if(chosen<0){ok=false;break;}
            a[v.u].slot=chosen;for(int p:v.team)a[v.u].robots.push_back(ordered[p][v.a][used[chosen][p]++]);}
        if(ok){task.attain(a);
            double heuristicObjective=0;for(int i=0;i<lp.n;++i)heuristicObjective+=lp.x[i]*lp.cost[lp.basis[i]];
            if(abs(double(task.ub)-heuristicObjective)<1e-7)break;}}
    if(!task.best.empty())for(int i=0;i<int(task.blocks.size());++i){
        Plan local;for(int u:task.parts[i].first)local.push_back(task.best[u]);task.add(i,task.column(i,local));}
}
}

