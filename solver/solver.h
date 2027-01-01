// Finds the cheapest plan: every item the craft can lead to, every move on it, and the best one.
#pragma once
#include <atomic>
#include <bit>
#include <chrono>
#include <cmath>
#include <memory>
#include <numeric>
#include <thread>

#include "model.h"

struct Cancelled {};

// Runs work(begin, end, thread) over 0..n in chunks on all threads.
template <class F> void parallel(size_t n, int threads, size_t chunk, F&& work) {
    if (threads <= 1 || n <= chunk) { if (n) work(size_t(0), n, 0); return; }
    std::atomic<size_t> next{0};
    auto run = [&](int id) { for (size_t a; (a = next.fetch_add(chunk)) < n;) work(a, std::min(n, a + chunk), id); };
    std::vector<std::thread> pool;
    for (int i = 1; i < threads; i++) pool.emplace_back(run, i);
    run(0);
    for (auto& t : pool) t.join();
}

struct Solver {
    const Model& m;
    int threads;
    std::atomic<bool>* stop = nullptr;

    // Items, sorted by key
    std::vector<uint32_t> keys;
    std::vector<uint64_t> seen;
    std::vector<uint32_t> rank;
    int start = 0;  // which of the model's starts is best
    const State* given = nullptr;  // the item the player already has
    std::vector<State> also;  // items to work out even if the plan never leads to them
    size_t n = 0;
    // Moves of item s are moveAt[s] .. moveAt[s + 1], their outcomes outAt[k] .. outAt[k + 1]
    std::vector<uint32_t> moveAt, outAt;
    std::vector<uint16_t> what;
    std::vector<float> ruined;  // the chance that the item is ruined
    std::vector<uint32_t> to;
    std::vector<float> chance;
    // The answer
    std::vector<double> value, fail;  // cost to finish from here, and the chance to end up starting over
    std::vector<int32_t> policy;  // index into the moves, -1 start over, -2 done
    std::vector<double> cost;  // per kind of move, effort included
    double fresh = 0;  // the value of starting over
    double seconds[2] = {};
    int rounds = 0;

    Solver(const Model& model, int threads_) : m(model), threads(std::max(1, threads_)) {
        bool quality = std::any_of(m.q.item.essences.begin(), m.q.item.essences.end(), [&](auto& e) { return m.gives(e); });
        int can = m.q.runes | m.q.grown | (quality ? MORE_QUALITY : 0);
        for (int r = 0; r < 256; r++) if (!(r & ~can) && std::popcount(unsigned(r & m.q.runes)) <= m.q.sockets) { pack[r] = (uint8_t)unpack.size(); unpack.push_back((uint8_t)r); }
        for (int s : {0, 1}) junk[s] = m.most(s) + 1;
        runes = (uint32_t)unpack.size();
        second = m.q.runes & SECOND_CRAFTED ? m.n + 3 : 1;
        ends = m.q.corrupt() ? 4 : 1;
        for (int i = 0; i < m.n; i++) values[i] = m.values(i);
    }
    // How many keys there are
    double size() const {
        double marks = m.n + 3, all = 2. * junk[0] * junk[1] * marks * marks * marks * second * runes * ends;
        for (int i = 0; i < m.n; i++) all *= values[i];
        return all;
    }
    static constexpr double MOST = 1.6e9;

    void check() const { if (stop && *stop) throw Cancelled{}; }

