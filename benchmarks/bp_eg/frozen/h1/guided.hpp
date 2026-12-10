#pragma once
#include "forest.hpp"
namespace rf {
struct Slot {
    H time;
    int a;
};
// First n occurrences per type suffice; any assignment uses at most n
// distinct ranks of that type. Preserve chronological order for makespan ties.
inline vector<Slot> slots(const Model &m, H h) {
    vector<Slot> ans;
    auto count = m.counts(h);
    for (int a = 0; a < m.L; ++a)
        for (int k = 0; k < min<H>(m.n, count[a]); ++k)
            ans.push_back({m.slot(a, k), a});
    sort(ans.begin(), ans.end(), [](auto x, auto y) { return x.time < y.time; });
    return ans;
}
struct Schedule {
    const Model &m;
    vector<Slot> slots_;
    map<H, int> idx;
    Plan plan;
    vector<vector<char>> busy;
    C cost = 0;
    Schedule(const Model &m, H h)
        : m(m), slots_(slots(m, h)), plan(m.n), busy(slots_.size(), vector<char>(m.R)) {
        for (int i = 0; i < int(slots_.size()); ++i)
            idx[slots_[i].time] = i;
    }
    C fee(int u, const Call &c) const {
        int a = m.label(c.slot);
        C val = m.d[u][a];
        for (int r : c.robots)
            val += m.c[u][r][a];
        return val;
    }
    void set(int u, Call choice) {
        auto &old = plan[u];
        if (old.slot >= 0) {
            for (int r : old.robots)
                busy[idx.at(old.slot)][r] = 0;
            cost -= fee(u, old);
        }
        if (choice.slot >= 0) {
            for (int r : choice.robots) {
                auto &x = busy[idx.at(choice.slot)][r];
                require(!x, "heuristic overlap");
                x = 1;
            }
            cost += fee(u, choice);
        }
        old = move(choice);
    }
    // Exact cheapest legal team in this slot. For each optional profile
    // maintain ordinary coverage and unique hits in a guessed private set.
    pair<C, Call> team(int u, int si, const Options &budget) const {
        auto [h, a] = slots_[si];
        auto &t = m.tasks[u];
        if (!m.av[u][a] || !t.valid)
            return {INF, {}};
        Ids forced;
        C fixed = m.d[u][a];
        vector<tuple<Z, int, C>> optional;
        for (int p : t.eligible) {
            int best = -1;
            for (int r : m.copies[p])
                if (m.seat[r][a] && !busy[si][r] && (best < 0 || m.c[u][r][a] < m.c[u][best][a]))
                    best = r;
            if (bit(t.forced, p)) {
                if (best < 0)
                    return {INF, {}};
                forced.push_back(best);
                fixed += m.c[u][best][a];
            } else if (best >= 0)
                optional.emplace_back(t.hits[p], best, m.c[u][best][a]);
        }
        C value = INF;
        Call call;
        for (Z cursor = 0; cursor <= t.variable_private;
             cursor = next_subset(cursor, t.variable_private)) {
            Z priv = t.always_private | cursor;
            budget.check();
            map<Z, pair<C, Ids>> dp{{0, {fixed, forced}}};
            for (auto &[mask, r, cost] : optional) {
                if (!(mask & priv))
                    continue;
                auto next = dp;
                for (auto &[prev, x] : dp)
                    if (!(prev & priv & mask)) {
                        Z k = prev | mask;
                        C val = x.first + cost;
                        if (!next.contains(k) || val < next.at(k).first) {
                            auto team = x.second;
                            team.push_back(r);
                            next[k] = {val, move(team)};
                        }
                    }
                dp = move(next);
            }
            auto it = dp.find(all(t.w));
            if (it != dp.end() && it->second.first < value) {
                value = it->second.first;
                call = {h, it->second.second};
            }
        }
        sort(call.robots.begin(), call.robots.end());
        return {value, call};
    }
    pair<C, Call> best(int u, const Options &opt, optional<H> only = {}) const {
        pair<C, Call> ret{INF, {}};
        for (int s = 0; s < int(slots_.size()); ++s) {
            if (only && slots_[s].time != *only)
                continue;
            auto choice = team(u, s, opt);
            if (choice.first < ret.first)
                ret = move(choice);
        }
        return ret;
    }
    bool construct(Ids order, bool auctions, const Options &opt, mt19937_64 &rng) {
        for (int u = 0; u < m.n; ++u)
            set(u, {});
        auto rescue = [&](int u) {
            // One eviction, then optimally re-team both jobs under fixed seats.
            Ids occupied;
            for (int v : order)
                if (plan[v].slot >= 0)
                    occupied.push_back(v);
            shuffle(occupied.begin(), occupied.end(), rng);
            for (int v : occupied) {
                Call saved = plan[v];
                set(v, {});
                auto a = best(u, opt);
                if (a.first != INF) {
                    set(u, a.second);
                    auto b = best(v, opt);
                    if (b.first != INF) {
                        set(v, b.second);
                        return true;
                    }
                    set(u, {});
                }
                set(v, saved);
            }
            return false;
        };
        if (!auctions) {
            for (int u : order) {
                auto [cost, x] = best(u, opt);
                if (cost == INF) {
                    if (!rescue(u))
                        return false;
                } else
                    set(u, x);
            }
            return true;
        }
        // Independent coalition bids in rounds. A scarce alternative raises a
        // task's regret bid. Simultaneous, disjoint winning coalitions commit.
        while (!order.empty()) {
            struct Bid {
                C regret, fee;
                int u;
                Call call;
            };
            vector<Bid> bids;
            for (int u : order) {
                C first = INF, second = INF;
                Call best;
                for (int i = 0; i < int(slots_.size()); ++i) {
                    auto [v, c] = team(u, i, opt);
                    if (v < first) {
                        second = first;
                        first = v;
                        best = c;
                    } else if (v < second)
                        second = v;
                }
                if (first != INF)
                    bids.push_back({second == INF ? INF : second - first, first, u, best});
            }
            if (bids.empty()) {
                int u = order.back();
                if (!rescue(u))
                    return false;
                order.pop_back();
                continue;
            }
            sort(bids.begin(), bids.end(), [](const Bid &x, const Bid &y) {
                if (x.regret != y.regret)
                    return x.regret > y.regret;
                return tie(x.fee, x.u) < tie(y.fee, y.u);
            });
            for (auto &b : bids) {
                int s = idx.at(b.call.slot);
                if (any_of(b.call.robots.begin(), b.call.robots.end(),
                           [&](int r) { return busy[s][r]; }))
                    continue;
                set(b.u, b.call);
                order.erase(find(order.begin(), order.end(), b.u));
            }
        }
        return true;
    }
};
inline Ids h1_guide;
inline Ids neighborhood(const Model &m, const Schedule &sc, mt19937_64 &rng, int turn,
                        const Options &budget) {
    Ids candidates(m.n);
    iota(candidates.begin(), candidates.end(), 0);
    shuffle(candidates.begin(), candidates.end(), rng);
    if (!h1_guide.empty() && turn % 3 != 2)
        stable_sort(candidates.begin(), candidates.end(), [&](int u, int v) { return h1_guide[u] > h1_guide[v]; });
    else if (turn % 3 == 0)
        stable_sort(candidates.begin(), candidates.end(),
                    [&](int u, int v) { return sc.fee(u, sc.plan[u]) > sc.fee(v, sc.plan[v]); });
    vector<bool> gone(m.n + m.P);
    fill_n(gone.begin(), m.n, true);
    Ids free;
    int maxsize = min(m.n, 12 + int(rng() % 29));
    set<int> boundary;
    while (!candidates.empty() && int(free.size()) < maxsize) {
        auto it = find_if(candidates.begin(), candidates.end(), [&](int u) {
            for (int p : m.tasks[u].eligible)
                if (boundary.contains(p))
                    return true;
            return false;
        });
        if (it == candidates.end())
            it = candidates.begin();
        int u = *it;
        candidates.erase(it);
        gone[u] = false;
        budget.check();
        auto ring = cycle(m, gone);
        if (!ring.empty()) {
            bool near_forest = false;
            for (int z : ring)
                if (z < m.n && m.tasks[z].w == 0) {
                    gone[z] = true;
                    near_forest = cycle(m, gone).empty();
                    gone[z] = false;
                    if (near_forest)
                        break;
                }
            if (!near_forest) {
                gone[u] = true;
                continue;
            }
        }
        free.push_back(u);
        for (int p : m.tasks[u].eligible)
            boundary.insert(p);
    }
    return free;
}
inline bool improve_forest(const Model &m, Schedule &sc, const Ids &free, const Options &budget) {
    if (free.empty())
        return false;
    Model sub;
    sub.n = free.size();
    sub.R = m.R;
    sub.P = m.P;
    sub.rows = m.rows;
    sub.profiles = m.profiles;
    sub.copies = m.copies;
    sub.profile = m.profile;
    sub.scale = m.scale;
    vector<vector<char>> used = sc.busy;
    for (int u : free)
        for (int r : sc.plan[u].robots)
            used[sc.idx.at(sc.plan[u].slot)][r] = 0;
    // Split calendar types by the exact fixed copy-ID reservation pattern.
    // Forest recovery permutes slots only within a single such refined type.
    map<pair<int, vector<char>>, int> types;
    Ids origin;
    sub.seat.resize(m.R);
    for (int i = 0; i < int(sc.slots_.size()); ++i) {
        int a = sc.slots_[i].a;
        auto [it, newtype] = types.emplace(make_pair(a, used[i]), types.size());
        int k = it->second;
        if (newtype) {
            origin.push_back(a);
            sub.labels.push_back(to_string(k));
            for (int r = 0; r < m.R; ++r)
                sub.seat[r].push_back(m.seat[r][a] && !used[i][r]);
        }
        if (!sub.runs.empty() && sub.runs.back().a == k)
            ++sub.runs.back().len;
        else
            sub.runs.push_back({k, i, 1});
    }
    sub.L = origin.size();
    sub.horizon = sc.slots_.size();
    for (int u : free) {
        sub.req.push_back(m.req[u]);
        sub.av.emplace_back();
        sub.d.emplace_back();
        sub.c.emplace_back(m.R);
        for (int a : origin) {
            sub.av.back().push_back(m.av[u][a]);
            sub.d.back().push_back(m.d[u][a]);
            for (int r = 0; r < m.R; ++r)
                sub.c.back()[r].push_back(m.c[u][r][a]);
        }
    }
    sub.normalize();
    sub.prices();
    Options opt = budget;
    opt.cut = "exact_weighted";
    opt.supplied = {};
    opt.mode = sub.additive ? "additive" : "arbitrary_zero_choice";
    Engine e(sub, sub.horizon, opt);
    auto ans = e.solve();
    require(ans.status == "OPTIMAL", "feasible incumbent lost in forest subproblem");
    C prior = 0;
    for (int u : free)
        prior += sc.fee(u, sc.plan[u]);
    if (ans.cost >= prior)
        return false;
    for (int u : free)
        sc.set(u, {});
    for (int i = 0; i < sub.n; ++i) {
        auto call = ans.plan[i];
        call.slot = sc.slots_[call.slot].time;
        sc.set(free[i], call);
    }
    return true;
}
inline j::object heuristic(Model &m, H h, string mode, double seconds, uint64_t seed) {
    require(seconds > 0, "positive time budget required");
    auto start = Clock::now();
    Options budget;
    budget.end = start + chrono::duration_cast<Clock::duration>(chrono::duration<double>(seconds));
    mt19937_64 rng(seed);
    Schedule sc(m, h);
    Ids order(m.n);
    iota(order.begin(), order.end(), 0);
    stable_sort(order.begin(), order.end(), [&](int i, int j) {
        return count(m.av[i].begin(), m.av[i].end(), true) < count(m.av[j].begin(), m.av[j].end(), true);
    });
    Answer best{"NO_INCUMBENT"};
    j::array log;
    int restarts = 0, attempts = 0, completed = 0, swaps = 0, min_free = INT_MAX, max_free = 0;
    auto save = [&]() {
        if (best.status != "FEASIBLE" || sc.cost < best.cost) {
            best = {"FEASIBLE", sc.cost, sc.plan};
            log.emplace_back(
                j::object{{"seconds", chrono::duration<double>(Clock::now() - start).count()},
                          {"cost", m.price(sc.cost)}});
        }
    };
    try {
        while (true) {
            budget.check();
            if (restarts++)
                shuffle(order.begin(), order.end(), rng);
            if (!sc.construct(order, mode == "Auction-CF", budget, rng)) {
                if (mode == "Greedy-MRTA" || mode == "Auction-CF")
                    break;
                continue;
            }
            save();
            if (mode == "Greedy-MRTA" || mode == "Auction-CF" || m.n == 0)
                break;
            if (mode == "RF-LNS") {
                int stale = 0;
                while (stale < max(10, m.n)) {
                    budget.check();
                    auto free = neighborhood(m, sc, rng, attempts++, budget);
                    min_free = min(min_free, int(free.size()));
                    max_free = max(max_free, int(free.size()));
                    bool improved = improve_forest(m, sc, free, budget);
                    ++completed;
                    if (improved) {
                        save();
                        stale = 0;
                    } else
                        ++stale;
                }
            } else {
                bool improved = true;
                while (improved) {
                    improved = false;
                    shuffle(order.begin(), order.end(), rng);
                    for (int u : order) {
                        auto old = sc.plan[u];
                        C oldval = sc.fee(u, old);
                        sc.set(u, {});
                        auto [val, c] = sc.best(u, budget);
                        sc.set(u, val < oldval ? c : old);
                        if (val < oldval) {
                            improved = true;
                            save();
                        }
                    }
                    for (int i = 0; i < m.n; ++i)
                        for (int k = i + 1; k < m.n; ++k) {
                            budget.check();
                            int u = order[i], v = order[k];
                            auto a = sc.plan[u], b = sc.plan[v];
                            C old = sc.fee(u, a) + sc.fee(v, b);
                            sc.set(u, {});
                            sc.set(v, {});
                            auto [c, x] = sc.best(u, budget, b.slot);
                            ++swaps;
                            if (c != INF) {
                                sc.set(u, x);
                                auto [d, y] = sc.best(v, budget, a.slot);
                                if (d != INF && c + d < old) {
                                    sc.set(v, y);
                                    improved = true;
                                    save();
                                    continue;
                                }
                                sc.set(u, {});
                            }
                            sc.set(u, a);
                            sc.set(v, b);
                        }
                }
            }
        }
    } catch (const Limit &) {
    }
    auto out = emit(m, best);
    out["anytime"] = move(log);
    out["restarts"] = restarts;
    out["neighborhoods_attempted"] = attempts;
    out["neighborhoods_solved"] = completed;
    out["swaps_evaluated"] = swaps;
    out["neighborhood_min"] = min_free == INT_MAX ? 0 : min_free;
    out["neighborhood_max"] = max_free;
    out["budget_seconds"] = seconds;
    out["elapsed_seconds"] = chrono::duration<double>(Clock::now() - start).count();
    return out;
}
} // namespace rf
