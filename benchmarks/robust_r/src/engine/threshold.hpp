#pragma once
#include "epigraph.hpp"
namespace robust {
inline Pick grouped(const Local &local, const Rows &rows, const Z &target, const Z &fixed, const Z &priv,
                    bool force_mip) {
    if ((fixed & target) != fixed)
        return {};
    Z unmet = target & ~fixed;
    int N = rows.size();
    if (!N)
        return unmet ? Pick{} : Pick{local.encoded(local.fixed), {}};
    Pick best;
    partitions(bits(unmet), N, [&](const vector<Z> &groups) {
        vector<Ids> domains;
        for (auto &g : groups) {
            set<int> d;
            for (auto &row : rows)
                for (auto &o : row)
                    if ((o.state.mask & target) == o.state.mask && !(o.state.mask & fixed & priv) &&
                        (o.state.mask & g) == g && (o.state.mask & priv) == (g & priv))
                        d.insert(o.state.b);
            if (d.empty())
                return;
            domains.emplace_back(d.begin(), d.end());
        }
        Ids labels;
        function<void(int)> label = [&](int k) {
            if (k < int(groups.size())) {
                for (int b : domains[k]) {
                    labels.push_back(b);
                    label(k + 1);
                    labels.pop_back();
                }
                return;
            }
            Menu menu;
            for (auto &row : rows) {
                map<pair<int, int>, MenuEdge> options;
                for (auto &o : row) {
                    auto &[b, mask] = o.state;
                    if ((mask & target) != mask || (mask & fixed & priv) ||
                        (b >= 0 && local.fixed[b] >= local.cap[b]))
                        continue;
                    auto offer = [&](int group) {
                        auto key = make_pair(b, group);
                        if (!options.contains(key) || o.value < options.at(key).cost)
                            options[key] = {b, group, o.state, o.value};
                    };
                    if (!(mask & priv))
                        offer(-1);
                    for (int j = 0; j < k; ++j)
                        if (labels[j] == b && (mask & groups[j]) == groups[j] &&
                            (mask & priv) == (groups[j] & priv))
                            offer(j);
                }
                if (options.empty())
                    return;
                menu.emplace_back();
                for (auto &[key, value] : options)
                    menu.back().push_back(value);
            }
            long long cells = 1;
            for (size_t b = 0; b < local.cap.size(); ++b)
                cells = min(100001LL, cells * (1LL + min(N, local.cap[b] - local.fixed[b])));
            auto candidate =
                force_mip || cells > 100000 ? epigraph(local, menu, labels) : compact(local, menu, labels);
            if (candidate.value < best.value)
                best = move(candidate);
        };
        label(0);
    });
    return best;
}
struct ThresholdForest : Forest {
    const Ids &attack;
    C theta, W;
    bool force_mip;
    ThresholdForest(const Model &m, const Tree &t, const Options &o, Stats &s, const vector<Bucket> &b,
                    const Ids &ctr, const Z &priv, const Ids &attack, C theta, C W, bool force)
        : Forest(m, t, o, s, b, ctr, priv, false, false), attack(attack), theta(theta), W(W),
          force_mip(force) {}
    Table robust_profile(int v) {
        int p = v - m.n;
        auto &children = t.children[v];
        Rows opts;
        for (int kid : children) {
            opts.emplace_back();
            for (auto &[k, r] : rows[kid])
                opts.back().push_back({k, r.cost});
        }
        Ids forced, maybe;
        for (int u : t.cut) {
            auto &task = m.tasks[u];
            if (bit(task.forced, p))
                forced.push_back(u);
            else if ((task.hits[p] << t.offset[u]) & priv)
                maybe.push_back(u);
        }
        Table out;
        submasks(all(maybe.size()), [&](const Z &chosen) {
            Ids calls = forced;
            Z mask = 0;
            for (int i : bits(chosen)) {
                int u = maybe[i];
                calls.push_back(u);
                mask |= m.tasks[u].hits[p] << t.offset[u];
            }
            Ids base(buckets.size()), cap;
            C fee = 0;
            for (int u : calls) {
                int b = central[u];
                ++base[b];
                fee += m.alpha[u][p][buckets[b].a];
            }
            for (auto &b : buckets)
                cap.push_back(capacity(b, m.copies[p].size() - attack[p], m.users[p].size()));
            set<Z> reachable{mask};
            for (auto &row : opts) {
                set<Z> next;
                for (auto &x : reachable)
                    for (auto &o : row)
                        if (!(x & o.state.mask & priv))
                            next.insert(x | o.state.mask);
                reachable = move(next);
            }
            for (int z = -1; z < (t.parent[v] < 0 ? 0 : int(buckets.size())); ++z) {
                Ids load = base;
                if (z >= 0)
                    ++load[z];
                bool ok = true;
                for (int b = 0; b < int(cap.size()); ++b)
                    if (load[b] > cap[b])
                        ok = false;
                if (!ok)
                    continue;
                Local local{m, p, buckets, load, cap, theta, W, bool(attack[p])};
                for (auto &target : reachable)
                    if ((target | t.outside[v]) == all(t.width)) {
                        auto pick = grouped(local, opts, target, mask, priv, force_mip);
                        if (pick.value == INF)
                            continue;
                        Record r;
                        r.cost = fee + pick.value;
                        r.calls = calls;
                        r.choices = move(pick.choice);
                        keep(out, {z, target}, move(r));
                    }
            }
        });
        return out;
    }
};
inline optional<C> jump(const Model &m, int p) {
    C delta = 0;
    for (auto &rank : m.rank[p]) {
        set<C> values;
        for (auto &r : rank)
            values.insert(r.first);
        if (values.size() > 2)
            return nullopt;
        if (values.size() == 2) {
            C gap = *values.rbegin() - *values.begin();
            if (delta && gap != delta)
                return nullopt;
            delta = gap;
        }
    }
    return delta;
}
inline j::object r2(Mission &input, int gamma, bool force_mip = false) {
    auto &m = input.m;
    if (!gamma)
        return r1(input, 0);
    Options opt;
    Stats stats;
    auto cut = select_cut(m, opt, stats, false);
    require(bool(cut), "cut unavailable");
    Tree tree(m, *cut);
    Ids attack = input.bars;
    for (int &k : attack)
        k = min(1, k);
    C W = 2 * input.bound + 1;
#ifndef ROBUST_WIDE
    require(Z(W + 1) * (Z(input.bound) + 1) * (m.P + m.n + 2) < (Z(1) << 112),
            "lexicographic price envelope exceeded");
#endif
    auto original_d = m.d;
    auto original_alpha = m.alpha;
    for (auto &row : m.d)
        for (auto &v : row)
            v *= W + 1;
    for (auto &row : m.alpha)
        for (auto &col : row)
            for (auto &v : col)
                v *= W + 1;
    C best = INF, win_theta = 0;
    Plan plan;
    int evaluations = 0;
    bool tier = true;
    vector<optional<C>> jumps;
    for (int p = 0; p < m.P; ++p) {
        jumps.push_back(jump(m, p));
        if (attack[p] && !jumps.back())
            tier = false;
    }
    buckets_for(m, tree, [&](auto &buckets, auto &central) {
        set<C> points{0};
        int eligible = accumulate(attack.begin(), attack.end(), 0);
        if (gamma < eligible)
            for (int p = 0; p < m.P; ++p)
                if (attack[p]) {
                    int deg = m.users[p].size();
                    if (jumps[p]) {
                        for (int j = 1; j <= deg; ++j)
                            points.insert(*jumps[p] * j);
                        continue;
                    }
                    Ids x(buckets.size());
                    function<void(int, int)> collect = [&](int b, int rest) {
                        if (b == int(x.size())) {
                            C nom = family_cost(m, p, buckets, x, {}), worst = nom;
                            for (int r : m.copies[p])
                                worst = max(worst, family_cost(m, p, buckets, x, {r}));
                            points.insert(worst - nom);
                            return;
                        }
                        int cap = capacity(buckets[b], m.copies[p].size() - 1, rest);
                        for (int k = 0; k <= cap; ++k) {
                            x[b] = k;
                            collect(b + 1, rest - k);
                        }
                    };
                    collect(0, deg);
                }
        for (C theta : points) {
            ++evaluations;
            function<void(int, Z)> cert = [&](int i, Z priv) {
                if (i < int(cut->size())) {
                    int u = cut->at(i);
                    each_certificate(m.tasks[u],
                                     [&](const Z &X) { cert(i + 1, priv | (X << tree.offset[u])); });
                    return;
                }
                ThresholdForest f(m, tree, opt, stats, buckets, central, priv, attack, theta, W, force_mip);
                for (auto it = tree.order.rbegin(); it != tree.order.rend(); ++it)
                    f.rows[*it] = *it < m.n ? f.task(*it) : f.robust_profile(*it);
                auto root = f.merge();
                if (root.cost == INF)
                    return;
                C score = root.cost + C(gamma) * theta * W;
                if (score < best) {
                    best = score;
                    win_theta = theta;
                    plan = f.recover(root);
                }
            };
            cert(0, 0);
        }
    });
    m.d = move(original_d);
    m.alpha = move(original_alpha);
    Answer ans{"INFEASIBLE"};
    C nominal = 0;
    if (best != INF) {
        nominal = evaluate(m, plan);
        require((best - nominal) % W == 0, "nominal recovery mismatch");
        ans = {"OPTIMAL", (best - nominal) / W, move(plan)};
    }
    auto out = result(m, ans, nominal);
    out["cut"] = arr(*cut);
    out["threshold"] = number(win_theta, m.scale);
    out["threshold_calls"] = evaluations;
    out["route"] = tier ? "two-tier" : "general";
    return out;
}
} // namespace robust
