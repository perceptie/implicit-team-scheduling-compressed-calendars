#pragma once
#include "oracle.hpp"
namespace rf {
// Standalone finite-option interface for the oracle ablation. Each input row
// contains child's attainable [bucket, mask, signed cost] alternatives.
inline j::object finite_oracle(const j::object &q, const Options &opt) {
    Model scale;
    auto &input = q.at("rows").as_array();
    auto &fees = q.at("marginals").as_array();
    scale.n = input.size();
    scale.R = fees.size();
    auto collect = [&](const j::value &x) {
        scale.scale = boost::multiprecision::lcm(scale.scale, Z(denominator(rational(x))));
    };
    for (auto &row : input)
        for (auto &o : row.as_array())
            collect(o.at(2));
    for (auto &f : fees)
        for (auto &c : f.as_array())
            collect(c);
    Rows rows;
    vector<vector<C>> marginal;
    for (auto &row : input) {
        rows.emplace_back();
        for (auto &o : row.as_array()) {
            H b = integer(o.at(0));
            auto mask = exact_int(atom(o.at(1)));
            require(b >= -1 && b < int(fees.size()) && mask >= 0, "invalid option");
            rows.back().push_back({{int(b), mask}, scale.scaled(rational(o.at(2)))});
        }
    }
    for (auto &f : fees) {
        marginal.emplace_back();
        for (auto &x : f.as_array())
            marginal.back().push_back(scale.scaled(rational(x)));
        require(is_sorted(marginal.back().begin(), marginal.back().end()),
                "marginal costs must be convex");
    }
    Z target = exact_int(atom(q.at("target"))), fixed = exact_int(atom(q.at("fixed"))),
      priv = exact_int(atom(q.at("private")));
    require(target >= 0 && fixed >= 0 && priv >= 0, "negative oracle mask");
    Stats s;
    auto start = Clock::now();
    auto out = oracle(rows, target, fixed, priv, marginal, s, opt);
    j::object ans{{"status", out.value == INF ? "INFEASIBLE" : "OPTIMAL"},
                  {"cost", nullptr},
                  {"choices", j::array{}}};
    if (out.value != INF) {
        ans["cost"] = scale.price(out.value);
        for (const auto &o : out.choice)
            ans["choices"].as_array().emplace_back(j::array{o.b, o.mask.str()});
    }
    ans["stats"] =
        j::object{{"tier1", s.tier1},
                  {"tier2", s.tier2},
                  {"tier3", s.tier3},
                  {"networks", s.networks},
                  {"augmentations", s.augments},
                  {"solve_ms", chrono::duration<double, milli>(Clock::now() - start).count()}};
    return ans;
}
} // namespace rf
