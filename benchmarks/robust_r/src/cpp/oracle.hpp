#pragma once
#include "model.hpp"
#include <memory>
namespace rf {
struct Edge {
    int to, back, cap;
    C fee;
};
struct Flow {
    vector<vector<Edge>> adj;
    explicit Flow(int n) : adj(n) {}
    using Ref = pair<int, int>;
    Ref edge(int u, int v, int cap, C fee) {
        require(u < v, "initial flow graph is not topological");
        int i = adj[u].size(), j = adj[v].size();
        adj[u].push_back({v, j, cap, fee});
        adj[v].push_back({u, i, 0, -fee});
        return {u, i};
    }
    bool used(Ref ref) const {
        auto [u, i] = ref;
        return !adj[u][i].cap;
    }
    C send(int units, Stats &s, const Options &opt) {
        int N = adj.size(), t = N - 1;
        vector<C> potential(N, 0);
        // Shortest labels from a virtual zero-cost source to every vertex.
        for (int i = 0; i < N; ++i)
            for (auto e : adj[i])
                if (e.cap)
                    potential[e.to] = min(potential[e.to], potential[i] + e.fee);
        C total = 0;
        ++s.networks;
        while (units > 0) {
            opt.check();
            vector<C> d(N, INF);
            vector<Ref> prev(N, {-1, 0});
            d[0] = 0;
            priority_queue<pair<C, int>, vector<pair<C, int>>, greater<pair<C, int>>> pq;
            pq.emplace(0, 0);
            while (!pq.empty()) {
                auto [dist, u] = pq.top();
                pq.pop();
                if (dist != d[u])
                    continue;
                for (int i = 0; i < int(adj[u].size()); ++i) {
                    auto e = adj[u][i];
                    if (!e.cap)
                        continue;
                    C nd = dist + e.fee + potential[u] - potential[e.to];
                    if (nd < d[e.to]) {
                        d[e.to] = nd;
                        prev[e.to] = {u, i};
                        pq.emplace(nd, e.to);
                    }
                }
            }
            if (d[t] == INF)
                return INF;
            for (int i = 0; i < N; ++i)
                if (d[i] != INF)
                    potential[i] += d[i];
            int flow = units;
            for (int v = t; v;) {
                auto [u, i] = prev[v];
                flow = min(flow, adj[u][i].cap);
                v = u;
            }
            for (int v = t; v;) {
                auto [u, i] = prev[v];
                auto &e = adj[u][i];
                e.cap -= flow;
                adj[v][e.back].cap += flow;
                v = u;
            }
            units -= flow;
            total += flow * (potential[t] - potential[0]);
            ++s.augments;
        }
        return total;
    }
};
struct State {
    int b;
    Z mask;
    auto operator<(const State &o) const {
        return tie(b, mask) < tie(o.b, o.mask);
    }
};
struct Option {
    State state;
    C value;
};
using Rows = vector<vector<Option>>;
struct Pick {
    C value = INF;
    vector<State> choice;
};
template <class F> void submasks(const Z &mask, F f) {
    Z s = mask;
    for (;;) {
        f(s);
        if (!s)
            break;
        s = (s - 1) & mask;
    }
}
inline void partitions(const Ids &bits, int max_groups, const function<void(const vector<Z> &)> &fn) {
    vector<Z> groups;
    function<void(int)> rec = [&](int i) {
        if (i == int(bits.size())) {
            fn(groups);
            return;
        }
        for (int j = 0; j < int(groups.size()); ++j) {
            bit_set(groups[j], bits[i]);
            rec(i + 1);
            bit_unset(groups[j], bits[i]);
        }
        if (int(groups.size()) < max_groups) {
            groups.push_back(Z(1) << bits[i]);
            rec(i + 1);
            groups.pop_back();
        }
    };
    rec(0);
}
struct Trace {
    State state;
    shared_ptr<const Trace> prev;
};
struct Cell {
    C value = INF;
    shared_ptr<const Trace> trace;
};
inline Pick subset_dp(const Rows &rows, const Z &U, const Z &priv, const vector<vector<C>> &marg,
                      bool affine, const Options &opt) {
    // A child may accept any subset of its ordinary hits, but must own every
    // private hit. A single cheapest attaining option suffices for each (A,b).
    using Key = pair<Z, Ids>;
    map<Key, Cell> dp;
    Ids active;
    for (int b = 0; b < int(marg.size()); ++b)
        if (!marg[b].empty())
            active.push_back(b);
    Ids initial(affine ? 0 : active.size());
    dp[{0, initial}] = {0, {}};
    for (auto &row : rows) {
        opt.check();
        map<Z, map<int, Option>> q;
        for (auto &o : row) {
            int b = o.state.b;
            if (b >= 0 && marg[b].empty())
                continue;
            Z fixed = o.state.mask & priv, optional = (o.state.mask & U) & ~priv;
            submasks(optional, [&](const Z &subset) {
                Z a = subset | fixed;
                C value = o.value + (affine && b >= 0 ? marg[b][0] : 0);
                int key = affine ? -1 : b;
                auto &menu = q[a];
                auto it = menu.find(key);
                if (it == menu.end() || value < it->second.value)
                    menu[key] = {o.state, value};
            });
        }
        map<Key, Cell> next;
        for (auto &[key, x] : dp)
            submasks(U & ~key.first, [&](const Z &a) {
                auto it = q.find(a);
                if (it == q.end())
                    return;
                for (auto &[b, o] : it->second) {
                    Ids used = key.second;
                    C fee = x.value + o.value;
                    if (b >= 0) {
                        int k = lower_bound(active.begin(), active.end(), b) - active.begin();
                        if (used[k] == int(marg[b].size()))
                            continue;
                        fee += marg[b][used[k]++];
                    }
                    auto &cell = next[{key.first | a, used}];
                    if (fee < cell.value)
                        cell = {fee, make_shared<Trace>(Trace{o.state, x.trace})};
                }
            });
        dp = move(next);
    }
    Pick result;
    shared_ptr<const Trace> tr;
    for (auto &[k, v] : dp)
        if (k.first == U && v.value < result.value) {
            result.value = v.value;
            tr = v.trace;
        }
    while (tr) {
        result.choice.push_back(tr->state);
        tr = tr->prev;
    }
    reverse(result.choice.begin(), result.choice.end());
    return result;
}
inline Pick transport(const Rows &rows, const Z &priv, const vector<Z> &groups, const Ids &labels,
                      const vector<vector<C>> &marg, bool prune, Stats &s, const Options &opt) {
    int N = rows.size(), K = groups.size(), B = marg.size();
    int child = 1, group = child + N, bucket = group + K, off = bucket + B, collector = off + 1,
        sink = collector + 1;
    Flow net(sink + 1);
    vector<vector<pair<Flow::Ref, State>>> refs(N);
    for (int i = 0; i < N; ++i) {
        net.edge(0, child + i, 1, 0);
        map<int, Option> best;
        auto offer = [&](int dest, const Option &o) {
            if (prune) {
                if (!best.contains(dest) || o.value < best.at(dest).value)
                    best[dest] = o;
            } else
                refs[i].emplace_back(net.edge(child + i, dest, 1, o.value), o.state);
        };
        for (auto &o : rows[i]) {
            int b = o.state.b;
            auto &mask = o.state.mask;
            if (!(mask & priv))
                offer(b < 0 ? off : bucket + b, o);
            for (int k = 0; k < K; ++k)
                if (labels[k] == b && (mask & groups[k]) == groups[k] &&
                    (mask & priv) == (groups[k] & priv))
                    offer(group + k, o);
        }
        for (auto &[dest, o] : best)
            refs[i].emplace_back(net.edge(child + i, dest, 1, o.value), o.state);
        if (refs[i].empty())
            return {};
    }
    for (int k = 0; k < K; ++k) {
        net.edge(group + k, sink, 1, 0);
        net.edge(0, labels[k] < 0 ? off : bucket + labels[k], 1, 0);
    }
    net.edge(off, collector, N, 0);
    net.edge(collector, sink, N, 0);
    for (int b = 0; b < B; ++b)
        for (C fee : marg[b])
            net.edge(bucket + b, collector, 1, fee);
    Pick out;
    out.value = net.send(N + K, s, opt);
    if (out.value != INF)
        for (auto &row : refs)
            for (auto &[arc, state] : row)
                if (net.used(arc))
                    out.choice.push_back(state);
    return out;
}
inline Pick oracle(const Rows &input, const Z &target, const Z &fixed, const Z &priv,
                   const vector<vector<C>> &marg, Stats &s, const Options &opt) {
    if ((fixed & target) != fixed)
        return {};
    Rows rows;
    for (auto &row : input) {
        rows.emplace_back();
        for (auto &o : row)
            if ((o.state.mask & target) == o.state.mask && !(o.state.mask & fixed & priv))
                rows.back().push_back(o);
        if (rows.back().empty())
            return {};
    }
    Z U = target & ~fixed;
    int N = rows.size();
    if (N == 0)
        return U == 0 ? Pick{0, {}} : Pick{};
    if (opt.oracle == "adaptive") {
        if (!U) {
            ++s.tier1;
            return transport(rows, priv, {}, {}, marg, true, s, opt);
        }
        bool affine = true;
        int r = 0;
        int64_t product = 1;
        for (auto &v : marg)
            if (!v.empty()) {
                ++r;
                product = min<int64_t>(opt.dp_limit + 1LL,
                                       product * (min<int64_t>(opt.dp_limit + 1LL, v.size() + 1)));
                if (int(v.size()) < N || v.front() != v.back())
                    affine = false;
            }
        if (affine || (r <= opt.r_thresh && product <= opt.dp_limit)) {
            ++s.tier2;
            return subset_dp(rows, U, priv, marg, affine, opt);
        }
    }
    ++s.tier3;
    bool prune = opt.oracle != "general_unpruned";
    Pick best;
    partitions(bits(U), N, [&](auto &groups) {
        vector<Ids> menus;
        for (auto &G : groups) {
            set<int> bs;
            if (prune) {
                for (auto &row : rows)
                    for (auto &o : row)
                        if ((o.state.mask & G) == G && (o.state.mask & priv) == (G & priv))
                            bs.insert(o.state.b);
            } else
                for (int b = -1; b < int(marg.size()); ++b)
                    bs.insert(b);
            menus.emplace_back(bs.begin(), bs.end());
        }
        Ids labels, used(marg.size());
        function<void(int)> rec = [&](int k) {
            opt.check();
            if (k == int(groups.size())) {
                auto p = transport(rows, priv, groups, labels, marg, prune, s, opt);
                if (p.value < best.value)
                    best = move(p);
                return;
            }
            for (int b : menus[k]) {
                if (prune && b >= 0 && used[b] >= int(marg[b].size()))
                    continue;
                labels.push_back(b);
                if (b >= 0)
                    ++used[b];
                rec(k + 1);
                if (b >= 0)
                    --used[b];
                labels.pop_back();
            }
        };
        rec(0);
    });
    return best;
}
} // namespace rf