    // ------------------------------------------------------------ keys
    uint32_t junk[2] = {4, 4}, second = 1, runes = 1, ends = 1, values[MAX_TARGETS] = {};  // how many values each can have
    uint8_t pack[256] = {};
    std::vector<uint8_t> unpack;
    uint32_t key(const State& s) const {
        // A white item takes the place of one that can't be: blue, with a fractured prefix it doesn't have
        uint32_t marks = m.n + 3, k = s.rare;
        for (int i = 0; i < m.n; i++) k = k * values[i] + s.t[i];
        k = (((k * junk[0] + s.junk[0]) * junk[1] + s.junk[1]) * marks + (s.white ? 1 : s.fractured)) * marks + s.desecrated;
        k = k * marks + s.crafted;
        if (second > 1) k = k * second + s.second;
        if (ends > 1) k = k * ends + s.end;
        return runes > 1 ? k * runes + pack[s.runes] : k;
    }
    State state(uint32_t k) const {
        uint32_t marks = m.n + 3;
        State s;
        auto take = [&](uint32_t by) { uint32_t v = k % by; k /= by; return uint8_t(v); };
        if (runes > 1) s.runes = unpack[take(runes)];
        if (ends > 1) s.end = take(ends);
        if (second > 1) s.second = take(second);
        s.crafted = take(marks); s.desecrated = take(marks); s.fractured = take(marks);
        s.junk[1] = take(junk[1]); s.junk[0] = take(junk[0]);
        for (int i = m.n; i--;) s.t[i] = take(values[i]);
        s.rare = uint8_t(k);
        if (!s.rare && s.fractured == 1 && !s.junk[0]) { s.white = 1; s.fractured = 0; }
        return s;
    }
    int64_t find(uint32_t k) const {
        uint64_t word = seen[k >> 6];
        if (!(word >> (k & 63) & 1)) return -1;
        return rank[k >> 6] + std::popcount(word & ((1ull << (k & 63)) - 1));
    }
    int64_t find(const State& s) const { return find(key(s)); }

    // ------------------------------------------------------------ every item and move
    void explore() {
        auto begin = std::chrono::steady_clock::now();
        if (size() > MOST) throw std::runtime_error("That's too much to work out at once. Allow fewer runes, or pick fewer modifiers");
        std::vector<std::atomic<uint64_t>> bits((size_t(size()) >> 6) + 1);
        struct Found { uint32_t key, moves, outs; uint16_t count; };
        struct Mine { std::vector<Found> items; std::vector<uint16_t> what; std::vector<float> ruined; std::vector<uint32_t> ends, to; std::vector<float> chance; std::vector<uint32_t> next; Dist d, tmp; };
        std::vector<Mine> mine(threads);
        std::vector<uint32_t> front;
        auto claim = [&](uint32_t k) { uint64_t bit = 1ull << (k & 63); auto& w = bits[k >> 6]; return !(w.load(std::memory_order_relaxed) & bit) && !(w.fetch_or(bit) & bit); };
        auto add = [&](const State& s) { uint32_t k = key(s); if (claim(k)) front.push_back(k); };
        add(State{});
        if (given) add(*given);
        for (auto& s : also) add(s);
        for (auto& s : m.starts) for (auto& o : s.d) add(o.s);
        while (!front.empty()) {
            check();
            parallel(front.size(), threads, 64, [&](size_t a, size_t b, int id) {
                Mine& me = mine[id];
                for (size_t i = a; i < b; i++) {
                    State s = state(front[i]);
                    Found f{front[i], (uint32_t)me.what.size(), (uint32_t)me.to.size(), 0};
                    if (!m.done(s)) for (size_t k = 0; k < m.moves.size(); k++) {
                        if (!m.apply(s, m.moves[k], me.d, me.tmp)) continue;
                        double sum = 0;
                        for (auto& o : me.d) {
                            uint32_t to = key(o.s);
                            if (claim(to)) me.next.push_back(to);
                            me.to.push_back(to);
                            me.chance.push_back(float(o.p));
                            sum += o.p;
                        }
                        me.what.push_back(uint16_t(k));
                        me.ruined.push_back(float(sum > 1 - 1e-9 ? 0 : 1 - sum));
                        me.ends.push_back((uint32_t)me.to.size());
                        f.count++;
                    }
                    me.items.push_back(f);
                }
            });
            front.clear();
            for (auto& me : mine) { front.insert(front.end(), me.next.begin(), me.next.end()); me.next.clear(); }
        }
        // Put the threads' pieces together in the order of the keys, so that every run gives the same answer.
        seen.resize(bits.size());
        rank.resize(bits.size());
        uint32_t total = 0;
        for (size_t i = 0; i < bits.size(); i++) { seen[i] = bits[i]; rank[i] = total; total += std::popcount(seen[i]); }
        n = total;
        keys.resize(n);
        moveAt.assign(n + 1, 0);
        std::vector<std::pair<int, uint32_t>> where(n);
        for (int t = 0; t < threads; t++) for (uint32_t i = 0; i < mine[t].items.size(); i++) {
            auto& f = mine[t].items[i];
            auto at = find(f.key);
            keys[at] = f.key;
            where[at] = {t, i};
            moveAt[at + 1] = f.count;
        }
        std::vector<uint32_t> outs(n + 1, 0);
        for (size_t s = 0; s < n; s++) {
            auto [t, i] = where[s];
            auto& f = mine[t].items[i];
            outs[s + 1] = outs[s] + (f.count ? mine[t].ends[f.moves + f.count - 1] - f.outs : 0);
            moveAt[s + 1] += moveAt[s];
        }
        what.resize(moveAt[n]);
        ruined.resize(moveAt[n]);
        outAt.resize(moveAt[n] + 1);
        outAt[moveAt[n]] = outs[n];
        to.resize(outs[n]);
        chance.resize(outs[n]);
        parallel(n, threads, 1024, [&](size_t a, size_t b, int) {
            for (size_t s = a; s < b; s++) {
                auto [t, i] = where[s];
                auto& me = mine[t];
                auto& f = me.items[i];
                uint32_t o = outs[s], from = f.outs;
                for (uint32_t k = 0; k < f.count; k++) {
                    uint32_t at = moveAt[s] + k;
                    what[at] = me.what[f.moves + k];
                    ruined[at] = me.ruined[f.moves + k];
                    outAt[at] = o;
                    for (uint32_t e = me.ends[f.moves + k]; from < e; from++, o++) { to[o] = (uint32_t)find(me.to[from]); chance[o] = me.chance[from]; }
                }
            }
        });
        seconds[0] = std::chrono::duration<double>(std::chrono::steady_clock::now() - begin).count();
    }

