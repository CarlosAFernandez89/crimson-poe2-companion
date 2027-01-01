// The rules of crafting: what an item can be, and what every material does to it.
#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstring>
#include <map>
#include <string>
#include <vector>

#include "json.h"

constexpr int MAX_TARGETS = 6;

struct Tier { int level; std::string text; double weight; std::string source; };
struct Mod {
    int side = 0;  // 0 prefix, 1 suffix
    std::string family, lich;
    std::vector<std::string> tags;
    std::vector<Tier> tiers;  // best first
    bool desecrated = false, only = false;  // only: no orb gives it, just an essence or alloy
};
struct Essence { std::string name; bool swap; int mod, tier; };
struct Item {
    std::string id, name, kind, bone;
    int cap = 3;  // prefixes, and suffixes, on a rare. 0: can't be rare
    bool liches = false;
    std::array<std::string, 3> forge;
    std::vector<Mod> mods;
    std::vector<Essence> essences;
    std::vector<std::pair<std::string, std::string>> catalysts;  // tag, name
};
struct Target { int mod, tier; };  // tier: the worst one that's good enough, 0 is the best

struct Request {
    Item item;
    std::vector<Target> targets;
    int level = 82;
    double base = 5, effort = 2;  // the price of a base, and what one click is worth
    double catalysts = 20;  // uses for full quality on a rare
    double boost = 5;  // how much likelier full quality makes a matching modifier
    int more = 0;  // quality this item can have above the usual 20%
    double boostAt(int extra) const { return boost + .12 * extra; }
    double usesAt(int extra) const { return catalysts * (1 + extra / 20.); }
    bool untested = false;  // allow moves nobody has confirmed
    bool breach = false;  // may plan with Essence of the Breach, which takes a prefix for good
    bool careful = false;  // plan only steps that can't lose a wanted modifier, or a place for one
    int limits[2] = {};  // more or fewer prefixes and suffixes, from the base
    int runes = 0;  // the ones the plan may socket: FOURTH_SUFFIX, SECOND_CRAFTED
    std::map<std::string, double> prices;
};

constexpr int FOURTH_SUFFIX = 1, SECOND_CRAFTED = 2;
constexpr int MORE_QUALITY = 4;  // kept with the runes: the fractured "+20% to Maximum Quality" of Essence of the Breach
constexpr const char* RUNES[2] = {"Serle's Triumph", "Astrid's Creativity"};

// An item as the solver sees it. Marks (fractured, desecrated, crafted) are 0 for none,
// 1 or 2 for an unwanted prefix or suffix, and 3 + i for target i.
struct State {
    uint8_t rare = 0, t[MAX_TARGETS] = {}, junk[2] = {}, fractured = 0, desecrated = 0, crafted = 0, second = 0, runes = 0;  // second: another crafted one, never above the first
    bool operator==(const State&) const = default;
};

struct Outcome { State s; double p; };
using Dist = std::vector<Outcome>;  // what's missing to 1 is a ruined item

inline void put(Dist& d, const State& s, double p) {
    if (p <= 0) return;
    for (auto& o : d) if (o.s == s) { o.p += p; return; }
    d.push_back({s, p});
}

enum class Kind : uint8_t { Augment, Regal, UpgradeEssence, Annul, AnnulDesecrated, Chaos, Exalt, ExaltTwo, Bone, BoneReplace, AbyssBone, Swap, Fracture, Forge, Alchemy, Socket };

struct Move {
    Kind kind;
    int pool = 0, second = 0;  // index into Model::pools
    int side = -1;  // the side an omen picks
    int echo = 0, lich = -1, target = -1, junk = -1;
    bool quality = false;  // gives MORE_QUALITY, or needs it
    uint8_t value = 1;  // 2: an essence gives the wanted modifier, but too low
    bool untested = false;
    double cost = 0, effort = 0;
    std::vector<std::pair<std::string, double>> materials;
};

// The modifiers an orb can roll, split into the wanted ones and the rest.
struct Pool {
    int floor; std::string tag;
    int extra = 0;  // quality above 20%
    double good[MAX_TARGETS] = {}, low[MAX_TARGETS] = {};
    std::vector<double> junk[2];  // one weight per family
    double total[2] = {}, repeat[2] = {};  // all junk, and what one that's already there takes away
    double left(int side, int there) const { return std::max(total[side] - there * repeat[side], total[side] * .05); }
};

