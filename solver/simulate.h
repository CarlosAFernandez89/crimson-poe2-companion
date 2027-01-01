// Plays the plan on single items, with every modifier kept apart, as a check that doesn't
// share the solver's shortcuts.
#pragma once
#include "solver.h"

struct Random {
    uint64_t s;
    explicit Random(uint64_t seed) : s(seed) { s = next() ^ next() << 1; }  // mixed, or neighbouring seeds share their numbers
    uint64_t next() { uint64_t z = (s += 0x9E3779B97F4A7C15ull); z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull; z = (z ^ (z >> 27)) * 0x94D049BB133111EBull; return z ^ (z >> 31); }
    double real() { return (next() >> 11) * 0x1p-53; }
    int below(int n) { return int(real() * n); }
};

struct Simulator {
    const Solver& v;
    const Model& m;
    struct Roll { int mod, tier, side, family; double w; };
    std::vector<std::vector<Roll>> rolls;  // per pool, one entry per tier
    std::vector<int> family;
    std::vector<int> desecrated[2], desecratedBy[2][3];
    std::vector<int> target;  // per modifier

    struct Has { int mod, tier, side, family; bool desecrated = false, crafted = false, fractured = false; };
    struct Craft { bool rare = false; std::vector<Has> has; int runes = 0; };

    explicit Simulator(const Solver& solver) : v(solver), m(solver.m) {
        auto& mods = m.q.item.mods;
        std::map<std::pair<int, std::string>, int> ids;
        for (auto& mod : mods) family.push_back(ids.emplace(std::pair{mod.side, mod.family}, (int)ids.size()).first->second);
        target.assign(mods.size(), -1);
        for (int i = 0; i < m.n; i++) target[m.q.targets[i].mod] = i;
        for (auto& p : m.pools) {
            auto& r = rolls.emplace_back();
            for (size_t i = 0; i < mods.size(); i++) if (!mods[i].desecrated && !mods[i].only)
                for (int t : m.rollable(mods[i], p.floor)) r.push_back({(int)i, t, mods[i].side, family[i], mods[i].tiers[t].weight * (!p.tag.empty() && std::count(mods[i].tags.begin(), mods[i].tags.end(), p.tag) ? m.q.boostAt(p.extra) : 1)});
        }
        for (size_t i = 0; i < mods.size(); i++) if (mods[i].desecrated && mods[i].tiers[0].level <= m.q.level) {
            desecrated[mods[i].side].push_back((int)i);
            if (int l = Model::lichIndex(mods[i].lich); l >= 0) desecratedBy[mods[i].side][l].push_back((int)i);
        }
    }
    bool good(const Has& h) const { return h.mod >= 0 && target[h.mod] >= 0 && h.tier <= m.q.targets[target[h.mod]].tier; }

    State state(const Craft& c) const {
        State s;
        s.rare = c.rare;
        s.runes = (uint8_t)c.runes;
        for (auto& h : c.has) {
            int mark = 1 + h.side, t = h.mod >= 0 ? target[h.mod] : -1;
            if (t < 0) for (int i = 0; i < m.n; i++) if (h.mod >= 0 && !m.q.item.mods[h.mod].desecrated && family[m.q.targets[i].mod] == h.family) t = i;
            if (t >= 0 && !s.t[t]) { s.t[t] = good(h) ? 1 : 2; mark = 3 + t; } else s.junk[h.side]++;
            if (h.fractured) s.fractured = (uint8_t)mark;
            if (h.desecrated) s.desecrated = (uint8_t)mark;
            if (h.crafted) Model::craft(s, mark);
        }
        return s;
    }
    int room(const Craft& c, int side) const { State s; s.rare = c.rare; s.runes = (uint8_t)c.runes; return m.room(s, side); }
    static int count(const Craft& c, int side) { int k = 0; for (auto& h : c.has) k += h.side == side; return k; }

