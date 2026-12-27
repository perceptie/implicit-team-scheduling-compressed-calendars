#pragma once
#include "forest.hpp"
namespace rf {
struct Occupancy {
    vector<set<int>> by_copy;
    map<H, map<int, int>> by_slot;
    explicit Occupancy(const Model &m, const Answer &ans) : by_copy(m.R) {
        for (int u = 0; u < int(ans.plan.size()); ++u)
            for (int r : ans.plan[u].robots) {
                by_copy[r].insert(u);
                by_slot[ans.plan[u].slot][r] = u;
            }
    }
};
inline bool absorb(Model &m, int r, Answer &ans, Occupancy &occ) {
    if (ans.status != "OPTIMAL")
        return false;
    auto affected = occ.by_copy[r];
    map<H, set<int>> reserved;
    vector<pair<int, int>> moves;
    for (int u : affected) {
        H slot = ans.plan[u].slot;
        int a = m.label(slot), pick = -1, p = m.profile[r];
        for (auto [beta, q] : m.rank[p][a])
            if (!occ.by_slot[slot].contains(q) && !reserved[slot].contains(q) &&
                m.c[u][q][a] <= m.c[u][r][a]) {
                pick = q;
                break;
            }
        if (pick < 0)
            return false;
        reserved[slot].insert(pick);
        moves.emplace_back(u, pick);
    }
    for (auto [u, q] : moves) {
        auto &call = ans.plan[u];
        int a = m.label(call.slot);
        ans.cost += m.c[u][q][a] - m.c[u][r][a];
        auto it = find(call.robots.begin(), call.robots.end(), r);
        *it = q;
        sort(call.robots.begin(), call.robots.end());
        occ.by_copy[r].erase(u);
        occ.by_copy[q].insert(u);
        occ.by_slot[call.slot].erase(r);
        occ.by_slot[call.slot][q] = u;
    }
    return true;
}
inline j::object repair_stream(Model &m, H h, Options opt, const j::array &events) {
    opt.mode = m.additive ? "additive" : "arbitrary_zero_choice";
    auto engine = make_unique<Engine>(m, h, opt);
    Answer ans = engine->solve(true);
    Occupancy occ(m, ans);
    j::object out = emit(m, ans);
    j::array log;
    set<int> pending;
    for (auto &e : events) {
        auto start = Clock::now();
        auto &ev = e.as_object();
        string kind = atom(ev.at("kind"));
        int v = -1, failed = -1, a = -1;
        bool absorbed = false, rebuilt = false;
        if (auto label = ev.if_contains("type")) {
            auto it = find(m.labels.begin(), m.labels.end(), atom(*label));
            require(it != m.labels.end(), "unknown event type label");
            a = it - m.labels.begin();
        }
        auto id = [&](const char *key, int limit) {
            H x = integer(ev.at(key));
            require(x >= 0 && x < limit, "event ID outside instance");
            return int(x);
        };
        if (kind == "copy_failure" || kind == "capacity_drop" || kind == "surcharge") {
            int r = id("robot", m.R), p = m.profile[r];
            v = m.n + p;
            if (kind == "surcharge") {
                require(a >= 0, "type required");
                C delta = m.scaled(rational(ev.at("delta")));
                for (int u = 0; u < m.n; ++u) {
                    m.c[u][r][a] = m.scaled(Rat(Z(m.c[u][r][a]) + Z(delta), m.scale));
                }
            } else {
                for (int k = 0; k < m.L; ++k)
                    if (a < 0 || a == k)
                        m.seat[r][k] = false;
                failed = r;
            }
            // Keep the original alpha gauge. Re-anchoring to a changed
            // copy would move costs into unrelated task messages.
            for (int k = 0; k < m.L; ++k) {
                auto &rank = m.rank[p][k];
                rank.clear();
                for (int robot : m.copies[p])
                    if (m.seat[robot][k]) {
                        C beta = m.users[p].empty()
                                     ? 0
                                     : m.c[m.users[p][0]][robot][k] - m.alpha[m.users[p][0]][p][k];
                        rank.emplace_back(beta, robot);
                    }
                sort(rank.begin(), rank.end());
            }
        } else if (kind == "task_cost" || kind == "availability") {
            v = id("task", m.n);
            require(a >= 0, "type required");
            if (kind == "task_cost")
                m.d[v][a] = m.scaled(rational(ev.at("value")));
            else
                m.av[v][a] = ev.at("value").as_bool();
        } else if (kind == "replace_problem") {
            vector<Rat> prices;
            for (auto &item : events) {
                auto k = atom(item.at("kind"));
                if (k == "surcharge")
                    prices.push_back(rational(item.at("delta")));
                if (k == "task_cost")
                    prices.push_back(rational(item.at("value")));
            }
            m = Model(ev.at("problem").as_object(), prices);
            if (auto d = ev.if_contains("deadline"))
                h = integer(*d);
            opt.mode = m.additive ? "additive" : "arbitrary_zero_choice";
            if (auto cut = ev.if_contains("cut")) {
                opt.supplied = ids(*cut);
                opt.cut = "supplied";
            }
            m.counts(h);
            rebuilt = true;
        } else if (kind == "deadline") {
            h = integer(ev.at("deadline"));
            m.counts(h);
            rebuilt = true;
        } else
            throw invalid_argument("unknown disruption " + kind);
        int updated = 0;
        if (v >= 0 && engine->tree && engine->tree->parent[v] != -3)
            pending.insert(v);
        int moved = 0, changed = 0;
        if (failed >= 0 && a < 0) {
            changed = occ.by_copy[failed].size();
            absorbed = absorb(m, failed, ans, occ);
        }
        if (!absorbed) {
            Plan before = ans.plan;
            changed = 0;
            if (rebuilt) {
                engine = make_unique<Engine>(m, h, opt);
                ans = engine->solve(true);
                updated = engine->tree ? engine->tree->order.size() : 0;
            } else {
                updated = engine->repair(pending);
                ans = engine->rejection.empty() ? engine->incumbent : Answer{engine->rejection};
            }
            pending.clear();
            occ = Occupancy(m, ans);
            if (before.size() != ans.plan.size())
                moved = changed = m.n;
            else
                for (int u = 0; u < int(before.size()); ++u) {
                    moved += before[u].slot != ans.plan[u].slot;
                    changed += before[u] != ans.plan[u];
                }
        }
        auto latency = chrono::duration<double, milli>(Clock::now() - start).count();
        auto row = emit(m, ans);
        row["repair_ms"] = latency;
        // A certificate gives the repaired plan immediately. Before processing
        // the next event refresh this failure's path to keep its cache exact.
        int maintenance = 0;
        auto maintenance_start = Clock::now();
        if (absorbed && &e != &events.back()) {
            maintenance = engine->refresh(pending);
            pending.clear();
        }
        row["cache_refresh_nodes"] = maintenance;
        row["cache_refresh_ms"] =
            maintenance ? chrono::duration<double, milli>(Clock::now() - maintenance_start).count()
                        : 0.0;
        row["nodes_updated"] = updated;
        row["total_nodes"] = engine->tree ? engine->tree->order.size() : 0;
        row["tasks_rescheduled"] = moved;
        row["assignments_changed"] = changed;
        row["local_absorption"] = absorbed;
        row["full_rebuild"] = rebuilt;
        log.emplace_back(move(row));
    }
    out["repairs"] = move(log);
    return out;
}
} // namespace rf
