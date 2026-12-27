#pragma once
#include "threshold.hpp"
namespace robust {
struct Choice {
    int u, b;
    Ids team;
};
struct TraceNode {
    shared_ptr<const TraceNode> left, right;
    optional<Choice> assignment;
};
using Link = shared_ptr<const TraceNode>;
using Front = map<Score, Link>;
inline void retain(Front &f, Score v, Link link) {
    auto dominates = [](const Score &a, const Score &b) {
        for (size_t j = 0; j < a.size(); ++j)
            if (a[j] > b[j])
                return false;
        return true;
    };
    for (auto &[w, s] : f)
        if (dominates(w, v))
            return;
    for (auto it = f.begin(); it != f.end();)
        if (dominates(v, it->first))
            it = f.erase(it);
        else
            ++it;
    f.emplace(move(v), move(link));
}
inline Front combine(const Front &a, const Front &b) {
    Front out;
    for (auto &[v, t] : a)
        for (auto &[w, s] : b) {
            Score z(v.size(), -INF);
            for (int j = 0; j < int(z.size()); ++j)
                for (int i = 0; i <= j; ++i)
                    z[j] = max(z[j], v[i] + w[j - i]);
            retain(out, move(z), t && s ? make_shared<TraceNode>(TraceNode{t, s, {}}) : (t ? t : s));
        }
    return out;
}
inline vector<Ids> minimal(const Model &m, int u, const Ids &loss) {
    set<Z> current{0};
    for (int skill : bits(m.req[u])) {
        set<Z> next;
        for (auto &s : current)
            for (int p : m.tasks[u].eligible)
                if (int(m.copies[p].size()) > loss[p] && bit(m.profiles[p], skill))
                    next.insert(s | (Z(1) << p));
        current.clear();
        for (auto &x : next)
            if (none_of(next.begin(), next.end(), [&](auto &y) { return x != y && (x & y) == y; }))
                current.insert(x);
    }
    vector<Ids> out;
    for (auto &s : current)
        out.push_back(bits(s));
    return out;
}
inline j::object multi(Mission &input, int g) {
    auto &m = input.m;
    Ids loss = input.bars;
    vector<vector<Ids>> teams;
    for (int p = 0; p < m.P; ++p)
        loss[p] = min({loss[p], g, int(m.copies[p].size())});
    auto impossible = [&]() {
        auto out = result(m, {"INFEASIBLE"}, 0);
        out["pareto"] = j::array{};
        out["route"] = "budget-vector";
        return out;
    };
    for (int u = 0; u < m.n; ++u) {
        teams.push_back(minimal(m, u, loss));
        if (teams.back().empty())
            return impossible();
    }
    Stats st;
    auto cut = select_cut(m, {}, st, false);
    require(bool(cut), "cut unavailable");
    Tree tree(m, *cut);
    Front allfront;
    Plan winner;
    pair<C, C> best{INF, INF};
    auto has = [](const Ids &s, int p) { return find(s.begin(), s.end(), p) != s.end(); };
    buckets_for(m, tree, [&](const vector<Bucket> &bs, const Ids &central) {
        int B = bs.size();
        vector<Choice> pinned;
        function<void(int)> outer = [&](int i) {
            if (i < int(cut->size())) {
                int u = cut->at(i);
                for (auto &team : teams[u]) {
                    pinned.push_back({u, central[u], team});
                    outer(i + 1);
                    pinned.pop_back();
                }
                return;
            }
            vector<Ids> base(m.P, Ids(B)), caps(m.P, Ids(B));
            C fixedcost = 0;
            for (auto &[u, b, team] : pinned) {
                int a = bs[b].a;
                fixedcost += m.d[u][a];
                for (int p : team) {
                    ++base[p][b];
                    fixedcost += m.alpha[u][p][a];
                }
            }
            for (int p = 0; p < m.P; ++p)
                for (int b = 0; b < B; ++b) {
                    caps[p][b] = capacity(bs[b], m.copies[p].size() - loss[p], m.users[p].size());
                    if (base[p][b] > caps[p][b])
                        return;
                }
            vector<map<int, Front>> messages(m.n + m.P);
            for (auto it = tree.order.rbegin(); it != tree.order.rend(); ++it) {
                int v = *it, par = tree.parent[v];
                auto &children = tree.children[v];
                map<Ids, Score> cached;
                for (int z = -1; z < (par < 0 ? 0 : B); ++z) {
                    auto &out = messages[v][z];
                    if (v < m.n) {
                        for (auto &team : teams[v]) {
                            if (par >= 0 && has(team, par - m.n) != (z >= 0))
                                continue;
                            for (int b = 0; b < B; ++b) {
                                int a = bs[b].a;
                                if (!m.av[v][a] || (z >= 0 && z != b))
                                    continue;
                                C c = m.d[v][a];
                                for (int p : team)
                                    c += m.alpha[v][p][a];
                                Front f{{Score(g + 1, c),
                                         make_shared<TraceNode>(TraceNode{{}, {}, Choice{v, b, team}})}};
                                for (int kid : children)
                                    f = combine(f, messages[kid].at(has(team, kid - m.n) ? b : -1));
                                for (auto &[vec, s] : f)
                                    retain(out, vec, s);
                            }
                        }
                    } else {
                        int p = v - m.n;
                        auto init = base[p];
                        if (z >= 0 && ++init[z] > caps[p][z])
                            continue;
                        map<Ids, Front> dp{{init, {{Score(g + 1, 0), {}}}}};
                        for (int kid : children) {
                            map<Ids, Front> next;
                            for (auto &[x, f] : dp)
                                for (auto &[b, h] : messages[kid]) {
                                    if (h.empty())
                                        continue;
                                    auto loads = x;
                                    if (b >= 0 && ++loads[b] > caps[p][b])
                                        continue;
                                    auto candidate = combine(f, h);
                                    for (auto &[vec, s] : candidate)
                                        retain(next[loads], vec, s);
                                }
                            dp = move(next);
                        }
                        for (auto &[x, f] : dp) {
                            if (!cached.contains(x)) {
                                Score local(g + 1);
                                for (int k = 0; k <= loss[p]; ++k) {
                                    local[k] = -INF;
                                    subsets(m.copies[p], k, [&](const Ids &F) {
                                        local[k] = max(local[k], family_cost(m, p, bs, x, F));
                                    });
                                }
                                for (int k = loss[p] + 1; k <= g; ++k)
                                    local[k] = local[loss[p]];
                                cached[x] = move(local);
                            }
                            auto candidate = combine(f, Front{{cached.at(x), {}}});
                            for (auto &[vec, s] : candidate)
                                retain(out, vec, s);
                        }
                    }
                }
            }
            Front total{{Score(g + 1, fixedcost), {}}};
            for (int root : tree.roots)
                total = combine(total, messages[root].at(-1));
            for (auto &[vec, link] : total) {
                retain(allfront, vec, {});
                auto key = make_pair(vec.back(), vec.front());
                if (key >= best)
                    continue;
                vector<Choice> picks(m.n);
                for (auto &v : pinned)
                    picks[v.u] = v;
                function<void(Link)> unpack = [&](Link t) {
                    if (!t)
                        return;
                    if (t->assignment)
                        picks[t->assignment->u] = *t->assignment;
                    unpack(t->left);
                    unpack(t->right);
                };
                unpack(link);
                Plan plan(m.n);
                for (auto &[u, b, team] : pinned)
                    plan[u].slot = m.slot(bs[b].a, bs[b].first);
                for (int v : tree.order) {
                    if (v < m.n) {
                        auto &b = bs[picks[v].b];
                        if (plan[v].slot < 0)
                            plan[v].slot = m.slot(b.a, b.first);
                        continue;
                    }
                    int p = v - m.n, par = tree.parent[v];
                    vector<Ids> calls(B);
                    if (par >= 0 && has(picks[par].team, p))
                        calls[picks[par].b].push_back(par);
                    for (auto &[u, b, team] : pinned)
                        if (has(team, p))
                            calls[b].push_back(u);
                    for (int kid : tree.children[v])
                        if (has(picks[kid].team, p))
                            calls[picks[kid].b].push_back(kid);
                    for (int b = 0; b < B; ++b) {
                        auto block = bs[b];
                        H first = m.slot(block.a, block.first), anchor = first;
                        if (!calls[b].empty() && calls[b][0] == par)
                            anchor = plan[par].slot;
                        for (int j = 0; j < int(calls[b].size()); ++j) {
                            H slot = m.slot(block.a, block.first + j % block.count);
                            if (slot == first)
                                slot = anchor;
                            else if (slot == anchor)
                                slot = first;
                            int u = calls[b][j];
                            require(plan[u].slot < 0 || plan[u].slot == slot, "inconsistent balanced lift");
                            plan[u].slot = slot;
                            plan[u].robots.push_back(m.rank[p][block.a][j / block.count].second);
                        }
                    }
                }
                require(evaluate(m, plan) == vec[0], "nominal Pareto witness mismatch");
                best = key;
                winner = move(plan);
            }
        };
        outer(0);
    });
    if (winner.empty())
        return impossible();
    auto out = result(m, {"OPTIMAL", best.first, move(winner)}, best.second);
    j::array front;
    for (auto &[vec, trace] : allfront) {
        j::array value;
        for (C c : vec)
            value.emplace_back(number(c, m.scale));
        front.emplace_back(value);
    }
    out["pareto"] = front;
    out["route"] = "budget-vector";
    out["cut"] = arr(*cut);
    return out;
}
} // namespace robust