    // ------------------------------------------------------------ the best move for every item
    // Blue items that a plan may not give up (Model::stay). Doing it anyway costs more than any way on
    static constexpr double KEEP = 1e9;
    std::vector<uint8_t> held;
    double over(size_t s) const { return !held.empty() && held[s] ? KEEP : 0; }

    double worth(uint32_t k, double again) const {
        double v = cost[what[k]] + ruined[k] * again;
        for (uint32_t o = outAt[k], e = outAt[k + 1]; o < e; o++) v += chance[o] * value[to[o]];
        return v;
    }

    // One pass over every move of every item. Returns the largest relative drop in value.
    double improve(double again) {
        std::vector<double> drop(threads, 0);
        parallel(n, threads, 512, [&](size_t a, size_t b, int id) {
            for (size_t s = a; s < b; s++) {
                if (policy[s] == -2) continue;
                double best = again + over(s), now = value[s];
                int32_t pick = -1;
                for (uint32_t k = moveAt[s]; k < moveAt[s + 1]; k++) if (double v = worth(k, again); v < best) { best = v; pick = (int32_t)k; }
                if (best < now * (1 - 1e-6)) {  // less than the rounding of the chances isn't an improvement
                    std::atomic_ref<double>(value[s]).store(best, std::memory_order_relaxed);
                    policy[s] = pick;
                    drop[id] = std::max(drop[id], (now - best) / (now + 1));
                }
            }
        });
        return *std::max_element(drop.begin(), drop.end());
    }

