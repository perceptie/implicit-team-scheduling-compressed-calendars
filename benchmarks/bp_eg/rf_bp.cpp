#include "recovery.hpp"
using namespace bp;
int main(int argc,char** argv){
    auto start=Clock::now();
    try{
        require(argc==3,"rf_bp METHOD BUDGET, JSON on stdin");string mode=argv[1];
        string line;getline(cin,line);auto q=parse_json(line).as_object();
        bool e=q.at("suiteE").as_bool();int h=integer(q.at("h"));
        Master task(q.at("problem").as_object(),h,mode=="cg0"?0:1,mode=="cc",e,start,stod(argv[2]));
        if(e)recoverE(task,integer(q.at("seed")));else task.plant(q.at("plant").as_object());
        bool search=mode=="bb"||mode=="bp"||mode=="cc",exhausted=false,timed=false,stalled=false;
        if(!e)task.improve();
        vector<Off> off(task.blocks.size());
        try{auto root=task.cg(off,task.seedpi,true,search);
            if(search){task.search(off,move(root),mode!="bb");exhausted=true;}
        }catch(const Limit&){timed=true;}catch(const GridStall&){stalled=true;}
        bool hasRoot=task.rootCert>=0;bool cert=hasRoot&&!task.best.empty()&&(task.ceiling(task.rootLB)>=task.ub||exhausted);
        j::array parts,rows,lpms,lprows;
        for(auto& [g,c]:task.parts)parts.emplace_back(j::array{arr(g),arr(c)});
        for(auto& r:task.rows)rows.emplace_back(j::array{r.robot,r.type,r.slot,r.cap,arr(r.clique)});
        for(double t:task.lpTimes)lpms.emplace_back(t*1000);
        for(int z:task.lpSizes)lprows.emplace_back(z);
        auto status=cert?"INTEGER_OPTIMAL":timed?"TIME_LIMIT":stalled?"GRID_STALL":task.rootClosed?"ROOT_EXACT":"GRID_STALL";
        j::object o{{"status",status},{"D",D},{"root_cert",task.rootCert},{"root_lp_exact",task.rootClosed},{"root_basis",task.rootBasis},
            {"integer_optimal",cert},{"tree_exhausted",exhausted},{"root_num",hasRoot?j::value(task.rootLB):j::value(nullptr)},
            {"inc",task.best.empty()?j::value(nullptr):j::value(emit(task.m,{"FEASIBLE",task.ub,task.best}))},{"parts",parts},{"rows",rows},
            {"ledger",move(task.ledger)},{"tree",move(task.tree)},{"iterations",task.iterations},{"nodes",task.nodes},{"price_calls",task.priceCalls},
            {"rmp_calls",task.lpCalls},{"rmp_ms",lpms},{"rmp_rows",lprows},{"pivots",task.pivots},{"child_pivots",task.nodePivots},{"child_added",task.nodeAdds},
            {"child_lp_closed",task.childExact},{"child_fathomed_ub",task.childEarly},
            {"global_dual_num",hasRoot?j::value(task.treeBound()):j::value(nullptr)},
            {"engine_s",chrono::duration<double>(Clock::now()-start).count()}};
#ifdef RF_TRACE
        if(!task.negativeTrace.empty())o["negative_trace"]=task.negativeTrace;
#endif
        cout<<j::serialize(o)<<'\n';
    }catch(exception& ex){cerr<<ex.what()<<'\n';return 1;}
}

