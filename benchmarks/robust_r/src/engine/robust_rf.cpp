#include "minimax.hpp"
#include <filesystem>
#include <unistd.h>
using namespace robust;

j::object local_api(const j::value &raw, bool use_mip) {
    auto &rates = raw.at("rates").as_array(), &matrix = raw.at("rows").as_array();
    Model m;
    m.P = 1;
    m.n = matrix.size();
    m.R = rates.size();
    m.L = raw.at("lengths").as_array().size();
    m.copies.resize(1);
    m.rank.resize(1);
    m.rank[0].resize(m.L);
    require(rational(raw.at("theta")) >= 0, "negative threshold");
    auto collect = [&](const j::value &x) {
        auto q = rational(x);
        m.scale = boost::multiprecision::lcm(m.scale, Z(denominator(q)));
    };
    collect(raw.at("theta"));
    for (auto &rr : rates)
        for (auto &v : rr.as_array())
            collect(v);
    for (auto &row : matrix)
        for (auto &e : row.as_array()) {
            collect(e.at(2));
            if (e.as_array().size() > 3)
                collect(e.at(3));
        }
    C absmax = 0;
    for (int r = 0; r < m.R; ++r) {
        m.copies[0].push_back(r);
        for (int a = 0; a < m.L; ++a) {
            C c = m.scaled(rational(rates.at(r).at(a)));
            m.rank[0][a].emplace_back(c, r);
            absmax = max(absmax, magnitude(c));
        }
    }
    for (auto &rank : m.rank[0])
        sort(rank.begin(), rank.end());
    Ids fixed = ids(raw.at("fixed")), labels, cap;
    vector<Bucket> bs;
    for (auto &x : raw.at("labels").as_array())
        labels.push_back(integer(x));
    for (int b = 0; b < m.L; ++b) {
        H len = integer(raw.at("lengths").at(b));
        require(len >= 0 && m.R > 0, "invalid local domain");
        bs.push_back({b, 0, len});
        cap.push_back(capacity(bs.back(), m.R - 1, fixed.at(b) + m.n));
        if (fixed[b] > cap[b])
            return {{"status", "infeasible"}};
    }
    C bound = absmax * (accumulate(fixed.begin(), fixed.end(), 0) + m.n);
    for (auto &row : matrix) {
        C mx = 0;
        for (auto &e : row.as_array())
            for (size_t k = 2; k < e.as_array().size(); ++k)
                mx = max(mx, magnitude(m.scaled(rational(e.at(k)))));
        bound += mx;
    }
    C W = 2 * bound + 1;
#ifndef ROBUST_WIDE
    require(Z(W) * (Z(bound) + 1) < (Z(1) << 110), "local scalarization overflow");
#endif
    Local local{m, 0, bs, fixed, cap, m.scaled(rational(raw.at("theta"))), W, true};
    Menu rows;
    for (auto &row : matrix) {
        rows.emplace_back();
        int j = 0;
        for (auto &e : row.as_array()) {
            int b = integer(e.at(0)), k = integer(e.at(1));
            require(b >= -1 && b < m.L && k >= -1 && k < int(labels.size()) && (k < 0 || labels[k] == b),
                    "group label mismatch");
            C w = m.scaled(rational(e.at(2))), n = m.scaled(rational(e.at(e.as_array().size() > 3 ? 3 : 2)));
            rows.back().push_back({b, k, {b, Z(j++)}, W * w + n});
        }
    }
    auto ans = use_mip ? epigraph(local, rows, labels) : compact(local, rows, labels);
    if (ans.value == INF)
        return {{"status", "infeasible"}};
    C nominal = 0;
    auto loads = fixed;
    Ids choices;
    for (int i = 0; i < m.n; ++i) {
        int j = ans.choice[i].mask.convert_to<int>();
        auto &e = matrix[i].at(j);
        choices.push_back(j);
        if (ans.choice[i].b >= 0)
            ++loads[ans.choice[i].b];
        nominal += m.scaled(rational(e.at(e.as_array().size() > 3 ? 3 : 2)));
    }
    nominal += local.fee(loads).second;
    require((ans.value - nominal) % W == 0, "local tie check");
    return {{"status", "optimal"},
            {"objective", number((ans.value - nominal) / W, m.scale)},
            {"nominal", number(nominal, m.scale)},
            {"choices", arr(choices)},
            {"loads", arr(loads)}};
}
#ifdef ROBUST_WIDE
// Summed fee denominators, all cost digits and 32-bit instance dimensions bound every
// path, scalarized score and reduced cost. The extra factor also covers absolute theta.
void set_infinity(const j::value &raw) {
    Z denominator_lcm = 1, largest = 1;
    auto include = [&](const j::value &v) {
        auto q = rational(v);
        denominator_lcm = boost::multiprecision::lcm(denominator_lcm, Z(denominator(q)));
        Z absolute = abs(numerator(q));
        largest = max(largest, absolute);
    };
    auto visit = [&](auto &&self, const j::value &v) -> void {
        if (v.is_array()) {
            for (auto &n : v.as_array())
                self(self, n);
        } else
            include(v);
    };
    if (raw.as_object().contains("rates")) {
        visit(visit, raw.at("rates"));
        include(raw.at("theta"));
        for (auto &row : raw.at("rows").as_array())
            for (auto &e : row.as_array())
                for (size_t k = 2; k < e.as_array().size(); ++k)
                    include(e.at(k));
    } else
        for (const char *key : {"alpha", "beta", "d"})
            visit(visit, raw.at(key));
    Z unit = denominator_lcm * largest + 1;
    INF = C(unit * unit) << 512;
}
#endif
int main(int argc, char **argv) {
    try {
        require(argc >= 3, "robust_rf input.json {r1|r2|r2-mip|multi} Gamma, or robust_rf fixture.json "
                           "{local-mip|local-dp}");
        ifstream in(argv[1]);
        require(bool(in), "input file unavailable");
        stringstream s;
        s << in.rdbuf();
        auto raw = parse_json(s.str());
#ifdef ROBUST_WIDE
        set_infinity(raw);
#endif
        string mode = argv[2];
        j::object out;
        if (mode == "local-mip" || mode == "local-dp")
            out = local_api(raw, mode == "local-mip");
        else {
            require(argc == 4, "missing failure budget");
            int g = stoi(argv[3]);
            require(g >= 0, "negative failure budget");
            Mission d(raw);
            if (mode == "r1")
                out = r1(d, g);
            else if (mode == "r2" || mode == "r2-mip")
                out = r2(d, g, mode == "r2-mip");
            else if (mode == "multi")
                out = multi(d, g);
            else
                throw invalid_argument("unknown model");
        }
#ifdef ROBUST_WIDE
        out["arithmetic"] = "multiprecision";
#endif
        cout << j::serialize(out) << "\n";
    } catch (const exception &e) {
#ifndef ROBUST_WIDE
        string reason = e.what();
        if (reason == "scaled costs exceed exact arithmetic envelope" ||
            reason == "lexicographic price envelope exceeded" || reason == "local scalarization overflow") {
            auto sibling = filesystem::canonical("/proc/self/exe").parent_path() / "robust_rf_wide";
            execv(sibling.c_str(), argv);
            cerr << "multiprecision backend unavailable: " << sibling << "\n";
            return 2;
        }
#endif
        cerr << e.what() << "\n";
        return 2;
    }
}