    // The chosen moves only, packed together in the order they are worked through.
    struct Chosen {
        std::vector<uint32_t> item, at, to;
        std::vector<double> p, self, cost, ruined;  // self: 1 / (1 - the chance that nothing changes)
    };
    Chosen chosen() const {
        Chosen c;
        std::vector<uint32_t> order;
        for (uint32_t s = 0; s < n; s++) if (policy[s] >= 0) order.push_back(s);
        std::sort(order.begin(), order.end(), [&](uint32_t a, uint32_t b) { return value[a] != value[b] ? value[a] < value[b] : a < b; });
        std::vector<int32_t> local(n, -1);
        for (size_t j = 0; j < order.size(); j++) local[order[j]] = (int32_t)j;
        c.item = std::move(order);
        c.at.push_back(0);
        for (size_t j = 0; j < c.item.size(); j++) {
            uint32_t k = policy[c.item[j]];
            double lose = ruined[k], stay = 0, sum = lose, extra = 0;
            for (uint32_t o = outAt[k]; o < outAt[k + 1]; o++) sum += chance[o];
            sum = 1 / sum;  // the chances are rounded, and loops would add that up
            lose *= sum;
            for (uint32_t o = outAt[k]; o < outAt[k + 1]; o++) {
                if (int32_t i = local[to[o]]; i == (int32_t)j) stay += chance[o] * sum;
                else if (i >= 0) { c.to.push_back(i); c.p.push_back(chance[o] * sum); }
                else if (policy[to[o]] == -1) { lose += chance[o] * sum; extra += chance[o] * sum * over(to[o]); }
            }
            c.at.push_back((uint32_t)c.to.size());
            c.self.push_back(1 / (1 - stay));
            c.cost.push_back(cost[what[k]] + extra);
            c.ruined.push_back(lose);
        }
        return c;
    }
    // Solves x = add + sum(p * x). Plain passes crawl when an item can go round in circles for
    // thousands of moves, so GMRES speeds them up. One step is a Gauss-Seidel pass.
    int settle(const Chosen& c, const std::vector<double>& add, std::vector<double>& x, double within) const {
        size_t k = c.item.size();
        if (!k) return 0;
        auto pass = [&](std::vector<double>& v, const double* plus) {
            for (size_t j = 0; j < k; j++) {
                double y = plus ? plus[j] : 0;
                for (uint32_t o = c.at[j], e = c.at[j + 1]; o < e; o++) y += c.p[o] * v[c.to[o]];
                v[j] = y * c.self[j];
            }
        };
        auto dot = [&](const std::vector<double>& a, const std::vector<double>& b) { double t = 0; for (size_t j = 0; j < k; j++) t += a[j] * b[j]; return t; };
        constexpr int M = 24;
        std::vector<std::vector<double>> q(M + 1);
        double h[M + 1][M], cs[M], sn[M], g[M + 1];
        int passes = 0;
        for (int again = 0; again < 400; again++) {
            check();
            q[0] = x;
            pass(q[0], add.data());
            passes++;
            double size = std::sqrt(dot(q[0], q[0])) + 1e-300;
            for (size_t j = 0; j < k; j++) q[0][j] -= x[j];
            double left = std::sqrt(dot(q[0], q[0]));
            if (left <= within * size || left < 1e-60) { for (size_t j = 0; j < k; j++) x[j] += q[0][j]; return passes; }
            for (double& v : q[0]) v /= left;
            std::fill(g, g + M + 1, 0.);
            g[0] = left;
            int i = 0;
            while (i < M) {
                q[i + 1] = q[i];
                pass(q[i + 1], nullptr);
                passes++;
                for (size_t j = 0; j < k; j++) q[i + 1][j] = q[i][j] - q[i + 1][j];
                double whole = std::sqrt(dot(q[i + 1], q[i + 1]));
                for (int r = 0; r <= i; r++) { h[r][i] = dot(q[i + 1], q[r]); for (size_t j = 0; j < k; j++) q[i + 1][j] -= h[r][i] * q[r][j]; }
                h[i + 1][i] = std::sqrt(dot(q[i + 1], q[i + 1]));
                if (h[i + 1][i] > 1e-300) for (double& v : q[i + 1]) v /= h[i + 1][i];
                for (int r = 0; r < i; r++) { double t = cs[r] * h[r][i] + sn[r] * h[r + 1][i]; h[r + 1][i] = -sn[r] * h[r][i] + cs[r] * h[r + 1][i]; h[r][i] = t; }
                // On a small craft the directions run out, and what's left is rounding noise
                double rest = h[i + 1][i], d = std::hypot(h[i][i], h[i + 1][i]);
                if (whole <= 1e-13 || d <= 1e-13 * whole) break;
                cs[i] = h[i][i] / d;
                sn[i] = h[i + 1][i] / d;
                h[i][i] = d;
                g[i + 1] = -sn[i] * g[i];
                g[i] *= cs[i];
                i++;
                if (std::abs(g[i]) <= within * size || rest <= 1e-13 * whole) break;
            }
            if (!i) { for (size_t j = 0; j < k; j++) x[j] += q[0][j] * left; continue; }
            double y[M];
            for (int r = i; r--;) { y[r] = g[r]; for (int t = r + 1; t < i; t++) y[r] -= h[r][t] * y[t]; y[r] /= h[r][r]; }
            for (int r = 0; r < i; r++) for (size_t j = 0; j < k; j++) x[j] += y[r] * q[r][j];
        }
        return passes;
    }