struct Model {
    Request q;
    int n = 0, sides[MAX_TARGETS] = {}, cap = 3, caps[2] = {3, 3}, blue[2] = {1, 1};
    int wanted[2] = {};
    std::vector<Pool> pools;
    std::vector<Move> moves;
    struct Start { std::string name; double cost; Dist d; Kind kind; int pool; };
    std::vector<Start> starts;
    Dist alchemy;
    int desecrated[2] = {}, byLich[2][3] = {}, lichOf[MAX_TARGETS];
    bool isDesecrated[MAX_TARGETS] = {};
    static constexpr const char* LICH[3] = {"Amanamu", "Kurgal", "Ulaman"};
    static constexpr double DESECRATED_SHARE = .08;  // of each choice after the first

    explicit Model(Request request) : q(std::move(request)) {
        n = (int)q.targets.size();
        cap = q.item.cap;
        for (int s : {0, 1}) { caps[s] = cap ? std::max(0, cap + q.limits[s]) : 0; blue[s] = std::max(0, 1 + q.limits[s]); }
        for (int i = 0; i < n; i++) {
            auto& m = q.item.mods[q.targets[i].mod];
            sides[i] = m.side;
            wanted[m.side]++;
            isDesecrated[i] = m.desecrated;
            lichOf[i] = lichIndex(m.lich);
        }
        for (auto& m : q.item.mods) if (m.desecrated && m.tiers[0].level <= q.level) {
            desecrated[m.side]++;
            if (int l = lichIndex(m.lich); l >= 0) byLich[m.side][l]++;
        }
        makeMoves();
    }

    bool gives(const Essence& e) const { return q.item.mods[e.mod].family == "LocalMaximumQuality"; }
    static int lichIndex(const std::string& name) {
        for (int i = 0; i < 3; i++) if (name == LICH[i]) return i;
        return -1;
    }
    double price(const std::string& name) const { auto at = q.prices.find(name); return at == q.prices.end() ? -1 : at->second; }

    int pool(int floor, const std::string& tag = "", int extra = 0) {
        for (size_t i = 0; i < pools.size(); i++) if (pools[i].floor == floor && pools[i].tag == tag && pools[i].extra == extra) return (int)i;
        Pool p{floor, tag, extra};
        std::map<std::pair<int, std::string>, double> junk;
        for (size_t i = 0; i < q.item.mods.size(); i++) {
            auto& m = q.item.mods[i];
            if (m.desecrated || m.only) continue;
            double boost = !tag.empty() && std::count(m.tags.begin(), m.tags.end(), tag) ? q.boostAt(extra) : 1;
            int target = -1;
            for (int g = 0; g < n; g++) if (sides[g] == m.side && q.item.mods[q.targets[g].mod].family == m.family) target = g;
            for (int t : rollable(m, floor)) {
                double w = m.tiers[t].weight * boost;
                if (target < 0) junk[{m.side, m.family}] += w;
                else if (q.targets[target].mod == (int)i && t <= q.targets[target].tier) p.good[target] += w;
                else p.low[target] += w;
            }
        }
        for (auto& [key, w] : junk) { p.junk[key.first].push_back(w); p.total[key.first] += w; p.repeat[key.first] += w * w; }
        for (int s : {0, 1}) if (p.total[s] > 0) p.repeat[s] /= p.total[s];
        pools.push_back(std::move(p));
        return (int)pools.size() - 1;
    }
    // The tiers an item of this level can get. Without one above the floor, its best one can still roll.
    std::vector<int> rollable(const Mod& m, int floor) const {
        std::vector<int> out;
        int best = -1;
        for (int t = 0; t < (int)m.tiers.size(); t++) {
            if (m.tiers[t].level > q.level) continue;
            if (best < 0) best = t;
            if (m.tiers[t].level >= floor) out.push_back(t);
        }
        if (out.empty() && best >= 0) out.push_back(best);
        return out;
    }

