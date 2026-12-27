#include "master.hpp"
using namespace bp;
int main(){
    string line;getline(cin,line);auto q=parse_json(line).as_object();
    auto start=Clock::now();
    Master m(q.at("problem").as_object(),integer(q.at("h")),1,false,false,start,60);
    m.plant(q.at("diagnostic_incumbent").as_object());
    vector<Off> off(m.blocks.size());
    for(auto& z:q.at("off").as_array())off[integer(z.at(0))].emplace(integer(z.at(1)),integer(z.at(2)));
    vector<I> pi(m.rows.size());
    auto zero=m.price(pi,off);m.record(pi,off,zero);
    auto closure=m.cg(off,pi,false,true);
    require(!closure.closedLP && m.ceiling(closure.p.lb)>=m.ub && !m.nodeCompatible(m.best,off),"R2A child closure classification");
    for(auto& z:q.at("prices").as_array()){
        int r=integer(z.at(0)),a=integer(z.at(1)),s=integer(z.at(2));
        int k=(s<0)?m.rm[r][a]:m.slotRow[r][s];
        if(s<0){
            bool split=false;
            for(auto& block:off)for(auto [rr,ss]:block)if(rr==r&&m.m.label(ss)==a)split=true;
            if(split){for(int ss=0;ss<m.h;++ss)if(m.m.label(ss)==a)pi[m.slotRow[r][ss]]=D*integer(z.at(3));continue;}
        }
        pi.at(k)=D*integer(z.at(3));
    }
    auto tightened=m.price(pi,off);m.record(pi,off,tightened);
    j::array parts,rows;
    for(auto& [g,c]:m.parts)parts.emplace_back(j::array{arr(g),arr(c)});
    for(auto& r:m.rows)rows.emplace_back(j::array{r.robot,r.type,r.slot,r.cap,arr(r.clique)});
    cout<<j::serialize(j::object{{"zero_num",zero.lb},{"tightened_num",tightened.lb},
        {"child_lp_closed",closure.closedLP},{"child_fathomed_ub",m.ceiling(closure.p.lb)>=m.ub},
        {"global_inc_compatible",m.nodeCompatible(m.best,off)},{"rows",rows},{"parts",parts},{"ledger",m.ledger}})<<'\n';
}