    void solve() {
        auto begin = std::chrono::steady_clock::now();
        cost.clear();
        for (auto& move : m.moves) cost.push_back(move.cost + move.effort);
        double again = 3e5;
        value.assign(n, again);
        held.clear();
        if (m.stay) for (size_t s = 0; s < n; s++) {
            State x = state(keys[s]);
            held.push_back(!x.rare && !x.white);
            value[s] += over(s);
        }
        policy.assign(n, -1);
        fail.assign(n, 0);
        for (size_t s = 0; s < n; s++) if (m.done(state(keys[s]))) { policy[s] = -2; value[s] = 0; }
        for (int i = 0; i < 25 && improve(again) > .01; i++) {}
        double drop = 1;
        for (int calm = 0; rounds < 400; rounds++) {
            check();
            // What this plan really costs, when every failure starts it over
            Chosen c = chosen();
            std::vector<double> a(c.item.size()), b(c.item.size());
            for (size_t j = 0; j < c.item.size(); j++) { b[j] = fail[c.item[j]]; a[j] = value[c.item[j]] - b[j] * again; }
            double within = calm ? 1e-11 : std::clamp(drop * 1e-4, 1e-10, 1e-6);
            settle(c, c.cost, a, within);
            settle(c, c.ruined, b, within);
            std::vector<double> x(n, 0), y(n, 0);
            for (size_t s = 0; s < n; s++) if (policy[s] == -1) { y[s] = 1; x[s] = over(s); }
            for (size_t j = 0; j < c.item.size(); j++) { x[c.item[j]] = a[j]; y[c.item[j]] = b[j]; }
            double next = 1e300;
            for (size_t i = 0; i < m.starts.size(); i++) {
                double total = m.q.base + m.starts[i].cost + 2 * m.q.effort, lose = 0;
                for (auto& o : m.starts[i].d) { auto at = find(o.s); total += o.p * x[at]; lose += o.p * y[at]; }
                if (lose < 1 - 1e-10 && total / (1 - lose) < next) { next = total / (1 - lose); start = (int)i; }
            }
            if (next == 1e300) next = again * 5;
            if (next > 1e14) throw std::runtime_error("No way to make this item was found");
            again = next;
            for (size_t s = 0; s < n; s++) if (policy[s] != -2) {
                value[s] = x[s] + y[s] * again;
                fail[s] = y[s];
                if (value[s] >= again + over(s)) { value[s] = again + over(s); policy[s] = -1; fail[s] = 1; }
            }
            drop = improve(again);
            if (!drop) { if (calm++) break; }
            else calm = 0;
        }
        fresh = again;
        seconds[1] = std::chrono::duration<double>(std::chrono::steady_clock::now() - begin).count();
    }

