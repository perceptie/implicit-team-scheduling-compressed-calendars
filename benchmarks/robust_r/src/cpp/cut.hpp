#pragma once
#include "model.hpp"
namespace rf {
// In the live two-core, every cycle traversing an interior degree-two
// vertex traverses the whole maximal chain. Branch on its cheapest legal
// interior task once, alongside the cycle's legal branch vertices.
inline Ids cycle(const Model &m, const vector<bool> &gone, bool reduce = false, const Ids &weight = {}) {
    int N = m.n + m.P;
    vector<int> degree(N), parent(N, -1), state(N);
    vector<bool> live(N);
    queue<int> q;
    for (int v = 0; v < N; ++v)
        if ((live[v] = !gone[v])) {
            for (int u : m.adj[v])
                degree[v] += !gone[u];
            if (degree[v] < 2)
                q.push(v);
        }
    while (!q.empty()) {
        int v = q.front();
        q.pop();
        if (!live[v])
            continue;
        live[v] = false;
        for (int w : m.adj[v])
            if (live[w] && --degree[w] == 1)
                q.push(w);
    }
    for (int root = 0; root < N; ++root)
        if (live[root] && !state[root]) {
            vector<pair<int, int>> stack{{root, 0}};
            state[root] = 1;
            while (!stack.empty()) {
                auto &[v, k] = stack.back();
                if (k == int(m.adj[v].size())) {
                    state[v] = 2;
                    stack.pop_back();
                    continue;
                }
                int u = m.adj[v][k++];
                if (!live[u] || u == parent[v])
                    continue;
                if (!state[u]) {
                    parent[u] = v;
                    state[u] = 1;
                    stack.emplace_back(u, 0);
                    continue;
                }
                if (state[u] != 1)
                    continue;
                Ids ring{v};
                while (ring.back() != u)
                    ring.push_back(parent[ring.back()]);
                if (!reduce)
                    return ring;
                auto joint = find_if(ring.begin(), ring.end(), [&](int z) { return degree[z] != 2; });
                if (joint != ring.end())
                    rotate(ring.begin(), joint, ring.end());
                Ids branch;
                int best = -1;
                auto flush = [&]() {
                    if (best >= 0)
                        branch.push_back(best);
                    best = -1;
                };
                for (int z : ring) {
                    if (degree[z] != 2) {
                        flush();
                        if (z < m.n)
                            branch.push_back(z);
                    } else if (z < m.n && (best < 0 || weight[z] < weight[best]))
                        best = z;
                }
                flush();
                return branch;
            }
        }
    return {};
}
inline bool valid_cut(const Model &m, const Ids &cut) {
    vector<bool> gone(m.n + m.P);
    for (int u : cut) {
        if (u < 0 || u >= m.n || gone[u])
            return false;
        gone[u] = true;
    }
    return cycle(m, gone).empty();
}
inline Ids mga(const Model &m, const Ids &weight) {
    int N = m.n + m.P;
    long long W = accumulate(weight.begin(), weight.end(), 0LL);
    vector<Rat> fee(N, 2 * Z(W) + 1);
    for (int u = 0; u < m.n; ++u)
        fee[u] = weight[u];
    Ids degree(N), chosen;
    vector<bool> live(N, true);
    deque<int> peel;
    for (int v = 0; v < N; ++v) {
        degree[v] = m.adj[v].size();
        if (degree[v] <= 1)
            peel.push_back(v);
    }
    auto remove = [&](int v, const Rat &ratio) {
        live[v] = false;
        for (int u : m.adj[v])
            if (live[u]) {
                fee[u] -= ratio;
                if (--degree[u] <= 1)
                    peel.push_back(u);
            }
    };
    Rat charge = 0;
    for (;;) {
        while (!peel.empty()) {
            int v = peel.front();
            peel.pop_front();
            if (live[v])
                remove(v, charge);
        }
        int pick = -1;
        // S1 uses tagged IDs in ties: ('q',p) precedes ('t',u).
        for (int k = 0; k < N; ++k) {
            int v = (k + m.n) % N;
            if (!live[v])
                continue;
            if (pick < 0 || fee[v] * degree[pick] < fee[pick] * degree[v])
                pick = v;
        }
        if (pick < 0)
            break;
        charge = fee[pick] / degree[pick];
        chosen.push_back(pick);
        remove(pick, charge);
    }
    vector<bool> gone(N);
    for (int v : chosen)
        gone[v] = true;
    for (auto it = chosen.rbegin(); it != chosen.rend(); ++it) {
        gone[*it] = false;
        if (!cycle(m, gone).empty())
            gone[*it] = true;
    }
    Ids result;
    for (int v = 0; v < N; ++v)
        if (gone[v]) {
            require(v < m.n, "profile protection invariant");
            result.push_back(v);
        }
    return result;
}
inline optional<Ids> select_cut(const Model &m, const Options &opt, Stats &stats, bool zero = false) {
    if (opt.cut == "supplied") {
        if (!valid_cut(m, opt.supplied))
            return {};
        if (zero)
            for (int u : opt.supplied)
                if (m.tasks[u].w)
                    return {};
        return opt.supplied;
    }
    require(opt.cut == "exact_weighted" || opt.cut == "mga_weighted" || opt.cut == "mga_unweighted",
            "unknown cut mode");
    Ids weight;
    vector<bool> gone(m.n + m.P);
    for (int u = 0; u < m.n; ++u) {
        int w = m.tasks[u].w;
        weight.push_back(zero ? (w ? 2 * m.n + 1 : 1) : (opt.cut == "mga_unweighted" ? 1 : 1 + w));
        if (zero && !w)
            gone[u] = true;
    }
    if (zero && !cycle(m, gone).empty())
        return {};
    fill(gone.begin(), gone.end(), false);
    Ids best = mga(m, weight);
    if (opt.cut != "exact_weighted" || best.empty())
        return best;
    long long upper = 0;
    for (int u : best)
        upper += weight[u];
    Ids path;
    function<void(long long)> visit = [&](long long paid) {
        if (paid >= upper)
            return;
        if (stats.bb >= opt.nodes) {
            stats.bb_closed = false;
            return;
        }
        opt.check();
        ++stats.bb;
        auto ring = cycle(m, gone, true, weight);
        if (ring.empty()) {
            best = path;
            upper = paid;
            return;
        }
        sort(ring.begin(), ring.end(),
             [&](int i, int j) { return tie(weight[i], i) < tie(weight[j], j); });
        for (int u : ring) {
            if (paid + weight[u] >= upper)
                break;
            gone[u] = true;
            path.push_back(u);
            visit(paid + weight[u]);
            path.pop_back();
            gone[u] = false;
            if (!stats.bb_closed)
                break;
        }
    };
    visit(0);
    sort(best.begin(), best.end());
    return best;
}
} // namespace rf
