// Persistent block models. Each call instantiates a fresh exact rf::Engine;
// shift types have been split into actual slots for node-specific exclusions.
#include "forest.hpp"
using namespace rf;
namespace {
thread_local string output;
struct Block {
    Model model;
    Ids cut;
    explicit Block(const j::object& q):model(q.at("problem").as_object()),cut(ids(q.at("cut"))) {
        require(valid_cut(model,cut),"invalid task-side deletion certificate");
    }
    j::object price(const j::object& q) const {
        Model b=model;
        const Z den=exact_int(atom(q.at("den")));
        require(den>0,"invalid dual denominator");
        b.scale=model.scale*den;
        // All exact prices pass the archived scaled-arithmetic envelope.
        for(auto& row:b.d) for(auto& v:row) v=b.scaled(Rat(Z(v),model.scale));
        for(auto& task:b.c) for(auto& row:task) for(auto& v:row) v=b.scaled(Rat(Z(v),model.scale));
        for(auto& rec:q.at("pi").as_array()){
            int r=integer(rec.at(0)), a=integer(rec.at(1));Z n=exact_int(atom(rec.at(2)));
            require(n>=0,"negative price");
            for(int u=0;u<b.n;++u) b.c[u].at(r).at(a)=b.scaled(Rat(Z(model.c[u][r][a]),model.scale)+Rat(n,den));
        }
        for(auto& rec:q.at("off").as_array()) b.seat.at(integer(rec.at(0))).at(integer(rec.at(1)))=false;
        b.prices();
        Options opt;opt.mode="additive";opt.cut="supplied";opt.supplied=cut;
        Engine engine(b,b.horizon,opt);
        auto ans=engine.solve();
        if(ans.status=="INFEASIBLE")return {{"status",ans.status}};
        require(ans.status=="OPTIMAL","unsupported/nonoptimal pricing: "+ans.status);
        j::array calls;for(const auto& c:ans.plan) calls.emplace_back(j::array{c.slot,arr(c.robots)});
        return {{"status",ans.status},{"minimum",b.price(ans.cost)},{"calls",calls}};
    }
};
}
extern "C" {
void* vl_open(const char* raw){
    try{return new Block(parse_json(raw).as_object());}
    catch(const std::exception& e){output=e.what();return nullptr;}
}
const char* vl_last(){return output.c_str();}
const char* vl_price(void* ptr,const char* raw){
    try{output=j::serialize(static_cast<Block*>(ptr)->price(parse_json(raw).as_object()));}
    catch(const std::exception& e){output=j::serialize(j::object{{"status","ERROR"},{"error",e.what()}});}
    return output.c_str();
}
void vl_close(void* p){delete static_cast<Block*>(p);}
}
