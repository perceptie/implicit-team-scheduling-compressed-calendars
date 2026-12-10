#pragma once
#include <cmath>
#include <limits>
#include <stdexcept>
#include <vector>
#include <set>
#include <algorithm>
#include <numeric>
#include <functional>
#include <chrono>
namespace bp {
using Sparse=std::vector<std::pair<int,double>>;
// Primal revised simplex. Bootstrap convexity rows with artificials and upper
// rows with slacks. Columns can be appended without invalidating the basis.
struct Simplex {
    int n, equal, pivots=0;
    bool initialized=false;
    std::vector<Sparse> cols;
    std::vector<double> cost, x, dual, inv;
    std::vector<int> basis;
    std::vector<char> basic;
    double seconds=0;
    int add(Sparse col,double c) {
        int j=cols.size(); cols.push_back(std::move(col));cost.push_back(c);basic.push_back(false);return j;
    }
    Simplex(int eq,const std::vector<int>& cap,double penalty):n(eq+cap.size()),equal(eq),x(n,1),dual(n),inv(size_t(n)*n),basis(n) {
        for(int i=0;i<n;++i){
            basis[i]=add({{i,1}},i<eq?penalty:0);basic[i]=true;inv[size_t(i)*n+i]=1;
            if(i>=eq)x[i]=cap[i-eq];
        }
    }
    bool artificial() const {
        for(int i=0;i<n;++i)if(basis[i]<equal && x[i]>1e-7)return true;
        return false;
    }
    // A restricted master has one convexity coefficient per real column.
    // If the independent cheapest columns fit the capacity rows, they give
    // an optimal primal basis directly. Otherwise keep the artificial basis.
    void initialize() {
        if(initialized)return;
        initialized=true;
        std::vector<int> choice(basis.begin(),basis.begin()+equal);
        for(int j=n;j<int(cols.size());++j){
            auto& a=cols[j];
            if(a.empty()||a.front().first>=equal||a.front().second!=1)return;
            for(size_t t=1;t<a.size();++t)if(a[t].first<equal)return;
            int i=a.front().first;
            if(cost[j]<cost[choice[i]])choice[i]=j;
        }
        auto trial=x;
        for(int j:choice)for(auto [r,v]:cols[j])if(r>=equal)trial[r]-=v;
        for(int r=equal;r<n;++r)if(trial[r]<0)return;
        x=std::move(trial);
        for(int i=0;i<equal;++i){
            int j=choice[i];basic[basis[i]]=false;basis[i]=j;basic[j]=true;
            for(auto [r,v]:cols[j])if(r>=equal)inv[size_t(r)*n+i]=-v;
        }
    }
    void solve(const std::function<void()>& check) {
        auto start=std::chrono::steady_clock::now();
        initialize();
        bool bland=false;
        int stagnant=0;
        std::vector<double> dir(n);
        for(;;) {
            check(); std::fill(dual.begin(),dual.end(),0);
            for(int i=0;i<n;++i)if(double cb=cost[basis[i]];cb!=0){
                auto row=&inv[size_t(i)*n];
                for(int k=0;k<n;++k)dual[k]+=cb*row[k];
            }
            double best=-1e-8;int enter=-1;
            for(int j=equal;j<int(cols.size());++j)if(!basic[j]){
                double rc=cost[j]; for(auto [k,a]:cols[j])rc-=a*dual[k];
                if(rc<best){best=rc;enter=j;if(bland)break;}
            }
            if(enter<0)break;
            int leave=-1; double theta=std::numeric_limits<double>::infinity();
            for(int i=0;i<n;++i){
                auto row=&inv[size_t(i)*n];double v=0;
                for(auto [k,a]:cols[enter])v+=a*row[k];
                dir[i]=v;if(v<=1e-10)continue;
                double ratio=std::max(0.,x[i])/v;
                if(ratio<theta-1e-11 || (std::abs(ratio-theta)<=1e-11 && (leave<0||basis[i]<basis[leave]))){
                    theta=ratio;leave=i;
                }
            }
            if(leave<0)throw std::runtime_error("unbounded restricted master");
            auto source=&inv[size_t(leave)*n];
            for(int k=0;k<n;++k)source[k]/=dir[leave];
            for(int i=0;i<n;++i)if(i!=leave && std::abs(dir[i])>1e-13){
                auto row=&inv[size_t(i)*n];double v=dir[i];
                for(int k=0;k<n;++k)row[k]-=v*source[k];
                x[i]-=v*theta;
                if(std::abs(x[i])<1e-10)x[i]=0;
            }
            x[leave]=theta;basic[basis[leave]]=false;basis[leave]=enter;basic[enter]=true;
            if(theta<1e-10){if(++stagnant>n)bland=true;}else stagnant=0;
            ++pivots;
        }
        seconds+=std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count();
    }
};
}

