#pragma once
#include "forest.hpp"
#include "simplex.hpp"
using namespace rf;
namespace bp {
using I=long long;
constexpr I D=252000;
I narrow(C v){require(v>=-C(1LL<<60) && v<=C(1LL<<60),"integer pricing envelope");return I(v);}
using Parts=vector<pair<Ids,Ids>>;
struct DSU {
    Ids p;explicit DSU(int n):p(n){iota(p.begin(),p.end(),0);}
    int root(int x){while(p[x]!=x){p[x]=p[p[x]];x=p[x];}return x;}
    bool append(const Ids& ids){set<int> roots;for(int x:ids)if(!roots.insert(root(x)).second)return false;
        for(int x:roots)p[x]=*roots.begin();return true;}
};
Parts partition(const Model&m,int level,bool suiteE) {
    auto forest=[&](const Ids& g,int skip){DSU d(m.P);for(int u:g)if(u!=skip&&!d.append(m.tasks[u].eligible))return false;return true;};
    auto cut=[&](Ids g){if(forest(g,-1))return -1;
        sort(g.begin(),g.end(),[&](int u,int v){return pair(m.tasks[u].w,u)<pair(m.tasks[v].w,v);});
        for(int u:g)if(m.tasks[u].w<=3&&forest(g,u))return u;return -2;};
    vector<Ids> groups;
    if(suiteE){
        Ids order(m.n);iota(order.begin(),order.end(),0);
        stable_sort(order.begin(),order.end(),[&](int u,int v){return m.tasks[u].eligible.size()<m.tasks[v].eligible.size();});
        vector<DSU> trees;
        for(int u:order){size_t i=0;while(i<trees.size()&&!trees[i].append(m.tasks[u].eligible))++i;
            if(i==trees.size()){trees.emplace_back(m.P);trees.back().append(m.tasks[u].eligible);groups.emplace_back();}
            groups[i].push_back(u);}
    }else{
        vector<set<int>> adj(m.n);
        for(auto& us:m.users)for(int u:us)for(int v:us)if(u!=v)adj[u].insert(v);
        set<Ids> triples,pairs;
        for(int u=0;u<m.n;++u)for(int v:adj[u])if(u<v){
            if(!forest({u,v},-1))pairs.insert({u,v});
            for(int w:adj[v])if(v<w&&adj[u].contains(w)&&!forest({u,v,w},-1))triples.insert({u,v,w});}
        set<int> todo;for(int u=0;u<m.n;++u)todo.insert(u);
        for(auto* cs:{&triples,&pairs})for(auto& g:*cs)if(all_of(g.begin(),g.end(),[&](int u){return todo.contains(u);})&&cut(g)!=-2){
            groups.push_back(g);for(int u:g)todo.erase(u);}
        for(int u:todo){vector<pair<int,int>> rank;
            for(int k=0;k<int(groups.size());++k){auto& g=groups[k];int h=count_if(g.begin(),g.end(),[&](int v){return adj[u].contains(v);});
                if(h&&g.size()<6)rank.emplace_back(-h,k);}
            sort(rank.begin(),rank.end());bool added=false;
            for(auto [_,k]:rank){auto g=groups[k];g.push_back(u);if(cut(g)!=-2){groups[k]=g;added=true;break;}}
            if(!added)groups.push_back({u});}
        if(level==0){vector<Ids> fragments;
            for(auto& g:groups){vector<Ids> local;for(int u:g){bool found=false;
                for(auto& a:local){auto b=a;b.push_back(u);if(forest(b,-1)){a=b;found=true;break;}}
                if(!found)local.push_back({u});} fragments.insert(fragments.end(),local.begin(),local.end());}groups=move(fragments);}
    }
    Parts out;for(auto &g:groups){int k=cut(g);require(k!=-2,"invalid partition");Ids c;if(k>=0)c.push_back(k);out.emplace_back(g,c);}return out;
}
struct Row {int robot=-1, type=-1, slot=-1, cap=1;Ids clique;};
struct Column {I fee=0;Plan plan;map<int,int> use;};
using Off=set<pair<int,int>>;
struct Block {
    Ids tasks,robots,cut,origin;
    Model b;vector<vector<C>> d0;vector<vector<vector<C>>> c0;
    vector<vector<bool>> seat0;
    vector<tuple<int,int,int>> copyRows,taskRows;
    Block(const Model&m,const pair<Ids,Ids>& part,bool split,int h):tasks(part.first) {
        set<int> relevant;
        for(int u:tasks)for(int p:m.tasks[u].eligible)relevant.insert(m.copies[p].begin(),m.copies[p].end());
        robots.assign(relevant.begin(),relevant.end());
        for(int u:part.second)cut.push_back(find(tasks.begin(),tasks.end(),u)-tasks.begin());
        b.n=tasks.size();b.R=robots.size();b.scale=D;b.horizon=h;
        for(int s=0;s<h;++s){int a=m.label(s),i=split?s:a;
            if(i==int(origin.size())){origin.push_back(a);b.labels.push_back(split?to_string(s):m.labels[a]);}
            if(!b.runs.empty()&&b.runs.back().a==i)++b.runs.back().len;else b.runs.push_back({i,s,1});}
        b.L=origin.size();
        for(int r:robots){b.rows.push_back(m.rows[r]);b.seat.emplace_back();for(int a:origin)b.seat.back().push_back(m.seat[r][a]);}
        b.profiles=b.rows;sort(b.profiles.begin(),b.profiles.end());b.profiles.erase(unique(b.profiles.begin(),b.profiles.end()),b.profiles.end());
        b.P=b.profiles.size();b.copies.resize(b.P);
        for(int r=0;r<b.R;++r){int p=lower_bound(b.profiles.begin(),b.profiles.end(),b.rows[r])-b.profiles.begin();b.profile.push_back(p);b.copies[p].push_back(r);}
        for(int u:tasks){b.req.push_back(m.req[u]);b.av.emplace_back();b.d.emplace_back();b.c.emplace_back(b.R);
            for(int a:origin){b.av.back().push_back(m.av[u][a]);b.d.back().push_back(narrow(m.d[u][a])*C(D));
                for(int r=0;r<b.R;++r)b.c.back()[r].push_back(narrow(m.c[u][robots[r]][a])*C(D));}}
        b.normalize();b.prices();require(valid_cut(b,cut),"invalid frozen block cut");c0=b.c;d0=b.d;seat0=b.seat;
    }
    void bind(const vector<Row>& rows) {
        for(int k=0;k<int(rows.size());++k){auto& row=rows[k];
            if(row.robot>=0){auto r=lower_bound(robots.begin(),robots.end(),row.robot);
                if(r!=robots.end()&&*r==row.robot)for(int j=0;j<b.L;++j)if(origin[j]==row.type && (row.slot<0 || j==row.slot))copyRows.emplace_back(k,r-robots.begin(),j);
            }else {for(int u:row.clique){auto it=find(tasks.begin(),tasks.end(),u);if(it!=tasks.end())taskRows.emplace_back(k,it-tasks.begin(),row.slot);}}
        }
    }
    pair<I,Plan> price(const vector<I>& pi,const Off& off,optional<Clock::time_point> end={}) {
        b.c=c0;b.d=d0;b.seat=seat0;
        for(auto [r,s]:off){int i=lower_bound(robots.begin(),robots.end(),r)-robots.begin();require(i<b.R&&robots[i]==r,"invalid seat restriction");b.seat[i][s]=false;}
        for(auto [k,r,a]:copyRows)if(pi[k])for(int u=0;u<b.n;++u)b.c[u][r][a]+=pi[k];
        for(auto [k,u,a]:taskRows)b.d[u][a]+=pi[k];
        b.prices();Options opt;opt.cut="supplied";opt.supplied=cut;opt.end=end;
        auto ans=Engine(b,b.horizon,opt).solve();
        if(ans.status=="INFEASIBLE")return {0,{}};
        require(ans.status=="OPTIMAL","rf::Engine pricing "+ans.status);
        for(auto& c:ans.plan)for(int& r:c.robots)r=robots.at(r);
        return {narrow(ans.cost),move(ans.plan)};
    }
};
}

