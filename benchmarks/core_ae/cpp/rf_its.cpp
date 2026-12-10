#include "heuristics.hpp"
#include "local_cli.hpp"
#include "repair.hpp"
namespace rf {
j::object run(const j::object &request, const Options &defaults, bool lex_flag, optional<H> deadline) {
    auto get = [&](const char *k, string fallback) {
        if (auto p = request.if_contains(k))
            return atom(*p);
        return fallback;
    };
    Options opt = defaults;
    opt.mode = get("mode", opt.mode);
    opt.cut = get("cut_mode", opt.cut);
    opt.oracle = get("oracle_mode", opt.oracle);
    require(opt.oracle == "adaptive" || opt.oracle == "general_pruned" ||
                opt.oracle == "general_unpruned",
            "unknown oracle mode");
    if (auto p = request.if_contains("cut"))
        opt.supplied = ids(*p);
    if (auto p = request.if_contains("node_budget"))
        opt.nodes = integer(*p);
    if (auto p = request.if_contains("r_thresh"))
        opt.r_thresh = integer(*p);
    if (auto p = request.if_contains("dp_limit"))
        opt.dp_limit = integer(*p);
    if (opt.mode == "local_oracle")
        return finite_oracle(request, opt);
    vector<Rat> event_prices;
    auto events = request.if_contains("events");
    if (events)
        for (auto &e : events->as_array()) {
            auto kind = atom(e.at("kind"));
            if (kind == "surcharge")
                event_prices.push_back(rational(e.at("delta")));
            if (kind == "task_cost")
                event_prices.push_back(rational(e.at("value")));
        }
    auto problem = request.if_contains("problem");
    Model m(problem ? problem->as_object() : request, event_prices);
    H h =
        request.if_contains("deadline") ? integer(request.at("deadline")) : deadline.value_or(m.horizon);
    if (opt.mode == "incremental_repair") {
        require(events, "events array required");
        return repair_stream(m, h, opt, events->as_array());
    }
    if (opt.mode == "RF-LNS" || opt.mode == "Greedy-MRTA" || opt.mode == "Auction-CF" ||
        opt.mode == "MS-LS")
        return heuristic(m, h, opt.mode, stod(get("seconds", "1.0")), stoull(get("seed", "1")));
    Stats s;
    Ids cut;
    auto start = Clock::now();
    Answer ans{"TIME_LIMIT"};
    if (auto seconds = request.if_contains("seconds")) {
        double limit = stod(atom(*seconds));
        require(limit > 0, "positive time limit required");
        opt.end = start + chrono::duration_cast<Clock::duration>(chrono::duration<double>(limit));
    }
    try {
        ans = exact(m, h, opt, lex_flag || get("objective", "deadline") == "lexicographic", s, cut);
    } catch (const Limit &) {
    }

    auto out = emit(m, ans);
    out["cut"] = arr(cut);
    Ids widths;
    int D = 0;
    for (auto &task : m.tasks)
        widths.push_back(task.w);
    for (int u : cut)
        D += widths[u];
    out["widths"] = arr(widths);
    out["central_width"] = D;
    out["cut_weight"] = int(cut.size()) + D;
    out["stats"] =
        j::object{{"tier1", s.tier1},
                  {"tier2", s.tier2},
                  {"tier3", s.tier3},
                  {"networks", s.networks},
                  {"augmentations", s.augments},
                  {"outer_choices", s.outers},
                  {"bb_nodes", s.bb},
                  {"bb_closed", s.bb_closed},
                  {"solve_ms", chrono::duration<double, milli>(Clock::now() - start).count()}};
    return out;
}
} // namespace rf
int main(int argc, char **argv) {
    using namespace rf;
    try {
        Options opt;
        string file;
        bool lines = false, lex = false;
        optional<H> deadline;
        for (int i = 1; i < argc; ++i) {
            string key = argv[i];
            auto arg = [&]() {
                require(i + 1 < argc, "missing " + key + " argument");
                return string(argv[++i]);
            };
            if (key == "--jsonl")
                lines = true;
            else if (key == "--lexicographic")
                lex = true;
            else if (key == "--oracle-mode")
                opt.oracle = arg();
            else if (key == "--cut-mode")
                opt.cut = arg();
            else if (key == "--mode")
                opt.mode = arg();
            else if (key == "--deadline")
                deadline = stoll(arg());
            else if (key == "--node-budget")
                opt.nodes = stoll(arg());
            else if (key == "--cut")
                opt.supplied = ids(parse_json(arg()));
            else if (!key.starts_with("--") && file.empty())
                file = key;
            else
                throw invalid_argument("unknown argument " + key);
        }
        ifstream f;
        if (!file.empty()) {
            f.open(file);
            require(bool(f), "cannot read " + file);
        }
        istream &in = file.empty() ? cin : f;
        auto process = [&](const string &line) {
            j::object out;
            try {
                out = run(parse_json(line).as_object(), opt, lex, deadline);
            } catch (exception &e) {
                if (!lines)
                    throw;
                out = {{"status", "ERROR"}, {"error", e.what()}};
            }
            cout << j::serialize(out) << '\n' << flush;
        };
        if (lines) {
            string line;
            while (getline(in, line))
                if (!line.empty())
                    process(line);
        } else {
            ostringstream buf;
            buf << in.rdbuf();
            process(buf.str());
        }
    } catch (exception &e) {
        cerr << e.what() << '\n';
        return 1;
    }
}
