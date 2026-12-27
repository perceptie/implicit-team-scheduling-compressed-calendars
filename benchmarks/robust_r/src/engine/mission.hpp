#pragma once
#include "forest.hpp"

namespace robust {
using namespace rf;
using Score = vector<C>;
inline C magnitude(C x) { return x < 0 ? -x : x; }
inline j::value number(C x, const Z &scale = 1) {
    Rat v(Z(x), scale);
    if (denominator(v) == 1 && numerator(v) >= INT64_MIN && numerator(v) <= INT64_MAX)
        return numerator(v).convert_to<int64_t>();
    return j::value(v.str());
}
struct Mission {
    Model m;
    vector<int> bars;
    C bound = 0;
    explicit Mission(const j::value &raw) {
        auto &req = raw.at("needs").as_array(), &masks = raw.at("masks").as_array();
        auto &beta = raw.at("beta").as_array(), &alpha = raw.at("alpha").as_array();
        auto &base = raw.at("d").as_array(), &allowed = raw.at("allowed").as_array();
        m.n = req.size();
        m.P = masks.size();
        require(m.n && m.P && beta.size() == masks.size(), "empty mission or inconsistent profiles");
        m.L = base.at(0).as_array().size();
        for (const auto &v : req) {
            m.req.push_back(exact_int(atom(v)));
            require(m.req.back() > 0, "empty requirement");
        }
        set<Z> seen;
        for (const auto &v : masks) {
            Z mask = exact_int(atom(v));
            require(mask >= 0 && seen.insert(mask).second, "invalid or duplicate profile");
            m.profiles.push_back(mask);
        }
        for (int a = 0; a < m.L; ++a)
            m.labels.push_back(to_string(a));
        for (auto &r : raw.at("runs").as_array()) {
            auto a = integer(r.at(0)), g = integer(r.at(1));
            require(a >= 0 && a < m.L && g >= 0 && g <= INT64_MAX - m.horizon, "calendar bounds");
            if (g)
                m.runs.push_back({int(a), m.horizon, g});
            m.horizon += g;
        }
        map<string, Rat> fees;
        auto scan = [&](auto &&self, const j::value &x) -> void {
            if (x.is_array()) {
                for (auto &z : x.as_array())
                    self(self, z);
                return;
            }
            auto key = atom(x);
            if (!fees.contains(key)) {
                auto v = rational(x);
                fees[key] = v;
                m.scale = boost::multiprecision::lcm(m.scale, Z(denominator(v)));
            }
        };
        for (const char *key : {"alpha", "beta", "d"})
            scan(scan, raw.at(key));
        for (auto &rs : beta)
            m.R += rs.as_array().size();
        map<string, C> prices;
        for (auto &[s, q] : fees)
            prices[s] = m.scaled(q);
        auto val = [&](const j::value &x) { return prices.at(atom(x)); };
        m.copies.resize(m.P);
        m.rank.resize(m.P);
        for (int p = 0; p < m.P; ++p) {
            auto &rows = beta.at(p).as_array();
            require(!rows.empty(), "empty copy family");
            bars.push_back(rows.size());
            m.rank[p].resize(m.L);
            for (auto &row : rows) {
                int r = m.rows.size();
                m.rows.push_back(m.profiles[p]);
                m.profile.push_back(p);
                m.copies[p].push_back(r);
                for (int a = 0; a < m.L; ++a)
                    m.rank[p][a].emplace_back(val(row.at(a)), r);
            }
            for (auto &r : m.rank[p])
                sort(r.begin(), r.end());
        }
        if (raw.as_object().contains("kbar")) {
            bars = ids(raw.at("kbar"));
            require(int(bars.size()) == m.P, "kbar size");
        }
        m.seat.assign(m.R, vector<bool>(m.L, true));
        m.normalize();
        for (int u = 0; u < m.n; ++u) {
            m.av.emplace_back();
            m.d.emplace_back();
            m.alpha.emplace_back(m.P, vector<C>(m.L));
            m.c.emplace_back(m.R, vector<C>(m.L));
            C ub = 0;
            for (int a = 0; a < m.L; ++a) {
                m.av[u].push_back(allowed.at(u).at(a).as_bool());
                C fixed = val(base.at(u).at(a));
                m.d[u].push_back(fixed);
                C sum = magnitude(fixed);
                for (int p = 0; p < m.P; ++p) {
                    C c = m.alpha[u][p][a] = val(alpha.at(u).at(p).at(a));
                    C largest = 0;
                    for (auto [wear, r] : m.rank[p][a]) {
                        m.c[u][r][a] = c + wear;
                        largest = max(largest, magnitude(c) + magnitude(wear));
                    }
                    if ((m.profiles[p] & m.req[u]) != 0)
                        sum += largest;
                }
                ub = max(ub, sum);
            }
            bound += ub;
        }
    }
};
inline int capacity(const Bucket &b, int copies, int limit) {
    return int(min<C>(C(b.count) * copies, limit));
}
// Sorted survivor blocks have width g, clipped before any multiplication by a price.
inline C phi(const vector<pair<C, int>> &rank, H g, int demand, const Ids &lost) {
    if (!demand)
        return 0;
    if (!g)
        return INF;
    C value = 0;
    for (auto [price, r] : rank) {
        if (find(lost.begin(), lost.end(), r) != lost.end())
            continue;
        int take = min<H>(demand, g);
        value += take * price;
        demand -= take;
        if (!demand)
            return value;
    }
    return INF;
}
inline C family_cost(const Model &m, int p, const vector<Bucket> &buckets, const Ids &x, const Ids &F) {
    C sum = 0;
    for (size_t b = 0; b < x.size(); ++b) {
        auto fee = phi(m.rank[p][buckets[b].a], buckets[b].count, x[b], F);
        if (fee == INF)
            return INF;
        sum += fee;
    }
    return sum;
}
template <class Visit> void subsets(const Ids &family, int k, Visit visit) {
    Ids current;
    function<void(int)> rec = [&](int first) {
        if (int(current.size()) == k) {
            visit(current);
            return;
        }
        for (int i = first; i <= int(family.size()) - (k - int(current.size())); ++i) {
            current.push_back(family[i]);
            rec(i + 1);
            current.pop_back();
        }
    };
    rec(0);
}
using OuterFn = function<void(const vector<Bucket> &, const Ids &)>;
inline void buckets_for(const Model &m, const Tree &tree, const OuterFn &visit) {
    auto counts = m.counts(m.horizon);
    vector<H> used(m.L);
    vector<Bucket> named;
    Ids central(m.n, -1);
    function<void(int)> rec = [&](int i) {
        if (i == int(tree.cut.size())) {
            auto all = named;
            for (int a = 0; a < m.L; ++a)
                if (counts[a] > used[a])
                    all.push_back({a, used[a], counts[a] - used[a]});
            visit(all, central);
            return;
        }
        int u = tree.cut[i];
        for (int b = 0; b < int(named.size()); ++b)
            if (m.av[u][named[b].a]) {
                central[u] = b;
                rec(i + 1);
            }
        for (int a = 0; a < m.L; ++a)
            if (m.av[u][a] && used[a] < counts[a]) {
                central[u] = named.size();
                named.push_back({a, used[a]++, 1});
                rec(i + 1);
                named.pop_back();
                --used[a];
            }
    };
    rec(0);
}
inline j::object result(const Model &m, const Answer &ans, C nominal) {
    j::object out{{"status", ans.status == "OPTIMAL" ? "optimal" : "infeasible"}};
    if (ans.status != "OPTIMAL") {
        require(ans.status == "INFEASIBLE", "unresolved frozen engine status " + ans.status);
        return out;
    }
    out["objective"] = number(ans.cost, m.scale);
    out["nominal"] = number(nominal, m.scale);
    j::array plan, copies;
    for (auto &call : ans.plan) {
        Ids team;
        for (int r : call.robots)
            team.push_back(m.profile[r]);
        plan.emplace_back(j::array{call.slot, arr(team)});
        copies.emplace_back(arr(call.robots));
    }
    out["plan"] = plan;
    out["copies"] = copies;
    return out;
}
inline j::object r1(Mission &input, int gamma, bool single = false) {
    auto &m = input.m;
    auto ranking = m.rank;
    for (int p = 0; p < m.P; ++p)
        for (auto &rank : m.rank[p])
            rank.resize(rank.size() - min({int(rank.size()), gamma, input.bars[p], single ? 1 : INT_MAX}));
    Engine engine(m, m.horizon, {});
    auto answer = engine.solve();
    m.rank = move(ranking);
    auto out = result(m, answer, answer.cost);
    out["route"] = "rf::Engine";
    if (engine.tree)
        out["cut"] = arr(engine.tree->cut);
    return out;
}
} // namespace robust
