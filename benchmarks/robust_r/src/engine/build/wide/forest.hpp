#pragma once
#include "cut.hpp"
#include "oracle.hpp"
namespace rf {
struct Bucket {
    int a;
    H first, count;
};
struct Tree {
    Ids cut, parent, order, roots, offset, depth;
    vector<Ids> children;
    vector<Z> outside;
    vector<vector<Z>> required_prefix;
    vector<Z> root_prefix;
    int width = 0;
    Tree(const Model &m, const Ids &S)
        : cut(S), parent(m.n + m.P, -2), offset(m.n), children(m.n + m.P) {
        depth.assign(m.n + m.P, 0);
        for (int u : cut) {
            parent[u] = -3;
            offset[u] = width;
            width += m.tasks[u].w;
        }
        for (int v = 0; v < m.n + m.P; ++v)
            if (parent[v] == -2) {
                roots.push_back(v);
                parent[v] = -1;
                Ids stack{v};
                while (!stack.empty()) {
                    int x = stack.back();
                    stack.pop_back();
                    order.push_back(x);
                    for (int y : m.adj[x])
                        if (parent[y] == -2) {
                            parent[y] = x;
                            depth[y] = depth[x] + 1;
                            children[x].push_back(y);
                            stack.push_back(y);
                        } else if (y != parent[x] && parent[y] != -3)
                            throw logic_error("cycle after cut");
                }
            }
        // A central clause whose suppliers all lie in a processed prefix
        // must already be covered. The bounds depend only on topology.
        outside.resize(m.n + m.P);
        required_prefix.resize(m.n + m.P);
        vector<Z> local(m.n + m.P), support(m.n + m.P);
        for (int p = 0; p < m.P; ++p)
            for (int u : cut)
                local[m.n + p] |= m.tasks[u].hits[p] << offset[u];
        support = local;
        for (auto it = order.rbegin(); it != order.rend(); ++it)
            if (parent[*it] >= 0)
                support[parent[*it]] |= support[*it];
        Z full = all(width);
        auto distribute = [&](const Ids &branch, Z earlier, Z other, vector<Z> &needed) {
            vector<Z> suffix(branch.size() + 1);
            suffix.back() = other;
            for (int i = int(branch.size()) - 1; i >= 0; --i)
                suffix[i] = suffix[i + 1] | support[branch[i]];
            for (int i = 0; i < int(branch.size()); ++i) {
                int child = branch[i];
                outside[child] = earlier | suffix[i + 1];
                needed.push_back(full & ~suffix[i + 1]);
                earlier |= support[child];
            }
        };
        distribute(roots, 0, 0, root_prefix);
        for (int v : order)
            distribute(children[v], local[v], outside[v] | local[v], required_prefix[v]);
    }
};
struct Record {
    C cost = INF;
    int bucket = -1;
    vector<State> choices;
    Ids calls, robots;
};
using Table = map<State, Record>;
inline void keep(Table &table, const State &state, Record rec) {
    auto &old = table[state];
    if (rec.cost < old.cost)
        old = move(rec);
}
struct Forest {
    const Model &m;
    const Tree &t;
    const Options &opt;
    Stats &s;
    vector<Bucket> buckets;
    Ids central;
    Z priv;
    bool arbitrary, feas;
    vector<Table> rows;
    Forest(const Model &m, const Tree &t, const Options &opt, Stats &s, vector<Bucket> b, Ids ctr,
           Z priv, bool arb, bool feas)
        : m(m), t(t), opt(opt), s(s), buckets(move(b)), central(move(ctr)), priv(priv), arbitrary(arb),
          feas(feas), rows(m.n + m.P) {}
    Table task(int u) {
        Table out;
        auto &task = m.tasks[u];
        int par = t.parent[u], p = par - m.n;
        for (int z = -1; z < (par < 0 ? 0 : int(buckets.size())); ++z) {
            if (par >= 0 && bit(task.forced, p) && z < 0)
                continue;
            for (int b = 0; b < int(buckets.size()); ++b) {
                int a = buckets[b].a;
                if (!m.av[u][a] || (z >= 0 && z != b))
                    continue;
                if (feas) {
                    Z cover = z < 0 ? Z(0) : m.profiles[p];
                    Record r;
                    r.cost = 0;
                    r.bucket = b;
                    bool ok = true;
                    for (int v : t.children[u]) {
                        if (rows[v].contains({b, 0})) {
                            cover |= m.profiles[v - m.n];
                            r.choices.push_back({b, 0});
                        } else if (rows[v].contains({-1, 0}))
                            r.choices.push_back({-1, 0});
                        else {
                            ok = false;
                            break;
                        }
                    }
                    if (ok && (cover & m.req[u]) == m.req[u])
                        keep(out, {z, 0}, move(r));
                    continue;
                }
                Z full = all(task.w);
                each_certificate(task, [&](const Z &X) {
                    opt.check();
                    Z hit = z < 0 ? Z(0) : task.hits[p];
                    if (z >= 0 && !bit(task.forced, p) && !(hit & X))
                        return;
                    using Key = pair<Z, Z>;
                    map<Key, Cell> dp;
                    dp[{hit, 0}] = {m.d[u][a] + (z >= 0 && !arbitrary ? m.alpha[u][p][a] : 0), {}};
                    for (int i = 0; i < int(t.children[u].size()); ++i) {
                        int v = t.children[u][i], cp = v - m.n;
                        map<Key, Cell> next;
                        bool forced = bit(task.forced, cp);
                        for (auto &[k, x] : dp)
                            for (auto &[cs, rec] : rows[v]) {
                                if (cs.b != b && (cs.b != -1 || forced))
                                    continue;
                                if (k.second & cs.mask & priv)
                                    continue;
                                Z mask = k.second | cs.mask;
                                if ((mask & t.required_prefix[u][i]) != t.required_prefix[u][i])
                                    continue;
                                Z h = cs.b < 0 ? Z(0) : task.hits[cp];
                                if (cs.b >= 0 && !forced && !(h & X))
                                    continue;
                                if (k.first & h & X)
                                    continue;
                                C newval = x.value + rec.cost +
                                           (cs.b >= 0 && !arbitrary ? m.alpha[u][cp][a] : 0);
                                auto &vnext = next[{k.first | h, mask}];
                                if (newval < vnext.value)
                                    vnext = {newval, make_shared<Trace>(Trace{cs, x.trace})};
                            }
                        dp = move(next);
                        if (dp.empty())
                            break;
                    }
                    for (auto &[k, x] : dp)
                        if (k.first == full) {
                            State key{z, k.second};
                            if (out.contains(key) && out.at(key).cost <= x.value)
                                continue;
                            Record r;
                            r.cost = x.value;
                            r.bucket = b;
                            for (auto tr = x.trace; tr; tr = tr->prev)
                                r.choices.push_back(tr->state);
                            reverse(r.choices.begin(), r.choices.end());
                            keep(out, key, move(r));
                        }
                });
            }
        }
        return out;
    }
    Record seats(int v, int z, const Ids &fixed) {
        int p = v - m.n;
        auto &children = t.children[v];
        Ids tasks = fixed;
        if (z >= 0)
            tasks.push_back(t.parent[v]);
        int first = tasks.size();
        tasks.insert(tasks.end(), children.begin(), children.end());
        int N = tasks.size(), base = 1 + N;
        map<pair<int, int>, int> nodes;
        for (int b = 0; b < int(buckets.size()); ++b)
            for (auto [beta, r] : m.rank[p][buckets[b].a])
                nodes[{b, r}] = base + nodes.size();
        int sink = base + nodes.size();
        Flow net(sink + 1);
        vector<vector<tuple<Flow::Ref, State, int>>> refs(N);
        for (auto &[key, x] : nodes)
            net.edge(x, sink, min<H>(N, buckets[key.first].count), 0);
        for (int i = 0; i < N; ++i) {
            int u = tasks[i];
            net.edge(0, 1 + i, 1, 0);
            auto add = [&](State state, C val) {
                int b = state.b;
                if (b < 0)
                    refs[i].emplace_back(net.edge(i + 1, sink, 1, val), state, -1);
                else
                    for (auto [beta, r] : m.rank[p][buckets[b].a])
                        refs[i].emplace_back(
                            net.edge(i + 1, nodes.at({b, r}), 1, val + m.c[u][r][buckets[b].a]), state,
                            r);
            };
            if (i < first)
                add({i < int(fixed.size()) ? central[u] : z, 0}, 0);
            else
                for (auto &[state, rec] : rows[u])
                    add(state, rec.cost);
        }
        ++s.tier1;
        Record rec;
        rec.calls = fixed;
        rec.cost = net.send(N, s, opt);
        if (rec.cost == INF)
            return rec;
        for (int i = 0; i < N; ++i)
            for (auto &[ref, state, r] : refs[i])
                if (net.used(ref)) {
                    rec.robots.push_back(r);
                    if (i >= first)
                        rec.choices.push_back(state);
                    break;
                }
        return rec;
    }
    Table profile(int v) {
        int p = v - m.n;
        auto &children = t.children[v];
        Rows options;
        for (int child : children) {
            options.emplace_back();
            for (auto &[k, r] : rows[child])
                options.back().push_back({k, r.cost});
        }
        Ids force, maybe;
        for (int u : t.cut) {
            auto &task = m.tasks[u];
            if (bit(task.forced, p))
                force.push_back(u);
            else if ((task.hits[p] << t.offset[u]) & priv)
                maybe.push_back(u);
        }
        Table out;
        submasks(all(maybe.size()), [&](const Z &chosen) {
            Ids calls = force;
            Z fixedMask = 0;
            for (int i : bits(chosen)) {
                int u = maybe[i];
                calls.push_back(u);
                fixedMask |= m.tasks[u].hits[p] << t.offset[u];
            }
            for (int z = -1; z < (t.parent[v] < 0 ? 0 : int(buckets.size())); ++z) {
                if (arbitrary) {
                    auto rec = seats(v, z, calls);
                    if (rec.cost != INF)
                        keep(out, {z, 0}, move(rec));
                    continue;
                }
                C fee = 0;
                Ids load(buckets.size());
                for (int u : calls) {
                    int b = central[u];
                    ++load[b];
                    fee += m.alpha[u][p][buckets[b].a];
                }
                if (z >= 0)
                    ++load[z];
                vector<vector<C>> marginal(buckets.size());
                bool ok = true;
                for (int b = 0; b < int(buckets.size()); ++b) {
                    auto bucket = buckets[b];
                    auto &ranking = m.rank[p][bucket.a];
                    H capacity = min<__int128>(static_cast<__int128>(bucket.count) * ranking.size(),
                                               load[b] + children.size());
                    if (load[b] > capacity) {
                        ok = false;
                        break;
                    }
                    for (int k = 0; k < capacity; ++k) {
                        C val = feas ? 0 : ranking[k / bucket.count].first;
                        if (k < load[b])
                            fee += val;
                        else
                            marginal[b].push_back(val);
                    }
                }
                if (!ok)
                    continue;
                // A message can contain only a union of actual child hits.
                // Enumerating this support avoids looping over unrelated
                // central bits, particularly at isolated and leaf profiles.
                set<Z> reachable{fixedMask};
                for (const auto &row : options) {
                    set<Z> next;
                    for (const auto &mask : reachable)
                        for (const auto &o : row)
                            if (!(mask & o.state.mask & priv))
                                next.insert(mask | o.state.mask);
                    reachable = move(next);
                }
                for (const Z &target : reachable) {
                    if ((target | t.outside[v]) != all(t.width))
                        continue;
                    auto best = oracle(options, target, fixedMask, priv, marginal, s, opt);
                    if (best.value != INF) {
                        Record r;
                        r.cost = fee + best.value;
                        r.calls = calls;
                        r.choices = move(best.choice);
                        keep(out, {z, target}, move(r));
                    }
                }
            }
        });
        return out;
    }
    void update(int v) {
        opt.check();
        rows[v] = v < m.n ? task(v) : profile(v);
    }
    Record merge() const {
        C constant = 0;
        for (int u : t.cut) {
            int a = buckets[central[u]].a;
            if (!m.av[u][a])
                return {};
            constant += m.d[u][a];
        }
        map<Z, Cell> dp;
        dp[0] = {constant, {}};
        for (int i = 0; i < int(t.roots.size()); ++i) {
            int v = t.roots[i];
            map<Z, Cell> next;
            for (auto &[mask, x] : dp)
                for (auto &[k, r] : rows[v])
                    if (!(k.mask & mask & priv)) {
                        Z united = k.mask | mask;
                        if ((united & t.root_prefix[i]) != t.root_prefix[i])
                            continue;
                        auto &tmp = next[united];
                        C val = x.value + r.cost;
                        if (val < tmp.value)
                            tmp = {val, make_shared<Trace>(Trace{k, x.trace})};
                    }
            dp = move(next);
        }
        if (!dp.contains(all(t.width)))
            return {};
        auto win = dp.at(all(t.width));
        Record r;
        r.cost = win.value;
        for (auto tr = win.trace; tr; tr = tr->prev)
            r.choices.push_back(tr->state);
        reverse(r.choices.begin(), r.choices.end());
        return r;
    }
    Plan recover(const Record &root) const {
        Plan plan(m.n);
        for (int u : t.cut) {
            auto b = buckets[central[u]];
            plan[u].slot = m.slot(b.a, b.first);
        }
        vector<tuple<int, State, H>> stack;
        for (int i = 0; i < int(t.roots.size()); ++i)
            stack.emplace_back(t.roots[i], root.choices[i], -1);
        while (!stack.empty()) {
            auto [v, state, slot] = stack.back();
            stack.pop_back();
            auto &rec = rows[v].at(state);
            auto &children = t.children[v];
            if (v < m.n) {
                auto b = buckets[rec.bucket];
                if (slot < 0)
                    slot = m.slot(b.a, b.first);
                plan[v].slot = slot;
                for (int i = 0; i < int(children.size()); ++i)
                    stack.emplace_back(children[i], rec.choices[i], rec.choices[i].b < 0 ? -1 : slot);
                continue;
            }
            int p = v - m.n, z = state.b, idx = 0;
            vector<vector<pair<int, int>>> calls(buckets.size());
            for (int u : rec.calls) {
                calls[central[u]].emplace_back(u, arbitrary ? rec.robots[idx] : -1);
                ++idx;
            }
            int par = t.parent[v];
            if (z >= 0) {
                calls[z].insert(calls[z].begin(), {par, arbitrary ? rec.robots[idx] : -1});
                ++idx;
            }
            for (int i = 0; i < int(children.size()); ++i) {
                int b = rec.choices[i].b;
                if (b >= 0)
                    calls[b].emplace_back(children[i], arbitrary ? rec.robots[idx + i] : -1);
            }
            map<int, H> assigned;
            for (int b = 0; b < int(buckets.size()); ++b) {
                auto bucket = buckets[b];
                int k = 0;
                map<int, int> used;
                for (auto [u, r] : calls[b]) {
                    H rank;
                    if (arbitrary)
                        rank = used[r]++;
                    else {
                        rank = k % bucket.count;
                        r = m.rank[p][bucket.a][k / bucket.count].second;
                    }
                    H s0 = m.slot(bucket.a, bucket.first),
                      actual = m.slot(bucket.a, bucket.first + rank);
                    if (b == z && slot >= 0) {
                        if (actual == s0)
                            actual = slot;
                        else if (actual == slot)
                            actual = s0;
                    }
                    assigned[u] = actual;
                    plan[u].robots.push_back(r);
                    ++k;
                }
            }
            for (int i = 0; i < int(children.size()); ++i) {
                int u = children[i];
                stack.emplace_back(u, rec.choices[i], rec.choices[i].b < 0 ? -1 : assigned.at(u));
            }
        }
        for (int u = 0; u < m.n; ++u) {
            auto &rs = plan[u].robots;
            sort(rs.begin(), rs.end());
            if (feas)
                for (int i = int(rs.size()) - 1; i >= 0; --i) {
                    Z cover = 0;
                    for (int k = 0; k < int(rs.size()); ++k)
                        if (k != i)
                            cover |= m.rows[rs[k]];
                    if ((cover & m.req[u]) == m.req[u])
                        rs.erase(rs.begin() + i);
                }
        }
        return plan;
    }
};
struct Engine {
    Model &m;
    H h;
    Options opt;
    Stats s;
    optional<Tree> tree;
    string rejection;
    bool arb = false, feas = false;
    vector<unique_ptr<Forest>> cache;
    Answer incumbent{"INFEASIBLE"};
    Engine(Model &m, H h, Options opt) : m(m), h(h), opt(move(opt)) {
        m.counts(h);
        auto &mode = this->opt.mode;
        arb = mode == "arbitrary_zero_choice" || mode == "forest_cost";
        feas = mode == "forest_feasibility";
        require(arb || feas || mode == "additive", "unknown exact mode");
        if (!m.coverable) {
            rejection = "INFEASIBLE";
            return;
        }
        if (!arb && !feas && !m.additive) {
            rejection = "UNSUPPORTED_NONADDITIVE";
            return;
        }
        optional<Ids> cut;
        if (feas || mode == "forest_cost") {
            if (valid_cut(m, {}))
                cut = Ids{};
            else
                rejection = "UNSUPPORTED_NONFOREST";
        } else {
            cut = select_cut(m, this->opt, s, arb);
            if (!cut)
                rejection = this->opt.cut == "supplied" ? "INVALID_DELETION_SET"
                                                        : "UNSUPPORTED_NO_FIXED_TEAM_CUT";
        }
        if (cut)
            tree.emplace(m, *cut);
    }
    void consider(Forest &f) {
        auto root = f.merge();
        if (root.cost != INF && (incumbent.status != "OPTIMAL" || root.cost < incumbent.cost)) {
            auto plan = f.recover(root);
            C cost = evaluate(m, plan);
            require(feas || cost == root.cost, "reconstruction cost disagrees with message");
            incumbent = {"OPTIMAL", cost, move(plan)};
        }
    }
    Answer solve(bool retain = false) {
        if (!rejection.empty())
            return {rejection};
        auto counts = m.counts(h);
        vector<Bucket> b;
        Ids central(m.n, -1);
        vector<H> used(m.L);
        function<void(int)> outer = [&](int i) {
            opt.check();
            if (i < int(tree->cut.size())) {
                int u = tree->cut[i];
                for (int k = 0; k < int(b.size()); ++k) {
                    if (!retain && !m.av[u][b[k].a])
                        continue;
                    bool possible = true;
                    for (int sbit : bits(m.req[u])) {
                        int demand = 1, capacity = 0;
                        for (int j = 0; j < i; ++j)
                            if (central[tree->cut[j]] == k && bit(m.req[tree->cut[j]], sbit))
                                ++demand;
                        for (int r = 0; r < m.R; ++r)
                            if (bit(m.rows[r], sbit) && (retain || m.seat[r][b[k].a]))
                                ++capacity;
                        if (demand > capacity) {
                            possible = false;
                            break;
                        }
                    }
                    if (possible) {
                        central[u] = k;
                        outer(i + 1);
                    }
                }
                for (int a = 0; a < m.L; ++a)
                    if (used[a] < counts[a] && (retain || m.av[u][a])) {
                        central[u] = b.size();
                        b.push_back({a, used[a]++, 1});
                        outer(i + 1);
                        b.pop_back();
                        --used[a];
                    }
                return;
            }
            auto buckets = b;
            for (int a = 0; a < m.L; ++a)
                if (counts[a] > used[a])
                    buckets.push_back({a, used[a], counts[a] - used[a]});
            function<void(int, const Z &)> witnesses = [&](int k, const Z &priv) {
                if (k < int(tree->cut.size())) {
                    int u = tree->cut[k];
                    each_certificate(m.tasks[u], [&](const Z &X) {
                        witnesses(k + 1, priv | (X << tree->offset[u]));
                    });
                    return;
                }
                ++s.outers;
                auto f = make_unique<Forest>(m, *tree, opt, s, buckets, central, priv, arb, feas);
                for (auto it = tree->order.rbegin(); it != tree->order.rend(); ++it)
                    f->update(*it);
                consider(*f);
                if (retain)
                    cache.push_back(move(f));
            };
            witnesses(0, 0);
        };
        outer(0);
        return incumbent;
    }
    int refresh(const set<int> &changed) {
        if (!tree)
            return 0;
        set<int> dirty;
        for (int v : changed)
            while (v >= 0 && dirty.insert(v).second)
                v = tree->parent[v];
        Ids path(dirty.begin(), dirty.end());
        sort(path.begin(), path.end(), [&](int a, int b) { return tree->depth[a] > tree->depth[b]; });
        for (auto &f : cache)
            for (int v : path)
                f->update(v);
        return dirty.size();
    }
    int repair(const set<int> &changed) {
        int count = refresh(changed);
        incumbent = {"INFEASIBLE"};
        for (auto &f : cache)
            consider(*f);
        return count;
    }
};
inline Answer exact(Model &m, H h, const Options &opt, bool lex, Stats &stats, Ids &cut) {
    auto call = [&](H h) {
        Engine e(m, h, opt);
        auto ans = e.solve();
        stats = e.s;
        if (e.tree)
            cut = e.tree->cut;
        return ans;
    };
    auto best = call(h);
    if (!lex || best.status != "OPTIMAL")
        return best;
    H lo = 0, hi = 0;
    for (auto &c : best.plan)
        hi = max(hi, c.slot + 1);
    while (lo < hi) {
        H mid = lo + (hi - lo) / 2;
        auto result = call(mid);
        if (result.status == "OPTIMAL") {
            best = move(result);
            hi = mid;
        } else if (result.status == "INFEASIBLE")
            lo = mid + 1;
        else
            return result;
    }
    return best;
}
} // namespace rf
