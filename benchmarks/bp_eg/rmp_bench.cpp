#include "simplex.hpp"
#include <iostream>
#include <iomanip>
using namespace bp;
int main(int argc,char**){
    bool congested=argc>1;
    using clock=std::chrono::steady_clock;
    std::cout<<"rows,rep,cold_ms,warm_ms,cold_pivots,warm_pivots\n"<<std::setprecision(9);
    for(int n:{20,100,200,300,400})for(int repeat=0;repeat<25;++repeat){
        int m=n/2;std::vector<int> caps(m,1);
        Simplex lp(m,caps,10000);int opt=0;
        for(int u=0;u<m;++u){
            int fee=1+(u+repeat)%7;opt+=fee;
            lp.add({{u,1}},100);
            lp.add({{u,1},{m+(congested?0:(u+repeat)%m),1}},fee);
            lp.add({{u,1},{m+(u+repeat+1)%m,1}},fee+4);}
        auto verify=[&](int expected){
            double value=0;for(int i=0;i<n;++i)value+=lp.x[i]*lp.cost[lp.basis[i]];
            if(lp.artificial()||std::abs(value-expected)>1e-8)throw std::runtime_error("analytical objective mismatch");};
        if(congested)opt+=4*(m-1);
        auto t=clock::now();lp.solve([]{});auto done=clock::now();verify(opt);int initial=lp.pivots;
        int u=(repeat*7)%m;
        if(congested){
            while((u+repeat+1)%m==0)u=(u+1)%m;
            lp.add({{u,1},{m+(u+repeat+1)%m,1}},4+(u+repeat)%7);
        }else lp.add({{u,1},{m+(u+repeat)%m,1}},(u+repeat)%7);
        auto s=clock::now();lp.solve([]{});auto last=clock::now();verify(opt-1);
        std::cout<<n<<','<<repeat<<','<<std::chrono::duration<double,std::milli>(done-t).count()<<','
                 <<std::chrono::duration<double,std::milli>(last-s).count()<<','<<initial<<','<<lp.pivots-initial<<'\n';}
}

