// Compile against the frozen Phase-1 headers. Every pricing call uses rf::Engine.
#include "guided.hpp"
using namespace rf;
constexpr int PRICE_SCALE = 252000;
struct UnionFind {
    Ids parent;
    explicit UnionFind(int n):parent(n){iota(parent.begin(),parent.end(),0);}
    int root(int p){while(parent[p]!=p){parent[p]=parent[parent[p]];p=parent[p];}return p;}
    bool append(const Ids &neighbors){
        set<int> roots;
        for(int p:neighbors) if(!roots.insert(root(p)).second) return false;
        if(!roots.empty()) for(int x:roots) parent[x]=*roots.begin();
        return true;
    }
};
vector<Ids> partition(const Model &m){
    Ids order(m.n); iota(order.begin(),order.end(),0);
    stable_sort(order.begin(),order.end(),[&](int u,int v){return m.tasks[u].eligible.size()<m.tasks[v].eligible.size();});
    vector<Ids> groups; vector<UnionFind> trees;
    for(int u:order){
        int k=0; while(k<int(trees.size()) && !trees[k].append(m.tasks[u].eligible)) ++k;
        if(k==int(trees.size())){
            trees.emplace_back(m.P);require(trees.back().append(m.tasks[u].eligible),"singleton cycle");
            groups.emplace_back();
        }
        groups[k].push_back(u);
    }
    return groups;
}
Model restrict_block(const Model &m,const Ids &tasks,const vector<Slot> &reps,bool split,
                     const vector<Ids> &price){
    Model b; b.n=tasks.size();b.R=m.R;b.P=m.P;b.rows=m.rows;
    b.profiles=m.profiles;b.copies=m.copies;b.profile=m.profile;b.scale=m.scale*PRICE_SCALE;
    b.horizon=reps.size(); Ids origin;
    if(split){
        for(int s=0;s<int(reps.size());++s){
            origin.push_back(reps[s].a);b.labels.push_back(to_string(s));b.runs.push_back({s,s,1});
        }
    }else{
        b.labels=m.labels;origin.resize(m.L);iota(origin.begin(),origin.end(),0);
        for(int s=0;s<int(reps.size());++s){
            int a=reps[s].a;
            if(!b.runs.empty() && b.runs.back().a==a)++b.runs.back().len;
            else b.runs.push_back({a,s,1});
        }
    }
    b.L=origin.size(); b.seat.resize(m.R);
    for(int r=0;r<m.R;++r) for(int a:origin)b.seat[r].push_back(m.seat[r][a]);
    for(int u:tasks){
        b.req.push_back(m.req[u]);b.av.emplace_back();b.d.emplace_back();b.c.emplace_back(m.R);
        for(int j=0;j<b.L;++j){
            int a=origin[j];b.av.back().push_back(m.av[u][a]);b.d.back().push_back(m.d[u][a]*PRICE_SCALE);
            for(int r=0;r<m.R;++r){
                require(price.at(r).at(j)>=0,"negative multiplier");
                b.c.back()[r].push_back(m.c[u][r][a]*PRICE_SCALE+price[r][j]*m.scale.convert_to<C>());
            }
        }
    }
    b.normalize();b.prices();return b;
}
j::object price_blocks(const Model &m,H h,const vector<Ids>& groups,const j::object &q){
    auto reps=slots(m,h);
    bool split=q.at("kind").as_string()=="slot";
    vector<Ids> price; for(auto &r:q.at("prices").as_array())price.push_back(ids(r));
    j::array columns; C total=0,charge=0; int conflicts=0;
    vector<Ids> used(m.R,Ids(reps.size()));
    for(const auto &g:groups){
        if(g.empty())continue;
        Model b=restrict_block(m,g,reps,split,price);
        Options opt;opt.mode="additive";opt.cut="supplied";
        Engine engine(b,b.horizon,opt);auto ans=engine.solve();
        require(ans.status=="OPTIMAL","block failed exact pricing: "+ans.status);
        total+=ans.cost;
        j::array calls;
        for(int j=0;j<b.n;++j){
            const auto &v=ans.plan[j];
            for(int r:v.robots)++used[r][v.slot];
            calls.emplace_back(j::array{g[j],v.slot,arr(v.robots)});
        }
        columns.emplace_back(j::object{{"cost",b.price(ans.cost)},{"calls",calls}});
    }
    for(int r=0;r<m.R;++r) for(int s=0;s<int(reps.size());++s){
        int a=reps[s].a;
        if(m.seat[r][a]) charge+=price[r][split?s:a]*m.scale.convert_to<C>();
        conflicts+=max(used[r][s]-1,0);
    }
    return {{"lb",Rat(Z(total-charge),m.scale*PRICE_SCALE).str()},{"columns",columns},{"conflicts",conflicts}};
}
int main(){
    string line;
    try{
        require(bool(getline(cin,line)),"missing init");
        auto init=parse_json(line).as_object();Model m(init.at("problem").as_object());H h=integer(init.at("deadline"));
        auto groups=partition(m);
        j::array parts;for(auto &g:groups)parts.emplace_back(arr(g));
        cout<<j::serialize(j::object{{"groups",parts}})<<endl;
        while(getline(cin,line)){
            auto q=parse_json(line).as_object();
            if(q.contains("guide")){
                h1_guide=ids(q.at("guide"));require(int(h1_guide.size())==m.n,"guide size");
                auto res=heuristic(m,h,"RF-LNS",stod(atom(q.at("seconds"))),integer(q.at("seed")));
                cout<<j::serialize(res)<<endl;
            }else if(q.contains("unguided")){
                h1_guide.clear();auto res=heuristic(m,h,"RF-LNS",stod(atom(q.at("seconds"))),integer(q.at("seed")));
                cout<<j::serialize(res)<<endl;
            }else cout<<j::serialize(price_blocks(m,h,groups,q))<<endl;
        }
    }catch(exception &e){cerr<<e.what()<<endl;return 1;}
}