    int count(const State& s, int side) const {
        int c = s.junk[side];
        for (int i = 0; i < n; i++) c += s.t[i] && sides[i] == side;
        return c;
    }
    // How many prefixes or suffixes fit
    int room(const State& s, int side) const { return (s.rare ? caps : blue)[side] + (side && (s.runes & FOURTH_SUFFIX)); }
    int most(int side) const { return std::max(caps[side], blue[side]) + (side && (q.runes & FOURTH_SUFFIX)); }
    bool canCraft(const State& s) const { return !(s.runes & SECOND_CRAFTED ? s.second : s.crafted); }
    static void craft(State& s, int mark) { if (mark > s.crafted) { s.second = s.crafted; s.crafted = uint8_t(mark); } else s.second = uint8_t(mark); }
    static void uncraft(State& s, int mark) { if (s.crafted == mark) s.crafted = s.second, s.second = 0; else if (s.second == mark) s.second = 0; }
    static int crafts(const State& s, int mark) { return (s.crafted == mark) + (s.second == mark); }
    // After an unwanted modifier went, its marks may have to go too
    static void tidy(State& s, int side) {
        int mark = 1 + side;
        if (!s.junk[side] && s.desecrated == mark) s.desecrated = 0;
        while (crafts(s, mark) > s.junk[side]) uncraft(s, mark);
    }
    bool done(const State& s) const { for (int i = 0; i < n; i++) if (s.t[i] != 1) return false; return true; }

    void add(const State& x, const Pool& p, int only, double scale, Dist& out) const {
        double w[2][MAX_TARGETS], junk[2] = {}, total = 0;
        for (int side : {0, 1}) {
            if ((only >= 0 && side != only) || count(x, side) >= room(x, side)) { for (int i = 0; i < n; i++) if (sides[i] == side) w[0][i] = w[1][i] = 0; continue; }
            for (int i = 0; i < n; i++) if (sides[i] == side) {
                w[0][i] = x.t[i] ? 0 : p.good[i];
                w[1][i] = x.t[i] ? 0 : p.low[i];
                total += w[0][i] + w[1][i];
            }
            junk[side] = p.total[side] > 0 ? p.left(side, x.junk[side]) : 0;
            total += junk[side];
        }
        if (total <= 0) return;
        for (int i = 0; i < n; i++) for (int k : {0, 1}) if (w[k][i] > 0) { State y = x; y.t[i] = uint8_t(k + 1); put(out, y, scale * w[k][i] / total); }
        for (int side : {0, 1}) if (junk[side] > 0) { State y = x; y.junk[side]++; put(out, y, scale * junk[side] / total); }
    }

    void remove(const State& x, int only, Dist& out) const {
        struct Entry { State s; double w; };
        Entry e[16];
        int m = 0;
        double total = 0;
        for (int i = 0; i < n; i++) if (x.t[i] && x.fractured != 3 + i && (only < 0 || sides[i] == only)) {
            State y = x;
            y.t[i] = 0;
            if (x.desecrated == 3 + i) y.desecrated = 0;
            uncraft(y, 3 + i);
            e[m++] = {y, 1};
        }
        for (int side : {0, 1}) if (x.junk[side] && (only < 0 || only == side)) {
            int left = x.junk[side] - (x.fractured == 1 + side);
            State y = x;
            y.junk[side]--;
            if (x.desecrated == 1 + side && left > 0) { State z = y; z.desecrated = 0; e[m++] = {z, 1}; left--; }
            if (int k = std::min(left, crafts(x, 1 + side)); k > 0) { State z = y; uncraft(z, 1 + side); e[m++] = {z, (double)k}; left -= k; }
            if (left > 0) e[m++] = {y, (double)left};
        }
        for (int i = 0; i < m; i++) total += e[i].w;
        for (int i = 0; i < m; i++) put(out, e[i].s, e[i].w / total);
    }

    // Take away one unwanted modifier the player picks, a plain one if there is one.
    State drop(const State& x, int side) const {
        State y = x;
        y.junk[side]--;
        tidy(y, side);
        return y;
    }