    // How often each item comes up per finished craft, and how many bases that takes.
    std::vector<double> visits;
    double bases = 0;
    // The same plan's cost in currency alone, without what the clicks are worth
    std::vector<double> spend;
    double freshSpend = 0;
    double spending(uint32_t k) const {
        double v = m.moves[what[k]].cost + ruined[k] * freshSpend;
        for (uint32_t o = outAt[k], e = outAt[k + 1]; o < e; o++) v += chance[o] * spend[to[o]];
        return v;
    }
    void priceOnly() {
        Chosen c = chosen();
        for (size_t j = 0; j < c.item.size(); j++) c.cost[j] = m.moves[what[policy[c.item[j]]]].cost;
        std::vector<double> x(c.item.size(), 0);
        settle(c, c.cost, x, 1e-11);
        spend.assign(n, 0);
        for (size_t j = 0; j < c.item.size(); j++) spend[c.item[j]] = x[j];
        double total = m.q.base + m.starts[start].cost, lose = 0;
        for (auto& o : m.starts[start].d) { auto at = find(o.s); total += o.p * spend[at]; lose += o.p * fail[at]; }
        freshSpend = total / (1 - lose);
        for (size_t s = 0; s < n; s++) spend[s] += fail[s] * freshSpend;
    }

    void count() {
        // What the plan can lead to
        std::vector<int32_t> local(n, -1);
        std::vector<uint32_t> items;
        auto at = [&](uint32_t s) { if (local[s] < 0) { local[s] = (int32_t)items.size(); items.push_back(s); } return local[s]; };
        for (auto& o : m.starts[start].d) at((uint32_t)find(o.s));
        if (given) at((uint32_t)find(*given));
        for (size_t i = 0; i < items.size(); i++) if (int32_t k = policy[items[i]]; k >= 0) for (uint32_t o = outAt[k]; o < outAt[k + 1]; o++) at(to[o]);
        std::vector<std::vector<std::pair<uint32_t, double>>> in(items.size());
        std::vector<double> first(items.size(), 0), stay(items.size(), 0), u(items.size(), 0);
        for (auto& o : m.starts[start].d) first[local[find(o.s)]] += o.p;
        for (size_t i = 0; i < items.size(); i++) if (int32_t k = policy[items[i]]; k >= 0) for (uint32_t o = outAt[k]; o < outAt[k + 1]; o++) {
            uint32_t j = local[to[o]];
            if (j == i) stay[i] += chance[o]; else in[j].push_back({(uint32_t)i, chance[o]});
        }
        // The same equations as in solve, turned round
        Chosen c;
        c.at.push_back(0);
        for (size_t i = 0; i < items.size(); i++) {
            c.item.push_back((uint32_t)i);
            for (auto& [f, p] : in[i]) { c.to.push_back(f); c.p.push_back(p); }
            c.at.push_back((uint32_t)c.to.size());
            c.self.push_back(1 / (1 - stay[i]));
        }
        settle(c, first, u, 1e-11);
        auto lost = [&] {
            double sum = 0;
            for (size_t j = 0; j < items.size(); j++) if (int32_t k = policy[items[j]]; k == -1) sum += u[j]; else if (k >= 0) sum += u[j] * ruined[k];
            return sum;
        };
        bases = 1 / (1 - lost());
        visits.assign(n, 0);
        if (given) {  // that item first, and new bases only if it fails
            auto fromBase = u;
            first.assign(items.size(), 0);
            first[local[find(*given)]] = 1;
            u.assign(items.size(), 0);
            settle(c, first, u, 1e-11);
            bases *= lost();
            for (size_t j = 0; j < items.size(); j++) visits[items[j]] = u[j] + fromBase[j] * bases;
        } else for (size_t j = 0; j < items.size(); j++) visits[items[j]] = u[j] * bases;
    }
};