    bool pick(const Craft& c, int pool, int side, Random& r, Has& out, const std::vector<Has>* offered = nullptr) const {
        bool open[2] = {(side != 1) && count(c, 0) < room(c, 0), (side != 0) && count(c, 1) < room(c, 1)};
        uint64_t taken[4] = {};
        auto take = [&](int f) { taken[f >> 6 & 3] |= 1ull << (f & 63); };
        for (auto& h : c.has) take(h.family);
        if (offered) for (auto& h : *offered) take(h.family);
        double total = 0;
        auto ok = [&](const Roll& x) { return open[x.side] && !(taken[x.family >> 6 & 3] >> (x.family & 63) & 1); };
        for (auto& x : rolls[pool]) if (ok(x)) total += x.w;
        if (total <= 0) return false;
        double at = r.real() * total;
        const Roll* last = nullptr;
        for (auto& x : rolls[pool]) if (ok(x)) { last = &x; if ((at -= x.w) < 0) break; }
        out = {last->mod, last->tier, last->side, last->family};
        return true;
    }
    void add(Craft& c, int pool, int side, Random& r) const { if (Has h; pick(c, pool, side, r, h)) c.has.push_back(h); }
    void remove(Craft& c, int side, Random& r) const {
        int k = 0;
        auto can = [&](const Has& h) { return !h.fractured && (side < 0 || h.side == side); };
        for (auto& h : c.has) k += can(h);
        k = r.below(k);
        for (size_t i = 0; i < c.has.size(); i++) if (can(c.has[i]) && !k--) { c.has.erase(c.has.begin() + i); return; }
    }
    void reveal(Craft& c, int pool, int side, int echo, int lich, Random& r) const {
        for (int go = 0;; go++) {
            std::vector<Has> offer;
            auto special = [&](const std::vector<int>& from) { if (!from.empty()) { int i = from[r.below((int)from.size())]; offer.push_back({i, 0, side, family[i]}); } };
            special(lich >= 0 && !desecratedBy[side][lich].empty() ? desecratedBy[side][lich] : desecrated[side]);
            while (offer.size() < 3) {
                if (!desecrated[side].empty() && r.real() < Model::DESECRATED_SHARE) special(desecrated[side]);
                else if (Has h; pick(c, pool, side, r, h, &offer)) offer.push_back(h);
                else break;
            }
            // Take the choice that leaves the cheapest item to finish
            int best = -1;
            double least = 1e300;
            bool hit = false;
            for (size_t i = 0; i < offer.size(); i++) {
                Craft d = c;
                offer[i].desecrated = true;
                d.has.push_back(offer[i]);
                auto at = v.find(state(d));
                double x = at < 0 ? 1e299 : v.value[at];
                hit |= good(offer[i]);
                if (x < least) { least = x; best = (int)i; }
            }
            if (echo && !go && !hit) continue;
            if (best >= 0) c.has.push_back(offer[best]);
            return;
        }
    }