    // Reveal three choices, and take the hardest wanted one among them.
    void reveal(const State& x, int side, const Pool& p, int echo, int lich, double scale, Dist& out) const {
        int order[MAX_TARGETS], m = 0;
        double lowest = 0;
        for (int i = 0; i < n; i++) if (sides[i] == side && !x.t[i]) order[m++] = i;
        double factor = p.total[side] > 0 ? p.left(side, x.junk[side]) / p.total[side] : 0, total = p.total[side] * factor;
        for (int k = 0; k < m; k++) total += p.good[order[k]] + p.low[order[k]];
        int all = desecrated[side], from = lich >= 0 && byLich[side][lich] ? byLich[side][lich] : all;
        auto chance = [&](int i) { return isDesecrated[i] ? (all ? 1. / all : 0) : total > 0 ? p.good[i] / total : 0; };
        std::sort(order, order + m, [&](int a, int b) { return chance(a) != chance(b) ? chance(a) < chance(b) : a < b; });
        // The chance that none of the first k are offered
        auto none = [&](int k) {
            double hit = 0, first = 0, any = 0;
            for (int j = 0; j < k; j++) {
                int i = order[j];
                hit += p.good[i];
                if (isDesecrated[i]) { any++; first += from == all || lichOf[i] == lich; }
            }
            double one = 1, two = 1;
            if (total > 0) {
                one = 1 - hit / total;
                two = 0;
                for (double w : p.junk[side]) { w *= factor; two += w / total * (1 - (total > w ? hit / (total - w) : 0)); }
                for (int j = 0; j < m; j++) {
                    int i = order[j];
                    double g = j < k ? p.good[i] : 0, w = p.good[i] + p.low[i];
                    two += (w - g) / total * (1 - (total > w ? (hit - g) / (total - w) : 0));
                }
            }
            double a = from ? 1 - first / from : one, b = all ? 1 - any / all : one, s = DESECRATED_SHARE;
            return a * ((1 - s) * (1 - s) * two + 2 * s * (1 - s) * one * b + s * s * b * b);
        };
        double before = 1, miss = none(m), again = echo ? 1 + miss : 1;
        // Without desecrated-only modifiers on this side, all three can be wanted ones that are too weak.
        if (!from && m == 3 && total > 0) {
            double low = 0;
            for (int a = 0; a < 3; a++) for (int b = 0; b < 3; b++) if (a != b) {
                double wa = p.good[order[a]] + p.low[order[a]], wb = p.good[order[b]] + p.low[order[b]];
                low += p.low[order[a]] / total * p.low[order[b]] / (total - wa) * p.low[order[3 - a - b]] / (total - wa - wb);
            }
            low = std::min(low, miss);
            State y = x;
            y.t[order[m - 1]] = 2;
            y.desecrated = uint8_t(3 + order[m - 1]);
            put(out, y, scale * low * (echo ? miss : 1));
            lowest = low * (echo ? miss : 1);
        }
        for (int k = 0; k < m; k++) {
            double after = none(k + 1);
            State y = x;
            y.t[order[k]] = 1;
            y.desecrated = uint8_t(3 + order[k]);
            put(out, y, scale * (before - after) * again);
            before = after;
        }
        State y = x;
        y.junk[side]++;
        y.desecrated = uint8_t(1 + side);
        put(out, y, scale * ((echo ? miss * miss : miss) - lowest));
    }

