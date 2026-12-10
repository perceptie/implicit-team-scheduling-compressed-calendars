#pragma once
#include <algorithm>
#include <boost/json.hpp>
#include <boost/multiprecision/cpp_int.hpp>
#include <chrono>
#include <deque>
#include <fstream>
#include <functional>
#include <iostream>
#include <map>
#include <numeric>
#include <optional>
#include <queue>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>

namespace rf {
namespace j = boost::json;
using namespace std;
using Z = boost::multiprecision::cpp_int;
using Rat = boost::multiprecision::cpp_rational;
using C = __int128_t;
using H = int64_t;
using Clock = chrono::steady_clock;
using Ids = vector<int>;
const C INF = C(1) << 120;
inline void require(bool ok, string s) {
    if (!ok)
        throw invalid_argument(s);
}
inline string atom(const j::value &v) {
    if (v.is_string())
        return string(v.as_string());
    return j::serialize(v);
}
// Boost.JSON converts overflowing numeric tokens to double. Protect integer
// lexemes before parsing so that arbitrarily large raw skill masks survive.
inline j::value parse_json(const string &s) {
    string out;
    bool quoted = false, escape = false;
    for (size_t i = 0; i < s.size();) {
        char c = s[i];
        if (!quoted && (isdigit(c) || c == '-')) {
            size_t k = i + 1;
            while (k < s.size() && (isdigit(s[k]) || s[k] == '.' || s[k] == 'e' || s[k] == 'E' ||
                                    s[k] == '-' || s[k] == '+'))
                ++k;
            auto token = s.substr(i, k - i);
            if (token.size() > 18 && token.find_first_of(".eE") == string::npos)
                out += '"' + token + '"';
            else
                out += token;
            i = k;
            continue;
        }
        out += c;
        ++i;
        if (escape) {
            escape = false;
            continue;
        }
        if (quoted && c == '\\')
            escape = true;
        else if (c == '"')
            quoted = !quoted;
    }
    return j::parse(out);
}
inline Z exact_int(const string &s) {
    require(!s.empty(), "empty integer");
    size_t k = (s[0] == '+' || s[0] == '-');
    require(k < s.size(), "missing digits");
    Z v = 0;
    for (; k < s.size(); ++k) {
        require(isdigit(s[k]), "invalid integer " + s);
        v = v * 10 + (s[k] - '0');
    }
    return s[0] == '-' ? -v : v;
}
inline Rat rational(const j::value &v) {
    require(v.is_string() || v.is_int64() || v.is_uint64(), "fees must be exact strings or integers");
    string s = atom(v);
    auto slash = s.find('/');
    if (slash != string::npos) {
        Z den = exact_int(s.substr(slash + 1));
        require(den != 0, "zero denominator");
        return Rat(exact_int(s.substr(0, slash)), den);
    }
    auto dot = s.find('.');
    if (dot == string::npos)
        return Rat(exact_int(s));
    Z denom = 1;
    for (size_t i = dot + 1; i < s.size(); ++i)
        denom *= 10;
    s.erase(dot, 1);
    return Rat(exact_int(s), denom);
}
inline H integer(const j::value &v) {
    Z x = exact_int(atom(v));
    require(x >= numeric_limits<H>::min() && x <= numeric_limits<H>::max(), "integer outside int64");
    return x.convert_to<H>();
}
inline Z all(int w) {
    return (Z(1) << w) - 1;
}
inline Z next_subset(const Z &x, const Z &mask) {
    if (x == mask)
        return mask + 1;
    return (x - mask) & mask;
}
inline vector<int> bits(Z x) {
    Ids v;
    while (x > 0) {
        int i = boost::multiprecision::lsb(x);
        v.push_back(i);
        bit_unset(x, i);
    }
    return v;
}
inline bool bit(const Z &x, int i) {
    return bit_test(x, i);
}
inline j::array arr(const Ids &v) {
    j::array a;
    for (int k : v)
        a.emplace_back(k);
    return a;
}
inline Ids ids(const j::value &v) {
    Ids a;
    for (auto &x : v.as_array()) {
        H i = integer(x);
        require(i >= 0 && i <= INT_MAX, "invalid ID");
        a.push_back(i);
    }
    return a;
}
struct Task {
    Ids eligible;
    Z forced, always_private, variable_private;
    vector<Z> hits, clauses, certificates;
    int w = 0;
    bool valid = true;
};
// A minimal team admits a canonical certificate: its least private clause
// for each optional supplier. For small widths, compute the distinct possible
// certificates by a DP on (covered, multiply covered, must be multiply covered).
// No team or physical-copy menu is constructed.
inline void compress_certificates(Task &t) {
    if (!t.valid || t.w > 4 || !t.variable_private)
        return;
    int full = (1 << t.w) - 1;
    set<int> incidence;
    for (int p : t.eligible)
        if (t.hits[p])
            incidence.insert(t.hits[p].convert_to<int>());
    set<Z> certificates;
    for (int X = 1; X <= full; ++X) {
        using Signature = tuple<int, int, int>;
        set<Signature> states{{0, 0, 0}};
        for (int j = 0; j < t.w && !states.empty(); ++j)
            if (X & (1 << j)) {
                set<Signature> next;
                for (int B : incidence)
                    if ((B & X) == (1 << j))
                        for (auto [hit, shared, required] : states)
                            next.emplace(hit | B, shared | (hit & B), required | (B & ((1 << j) - 1)));
                states = move(next);
            }
        for (auto [hit, shared, required] : states)
            if (hit == full && (required & ~shared) == 0) {
                certificates.insert(t.always_private | (Z(X) & t.variable_private));
                break;
            }
    }
    require(!certificates.empty(), "coverable residual clauses lack a certificate");
    t.certificates.assign(certificates.begin(), certificates.end());
}
template <class F> inline void each_certificate(const Task &t, F visit) {
    if (!t.certificates.empty()) {
        for (const auto &mask : t.certificates)
            visit(mask);
        return;
    }
    for (Z cursor = 0; cursor <= t.variable_private; cursor = next_subset(cursor, t.variable_private)) {
        Z mask = t.always_private | cursor;
        if (mask || t.w == 0)
            visit(mask);
    }
}
struct Run {
    int a;
    H first, len;
};
struct Model {
    int n = 0, R = 0, P = 0, L = 0;
    H horizon = 0;
    Z scale = 1;
    vector<Z> rows, req, profiles;
    vector<Ids> copies, users, adj;
    Ids profile;
    vector<Task> tasks;
    vector<string> labels;
    vector<Run> runs;
    vector<vector<bool>> av;
    vector<vector<C>> d;
    vector<vector<vector<C>>> c;
    vector<vector<bool>> seat; // copy availability by type, including frozen reservations
    vector<vector<vector<C>>> alpha;
    vector<vector<vector<pair<C, int>>>> rank;
    bool additive = true, coverable = true;
    C scaled(const Rat &q) const {
        require(scale % denominator(q) == 0, "price denominator not in scale");
        Z v = numerator(q) * (scale / denominator(q));
        // Bound every intermediate in shortest paths, reduced costs and DP sums.
        require(abs(v) < (Z(1) << 108) / (Z(n) + R + P + 1) / (Z(n) + R + P + 1),
                "scaled costs exceed exact arithmetic envelope");
        return v.convert_to<C>();
    }
    string price(C v) const {
        return (Rat(Z(v), scale)).str();
    }
    Model() = default;
    explicit Model(const j::object &raw, const vector<Rat> &event_prices = {}) {
        for (auto &x : raw.at("robot_skills").as_array()) {
            rows.push_back(exact_int(atom(x)));
            require(rows.back() >= 0, "negative skills");
        }
        for (auto &x : raw.at("requirements").as_array()) {
            req.push_back(exact_int(atom(x)));
            require(req.back() > 0, "empty requirements");
        }
        n = req.size();
        R = rows.size();
        profiles = rows;
        sort(profiles.begin(), profiles.end());
        profiles.erase(unique(profiles.begin(), profiles.end()), profiles.end());
        P = profiles.size();
        copies.resize(P);
        users.resize(P);
        adj.resize(n + P);
        for (int r = 0; r < R; ++r) {
            int p = lower_bound(profiles.begin(), profiles.end(), rows[r]) - profiles.begin();
            profile.push_back(p);
            copies[p].push_back(r);
        }
        for (auto &x : raw.at("runs").as_array()) {
            auto a = atom(x.at("type"));
            auto it = find(labels.begin(), labels.end(), a);
            int k = it - labels.begin();
            if (it == labels.end())
                labels.push_back(a);
            H len = integer(x.at("length"));
            require(len > 0 && len <= INT64_MAX - horizon, "invalid run length");
            runs.push_back({k, horizon, len});
            horizon += len;
        }
        L = labels.size();
        seat.assign(R, vector<bool>(L, true));
        if (auto disabled = raw.if_contains("disabled"))
            for (int r : ids(*disabled)) {
                require(r < R, "invalid disabled copy");
                fill(seat[r].begin(), seat[r].end(), false);
            }
        if (auto disabled = raw.if_contains("disabled_types"))
            for (auto &kv : disabled->as_object()) {
                H r = integer(j::value(kv.key()));
                require(r >= 0 && r < R, "invalid disabled copy");
                for (auto &v : kv.value().as_array()) {
                    auto it = find(labels.begin(), labels.end(), atom(v));
                    require(it != labels.end(), "unknown disabled type");
                    seat[r][it - labels.begin()] = false;
                }
            }
        auto &costs = raw.at("c").as_array();
        require(int(costs.size()) == n, "price row count");
        av.assign(n, vector<bool>(L, true));
        d.assign(n, vector<C>(L));
        c.assign(n, vector<vector<C>>(R, vector<C>(L)));
        auto fees = raw.if_contains("d"), availability = raw.if_contains("availability");
        if (fees)
            require(int(fees->as_array().size()) == n, "fee row count");
        if (availability)
            require(int(availability->as_array().size()) == n, "availability row count");
        auto add_scale = [&](const Rat &q) {
            scale = boost::multiprecision::lcm(scale, Z(denominator(q)));
        };
        for (auto &q : event_prices)
            add_scale(q);
        map<string, Rat> values;
        auto collect = [&](const j::value &x) {
            string s = atom(x);
            if (!values.contains(s)) {
                auto q = rational(x);
                add_scale(q);
                values.emplace(s, q);
            }
        };
        for (int u = 0; u < n; ++u) {
            require(int(costs[u].as_array().size()) == R, "price column count");
            for (int a = 0; a < L; ++a) {
                if (availability) {
                    auto entry = availability->at(u).as_object().if_contains(labels[a]);
                    av[u][a] = entry && entry->as_bool();
                }
                if (fees)
                    if (auto f = fees->at(u).as_object().if_contains(labels[a]))
                        collect(*f);
                for (int r = 0; r < R; ++r)
                    collect(costs[u].at(r).at(labels[a]));
            }
        }
        map<string, C> scaled_values;
        for (auto &[s, q] : values)
            scaled_values[s] = scaled(q);
        for (int u = 0; u < n; ++u)
            for (int a = 0; a < L; ++a) {
                if (fees)
                    if (auto f = fees->at(u).as_object().if_contains(labels[a]))
                        d[u][a] = scaled_values.at(atom(*f));
                for (int r = 0; r < R; ++r)
                    c[u][r][a] = scaled_values.at(atom(costs[u].at(r).at(labels[a])));
            }
        normalize();
        prices();
    }
    void normalize() {
        tasks.clear();
        adj.assign(n + P, {});
        users.assign(P, {});
        coverable = true;
        for (int u = 0; u < n; ++u) {
            Task t;
            t.hits.resize(P);
            auto skills = bits(req[u]);
            vector<Z> suppliers(skills.size());
            for (int i = 0; i < int(skills.size()); ++i) {
                int s = skills[i];
                Z without = 0;
                for (auto &q : profiles)
                    if (!bit(q, s))
                        without |= q;
                for (int p = 0; p < P; ++p)
                    if (bit(profiles[p], s) && ((profiles[p] | without) & req[u]) == req[u])
                        bit_set(suppliers[i], p);
            }
            Z eligible = 0;
            for (auto &x : suppliers)
                eligible |= x;
            t.eligible = bits(eligible);
            for (auto &x : suppliers)
                x = 0;
            for (int p : t.eligible) {
                adj[u].push_back(n + p);
                adj[n + p].push_back(u);
                users[p].push_back(u);
                for (int i = 0; i < int(skills.size()); ++i)
                    if (bit(profiles[p], skills[i]))
                        bit_set(suppliers[i], p);
            }
            for (auto &x : suppliers) {
                if (!x)
                    t.valid = coverable = false;
                else if ((x & (x - 1)) == 0)
                    t.forced |= x;
            }
            set<Z> remaining;
            for (auto &x : suppliers)
                if (x && !(x & t.forced))
                    remaining.insert(x);
            for (auto &x : remaining)
                if (none_of(remaining.begin(), remaining.end(),
                            [&](auto &y) { return x != y && (x & y) == y; })) {
                    for (int p : bits(x))
                        bit_set(t.hits[p], t.w);
                    ++t.w;
                    t.clauses.push_back(x);
                }
            // A clause is universally private if no legal minimal team can
            // contain two of its suppliers. To test a pair, reserve a private
            // clause for each, then union all suppliers avoiding both. A
            // covering union can be shrunk while retaining the reserved pair.
            Z overlap = 0, full = all(t.w);
            for (int i = 0; i < int(t.eligible.size()); ++i)
                for (int k = 0; k < i; ++k) {
                    int p = t.eligible[i], q = t.eligible[k];
                    Z a = t.hits[p], b = t.hits[q];
                    if (!(a & b & ~overlap) || !(a & ~b) || !(b & ~a))
                        continue;
                    bool together = false;
                    for (int x : bits(a & ~b)) {
                        for (int y : bits(b & ~a)) {
                            Z cover = a | b;
                            for (int r : t.eligible)
                                if (!bit(t.hits[r], x) && !bit(t.hits[r], y))
                                    cover |= t.hits[r];
                            if (cover == full) {
                                together = true;
                                break;
                            }
                        }
                        if (together)
                            break;
                    }
                    if (together)
                        overlap |= (a & b);
                }
            t.always_private = full & ~overlap;
            for (int p : t.eligible)
                if (!(t.hits[p] & t.always_private))
                    t.variable_private |= (t.hits[p] & overlap);
            compress_certificates(t);
            tasks.push_back(move(t));
        }
    }
    bool profile_prices(int p) {
        bool ok = true;
        for (int a = 0; a < L; ++a) {
            auto &ranking = rank[p][a];
            ranking.clear();
            int anchor = copies[p][0];
            for (int r : copies[p]) {
                C beta = users[p].empty() ? 0 : c[users[p][0]][r][a] - c[users[p][0]][anchor][a];
                if (seat[r][a])
                    ranking.emplace_back(beta, r);
                for (int u : users[p]) {
                    alpha[u][p][a] = c[u][anchor][a];
                    if (c[u][r][a] != alpha[u][p][a] + beta)
                        ok = false;
                }
            }
            sort(ranking.begin(), ranking.end());
        }
        return ok;
    }
    void prices() {
        alpha.assign(n, vector<vector<C>>(P, vector<C>(L)));
        rank.assign(P, vector<vector<pair<C, int>>>(L));
        additive = true;
        for (int p = 0; p < P; ++p)
            if (!profile_prices(p))
                additive = false;
    }
    vector<H> counts(H h) const {
        require(h >= 0 && h <= horizon, "deadline outside calendar");
        vector<H> v(L);
        for (auto run : runs)
            v[run.a] += min(run.len, max(H(0), h - run.first));
        return v;
    }
    H slot(int a, H k) const {
        for (auto run : runs)
            if (run.a == a) {
                if (k < run.len)
                    return run.first + k;
                k -= run.len;
            }
        throw logic_error("calendar rank");
    }
    int label(H h) const {
        for (auto run : runs)
            if (h >= run.first && h - run.first < run.len)
                return run.a;
        throw logic_error("calendar slot");
    }
};
struct Call {
    H slot = -1;
    Ids robots;
    bool operator==(const Call &) const = default;
};
using Plan = vector<Call>;
inline C evaluate(const Model &m, const Plan &plan) {
    C cost = 0;
    for (int u = 0; u < m.n; ++u) {
        int a = m.label(plan[u].slot);
        cost += m.d[u][a];
        for (int r : plan[u].robots)
            cost += m.c[u][r][a];
    }
    return cost;
}
struct Answer {
    string status;
    C cost = 0;
    Plan plan;
};
inline j::object emit(const Model &m, const Answer &x) {
    j::object out{{"status", x.status}, {"cost", nullptr}, {"makespan", nullptr}, {"plan", j::array{}}};
    if (x.status != "OPTIMAL" && x.status != "FEASIBLE")
        return out;
    H makespan = 0;
    for (int u = 0; u < m.n; ++u) {
        auto &call = x.plan.at(u);
        makespan = max(makespan, call.slot + 1);
        out["plan"].as_array().emplace_back(j::object{{"task", u},
                                                      {"slot", call.slot},
                                                      {"type", m.labels[m.label(call.slot)]},
                                                      {"robots", arr(call.robots)}});
    }
    out["cost"] = m.price(x.cost);
    out["makespan"] = makespan;
    return out;
}
struct Limit : runtime_error {
    Limit() : runtime_error("wall-clock limit") {}
};
struct Options {
    string cut = "exact_weighted", oracle = "adaptive", mode = "additive";
    Ids supplied;
    long long nodes = 500000;
    int r_thresh = 3, dp_limit = 4096;
    optional<Clock::time_point> end;
    void check() const {
        if (end && Clock::now() >= *end)
            throw Limit();
    }
};
struct Stats {
    int64_t tier1 = 0, tier2 = 0, tier3 = 0, networks = 0, augments = 0, outers = 0, bb = 0;
    bool bb_closed = true;
};
} // namespace rf