    // Returns false if the item is ruined.
    bool play(Craft& c, const Move& k, Random& r) const {
        auto essence = [&](int g, int side) {
            Has h{g >= 0 ? m.q.targets[g].mod : -1, 0, side, g >= 0 ? family[m.q.targets[g].mod] : 255};
            h.crafted = true;
            c.has.push_back(h);
        };
        int side = k.side;
        switch (k.kind) {
            case Kind::Augment: add(c, k.pool, -1, r); break;
            case Kind::Regal: c.rare = true; add(c, k.pool, -1, r); break;
            case Kind::UpgradeEssence: c.rare = true; essence(k.target, m.sides[k.target]); break;
            case Kind::Socket: c.runes |= k.target; break;
            case Kind::Alchemy: c = {true, {}, c.runes & ~MORE_QUALITY}; for (int i = 0; i < 4; i++) add(c, k.pool, -1, r); break;
            case Kind::Annul: remove(c, side, r); break;
            case Kind::AnnulDesecrated: std::erase_if(c.has, [](const Has& h) { return h.desecrated; }); break;
            case Kind::Chaos: remove(c, side, r); add(c, k.pool, -1, r); break;
            case Kind::Exalt: add(c, k.pool, side, r); break;
            case Kind::ExaltTwo: add(c, k.pool, side, r); add(c, k.pool, side, r); break;
            case Kind::AbyssBone: case Kind::BoneReplace: remove(c, side, r); side = -1; [[fallthrough]];
            case Kind::Bone: {
                if (side < 0) { bool a = count(c, 0) < room(c, 0), b = count(c, 1) < room(c, 1); side = a && b ? r.below(2) : a ? 0 : 1; }
                reveal(c, k.pool, side, k.echo, k.lich, r);
                break;
            }
            case Kind::Swap:
                remove(c, side, r);
                essence(k.target, k.target >= 0 ? m.sides[k.target] : k.junk);
                if (k.quality) { c.has.back().fractured = true; c.runes |= MORE_QUALITY; }
                break;
            case Kind::Fracture: {
                int can = 0;
                for (auto& h : c.has) can += !h.desecrated;
                can = r.below(can);
                for (auto& h : c.has) if (!h.desecrated && !can--) { h.fractured = true; break; }
                break;
            }
            case Kind::Forge: {
                int worst = -1, least = 9;
                for (size_t i = 0; i < c.has.size(); i++) {
                    auto& h = c.has[i];
                    bool wanted = false;
                    for (int g = 0; g < m.n; g++) wanted |= h.mod >= 0 && !m.q.item.mods[h.mod].desecrated && family[m.q.targets[g].mod] == h.family;
                    if (h.side != side || wanted || good(h)) continue;
                    if (int marks = h.desecrated + h.crafted; marks < least) { least = marks; worst = (int)i; }
                }
                if (worst < 0) return false;
                c.has.erase(c.has.begin() + worst);
                size_t before = c.has.size();
                add(c, k.pool, side, r);
                if (c.has.size() > before) c.has.back().fractured = true;
                break;
            }
        }
        // A fractured modifier of a wanted kind that's too weak can never be replaced
        State s = state(c);
        return !(s.fractured >= 3 && s.t[s.fractured - 3] == 2) && !(s.fractured > 0 && s.fractured < 3 && m.wanted[s.fractured - 1] >= m.most(s.fractured - 1));
    }

    struct Run { double currency = 0, clicks = 0, bases = 0; bool finished = false; };
    std::atomic<long> lost{0};
    const Craft* given = nullptr;  // the item the player already has, used up before any new base
    Run one(Random& r) {
        Run out;
        long steps = 0;
        auto& s0 = m.starts[v.start];
        for (bool mine = given;; mine = false) {
            if (v.stop && *v.stop) throw Cancelled{};
            Craft c;
            if (mine) c = *given;
            else {
                out.bases++;
                out.currency += m.q.base + s0.cost;
                out.clicks += 1;
                if (s0.kind == Kind::Regal) { c.rare = true; for (int i = 0; i < 4; i++) add(c, s0.pool, -1, r); }
                else add(c, s0.pool, -1, r);
            }
            while (true) {
                if (++steps > 200'000'000) throw std::runtime_error("circles");
                auto at = v.find(state(c));
                if (at < 0) { lost++; break; }
                int32_t k = v.policy[at];
                if (k == -2) { out.finished = true; return out; }
                if (k == -1) break;
                auto& move = m.moves[v.what[k]];
                out.currency += move.cost;
                out.clicks++;
                if (!play(c, move, r)) break;
            }
        }
    }
    std::vector<Run> many(int most, double seconds, uint64_t seed) {
        std::vector<Run> runs(most);
        std::atomic<int> next{0};
        std::atomic<bool> cancelled{false}, circles{false};
        auto begin = std::chrono::steady_clock::now();
        auto work = [&] {
            try {
                for (int i; (i = next.fetch_add(1)) < most;) {
                    // Every run that is started is finished: leaving out long ones would make the craft look cheaper.
                    Random r(seed + i);
                    runs[i] = one(r);
                    if (std::chrono::duration<double>(std::chrono::steady_clock::now() - begin).count() > seconds) return;
                }
            } catch (Cancelled&) { cancelled = true; } catch (std::runtime_error&) { circles = true; }
        };
        std::vector<std::thread> pool;
        for (int i = 1; i < v.threads; i++) pool.emplace_back(work);
        work();
        for (auto& t : pool) t.join();
        if (cancelled) throw Cancelled{};
        if (circles) throw std::runtime_error("The plan for this item goes round in circles");
        std::erase_if(runs, [](const Run& r) { return !r.finished; });
        return runs;
    }
};
