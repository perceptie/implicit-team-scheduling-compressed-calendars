#pragma once
#include "mission.hpp"
namespace robust {
// Exact two-phase simplex, max c.x, A.x <= b, x >= 0. Bland's rule handles ties.
struct Tableau {
    int m, n;
    Ids basic, nonbasic;
    vector<vector<Rat>> a;
    Tableau(const vector<vector<Rat>> &A, const vector<Rat> &b, const vector<Rat> &c)
        : m(b.size()), n(c.size()), basic(m), nonbasic(n + 1), a(m + 2, vector<Rat>(n + 2)) {
        for (int i = 0; i < m; ++i) {
            for (int j = 0; j < n; ++j)
                a[i][j] = A[i][j];
            basic[i] = n + i;
            a[i][n] = -1;
            a[i][n + 1] = b[i];
        }
        for (int j = 0; j < n; ++j) {
            nonbasic[j] = j;
            a[m][j] = -c[j];
        }
        nonbasic[n] = -1;
        a[m + 1][n] = 1;
    }
    void pivot(int r, int s) {
        Rat inv = 1 / a[r][s];
        for (int i = 0; i < m + 2; ++i)
            if (i != r && a[i][s] != 0) {
                Rat f = a[i][s] * inv;
                for (int j = 0; j < n + 2; ++j)
                    if (j != s && a[r][j] != 0)
                        a[i][j] -= a[r][j] * f;
                a[i][s] = -f;
            }
        for (int j = 0; j < n + 2; ++j)
            if (j != s)
                a[r][j] *= inv;
        a[r][s] = inv;
        swap(basic[r], nonbasic[s]);
    }
    bool phase(int obj) {
        for (;;) {
            int s = -1, r = -1;
            for (int j = 0; j <= n; ++j)
                if ((obj == m + 1 || nonbasic[j] != -1) && a[obj][j] < 0 &&
                    (s < 0 || nonbasic[j] < nonbasic[s]))
                    s = j;
            if (s < 0)
                return true;
            for (int i = 0; i < m; ++i)
                if (a[i][s] > 0) {
                    if (r < 0) {
                        r = i;
                        continue;
                    }
                    Rat left = a[i][n + 1] * a[r][s], right = a[r][n + 1] * a[i][s];
                    if (left < right || (left == right && basic[i] < basic[r]))
                        r = i;
                }
            if (r < 0)
                return false;
            pivot(r, s);
        }
    }
    optional<vector<Rat>> solve() {
        int r = 0;
        for (int i = 1; i < m; ++i)
            if (a[i][n + 1] < a[r][n + 1])
                r = i;
        if (m && a[r][n + 1] < 0) {
            pivot(r, n);
            if (!phase(m + 1) || a[m + 1][n + 1] != 0)
                return nullopt;
            for (int i = 0; i < m; ++i)
                if (basic[i] == -1) {
                    int s = -1;
                    for (int j = 0; j <= n; ++j)
                        if (a[i][j] != 0 && (s < 0 || nonbasic[j] < nonbasic[s]))
                            s = j;
                    if (s >= 0)
                        pivot(i, s);
                }
        }
        require(phase(m), "unbounded epigraph");
        vector<Rat> x(n);
        for (int i = 0; i < m; ++i)
            if (basic[i] >= 0 && basic[i] < n)
                x[basic[i]] = a[i][n + 1];
        return x;
    }
};
struct MenuEdge {
    int bucket, group;
    State state;
    C cost;
};
using Menu = vector<vector<MenuEdge>>;
struct Local {
    const Model &m;
    int p;
    const vector<Bucket> &bs;
    Ids fixed, cap;
    C theta, W;
    bool attacked;
    pair<C, C> fee(const Ids &x) const {
        C nominal = family_cost(m, p, bs, x, {}), offered = nominal;
        if (attacked)
            for (int r : m.copies[p])
                offered = max(offered, family_cost(m, p, bs, x, {r}) - theta);
        return {offered, nominal};
    }
    C encoded(const Ids &x) const {
        auto [v, n] = fee(x);
        return W * v + n;
    }
};
// For fixed integer exits the remaining problem is a min-cost integral transportation network.
inline Pick fixed_flow(const Menu &rows, const Ids &labels, const Ids &demand) {
    int N = rows.size(), K = labels.size(), B = demand.size(), group = 1 + N, bucket = group + K,
        sink = bucket + B + 1;
    Flow net(sink + 1);
    vector<vector<pair<Flow::Ref, State>>> refs(N);
    Ids rest = demand;
    rest.push_back(N - accumulate(demand.begin(), demand.end(), 0));
    for (int i = 0; i < K; ++i) {
        int b = labels[i] < 0 ? B : labels[i];
        --rest[b];
        net.edge(group + i, sink, 1, 0);
    }
    for (int b = 0; b <= B; ++b) {
        if (rest[b] < 0)
            return {};
        net.edge(bucket + b, sink, rest[b], 0);
    }
    for (int i = 0; i < N; ++i) {
        net.edge(0, 1 + i, 1, 0);
        for (auto &e : rows[i]) {
            int dest = e.group < 0 ? bucket + (e.bucket < 0 ? B : e.bucket) : group + e.group;
            refs[i].emplace_back(net.edge(1 + i, dest, 1, e.cost), e.state);
        }
    }
    Stats stats;
    Pick out;
    out.value = net.send(N, stats, {});
    if (out.value != INF)
        for (auto &row : refs)
            for (auto &[ref, state] : row)
                if (net.used(ref)) {
                    out.choice.push_back(state);
                    break;
                }
    return out;
}
inline Pick compact(const Local &l, const Menu &rows, const Ids &labels) {
    using Key = pair<Z, Ids>;
    map<Key, Cell> dp{{{0, l.fixed}, {0, {}}}};
    for (auto &row : rows) {
        map<Key, Cell> next;
        for (auto &[key, old] : dp)
            for (auto &e : row) {
                if (e.group >= 0 && bit(key.first, e.group))
                    continue;
                auto k = key;
                if (e.group >= 0)
                    bit_set(k.first, e.group);
                if (e.bucket >= 0 && ++k.second[e.bucket] > l.cap[e.bucket])
                    continue;
                C cost = old.value + e.cost;
                auto &dest = next[k];
                if (cost < dest.value)
                    dest = {cost, make_shared<Trace>(Trace{e.state, old.trace})};
            }
        dp = move(next);
    }
    Pick out;
    shared_ptr<const Trace> trace;
    for (auto &[k, v] : dp)
        if (k.first == all(labels.size())) {
            C cost = v.value + l.encoded(k.second);
            if (cost < out.value) {
                out.value = cost;
                trace = v.trace;
            }
        }
    for (; trace; trace = trace->prev)
        out.choice.push_back(trace->state);
    reverse(out.choice.begin(), out.choice.end());
    return out;
}
struct Linear {
    vector<vector<Rat>> A;
    vector<Rat> b, c;
    explicit Linear(int n) : c(n) {}
    void le(vector<Rat> row, Rat rhs) {
        A.push_back(move(row));
        b.push_back(rhs);
    }
    void eq(vector<Rat> row, Rat rhs) {
        le(row, rhs);
        for (auto &x : row)
            x = -x;
        le(move(row), -rhs);
    }
    vector<Rat> row() const { return vector<Rat>(c.size()); }
};
inline Pick epigraph(const Local &l, const Menu &rows, const Ids &labels) {
    int B = l.bs.size(), N = rows.size();
    vector<Ids> scen(1);
    if (l.attacked)
        for (int r : l.m.copies[l.p])
            scen.push_back({r});
    Ids offset{0};
    for (auto &row : rows)
        offset.push_back(offset.back() + row.size());
    int x0 = offset.back(), f0 = x0 + B, v = f0 + scen.size() * B;
    Linear lp(v + 1);
    auto add = [&](int i, auto predicate) {
        auto c = lp.row();
        for (int j = 0; j < int(rows[i].size()); ++j)
            if (predicate(rows[i][j]))
                c[offset[i] + j] = 1;
        return c;
    };
    for (int i = 0; i < N; ++i) {
        lp.eq(add(i, [](auto &) { return true; }), 1);
        for (int j = 0; j < int(rows[i].size()); ++j)
            lp.c[offset[i] + j] = -Z(rows[i][j].cost);
    }
    for (int k = 0; k < int(labels.size()); ++k) {
        auto c = lp.row();
        for (int i = 0; i < N; ++i)
            for (int j = 0; j < int(rows[i].size()); ++j)
                if (rows[i][j].group == k)
                    c[offset[i] + j] = 1;
        lp.eq(c, 1);
    }
    for (int b = 0; b < B; ++b) {
        auto c = lp.row();
        c[x0 + b] = 1;
        lp.le(c, l.cap[b]);
        for (int i = 0; i < N; ++i)
            for (int j = 0; j < int(rows[i].size()); ++j)
                if (rows[i][j].bucket == b)
                    c[offset[i] + j] = -1;
        lp.eq(c, l.fixed[b]);
    }
    // Translate every signed epigraph by an exact common lower bound.
    C floor = 0;
    for (int b = 0; b < B; ++b) {
        auto &rank = l.m.rank[l.p][l.bs[b].a];
        if (!rank.empty())
            floor += min(C(0), rank.front().first) * l.cap[b];
    }
    for (int k = 0; k < int(scen.size()); ++k) {
        for (int b = 0; b < B; ++b) {
            int f = f0 + k * B + b;
            H g = l.bs[b].count;
            int used = 0;
            C prefix = 0;
            auto line = [&](C slope) {
                auto c = lp.row();
                c[x0 + b] = Z(slope);
                c[f] = -1;
                lp.le(c, Z(floor - prefix + C(used) * slope));
            };
            if (!l.cap[b])
                line(0);
            for (auto [price, r] : l.m.rank[l.p][l.bs[b].a]) {
                if (used >= l.cap[b])
                    break;
                if (!scen[k].empty() && scen[k][0] == r)
                    continue;
                line(price);
                int take = min<H>(g, l.cap[b] - used);
                used += take;
                prefix += take * price;
            }
            require(used == l.cap[b], "epigraph capacity beyond survivors");
        }
        auto c = lp.row();
        for (int b = 0; b < B; ++b)
            c[f0 + k * B + b] = 1;
        c[v] = -1;
        lp.le(c, Z((1 - B) * floor + (k ? l.theta : 0)));
    }
    lp.c[v] = -Z(l.W);
    for (int b = 0; b < B; ++b)
        lp.c[f0 + b] = -1;
    C constant = (l.W + B) * floor;
    Pick best;
    function<void()> branch = [&] {
        Tableau tableau(lp.A, lp.b, lp.c);
        auto sol = tableau.solve();
        if (!sol)
            return;
        Rat bound = Z(constant);
        for (int i = 0; i <= v; ++i)
            bound -= lp.c[i] * (*sol)[i];
        if (best.value != INF && bound >= Z(best.value))
            return;
        Ids demand(B);
        for (int b = 0; b < B; ++b) {
            auto value = (*sol)[x0 + b];
            Z low = numerator(value) / denominator(value);
            if (denominator(value) != 1) {
                auto c = lp.row();
                c[x0 + b] = 1;
                lp.le(c, low);
                branch();
                lp.A.pop_back();
                lp.b.pop_back();
                c[x0 + b] = -1;
                lp.le(c, -low - 1);
                branch();
                lp.A.pop_back();
                lp.b.pop_back();
                return;
            }
            demand[b] = low.convert_to<int>() - l.fixed[b];
        }
        auto candidate = fixed_flow(rows, labels, demand);
        require(candidate.value != INF, "integral exit flow failed");
        for (int b = 0; b < B; ++b)
            demand[b] += l.fixed[b];
        candidate.value += l.encoded(demand);
        require(Rat(Z(candidate.value)) == bound, "rational LP and integer flow disagree");
        if (candidate.value < best.value)
            best = move(candidate);
    };
    branch();
    return best;
}
} // namespace robust