    // What a move does. Returns false if it can't or shouldn't be used here.
    // wise: leave out what the game allows but never helps.
    bool apply(const State& x, const Move& m, Dist& out, Dist& tmp, bool wise = true) const {
        out.clear();
        tmp.clear();
        int c[2] = {count(x, 0), count(x, 1)}, all = c[0] + c[1], full = room(x, 0) + room(x, 1), side = m.side;
        bool open[2] = {c[0] < room(x, 0), c[1] < room(x, 1)};
        int loose = all - (x.fractured > 0);
        switch (m.kind) {
            case Kind::Augment:
                if (x.rare || all >= full) return false;
                add(x, pools[m.pool], -1, 1, out);
                break;
            case Kind::Regal: {
                if (x.rare || !all) return false;
                State y = x;
                y.rare = 1;
                add(y, pools[m.pool], -1, 1, out);
                break;
            }
            case Kind::UpgradeEssence: {
                if (x.rare || !all || (m.target >= 0 && x.t[m.target])) return false;
                State y = x;
                y.rare = 1;
                if (m.target >= 0) { y.t[m.target] = m.value; craft(y, 3 + m.target); }
                else { y.junk[m.junk]++; craft(y, 1 + m.junk); }
                if (count(y, m.target >= 0 ? sides[m.target] : m.junk) > room(y, m.target >= 0 ? sides[m.target] : m.junk)) return false;
                put(out, y, 1);
                break;
            }
            case Kind::Annul:
                if (!loose || (wise && x.rare && all < 2) || (!x.rare && side >= 0)) return false;
                remove(x, side, out);
                break;
            case Kind::AnnulDesecrated: {
                if (!x.desecrated || (wise && all < 2)) return false;
                State y = x;
                if (x.desecrated >= 3) { y.t[x.desecrated - 3] = 0; uncraft(y, x.desecrated); }
                else {
                    int s = x.desecrated - 1;
                    y.junk[s]--;
                    tidy(y, s);
                }
                y.desecrated = 0;
                put(out, y, 1);
                break;
            }
            case Kind::Chaos:
                if (!x.rare || (wise && all < 2) || !loose) return false;
                remove(x, side, tmp);
                for (auto& o : tmp) add(o.s, pools[m.pool], -1, o.p, out);
                break;
            case Kind::Exalt:
                if (!x.rare || (m.quality && !(x.runes & MORE_QUALITY)) || all >= full || (side >= 0 && (!open[side] || (wise && !open[1 - side])))) return false;
                add(x, pools[m.pool], side, 1, out);
                break;
            case Kind::ExaltTwo:
                if (!x.rare || all > full - 2 || (side >= 0 && (c[side] > room(x, side) - 2 || (wise && !open[1 - side])))) return false;
                add(x, pools[m.pool], side, 1, tmp);
                for (auto& o : tmp) add(o.s, pools[m.pool], side, o.p, out);
                break;
            case Kind::Bone:
                if (!x.rare || x.desecrated || all >= full || (side >= 0 && (!open[side] || (wise && !open[1 - side])))) return false;
                for (int s : {0, 1}) if (open[s] && (side < 0 || side == s)) reveal(x, s, pools[m.pool], m.echo, m.lich, side < 0 && open[0] && open[1] ? .5 : 1, out);
                break;
            case Kind::BoneReplace:
                if (!x.rare || x.desecrated || all < full || !loose) return false;
                remove(x, side, tmp);
                for (auto& o : tmp) reveal(o.s, count(o.s, 0) < room(x, 0) ? 0 : 1, pools[m.pool], m.echo, m.lich, o.p, out);
                break;
            case Kind::AbyssBone:
                if (!x.rare || !canCraft(x) || !loose || (x.desecrated && !q.untested)) return false;
                remove(x, side, tmp);
                for (auto& o : tmp) if (o.s.desecrated) return false;
                for (auto& o : tmp) {
                    bool a = count(o.s, 0) < room(x, 0), b = count(o.s, 1) < room(x, 1);
                    if (a) reveal(o.s, 0, pools[m.pool], m.echo, m.lich, o.p * (b ? .5 : 1), out);
                    if (b) reveal(o.s, 1, pools[m.pool], m.echo, m.lich, o.p * (a ? .5 : 1), out);
                }
                break;
            case Kind::Swap: {
                if (!x.rare || !canCraft(x) || !loose || (m.quality && x.fractured)) return false;
                // Its place would be gone for good, and the wanted modifiers need them all: that ruins the item
                if (m.quality && m.target < 0 && wanted[0] >= most(0)) return !wise;
                int s = m.target >= 0 ? sides[m.target] : m.junk;
                if (m.target >= 0 && x.t[m.target]) return false;
                remove(x, side, tmp);
                for (auto& o : tmp) {
                    if (count(o.s, s) >= room(x, s)) return false;
                    State y = o.s;
                    if (m.target >= 0) { y.t[m.target] = m.value; craft(y, 3 + m.target); }
                    else { y.junk[s]++; craft(y, 1 + s); }
                    if (m.quality) { y.fractured = uint8_t(m.target >= 0 ? 3 + m.target : 1 + s); y.runes |= MORE_QUALITY; }
                    put(out, y, o.p);
                }
                break;
            }
            case Kind::Fracture: {
                int can = all - (x.desecrated > 0);
                if (!x.rare || x.fractured || can < 4) return false;
                for (int i = 0; i < n; i++) if (x.t[i] == 1 && x.desecrated != 3 + i) { State y = x; y.fractured = uint8_t(3 + i); put(out, y, 1. / can); }
                if (out.empty() && wise) return false;
                for (int s : {0, 1}) if (wanted[s] < most(s)) {
                    int j = x.junk[s] - (x.desecrated == 1 + s);
                    if (j > 0) { State y = x; y.fractured = uint8_t(1 + s); put(out, y, (double)j / can); }
                }
                if (!wise) return true;  // also when it can only ruin the item
                break;
            }
            case Kind::Forge: {
                if (!x.rare || x.fractured || !x.junk[side]) return false;
                State z = drop(x, side);
                add(z, pools[m.pool], side, 1, tmp);
                bool hit = false;
                for (auto& o : tmp) {
                    State y = o.s;
                    if (y.junk[side] > z.junk[side]) { if (wanted[side] >= most(side)) continue; y.fractured = uint8_t(1 + side); }
                    else {
                        int g = 0;
                        while (y.t[g] == z.t[g]) g++;
                        if (y.t[g] != 1) continue;
                        y.fractured = uint8_t(3 + g);
                        hit = true;
                    }
                    put(out, y, o.p);
                }
                if (!hit && wise) return false;
                break;
            }
            case Kind::Alchemy:
                if (x.rare) return false;
                out = alchemy;
                for (auto& o : out) o.s.runes = x.runes & ~MORE_QUALITY;
                break;
            case Kind::Socket: {
                if (!x.rare || (x.runes & m.target)) return false;
                State y = x;
                y.runes |= uint8_t(m.target);
                put(out, y, 1);
                break;
            }
        }
        if (wise && q.careful && (risk(x, out).loses > 1e-9 || risk(x, out).takes > 1e-9)) return false;
        return !out.empty();
    }

