#pragma once
#include "blocks.hpp"
namespace bp {
struct GridStall : std::runtime_error { GridStall():std::runtime_error("unresolved restricted master"){} };
struct Master {
    Model m;int h;bool suiteE;
    Parts parts;vector<Block> blocks;vector<Row> rows;vector<Ids> rm, slotRow;
    vector<vector<Column>> pool;vector<set<Ids>> seen;Ids owner;vector<Ids> membership;
    vector<I> seedpi;
    I ub=(1LL<<60);Plan best;
    Clock::time_point start,end;
    int priceCalls=0,nodes=0,iterations=0,pivots=0,lpCalls=0,nodeAdds=0,nodePivots=0;
    double lpSeconds=0;vector<double> lpTimes;Ids lpSizes;
    j::array ledger;
    int childExact=0,childEarly=0;
#ifdef RF_TRACE
    j::array negativeTrace;
#endif
    Master(const j::object& raw,int horizon,int level,bool cuts,bool e,Clock::time_point t,double budget):
        m(raw),h(horizon),suiteE(e),parts(partition(m,level,e)),rm(m.R,Ids(m.L,-1)),slotRow(m.R,Ids(e?0:horizon,-1)),owner(m.n,-1),membership(m.n),start(t),
        end(t+chrono::duration_cast<Clock::duration>(chrono::duration<double>(budget))) {
        require(m.scale==1 && m.additive && h>0 && h<=m.horizon,"integral additive costs and bounded horizon required");
        vector<set<int>> owners(m.R);
        for(int i=0;i<int(parts.size());++i){blocks.emplace_back(m,parts[i],!suiteE,h);
            for(int u:parts[i].first)owner[u]=i;
            for(int r:blocks.back().robots)owners[r].insert(i);}
        auto counts=m.counts(h);
        for(int r=0;r<m.R;++r)for(int a=0;a<m.L;++a)if(owners[r].size()>1&&m.seat[r][a]&&counts[a]){
            rm[r][a]=rows.size();rows.push_back({r,a,-1,int(counts[a]),{}});}
        // The catalogue has stable IDs. Each node activates exactly one representation per copy/type.
        if(!suiteE)for(int r=0;r<m.R;++r)for(int s=0;s<h;++s){
            int a=m.label(s);
            if(rm[r][a]>=0){slotRow[r][s]=rows.size();rows.push_back({r,a,s,1,{}});}
        }
        if(cuts){
            vector<set<int>> adj(m.n);
            for(int r=0;r<m.R;++r)if(m.copies[m.profile[r]].size()==1){
                Ids forced;
                for(int u:m.users[m.profile[r]])if(bit(m.tasks[u].forced,m.profile[r]))forced.push_back(u);
                for(int u:forced)for(int v:forced)if(u!=v)adj[u].insert(v);}
            // All maximal cliques of size >=3 in these sparse conflict graphs.
            function<void(Ids,set<int>,set<int>)> visit=[&](Ids cur,set<int> p,set<int> x){
                if(p.empty()&&x.empty()&&cur.size()>=3){
                    set<int> os;for(int u:cur)os.insert(owner[u]);if(os.size()>1){
                        for(int s=0;s<h;++s){int k=rows.size();rows.push_back({-1,-1,s,1,cur});for(int u:cur)membership[u].push_back(k);}}}
                while(!p.empty()){int u=*p.begin();p.erase(u);set<int> pp,xx;
                    set_intersection(p.begin(),p.end(),adj[u].begin(),adj[u].end(),inserter(pp,pp.begin()));
                    set_intersection(x.begin(),x.end(),adj[u].begin(),adj[u].end(),inserter(xx,xx.begin()));
                    auto a=cur;a.push_back(u);visit(a,pp,xx);x.insert(u);}};
            set<int> vertices;for(int u=0;u<m.n;++u)vertices.insert(u);visit({},vertices,{});
        }
        pool.resize(blocks.size());seen.resize(blocks.size());seedpi.resize(rows.size());
        for(auto& b:blocks)b.bind(rows);
    }
    void check()const{if(Clock::now()>=end)throw Limit();}
    Column column(int i,const Plan& plan)const{
        Column c;c.plan=plan;
        for(int j=0;j<int(plan.size());++j){auto& e=plan[j];int u=parts[i].first[j],a=m.label(e.slot);
            c.fee+=narrow(m.d[u][a]);for(int r:e.robots){c.fee+=narrow(m.c[u][r][a]);if(rm[r][a]>=0){++c.use[rm[r][a]];if(!suiteE)++c.use[slotRow[r][e.slot]];}}
            for(int k:membership[u])if(e.slot==rows[k].slot)++c.use[k];}
        return c;
    }
    bool add(int i,const Column& c){Ids key;for(auto& e:c.plan){key.push_back(e.slot);key.push_back(e.robots.size());key.insert(key.end(),e.robots.begin(),e.robots.end());}
        if(!seen[i].insert(key).second)return false;pool[i].push_back(c);return true;}
    bool compatible(const Column& c,const Off& off)const{
        for(auto&e:c.plan)for(int r:e.robots)if(off.contains({r,e.slot}))return false;return true;}
    bool valid(const Plan& plan) const {
        if(int(plan.size())!=m.n)return false;
        set<pair<int,H>> used;
        for(int u=0;u<m.n;++u){auto& v=plan[u];if(v.slot<0||v.slot>=h||!m.av[u][m.label(v.slot)])return false;
            for(int r:v.robots)if(!m.seat[r][m.label(v.slot)]||!used.emplace(r,v.slot).second)return false;}
        return true;
    }
    void attain(const Plan& plan){if(!valid(plan))return;I val=narrow(evaluate(m,plan));if(val<ub){ub=val;best=plan;}}
    void plant(const j::object& sol){
        Plan a(m.n);
        for(auto& e:sol.at("plan").as_array())a.at(integer(e.at("task")))={integer(e.at("slot")),ids(e.at("robots"))};
        attain(a);require(ub==integer(sol.at("cost")),"invalid initial cost");
        for(int i=0;i<int(blocks.size());++i){Plan local;for(int u:parts[i].first)local.push_back(a[u]);add(i,column(i,local));}
    }
    // Kempe interchanges on fixed physical teams. Every proposed plan is checked before acceptance.
    void improve(){
        if(best.empty())return;
        for(int repeat=0;repeat<8;++repeat){I initial=ub;
            for(int s=0;s<h;++s)for(int t=s+1;t<h;++t){
                DSU d(m.n);map<int,int> users;
                for(int u=0;u<m.n;++u)if(best[u].slot==s||best[u].slot==t)for(int r:best[u].robots){
                    if(users.contains(r))d.p[d.root(u)]=d.root(users[r]);else users[r]=u;}
                map<int,Ids> comp;for(int u=0;u<m.n;++u)if(best[u].slot==s||best[u].slot==t)comp[d.root(u)].push_back(u);
                for(auto& [_,g]:comp){Plan test=best;for(int u:g)test[u].slot=s+t-test[u].slot;attain(test);}
            }if(initial==ub)break;}
    }
    struct Pricing{I lb=0;bool feasible=true;vector<Column> cols;vector<I> minima;};
    Pricing price(const vector<I>& pi,const vector<Off>& off){
        Pricing p;
        for(int i=0;i<int(blocks.size());++i){check();++priceCalls;
            auto [minimum,plan]=blocks[i].price(pi,off[i],end);
            if(plan.empty()){p.feasible=false;p.minima.push_back(0);break;}
            auto c=column(i,plan);C verify=C(c.fee)*D;
            for(auto [k,a]:c.use)verify+=C(a)*pi[k];require(verify==minimum,"pricing mismatch");
            p.lb=narrow(C(p.lb)+minimum);p.minima.push_back(minimum);p.cols.push_back(move(c));}
        for(int k=0;k<int(rows.size());++k)p.lb=narrow(C(p.lb)-C(pi[k])*rows[k].cap);
        return p;
    }
    int record(const vector<I>& pi,const vector<Off>& off,const Pricing& p){
        j::array prices,restr,mins;
        for(int k=0;k<int(pi.size());++k)if(pi[k])prices.emplace_back(j::array{k,pi[k]});
        for(int i=0;i<int(off.size());++i)for(auto [r,s]:off[i])restr.emplace_back(j::array{i,r,s});
        for(I a:p.minima)mins.emplace_back(a);
        ledger.emplace_back(j::object{{"pi",prices},{"off",restr},{"min",mins},{"lb",p.feasible?j::value(p.lb):j::value(nullptr)},{"infeasible",!p.feasible}});
        return int(ledger.size())-1;
    }
    Plan assemble(const vector<Column>& cols)const{Plan p(m.n);for(int i=0;i<int(cols.size());++i)for(int j=0;j<int(cols[i].plan.size());++j)p[parts[i].first[j]]=cols[i].plan[j];return p;}
    tuple<int,int,int,int> conflict(const vector<Column>& cols)const{
        map<pair<int,int>,int> used;for(int i=0;i<int(cols.size());++i)for(auto& c:cols[i].plan)for(int r:c.robots){
            pair<int,int> seat={r,c.slot};if(used.contains(seat))return {r,c.slot,used[seat],i};used[seat]=i;}
        return {-1,-1,-1,-1};
    }
    I ceiling(I v)const{return v/D+(v%D>0);}
    struct Node {Pricing p;vector<I> pi;int cert=-1;bool closedLP=false;};
    j::array rootBasis;int rootCert=-1;I rootLB=-(1LL<<60);bool rootClosed=false;
    Node cg(const vector<Off>& off,vector<I> pi,bool root,bool allowPrune){
        int n=blocks.size();
        set<pair<int,int>> split;
        for(const auto& restrictions:off)for(auto [r,s]:restrictions)split.emplace(r,m.label(s));
        vector<int> caps,active(rows.size(),-1);
        for(int k=0;k<int(rows.size());++k){
            const auto& row=rows[k];
            if(row.robot>=0 && split.contains({row.robot,row.type})!=(row.slot>=0))continue;
            active[k]=caps.size();caps.push_back(row.cap);
        }
        // Lift a parent's symmetric multiplier equally onto the replacement slot rows.
        for(auto [r,a]:split){
            int k=rm[r][a];require(k>=0,"branch on nonshared row");
            for(int s=0;s<h;++s)if(m.label(s)==a)pi[slotRow[r][s]]+=pi[k];
            pi[k]=0;
        }
        Simplex lp(n,caps,10000);vector<pair<int,int>> index(lp.n,{-1,-1});
        vector<set<pair<I,map<int,int>>>> local(n);
        auto insert=[&](int i,int j){auto& c=pool[i][j];if(!compatible(c,off[i]))return;
            map<int,int> use;
            for(auto [k,v]:c.use)if(active[k]>=0)use[active[k]]=v;
            if(!local[i].emplace(c.fee,use).second)return;
            Sparse a{{i,1}};for(auto [k,v]:use)a.emplace_back(n+k,v);lp.add(move(a),c.fee);index.emplace_back(i,j);};
        for(int i=0;i<n;++i)for(int j=0;j<int(pool[i].size());++j)insert(i,j);
        I primal=(1LL<<60);j::array basis;Node bestNode;
        auto closeMix=[&](){
            bestNode.closedLP=true;
            ledger[bestNode.cert].as_object()["lp_basis"]=basis;
            if(root){rootClosed=true;rootBasis=basis;}
        };
        for(int round=0;;++round){
            auto p=price(pi,off);++iterations;
            if(!p.feasible){Node x;x.p=move(p);x.cert=record(pi,off,x.p);return x;}
            attain(assemble(p.cols));
            if(bestNode.cert<0||p.lb>bestNode.p.lb){
                bestNode={p,pi,record(pi,off,p)};
                if(root){rootCert=bestNode.cert;rootLB=p.lb;}
            }
            if(primal==bestNode.p.lb){closeMix();return bestNode;}
            if(C(ub)*D==bestNode.p.lb && nodeCompatible(best,off)){
                bestNode.closedLP=true;
                ledger[bestNode.cert].as_object()["lp_inc"]=emit(m,{"FEASIBLE",ub,best});
                if(root)rootClosed=true;
                return bestNode;
            }
            if(allowPrune&&ceiling(bestNode.p.lb)>=ub)return bestNode;
            int added=0;
            for(int i=0;i<n;++i)if(add(i,p.cols[i])){
                auto before=index.size();insert(i,pool[i].size()-1);added+=int(index.size()>before);
#ifdef RF_TRACE
                if(!root&&round>0&&index.size()>before&&negativeTrace.size()<8){
                    I alpha=llround(D*lp.dual[i]);
                    if(p.minima[i]<alpha)negativeTrace.emplace_back(j::object{
                        {"cert",record(pi,off,p)},{"block",i},{"rmp_alpha_num",alpha},
                        {"minimum_num",p.minima[i]},{"reduced_num",p.minima[i]-alpha},{"round",round}});
                }
#endif
            }
            if(!root)nodeAdds+=added;
            auto tick=Clock::now();int prior=lp.pivots;lp.solve([&]{check();});
            double sec=chrono::duration<double>(Clock::now()-tick).count();lpSeconds+=sec;lpTimes.push_back(sec);lpSizes.push_back(lp.n);++lpCalls;pivots+=lp.pivots-prior;if(!root)nodePivots+=lp.pivots-prior;
            vector<I> next(rows.size());
            for(int k=0;k<int(rows.size());++k)if(active[k]>=0)next[k]=llround(D*max(0.,-lp.dual[n+active[k]]));
            vector<vector<pair<I,int>>> picks(n);
            vector<I> mass(n),usage(rows.size());I value=0;j::array support;
            for(int s=0;s<lp.n;++s)if(lp.x[s]>1e-9&&lp.basis[s]>=lp.n){
                auto [i,j]=index[lp.basis[s]];I w=llround(lp.x[s]*D);if(w<=0)continue;auto& c=pool[i][j];picks[i].emplace_back(w,j);mass[i]+=w;value=narrow(C(value)+C(w)*c.fee);
                for(auto [k,a]:c.use)usage[k]+=w*a;
                j::array calls;for(auto&e:c.plan)calls.emplace_back(j::array{e.slot,arr(e.robots)});
                support.emplace_back(j::array{i,w,calls});}
            bool valid=all_of(mass.begin(),mass.end(),[](I x){return x==D;});
            for(int k=0;k<int(rows.size());++k)if(active[k]>=0)valid&=usage[k]<=D*rows[k].cap;
            if(valid && !root)roundSupport(picks);
            if(valid&&value<primal){primal=value;basis=move(support);}
            if(primal==bestNode.p.lb){closeMix();return bestNode;}
            if(!added&&next==pi){return bestNode;}pi=move(next);
        }
    }
    bool nodeCompatible(const Plan& plan,const vector<Off>& off)const{
        if(int(plan.size())!=m.n)return false;
        for(int u=0;u<m.n;++u)for(int r:plan[u].robots)
            if(off[owner[u]].contains({r,plan[u].slot}))return false;
        return true;
    }
    void roundSupport(vector<vector<pair<I,int>>>& choices){
        set<pair<int,H>> used;
        Plan plan(m.n);
        Ids order(choices.size());iota(order.begin(),order.end(),0);
        stable_sort(order.begin(),order.end(),[&](int i,int j){return choices[i].size()<choices[j].size();});
        for(int i:order){
            auto& candidates=choices[i];sort(candidates.rbegin(),candidates.rend());
            bool found=false;
            for(auto [w,j]:candidates){
                auto& col=pool[i][j];bool fits=true;
                for(auto& v:col.plan)for(int r:v.robots)if(used.contains({r,v.slot}))fits=false;
                if(!fits)continue;
                for(int k=0;k<int(col.plan.size());++k){
                    auto& v=col.plan[k];plan[parts[i].first[k]]=v;
                    for(int r:v.robots)used.emplace(r,v.slot);
                }
                found=true;break;
            }
            if(!found)return;
        }
        attain(plan);
    }
    j::array tree;
    struct Work {vector<Off> off;vector<I> pi;I inherited;};
    void search(const vector<Off>& unrestricted,Node root,bool reopt){
        map<int,Work> pending;
        set<pair<I,int>> byBound;
        auto push=[&](Work w){
            int id=tree.size();tree.emplace_back(j::object{{"action","open"}});
            byBound.emplace(w.inherited,id);pending.emplace(id,move(w));return id;
        };
        push({unrestricted,root.pi,root.p.lb});
        while(!byBound.empty()){
            check();
            int id=(nodes%8==7)?pending.rbegin()->first:byBound.begin()->second;
            Work w=move(pending.at(id));pending.erase(id);byBound.erase({w.inherited,id});
            ++nodes;
            auto& tr=tree[id].as_object();
            if(id && ceiling(w.inherited)>=ub){
                tr["action"]="inherited_bound";tr["ub_at_fathom"]=ub;
                tr["child_fathomed_ub"]=true;tr["child_lp_closed"]=false;++childEarly;continue;
            }
            Node node;
            if(!id)node=move(root);
            else if(reopt)node=cg(w.off,move(w.pi),false,true);
            else{node.pi=move(w.pi);node.p=price(node.pi,w.off);node.cert=record(node.pi,w.off,node.p);}
            tr["cert"]=node.cert;
            if(id){tr["child_lp_closed"]=node.closedLP;tr["child_fathomed_ub"]=false;childExact+=node.closedLP;}
            if(!node.p.feasible){tr["action"]="infeasible";continue;}
            I bound=max(w.inherited,node.p.lb);
            auto prune=[&](){
                if(ceiling(bound)<ub)return false;
                tr["action"]="bound";tr["ub_at_fathom"]=ub;
                if(id){tr["child_fathomed_ub"]=true;++childEarly;}
                return true;
            };
            attain(assemble(node.p.cols));
            if(prune())continue;
            auto [r,s,i,j]=conflict(node.p.cols);
            if(r<0){
                auto free=price(vector<I>(rows.size()),w.off);
                require(free.feasible,"inconsistent feasibility");
                tr["zero"]=record(vector<I>(rows.size()),w.off,free);
                bound=max(bound,free.lb);
                tie(r,s,i,j)=conflict(free.cols);
                if(r<0){attain(assemble(free.cols));require(prune(),"zero optimality");continue;}
                if(prune())continue;
            }
            require(i!=j&&!w.off[i].contains({r,s})&&!w.off[j].contains({r,s}),"branch progress");
            tr["action"]="split";tr["branch"]=j::array{r,s,i,j};
            for(int b:{i,j}){
                auto off=w.off;off[b].emplace(r,s);
                int child=push({move(off),node.pi,bound});
                tree[id].as_object()[b==i?"left":"right"]=child;
            }
        }
    }
    I treeBound()const{
        if(tree.empty())return rootLB;
        vector<I> vals(tree.size(),rootLB);
        for(int i=int(tree.size())-1;i>=0;--i){
            const auto& t=tree[i].as_object();
            for(auto key:{"cert","zero"})if(t.contains(key)){
                const auto& c=ledger[t.at(key).as_int64()].as_object();
                if(c.at("infeasible").as_bool())vals[i]=ub*D;
                else vals[i]=max(vals[i],I(c.at("lb").as_int64()));
            }
            if(t.contains("left")&&t.contains("right"))
                vals[i]=max(vals[i],min(vals[t.at("left").as_int64()],vals[t.at("right").as_int64()]));
        }
        return min(vals[0],ub*D);
    }
};
}