    // What can go wrong: the chance to lose a wanted modifier or the whole item, and to lose a place for good to an unwanted one
    struct Risk { double loses = 0, takes = 0; int side = 0; };
    Risk risk(const State& x, const Dist& out) const {
        Risk r;
        double sum = 0;
        for (auto& o : out) {
            sum += o.p;
            for (int i = 0; i < n; i++) if (x.t[i] == 1 && o.s.t[i] != 1) { r.loses += o.p; break; }
            if (!x.fractured && (o.s.fractured == 1 || o.s.fractured == 2)) { r.takes += o.p; r.side = o.s.fractured - 1; }
        }
        if (sum < 1 - 1e-6) r.loses += 1 - sum;
        return r;
    }

    #include "steps.h"

private:
    void move(Move m, std::vector<std::pair<std::string, double>> materials, double clicks = 1) {
        for (auto& [name, uses] : materials) {
            double p = price(name);
            if (p < 0) return;  // nobody sells it
            m.cost += p * uses;
        }
        m.effort = clicks * q.effort;
        m.materials = std::move(materials);
        moves.push_back(std::move(m));
    }

    void makeMoves() {
        static const char* GRADE[3] = {"", "Greater ", "Perfect "};
        static const int BLUE[3] = {0, 44, 70}, RARE[3] = {0, 35, 50};
        static const char* SIDE[2] = {"Sinistral", "Dextral"};
        auto omen = [&](const std::string& what, int side) { return std::string("Omen of ") + SIDE[side] + " " + what; };
        State empty;
        for (int g = 0; g < 3; g++) {
            Start s{std::string(GRADE[g]) + "Orb of Transmutation", 0, {}, Kind::Augment, pool(BLUE[g])};
            s.cost = price(s.name);
            add(empty, pools[s.pool], -1, 1, s.d);
            if (s.cost >= 0 && !s.d.empty()) starts.push_back(std::move(s));
            move({.kind = Kind::Augment, .pool = pool(BLUE[g])}, {{std::string(GRADE[g]) + "Orb of Augmentation", 1}});
        }
        move({.kind = Kind::Annul}, {{"Orb of Annulment", 1}});
        if (!cap) return;
        for (int k : {0, 1}) if (q.runes >> k & 1) move({.kind = Kind::Socket, .target = 1 << k}, {{RUNES[k], 1}});
        if (double p = price("Orb of Alchemy"); p >= 0) {
            Start s{"Orb of Alchemy", p, {}, Kind::Regal, pool(0)};
            State x;
            x.rare = 1;
            Dist now{{x, 1}}, next;
            for (int i = 0; i < 4; i++) { next.clear(); for (auto& o : now) add(o.s, pools[s.pool], -1, o.p, next); now.swap(next); }
            s.d = alchemy = now;
            starts.push_back(std::move(s));
            move({.kind = Kind::Alchemy}, {{"Orb of Alchemy", 1}});  // on a blue item it rolls everything again
        }
        // Essences that give a wanted modifier, and the cheapest that gives an unwanted one on each side
        for (int g = 0; g < n; g++) for (bool swap : {false, true}) {
            const Essence* best = nullptr;
            for (auto& e : q.item.essences) if (e.swap == swap && e.mod == q.targets[g].mod && e.tier <= q.targets[g].tier && price(e.name) >= 0 && (!best || price(e.name) < price(best->name))) best = &e;
            if (!best) continue;
            bool quality = gives(*best);
            if (!swap) move({.kind = Kind::UpgradeEssence, .target = g}, {{best->name, 1}});
            else {
                move({.kind = Kind::Swap, .target = g, .quality = quality}, {{best->name, 1}});
                for (int s : {0, 1}) move({.kind = Kind::Swap, .side = s, .target = g, .quality = quality}, {{best->name, 1}, {omen("Crystallisation", s), 1}});
            }
        }
        for (int side : {0, 1}) {
            const Essence* best = nullptr;
            for (auto& e : q.item.essences) {
                auto& m = q.item.mods[e.mod];
                bool clash = false;
                for (auto& t : q.targets) clash |= q.item.mods[t.mod].family == m.family;
                if (e.swap && !gives(e) && m.side == side && !clash && price(e.name) >= 0 && (!best || price(e.name) < price(best->name))) best = &e;
            }
            if (!best) continue;
            move({.kind = Kind::Swap, .junk = side}, {{best->name, 1}});
            for (int s : {0, 1}) move({.kind = Kind::Swap, .side = s, .junk = side}, {{best->name, 1}, {omen("Crystallisation", s), 1}});
        }
        move({.kind = Kind::AnnulDesecrated}, {{"Orb of Annulment", 1}, {"Omen of Light", 1}});
        for (int s : {0, 1}) move({.kind = Kind::Annul, .side = s}, {{"Orb of Annulment", 1}, {omen("Annulment", s), 1}});
        // Catalysts that help at least one wanted modifier. An item that can have more than 20% quality can use more of them
        std::vector<std::pair<std::string, std::string>> tags;
        for (auto& c : q.item.catalysts) for (auto& t : q.targets) {
            auto& m = q.item.mods[t.mod];
            if (!m.desecrated && !m.only && std::count(m.tags.begin(), m.tags.end(), c.first)) { tags.push_back(c); break; }
        }
        std::vector<std::pair<int, bool>> qualities{{0, false}};
        if (!tags.empty()) {
            if (q.more) qualities.push_back({q.more, false});
            for (auto& e : q.item.essences) if (gives(e) && price(e.name) >= 0) {
                qualities.push_back({q.more + 20, true});
                if (std::any_of(q.targets.begin(), q.targets.end(), [&](auto& t) { return t.mod == e.mod; })) continue;
                if (!q.breach) continue;
                move({.kind = Kind::Swap, .junk = 0, .quality = true}, {{e.name, 1}});
                for (int s : {0, 1}) move({.kind = Kind::Swap, .side = s, .junk = 0, .quality = true}, {{e.name, 1}, {omen("Crystallisation", s), 1}});
            }
        }
        for (int g = 0; g < 3; g++) {
            std::string grade = GRADE[g], chaos = grade + "Chaos Orb", exalt = grade + "Exalted Orb";
            move({.kind = Kind::Regal, .pool = pool(RARE[g])}, {{grade + "Regal Orb", 1}});
            move({.kind = Kind::Chaos, .pool = pool(RARE[g])}, {{chaos, 1}});
            for (int s : {0, 1}) move({.kind = Kind::Chaos, .pool = pool(RARE[g]), .side = s}, {{chaos, 1}, {omen("Erasure", s), 1}});
            move({.kind = Kind::Exalt, .pool = pool(RARE[g])}, {{exalt, 1}});
            move({.kind = Kind::ExaltTwo, .pool = pool(RARE[g])}, {{exalt, 1}, {"Omen of Greater Exaltation", 1}});
            for (int s : {0, 1}) {
                move({.kind = Kind::Exalt, .pool = pool(RARE[g]), .side = s}, {{exalt, 1}, {omen("Exaltation", s), 1}});
                move({.kind = Kind::ExaltTwo, .pool = pool(RARE[g]), .side = s}, {{exalt, 1}, {omen("Exaltation", s), 1}, {"Omen of Greater Exaltation", 1}});
            }
            for (auto& [tag, name] : tags) for (auto [extra, quality] : qualities) for (int s : {-1, 0, 1}) {
                std::vector<std::pair<std::string, double>> use{{exalt, 1}, {"Omen of Catalysing Exaltation", 1}, {name, q.usesAt(extra)}};
                if (s >= 0) use.insert(use.begin() + 1, {omen("Exaltation", s), 1});
                move({.kind = Kind::Exalt, .pool = pool(RARE[g], tag, extra), .side = s, .quality = quality}, use, 9);
            }
        }
        // Bones
        bool rareDesecrated = false;
        for (int i = 0; i < n; i++) rareDesecrated |= isDesecrated[i];
        static const char* OMEN[3] = {"Omen of the Liege", "Omen of the Blackblooded", "Omen of the Sovereign"};
        struct Bone { const char* grade; int floor; };
        for (Bone b : {Bone{"Gnawed ", 0}, Bone{"Preserved ", 0}, Bone{"Ancient ", 40}}) {
            std::string bone = b.grade + q.item.bone;
            if (q.item.bone.empty() || (b.grade[0] == 'G' && q.level > 64)) continue;
            int p = pool(b.floor);
            for (int echo : {0, 1}) {
                std::vector<std::pair<std::string, double>> use{{bone, 1}};
                if (echo) use.push_back({"Omen of Abyssal Echoes", 1});
                move({.kind = Kind::Bone, .pool = p, .echo = echo}, use, 5);
                move({.kind = Kind::BoneReplace, .pool = p, .echo = echo}, use, 5);
                if (b.grade[0] == 'A') continue;
                int low = pool(int(.4 * q.level + .5));
                use.insert(use.begin(), {"Essence of the Abyss", 1});
                move({.kind = Kind::AbyssBone, .pool = low, .echo = echo}, use, 5);
                for (int s : {0, 1}) { auto more = use; more.insert(more.begin() + 1, {omen("Crystallisation", s), 1}); move({.kind = Kind::AbyssBone, .pool = low, .side = s, .echo = echo}, more, 5); }
            }
            for (int s : {0, 1}) {
                std::vector<std::pair<std::string, double>> use{{bone, 1}, {omen("Necromancy", s), 1}};
                move({.kind = Kind::Bone, .pool = p, .side = s}, use, 5);
                move({.kind = Kind::BoneReplace, .pool = p, .side = s}, use, 5);
            }
            if (q.item.liches && rareDesecrated) for (int l = 0; l < 3; l++) {
                bool use = false;
                for (int i = 0; i < n; i++) use |= isDesecrated[i] && lichOf[i] == l;
                if (!use) continue;
                move({.kind = Kind::Bone, .pool = p, .lich = l}, {{bone, 1}, {OMEN[l], 1}}, 5);
                move({.kind = Kind::BoneReplace, .pool = p, .lich = l}, {{bone, 1}, {OMEN[l], 1}}, 5);
            }
        }
        move({.kind = Kind::Fracture}, {{"Fracturing Orb", 1}});
        for (int g = 0; g < 3; g++) {
            if (q.item.forge[g].empty() || (!g && q.level > 64 && q.item.kind != "jewel")) continue;
            for (int s : {0, 1}) move({.kind = Kind::Forge, .pool = pool(RARE[g]), .side = s}, {{q.item.forge[g], 1}});
        }
    }
};
