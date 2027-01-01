// The rules of crafting: what an item can be, and what every material does to it.
#pragma once
#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
#include <cstring>
#include <map>
#include <string>
#include <vector>

#include "json.h"

constexpr int MAX_TARGETS = 7;  // three prefixes, and four suffixes with Serle's Triumph

struct Tier { int level; std::string text; double weight; std::string source; };
struct Mod {
    int side = 0;  // 0 prefix, 1 suffix
    std::string family, lich;
    std::vector<std::string> tags;
    std::vector<Tier> tiers;  // best first
    bool desecrated = false, only = false;  // only: no orb gives it, just an essence or alloy
    bool other = false;  // desecrated, and only an Altered Collarbone reveals it
    std::string rune;  // only rolls with this rune in the item
    std::vector<std::string> blood;  // the vials that can give it
    std::string made;  // only comes of other modifiers, through this rune
    std::string kin, element;  // what can turn into each other differs in the element alone
    std::vector<int> steps;  // how good each tier is, to compare tiers of two elements
    bool crafted() const { return only && blood.empty() && made.empty(); }
};
// emotion: a liquid emotion for jewels, which no omen goes with. either: it gives this or the next one
struct Essence { std::string name; bool swap; int mod, tier; bool emotion = false, either = false; };
struct Enchant { std::string text, group, upgraded; };
struct Item {
    std::string id, name, kind, bone;
    int cap = 3;  // prefixes, and suffixes, on a rare. 0: can't be rare
    bool liches = false;
    std::array<std::string, 3> forge;
    std::vector<Mod> mods;
    std::vector<Essence> essences;
    std::vector<std::pair<std::string, std::string>> catalysts;  // tag, name
    std::vector<std::string> more;  // the runes that let it roll more modifiers, up to two
    std::string upgrade;  // raises a modifier's tier, up to item level 35
    std::vector<Enchant> enchants;  // what corruption can add
    std::string sacrifice;  // the orb that upgrades one
    int sockets = 0;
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
    bool blue = false;  // keep an item blue, and never give it up, until as many wanted modifiers are on as fit there, two at most
    bool careful = false;  // plan only steps that can't lose a wanted modifier, or a place for one
    int limits[2] = {};  // more or fewer prefixes and suffixes, from the base
    int runes = 0;  // the ones the plan may socket: FOURTH_SUFFIX, SECOND_CRAFTED, ROLLS, TURNED
    int grown = 0;  // and the places an item can grow without a rune: FOURTH_SUFFIX, FOURTH_PREFIX
    int sockets = 0;  // how many of them fit
    // What comes after the last modifier
    int enchant = -1;  // a corruption enchantment
    bool upgraded = false, siphon = false;
    bool rot = false;  // may plan with Omen of Putrefaction, which corrupts the item
    int turn = -1;  // the element a rune of Aldur turns every other one into
    bool corrupt() const { return enchant >= 0 || siphon; }
    bool kin = true;  // may use a modifier of another element and turn it. Makes big crafts bigger
    std::map<std::string, std::string> turns[2];  // element: the flux, and the rune
    std::map<std::string, double> prices;
};

constexpr int FOURTH_SUFFIX = 1, SECOND_CRAFTED = 2;
constexpr int MORE_QUALITY = 4;  // kept with the runes: the fractured "+20% to Maximum Quality" of Essence of the Breach
constexpr int ROLLS = 8, TURNED = 32, FOURTH_PREFIX = 64;  // ROLLS << k: Item::more[k]. FOURTH_PREFIX only comes of a liquid emotion
constexpr const char* RUNES[2] = {"Serle's Triumph", "Astrid's Creativity"};
constexpr const char* ALWAYS = "Atziri's Soul Core of Inoculation";
constexpr const char* LOCK = "Hinekora's Lock";
constexpr const char* ELEMENTS[4] = {"fire", "cold", "lightning", "chaos"};
// A wanted modifier's place, State::t. LIKE: one of another element that can be turned into it. NEARLY: one tier too low
constexpr uint8_t GOOD = 1, LOW = 2, LIKE = 3, NEARLY = 4;
// State::end, for a corrupted item: nothing more, with the enchantment before it's upgraded, and finished
constexpr uint8_t CORRUPTED = 1, ENCHANTED = 2, FINISHED = 3;

// An item as the solver sees it. Marks (fractured, desecrated, crafted) are 0 for none,
// 1 or 2 for an unwanted prefix or suffix, and 3 + i for target i.
struct State {
    uint8_t rare = 0, t[MAX_TARGETS] = {}, junk[2] = {}, fractured = 0, desecrated = 0, crafted = 0, second = 0, runes = 0, end = 0, white = 0;  // second: another crafted one, never above the first. white: no modifiers yet, but a rune can be in
    bool operator==(const State&) const = default;
};

struct Outcome { State s; double p; };
using Dist = std::vector<Outcome>;  // what's missing to 1 is a ruined item

inline void put(Dist& d, const State& s, double p) {
    if (p <= 0) return;
    for (auto& o : d) if (o.s == s) { o.p += p; return; }
    d.push_back({s, p});
}

enum class Kind : uint8_t { Augment, Regal, UpgradeEssence, Annul, AnnulDesecrated, Chaos, Exalt, ExaltTwo, Bone, BoneReplace, AbyssBone, Swap, Fracture, Forge, Alchemy, Socket,
                            Flux, Turn, Upgrade, Blood, Vaal, Architect, Sacrifice, Siphon, Putrefy, Transmute };

struct Move {
    Kind kind;
    int pool = 0, second = 0;  // index into Model::pools
    int side = -1;  // the side an omen picks
    int echo = 0, lich = -1, target = -1, junk = -1;
    bool quality = false;  // gives MORE_QUALITY, or needs it
    uint8_t value = 1;  // 2: an essence gives the wanted modifier, but too low
    bool untested = false;
    bool other = false;  // a bone that reveals otherworldly modifiers
    bool sure = false;  // a Vaal Orb that always changes something
    bool lock = false, look = false;  // lock: seen beforehand with Hinekora's Lock, and only used when it helps. look: what it shows
    int also = -2;  // the suffix a liquid emotion can give instead: a wanted one, or -1 for any. -2: none
    uint8_t alsoValue = 1;
    int tier = 0, alsoTier = 0;  // the ones it gives
    int grants = 0;  // the bit that comes with a fractured modifier
    double cost = 0, effort = 0;
    std::vector<std::pair<std::string, double>> materials;
};

// The modifiers an orb can roll, split into the wanted ones and the rest.
struct Pool {
    int floor; std::string tag;
    int extra = 0;  // quality above 20%
    int runes = 0;  // which of Item::more are in
    int with[4] = {};  // the same pool with other runes
    double good[MAX_TARGETS] = {}, low[MAX_TARGETS] = {}, near[MAX_TARGETS] = {}, like[MAX_TARGETS] = {};
    std::vector<double> junk[2];  // one weight per family
    double total[2] = {}, after[2][8] = {};  // all junk, and what's left of it on average when the item has some already
    double left(int side, int there) const { return after[side][std::min(there, 7)]; }
    void finish() {
        for (int s : {0, 1}) {
            std::vector<double> there(junk[s].size(), 1);  // the chance that each kind can still come
            for (double& a : after[s]) {
                a = 0;
                for (size_t f = 0; f < there.size(); f++) a += there[f] * junk[s][f];
                if (a > 0) for (size_t f = 0; f < there.size(); f++) there[f] = std::max(0., there[f] * (1 - junk[s][f] / a));
                a = std::max(a, total[s] * .01);
            }
        }
    }
};

struct Model {
    Request q;
    int stay = 0;  // how many wanted modifiers an item needs before it may turn rare
    int n = 0, sides[MAX_TARGETS] = {}, cap = 3, caps[2] = {3, 3}, blue[2] = {1, 1};
    int wanted[2] = {};
    std::vector<Pool> pools;
    std::vector<Move> moves;
    struct Start { std::string name; double cost; Dist d; Kind kind; int pool, rune = 0; };
    std::vector<Start> starts;
    Dist alchemy[4];
    // Modifiers of another element that stand for a wanted one. One element stands for one wanted modifier, the first it can
    std::vector<int> family, likeFor;  // per modifier, the wanted one it is a kind of or stands for
    int kinds[MAX_TARGETS] = {}, element[MAX_TARGETS] = {}, need[MAX_TARGETS] = {};
    bool twin[MAX_TARGETS] = {}, flux[MAX_TARGETS] = {}, near[MAX_TARGETS] = {};  // twin: it's of the same family, so an item has only one of them
    std::vector<std::vector<int>> vials;  // the modifiers each vial can give
    std::vector<std::string> vialNames;
    std::map<std::pair<int, int>, double> rotten;  // pool and runes: the chance that Omen of Putrefaction gives it all
    int others[2] = {};
    bool isOther[MAX_TARGETS] = {};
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
            isOther[i] = m.other;
        }
        findKin();
        findFluxed();
        for (size_t i = 0; i < q.item.mods.size(); i++) for (auto& name : q.item.mods[i].blood) {
            size_t at = std::find(vialNames.begin(), vialNames.end(), name) - vialNames.begin();
            if (at == vialNames.size()) { vialNames.push_back(name); vials.emplace_back(); }
            vials[at].push_back((int)i);
        }
        for (auto& m : q.item.mods) if (m.desecrated && m.tiers[0].level <= q.level) {
            if (m.other) { others[m.side]++; continue; }
            desecrated[m.side]++;
            if (int l = lichIndex(m.lich); l >= 0) byLich[m.side][l]++;
        }
        makeMoves();
    }

    bool gives(const Essence& e) const { return q.item.mods[e.mod].family == "LocalMaximumQuality"; }
    // The bit that comes with an essence or emotion that fractures what it gives
    int grants(const Essence& e) const { return grants(q.item.mods[e.mod]); }
    static int grants(const Mod& m) {
        if (m.family == "LocalMaximumQuality") return MORE_QUALITY;
        auto& text = m.tiers[0].text;
        return text == "+1 Suffix Modifier allowed" ? FOURTH_SUFFIX : text == "+1 Prefix Modifier allowed" ? FOURTH_PREFIX : 0;
    }
    // What an essence does for the wanted modifiers: target -1 for nothing
    struct Gift { int side, target; uint8_t value; };
    Gift gift(const Essence& e) const {
        auto& m = q.item.mods[e.mod];
        int g = family[e.mod], like = likeFor[e.mod];
        if (like >= 0 && !m.desecrated && m.steps[e.tier] >= need[like]) return {m.side, like, LIKE};
        if (g < 0 || (isDesecrated[g] && q.targets[g].mod != e.mod)) return {m.side, -1, GOOD};
        bool same = q.targets[g].mod == e.mod;
        return {m.side, g, same && e.tier <= q.targets[g].tier ? GOOD : same && near[g] && e.tier == q.targets[g].tier + 1 ? NEARLY : LOW};
    }
    // The moves of one essence or emotion, without omens. at: its place in the list
    Move giving(size_t at) const {
        auto& e = q.item.essences[at];
        Gift a = gift(e);
        Move m{.kind = e.swap ? Kind::Swap : Kind::UpgradeEssence, .target = a.target, .junk = a.side, .value = a.value, .tier = e.tier, .grants = grants(e)};
        if (e.either) { Gift b = gift(q.item.essences[at + 1]); m.also = b.target; m.alsoValue = b.value; m.alsoTier = q.item.essences[at + 1].tier; }
        return m;
    }
    static bool isResistance(const std::string& kin) { return kin.size() > 10 && kin.compare(kin.size() - 10, 10, "resistance") == 0 && kin[0] == '+'; }
    static int elementIndex(const std::string& name) { for (int i = 0; i < 4; i++) if (name == ELEMENTS[i]) return i; return -1; }
    // Chaos can't be turned into anything, and Breath of Aldur and the like take the two others
    static bool turnsInto(int from, int to) { return from >= 0 && from < 3 && to >= 0 && from != to; }
    void findKin() {
        auto& mods = q.item.mods;
        family.assign(mods.size(), -1);
        likeFor.assign(mods.size(), -1);
        for (size_t i = 0; i < mods.size(); i++) for (int g = 0; g < n; g++) {
            auto& t = mods[q.targets[g].mod];
            if (q.targets[g].mod == (int)i || (!mods[i].desecrated && t.side == mods[i].side && t.family == mods[i].family)) family[i] = g;
        }
        for (int g = 0; g < n; g++) {
            auto& [mod, tier] = q.targets[g];
            auto& t = mods[mod];
            near[g] = q.kin && q.level <= 35 && !q.item.upgrade.empty() && price(q.item.upgrade) >= 0 && !t.desecrated && !t.only && tier + 1 < (int)t.tiers.size();
            element[g] = elementIndex(t.element);
            if (t.kin.empty() || t.desecrated) continue;
            need[g] = t.steps[tier];
            flux[g] = isResistance(t.kin);
            auto by = q.turns[!flux[g]].find(t.element);
            bool can = (q.kin || !t.made.empty()) && by != q.turns[!flux[g]].end() && price(by->second) >= 0 && (flux[g] || (q.turn < 0 && (q.runes & TURNED)));
            for (size_t i = 0; i < mods.size() && can; i++) {
                auto& m = mods[i];
                if (m.kin != t.kin || m.side != t.side || !m.rune.empty() || m.desecrated || m.only || likeFor[i] >= 0 || !turnsInto(elementIndex(m.element), element[g])) continue;
                if (family[i] >= 0 && family[i] != g) continue;
                if (!std::any_of(m.tiers.begin(), m.tiers.end(), [&](auto& k) { return k.weight > 0 && k.level <= q.level; })) continue;
                likeFor[i] = g;
                kinds[g]++;
                twin[g] |= family[i] == g;
            }
        }
    }
    double fluxed[2][MAX_TARGETS] = {};  // how many of the unwanted modifiers on that side are resistances it could turn, on average: too low ones, and good ones
    double better[MAX_TARGETS][MAX_TARGETS] = {};  // the chance that one wanted modifier is good enough to stand for another
    void findFluxed() {
        for (int i = 0; i < n; i++) for (int g = 0; g < n; g++) if (flux[i] && flux[g]) {
            auto& m = q.item.mods[q.targets[i].mod];
            double all = 0, fine = 0;
            for (int t : rollable(m, 0)) if (t <= q.targets[i].tier) { all += m.tiers[t].weight; if (m.steps[t] >= need[g]) fine += m.tiers[t].weight; }
            better[i][g] = need[i] >= need[g] ? 1 : all > 0 ? fine / all : 0;
        }
        for (int g = 0; g < n; g++) if (flux[g] && kinds[g]) {
            double all = 0, one[2] = {};
            for (size_t i = 0; i < q.item.mods.size(); i++) if (auto& m = q.item.mods[i]; m.side == sides[g] && family[i] < 0 && rolls(m, 0)) for (int t : rollable(m, 0)) {
                all += m.tiers[t].weight;
                if (isResistance(m.kin) && turnsInto(elementIndex(m.element), element[g])) one[m.steps[t] >= need[g]] += m.tiers[t].weight;
            }
            if (all > 0) for (int k : {0, 1}) fluxed[k][g] = one[k] * (kinds[g] - 1) / kinds[g] / all;
        }
    }
    int values(int g) const { return near[g] ? 5 : kinds[g] ? 4 : 3; }  // how many State::t can have
    static int lichIndex(const std::string& name) {
        for (int i = 0; i < 3; i++) if (name == LICH[i]) return i;
        return -1;
    }
    double price(const std::string& name) const { auto at = q.prices.find(name); return at == q.prices.end() ? -1 : at->second; }

    int pool(int floor, const std::string& tag = "", int extra = 0) {
        for (size_t i = 0; i < pools.size(); i++) if (pools[i].floor == floor && pools[i].tag == tag && pools[i].extra == extra && !pools[i].runes) return (int)i;
        int with[4], can = q.runes / ROLLS & 3;
        for (int k = 0; k < 4; k++) with[k] = k & ~can ? with[k & can] : makePool(floor, tag, extra, k);
        for (int k = 0; k < 4; k++) std::copy(with, with + 4, pools[with[k]].with);
        return with[0];
    }
    const Pool& with(int pool, const State& x) const { return pools[pools[pool].with[x.runes / ROLLS & 3]]; }
    bool rolls(const Mod& m, int runes) const {
        if (m.desecrated || m.only) return false;
        for (size_t k = 0; k < q.item.more.size(); k++) if (m.rune == q.item.more[k]) return runes >> k & 1;
        return m.rune.empty();
    }
    int makePool(int floor, const std::string& tag, int extra, int runes) {
        Pool p{floor, tag, extra, runes};
        std::map<std::pair<int, std::string>, double> junk;
        for (size_t i = 0; i < q.item.mods.size(); i++) {
            auto& m = q.item.mods[i];
            if (!rolls(m, runes)) continue;
            double boost = !tag.empty() && std::count(m.tags.begin(), m.tags.end(), tag) ? q.boostAt(extra) : 1;
            int target = family[i], like = likeFor[i];
            for (int t : rollable(m, floor)) {
                double w = m.tiers[t].weight * boost;
                if (like >= 0 && m.steps[t] >= need[like]) p.like[like] += w;
                else if (target >= 0 && near[target] && q.targets[target].mod == (int)i && t == q.targets[target].tier + 1) p.near[target] += w;
                else if (target < 0) junk[{m.side, m.family}] += w;
                else if (q.targets[target].mod == (int)i && t <= q.targets[target].tier) p.good[target] += w;
                else p.low[target] += w;
            }
        }
        for (auto& [key, w] : junk) { p.junk[key.first].push_back(w); p.total[key.first] += w; }
        p.finish();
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
    int room(const State& s, int side) const { return (s.rare ? caps : blue)[side] + (s.runes & (side ? FOURTH_SUFFIX : FOURTH_PREFIX) ? 1 : 0); }
    int most(int side) const { return std::max(caps[side], blue[side]) + ((q.runes | q.grown) & (side ? FOURTH_SUFFIX : FOURTH_PREFIX) ? 1 : 0); }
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
    // One modifier on a real item. mod -1: one the planner doesn't know
    struct Has { int mod, tier, side, family; bool desecrated = false, crafted = false, fractured = false; };
    // Which modifier has which wanted one's place: the best there is for each. Everything else is unwanted
    void place(State& s, const std::vector<Has>& has) const {
        static constexpr int ORDER[5] = {0, 4, 1, 3, 2};
        int best[MAX_TARGETS];
        uint8_t value[MAX_TARGETS] = {};
        std::fill(best, best + MAX_TARGETS, -1);
        for (size_t i = 0; i < has.size(); i++) if (auto& h = has[i]; h.mod >= 0) {
            auto& mod = q.item.mods[h.mod];
            int g = family[h.mod];
            uint8_t v = LOW;
            if (g >= 0 && q.targets[g].mod == h.mod) v = h.tier <= q.targets[g].tier ? GOOD : near[g] && h.tier == q.targets[g].tier + 1 ? NEARLY : LOW;
            else if (int like = likeFor[h.mod]; like >= 0 && mod.steps[h.tier] >= need[like]) { g = like; v = LIKE; }
            if (g >= 0 && ORDER[v] > ORDER[value[g]]) { best[g] = (int)i; value[g] = v; }
        }
        for (size_t i = 0; i < has.size(); i++) {
            auto& h = has[i];
            int g = int(std::find(best, best + n, (int)i) - best), mark = g < n ? 3 + g : 1 + h.side;
            if (g < n) s.t[g] = value[g]; else s.junk[h.side]++;
            if (h.fractured) s.fractured = (uint8_t)mark;
            if (h.desecrated) s.desecrated = (uint8_t)mark;
            if (h.crafted) craft(s, mark);
        }
    }
    bool whole(const State& s) const { for (int i = 0; i < n; i++) if (s.t[i] != GOOD) return false; return true; }
    bool done(const State& s) const { return whole(s) && (q.turn < 0 || (s.runes & TURNED)) && (!q.corrupt() || s.end == FINISHED); }
    // A modifier that had a wanted one's place turns into any unwanted one
    void demote(State& s, int i) const {
        int mark = 3 + i, to = 1 + sides[i];
        s.t[i] = 0;
        s.junk[sides[i]]++;
        if (s.fractured == mark) s.fractured = uint8_t(to);
        if (s.desecrated == mark) s.desecrated = uint8_t(to);
        for (int k = crafts(s, mark); k--;) { uncraft(s, mark); craft(s, to); }
    }
    bool free(const State& s) const { return std::popcount(unsigned(s.runes & q.runes)) < q.sockets; }

    void add(const State& x, const Pool& p, int only, double scale, Dist& out) const {
        struct Way { int i; uint8_t t; bool moves; double w; };  // moves: what was in the place is now just another one
        Way ways[MAX_TARGETS * 4];
        int count_ = 0;
        double junk[2] = {}, total = 0;
        for (int side : {0, 1}) {
            if ((only >= 0 && side != only) || count(x, side) >= room(x, side)) continue;
            double more = 0;
            for (int i = 0; i < n; i++) if (sides[i] == side) {
                uint8_t t = x.t[i];
                auto way = [&](uint8_t to, bool moves, double w) { if (w > 0) { ways[count_++] = {i, to, moves, w}; total += w; } };
                if (!t) { way(GOOD, false, p.good[i]); way(LOW, false, p.low[i]); way(NEARLY, false, p.near[i]); way(LIKE, false, p.like[i]); }
                else if (twin[i]) continue;
                else if (t == LIKE) { way(GOOD, true, p.good[i]); more += p.low[i] + p.near[i] + p.like[i] * (kinds[i] - 1) / kinds[i]; }
                else if (t == GOOD) more += p.like[i];
                else way(LIKE, true, p.like[i]);
            }
            junk[side] = (p.total[side] > 0 ? p.left(side, x.junk[side]) : 0) + more;
            total += junk[side];
        }
        if (total <= 0) return;
        for (int k = 0; k < count_; k++) {
            State y = x;
            if (ways[k].moves) demote(y, ways[k].i);
            y.t[ways[k].i] = ways[k].t;
            put(out, y, scale * ways[k].w / total);
        }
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
            // What came with a quality or place of its own is fractured and crafted at once
            bool both = (x.runes & (MORE_QUALITY | q.grown)) && x.fractured == 1 + side;
            if (int k = std::min(left, crafts(x, 1 + side) - both); k > 0) { State z = y; uncraft(z, 1 + side); e[m++] = {z, (double)k}; left -= k; }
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

    // Reveal three choices, and take the hardest wanted one among them, or else one that can be turned into a wanted one.
    void reveal(const State& x, int side, const Pool& p, int echo, int lich, double scale, Dist& out, bool other = false) const {
        struct Pick { int i; uint8_t value; double w, chance; };
        Pick order[MAX_TARGETS * 2 + 8];  // the compiler thinks sort goes further
        int m = 0, free_ = 0, open[MAX_TARGETS];
        double lowest = 0;
        double factor = p.total[side] > 0 ? p.left(side, x.junk[side]) / p.total[side] : 0, total = p.total[side] * factor;
        for (int i = 0; i < n; i++) if (sides[i] == side) {
            total += p.like[i] * (x.t[i] == LIKE ? (kinds[i] - 1.) / kinds[i] : 1);
            if (x.t[i] && (x.t[i] != LIKE || twin[i])) continue;
            open[free_++] = i;
            total += p.good[i] + p.low[i] + p.near[i];
        }
        int all = desecrated[side] + (other ? others[side] : 0), from = lich >= 0 && byLich[side][lich] ? byLich[side][lich] : all;
        auto shown = [&](int i) { return isDesecrated[i] && (other || !isOther[i]); };
        for (int k = 0; k < free_; k++) {
            int i = open[k];
            order[m++] = {i, GOOD, p.good[i], isDesecrated[i] ? (all && shown(i) ? 1. / all : 0) : total > 0 ? p.good[i] / total : 0};
            if (!x.t[i] && p.like[i] > 0) order[m++] = {i, LIKE, p.like[i], p.like[i] / total};
        }
        std::sort(order, order + m, [&](auto& a, auto& b) { return a.value != b.value ? a.value < b.value : a.chance != b.chance ? a.chance < b.chance : a.i < b.i; });
        // The chance that none of the first k are offered
        auto none = [&](int k) {
            double hit = 0, first = 0, any = 0;
            for (int j = 0; j < k; j++) {
                hit += order[j].w;
                if (int i = order[j].i; shown(i) && order[j].value == GOOD) { any++; first += from == all || lichOf[i] == lich; }
            }
            double one = 1, two = 1;
            if (total > 0) {
                one = 1 - hit / total;
                two = 0;
                // One kind of modifier can only be offered once: w, of which g is among the first k
                auto kind = [&](double w, double g) { two += (w - g) / total * (1 - (total > w ? (hit - g) / (total - w) : 0)); };
                for (double w : p.junk[side]) kind(w * factor, 0);
                for (int j = 0; j < m; j++) {
                    auto& [i, value, w, c] = order[j];
                    double g = j < k ? w : 0;
                    if (value == GOOD) kind(w + p.low[i] + p.near[i], g);
                    else for (int f = 0; f < kinds[i]; f++) kind(w / kinds[i], g / kinds[i]);
                }
                for (int i = 0; i < n; i++) if (sides[i] == side && x.t[i] && p.like[i] > 0) kind(p.like[i] * (x.t[i] == LIKE ? (kinds[i] - 1.) / kinds[i] : 1), 0);
            }
            double a = from ? 1 - first / from : one, b = all ? 1 - any / all : one, s = DESECRATED_SHARE;
            return a * ((1 - s) * (1 - s) * two + 2 * s * (1 - s) * one * b + s * s * b * b);
        };
        int goods = 0;
        while (goods < m && order[goods].value == GOOD) goods++;
        double before = 1, miss = none(goods), again = echo ? 1 + miss : 1, left = none(m);
        // Without desecrated-only modifiers on this side, all three can be wanted ones that are too weak.
        if (!from && m == 3 && goods == 3 && total > 0) {
            double low = 0;
            for (int a = 0; a < 3; a++) for (int b = 0; b < 3; b++) if (a != b) {
                auto weak = [&](int k) { return p.low[order[k].i] + p.near[order[k].i]; };
                double wa = order[a].w + weak(a), wb = order[b].w + weak(b);
                low += weak(a) / total * weak(b) / (total - wa) * weak(3 - a - b) / (total - wa - wb);
            }
            low = std::min(low, miss);
            State y = x;
            y.t[order[m - 1].i] = LOW;
            y.desecrated = uint8_t(3 + order[m - 1].i);
            put(out, y, scale * low * (echo ? miss : 1));
            lowest = low * (echo ? miss : 1);
        }
        for (int k = 0; k < m; k++) {
            double after = none(k + 1);
            auto& o = order[k];
            State y = x;
            if (y.t[o.i]) demote(y, o.i);
            y.t[o.i] = o.value;
            y.desecrated = uint8_t(3 + o.i);
            put(out, y, scale * (before - after) * (o.value == GOOD ? again : echo ? miss : 1));
            before = after;
        }
        State y = x;
        y.junk[side]++;
        y.desecrated = uint8_t(1 + side);
        put(out, y, scale * ((echo ? miss * left : left) - lowest));
    }

    // What a move does. Returns false if it can't or shouldn't be used here.
    // wise: leave out what the game allows but never helps.
    bool apply(const State& x, const Move& m, Dist& out, Dist& tmp, bool wise = true) const {
        out.clear();
        tmp.clear();
        if (m.lock) {  // look first, and leave it if it doesn't help
            Move k = m;
            k.lock = false;
            k.look = true;
            if (x.end && k.kind != Kind::Architect) return false;
            Dist all;
            if (!apply(x, k, all, tmp, wise)) return false;
            double stay = 1;
            out.clear();
            for (auto& o : all) if (helps(x, o.s)) { put(out, o.s, o.p); stay -= o.p; }
            if (out.empty()) return false;
            if (stay > 1e-9) put(out, x, stay);
            return true;
        }
        if (m.value == LIKE && m.target >= 0 && x.t[m.target]) { Move k = m; k.target = -1; k.value = GOOD; return apply(x, k, out, tmp, wise); }  // just another one
        if (x.end && m.kind != Kind::Architect && m.kind != Kind::Sacrifice && m.kind != Kind::Siphon) return false;
        if (wise && stay && !x.rare && (m.kind == Kind::Regal || m.kind == Kind::UpgradeEssence || m.kind == Kind::Alchemy) && std::count(x.t, x.t + n, GOOD) < stay) return false;
        if (x.white ? m.kind != Kind::Transmute && m.kind != Kind::Alchemy && m.kind != Kind::Socket : m.kind == Kind::Transmute) return false;
        int c[2] = {count(x, 0), count(x, 1)}, all = c[0] + c[1], full = room(x, 0) + room(x, 1), side = m.side;
        bool open[2] = {c[0] < room(x, 0), c[1] < room(x, 1)};
        int loose = all - (x.fractured > 0);
        switch (m.kind) {
            case Kind::Transmute: {
                State y = x;
                y.white = 0;
                add(y, with(m.pool, x), -1, 1, out);
                break;
            }
            case Kind::Augment:
                if (x.rare || all >= full) return false;
                add(x, with(m.pool, x), -1, 1, out);
                break;
            case Kind::Regal: {
                if (x.rare || !all) return false;
                State y = x;
                y.rare = 1;
                add(y, with(m.pool, x), -1, 1, out);
                break;
            }
            case Kind::UpgradeEssence: {
                if (x.rare || !all || (m.target >= 0 && taken(x, m.target))) return false;
                State y = x;
                y.rare = 1;
                if (m.target >= 0 && y.t[m.target]) demote(y, m.target);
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
                for (auto& o : tmp) add(o.s, with(m.pool, x), -1, o.p, out);
                break;
            case Kind::Exalt:
                if (!x.rare || (m.quality && !(x.runes & MORE_QUALITY)) || all >= full || (side >= 0 && (!open[side] || (wise && !open[1 - side])))) return false;
                add(x, with(m.pool, x), side, 1, out);
                break;
            case Kind::ExaltTwo:
                if (!x.rare || all > full - 2 || (side >= 0 && (c[side] > room(x, side) - 2 || (wise && !open[1 - side])))) return false;
                add(x, with(m.pool, x), side, 1, tmp);
                for (auto& o : tmp) add(o.s, with(m.pool, x), side, o.p, out);
                break;
            case Kind::Bone:
                if (!x.rare || x.desecrated || all >= full || (side >= 0 && (!open[side] || (wise && !open[1 - side])))) return false;
                for (int s : {0, 1}) if (open[s] && (side < 0 || side == s)) reveal(x, s, with(m.pool, x), m.echo, m.lich, side < 0 && open[0] && open[1] ? .5 : 1, out, m.other);
                break;
            case Kind::BoneReplace:
                if (!x.rare || x.desecrated || all < full || !loose) return false;
                remove(x, side, tmp);
                for (auto& o : tmp) reveal(o.s, count(o.s, 0) < room(x, 0) ? 0 : 1, with(m.pool, x), m.echo, m.lich, o.p, out, m.other);
                break;
            case Kind::AbyssBone:
                if (!x.rare || !canCraft(x) || !loose || (x.desecrated && !q.untested)) return false;
                remove(x, side, tmp);
                for (auto& o : tmp) if (o.s.desecrated) return false;
                for (auto& o : tmp) {
                    bool a = count(o.s, 0) < room(x, 0), b = count(o.s, 1) < room(x, 1);
                    if (a) reveal(o.s, 0, with(m.pool, x), m.echo, m.lich, o.p * (b ? .5 : 1), out);
                    if (b) reveal(o.s, 1, with(m.pool, x), m.echo, m.lich, o.p * (a ? .5 : 1), out);
                }
                break;
            case Kind::Swap: {
                if (!x.rare || !canCraft(x) || !loose || (m.grants && x.fractured)) return false;
                // Its place would be gone for good, and the wanted modifiers need them all: that ruins the item
                if (m.grants && m.target < 0 && m.also < 0 && wanted[m.junk] >= most(m.junk)) return !wise;
                // What it gives: a wanted modifier, or -1 for any on that side. An emotion can give one on either side
                int gives[2] = {-2, -2};
                gives[m.target >= 0 ? sides[m.target] : m.junk] = m.target;
                if (m.also > -2) gives[1] = m.also;
                for (int s : {0, 1}) if (gives[s] >= 0 && taken(x, gives[s])) { if (m.also == -2) return false; gives[s] = -2; }
                remove(x, side, tmp);
                for (auto& o : tmp) {
                    bool fits[2];
                    for (int s : {0, 1}) fits[s] = gives[s] > -2 && count(o.s, s) < room(x, s);
                    if (!fits[0] && !fits[1]) return false;
                    for (int s : {0, 1}) if (fits[s]) {
                        State y = o.s;
                        int g = gives[s], grants = m.also > -2 && s && m.grants ? FOURTH_PREFIX : m.grants;
                        if (g >= 0) { if (y.t[g]) demote(y, g); y.t[g] = m.also > -2 && s ? m.alsoValue : m.value; craft(y, 3 + g); }
                        else { y.junk[s]++; craft(y, 1 + s); }
                        if (grants) {
                            if (g < 0 && wanted[s] >= most(s)) continue;
                            y.fractured = uint8_t(g >= 0 ? 3 + g : 1 + s);
                            y.runes |= uint8_t(grants);
                        }
                        put(out, y, o.p * (fits[1 - s] ? .5 : 1));
                    }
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
                add(z, with(m.pool, x), side, 1, tmp);
                bool hit = false;
                for (auto& o : tmp) {
                    State y = o.s;
                    int g = 0;
                    while (g < n && y.t[g] == z.t[g]) g++;
                    if (g == n) { if (wanted[side] >= most(side)) continue; y.fractured = uint8_t(1 + side); }
                    else {
                        if (y.t[g] != GOOD) continue;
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
                out = alchemy[x.runes / ROLLS & 3];
                for (auto& o : out) o.s.runes = uint8_t(x.runes & ~MORE_QUALITY);
                break;
            case Kind::Socket: {
                // A rune goes in at any stage. In a plan, the one that only helps a rare item waits until it is one
                if ((wise && !x.rare && !(m.target & (ROLLS | ROLLS << 1 | FOURTH_SUFFIX))) || (x.runes & m.target) || !free(x)) return false;
                State y = x;
                y.runes |= uint8_t(m.target);
                put(out, y, 1);
                break;
            }
            case Kind::Flux: {
                // One of the other elements' resistances at random
                int g = m.target, can[MAX_TARGETS], k = 0;
                if (g < 0 || x.t[g] != LIKE || x.fractured == 3 + g) return false;
                for (int i = 0; i < n; i++) if (i == g || (x.t[i] && flux[i] && x.fractured != 3 + i && (x.t[i] == LIKE || turnsInto(element[i], element[g])))) can[k++] = i;
                int junk = x.junk[sides[g]];  // it may turn an unwanted one
                double weak = junk * fluxed[0][g], fine = junk * fluxed[1][g], each = 1 / (k + weak + fine);
                put(out, x, weak * each);
                for (int a = 0; a < k; a++) {
                    State y = x;
                    int i = can[a];
                    if (i == g) y.t[g] = GOOD;
                    else if (q.item.mods[q.targets[i].mod].kin == q.item.mods[q.targets[g].mod].kin && better[i][g] > 0) {
                        if (better[i][g] < 1) { State z = x; demote(z, i); put(out, z, (1 - better[i][g]) * each); }
                        demote(y, g);  // it stays what it was, and the wanted one turned
                        int mark = 3 + i;
                        y.t[g] = GOOD;
                        y.t[i] = 0;
                        if (y.fractured == mark) y.fractured = 0;
                        if (y.desecrated == mark) y.desecrated = uint8_t(3 + g);
                        for (int c_ = crafts(y, mark); c_--;) { uncraft(y, mark); craft(y, 3 + g); }
                    } else demote(y, i);
                    put(out, y, (i == g ? 1 + fine : q.item.mods[q.targets[i].mod].kin == q.item.mods[q.targets[g].mod].kin && better[i][g] > 0 ? better[i][g] : 1) * each);
                }
                break;
            }
            case Kind::Turn: {
                if (!x.rare || (x.runes & TURNED) || !free(x) || !all_(c)) return false;
                State y = x;
                y.runes |= TURNED;
                if (q.turn >= 0) { if (!whole(x) && wise) return false; }  // the wanted ones are named by what they were before
                else {
                    int gained = 0, lost = 0;
                    for (int i = 0; i < n; i++) if (x.t[i] && !flux[i] && element[i] >= 0) {
                        if (x.t[i] == LIKE && element[i] == m.target) { y.t[i] = GOOD; gained++; }
                        else if (x.t[i] == LIKE || turnsInto(element[i], m.target)) { lost += x.t[i] == GOOD; demote(y, i); }
                    }
                    if (wise && (!gained || lost)) return false;
                }
                put(out, y, 1);
                break;
            }
            case Kind::Upgrade: {
                if (m.target < 0 || x.t[m.target] != NEARLY || x.fractured || x.desecrated == 3 + m.target) return false;
                State y = x;
                y.t[m.target] = GOOD;
                y.fractured = uint8_t(3 + m.target);
                put(out, y, 1);
                break;
            }
            case Kind::Blood: {
                if (!x.rare || x.fractured || !x.junk[1] || q.level < 65) return false;
                auto& from = vials[m.second];
                State z = drop(x, 1);
                int hits = 0;
                for (int mod : from) for (int g = 0; g < n; g++) if (q.targets[g].mod == mod && !x.t[g]) {
                    State y = z;
                    y.t[g] = GOOD;
                    y.fractured = uint8_t(3 + g);
                    put(out, y, 1. / (double)from.size());
                    hits++;
                }
                if (!hits && wise) return false;
                if (wanted[1] < most(1)) { State y = z; y.junk[1]++; y.fractured = 2; put(out, y, 1 - hits / (double)from.size()); }
                else if (!wise) return true;
                break;
            }
            case Kind::Vaal: {
                // Four results, as likely as each other by players' counts: nothing, new modifiers, an enchantment or a socket
                if (!q.corrupt() || !all_(c) || (wise && !whole(x)) || (m.sure && !free(x))) return false;
                double one = m.sure ? 1 / 3. : 1 / 4., hit = q.enchant >= 0 ? 1. / (double)q.item.enchants.size() : 0;
                State y = x;
                y.end = CORRUPTED;
                put(out, y, one * ((m.sure ? 1 : 2) + (1 - hit)));
                y.end = q.upgraded || q.siphon ? ENCHANTED : FINISHED;
                put(out, y, one * hit);
                break;
            }
            case Kind::Architect: {  // half of them destroy the item, the others add an enchantment of another kind
                if (x.end != CORRUPTED || q.enchant < 0) return false;
                State y = x;
                y.end = q.upgraded || q.siphon ? ENCHANTED : FINISHED;
                put(out, y, .5 / std::max(1., (double)q.item.enchants.size() - 1));
                break;
            }
            case Kind::Sacrifice: case Kind::Siphon: {
                if (x.end != (q.enchant < 0 ? CORRUPTED : ENCHANTED) || !x.rare || !loose) return false;
                remove(x, -1, tmp);
                for (auto& o : tmp) { o.s.end = FINISHED; if (whole(o.s) || !wise) put(out, o.s, o.p); }
                break;
            }
            case Kind::Putrefy: {
                if (!x.rare || (wise && whole(x))) return false;
                State y;
                y.rare = 1;
                y.runes = uint8_t(x.runes & ~(MORE_QUALITY | q.grown));
                auto at = rotten.find({pools[m.pool].with[x.runes / ROLLS & 3], y.runes & FOURTH_SUFFIX});
                if (at == rotten.end() || (wise && at->second < 1e-6)) return false;
                y.end = q.corrupt() ? CORRUPTED : 0;
                for (int i = 0; i < n; i++) y.t[i] = GOOD;
                put(out, y, at->second);
                break;
            }
        }
        if (wise && q.careful && !m.look && m.kind < Kind::Vaal && (risk(x, out).loses > 1e-9 || risk(x, out).takes > 1e-9)) return false;
        return !out.empty();
    }

    static bool all_(const int* c) { return c[0] + c[1] > 0; }
    // Whether the place of a wanted modifier can't take it: one of its family is there
    bool taken(const State& x, int g) const { return x.t[g] && !(x.t[g] == LIKE && !twin[g]); }
    // What Hinekora's Lock shows is used if it's a step forward
    bool helps(const State& x, const State& y) const {
        int was = 0, now = 0;
        for (int i = 0; i < n; i++) { was += x.t[i] == GOOD; now += y.t[i] == GOOD; if (x.t[i] == GOOD && y.t[i] != GOOD) return false; }
        if (y.end > x.end) return y.end > CORRUPTED;
        if (y.fractured && !x.fractured) return y.fractured >= 3;
        return now > was || y.junk[0] + y.junk[1] < x.junk[0] + x.junk[1];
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

    std::string runeName(int bit) const {
        if (bit == TURNED) return "";
        for (int k : {0, 1}) { if (bit == 1 << k) return RUNES[k]; if (bit == ROLLS << k) return k < (int)q.item.more.size() ? q.item.more[k] : ""; }
        return "";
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
        if (q.blue && cap) {
            int can[2] = {};
            for (auto& t : q.targets) if (auto& k = q.item.mods[t.mod]; !k.only && !k.desecrated && k.blood.empty() && k.tiers[(size_t)t.tier].weight > 0) can[k.side]++;
            for (int s : {0, 1}) stay += std::min(can[s], blue[s] + (s && (q.runes & FOURTH_SUFFIX) ? 1 : 0));
            stay = std::min(stay, 2);
            if (!stay) throw std::runtime_error("None of the modifiers you want can come on a blue item");
        }
        auto omen = [&](const std::string& what, int side) { return std::string("Omen of ") + SIDE[side] + " " + what; };
        State empty;
        for (int g = 0; g < 3; g++) {
            Start s{std::string(GRADE[g]) + "Orb of Transmutation", 0, {}, Kind::Augment, pool(BLUE[g])};
            s.cost = price(s.name);
            add(empty, pools[s.pool], -1, 1, s.d);
            if (s.cost >= 0 && !s.d.empty()) starts.push_back(std::move(s));
            move({.kind = Kind::Transmute, .pool = pool(BLUE[g])}, {{std::string(GRADE[g]) + "Orb of Transmutation", 1}});
            move({.kind = Kind::Augment, .pool = pool(BLUE[g])}, {{std::string(GRADE[g]) + "Orb of Augmentation", 1}});
        }
        move({.kind = Kind::Annul}, {{"Orb of Annulment", 1}});
        if (!cap) return;
        for (int bit : {FOURTH_SUFFIX, SECOND_CRAFTED, ROLLS, ROLLS << 1}) if (q.runes & bit) move({.kind = Kind::Socket, .target = bit}, {{runeName(bit), 1}});
        // A rune that lets its own modifiers roll is best in the base before the first orb. Serle's Triumph counts on a blue item too
        for (int bit : {FOURTH_SUFFIX, ROLLS, ROLLS << 1}) if ((q.runes & bit) && price(runeName(bit)) >= 0) {
            State x;
            x.white = 1;
            x.runes = uint8_t(bit);
            starts.push_back({runeName(bit), price(runeName(bit)), {{x, 1}}, Kind::Socket, -1, bit});
        }
        if (double p = price("Orb of Alchemy"); p >= 0) {
            const bool first = !stay;
            Start s{"Orb of Alchemy", p, {}, Kind::Regal, pool(0)};
            for (int k = 0; k < 4; k++) {
                State x;
                x.rare = 1;
                Dist now{{x, 1}}, next;
                for (int i = 0; i < 4; i++) { next.clear(); for (auto& o : now) add(o.s, pools[pools[s.pool].with[k]], -1, o.p, next); now.swap(next); }
                alchemy[k] = now;
            }
            s.d = alchemy[0];
            if (first) starts.push_back(std::move(s));
            move({.kind = Kind::Alchemy}, {{"Orb of Alchemy", 1}});  // on a blue item it rolls everything again
        }
        // Essences that give a wanted modifier, and the cheapest that gives an unwanted one on each side
        auto& essences = q.item.essences;
        auto cheaper = [&](const Essence& e, int best) { return price(e.name) >= 0 && (best < 0 || price(e.name) < price(essences[(size_t)best].name)); };
        auto give = [&](int at) {
            auto& e = essences[(size_t)at];
            Move m = giving((size_t)at);
            move(m, {{e.name, 1}});
            if (e.swap && !e.emotion) for (int s : {0, 1}) { m.side = s; move(m, {{e.name, 1}, {omen("Crystallisation", s), 1}}); }
        };
        auto second = [&](size_t i) { return i && essences[i - 1].either && essences[i - 1].name == essences[i].name; };
        for (int g = 0; g < n; g++) for (bool swap : {false, true}) for (bool emotion : {false, true}) {
            int best = -1;
            for (size_t i = 0; i < essences.size(); i++) if (auto& e = essences[i]; !e.either && e.swap == swap && e.emotion == emotion && e.mod == q.targets[g].mod && e.tier <= q.targets[g].tier && cheaper(e, best)) best = (int)i;
            if (best >= 0) give(best);
        }
        // An emotion that gives a prefix or a suffix, for one of them or for the place it adds
        for (size_t i = 0; i + 1 < essences.size(); i++) if (essences[i].either && !second(i) && price(essences[i].name) >= 0) {
            Gift a = gift(essences[i]), b = gift(essences[i + 1]);
            if ((a.target >= 0 && a.value == GOOD) || (b.target >= 0 && b.value == GOOD) || ((grants(essences[i]) | grants(essences[i + 1])) & q.grown)) give((int)i);
        }
        for (int side : {0, 1}) {
            int best = -1;
            for (size_t i = 0; i < essences.size(); i++) {
                auto& e = essences[i];
                if (e.swap && !e.either && !second(i) && !grants(e) && q.item.mods[e.mod].side == side && family[e.mod] < 0 && likeFor[e.mod] < 0 && cheaper(e, best)) best = (int)i;
            }
            if (best >= 0) give(best);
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
                if (q.breach) give(int(&e - essences.data()));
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
        bool rareDesecrated = false, otherworldly = false;
        for (int i = 0; i < n; i++) { rareDesecrated |= isDesecrated[i]; otherworldly |= isOther[i]; }
        static const char* OMEN[3] = {"Omen of the Liege", "Omen of the Blackblooded", "Omen of the Sovereign"};
        struct Bone { const char* grade; int floor; bool other = false; };
        for (Bone b : {Bone{"Gnawed ", 0}, Bone{"Preserved ", 0}, Bone{"Ancient ", 40}, Bone{"Altered ", 0, true}}) {
            std::string bone = b.grade + q.item.bone;
            if (q.item.bone.empty() || (b.grade[0] == 'G' && q.level > 64)) continue;
            if (b.other && !otherworldly) continue;
            int p = pool(b.floor);
            for (int echo : {0, 1}) {
                std::vector<std::pair<std::string, double>> use{{bone, 1}};
                if (echo) use.push_back({"Omen of Abyssal Echoes", 1});
                move({.kind = Kind::Bone, .pool = p, .echo = echo, .other = b.other}, use, 5);
                move({.kind = Kind::BoneReplace, .pool = p, .echo = echo, .other = b.other}, use, 5);
                if (b.floor || b.other) continue;
                int low = pool(int(.4 * q.level + .5));
                use.insert(use.begin(), {"Essence of the Abyss", 1});
                move({.kind = Kind::AbyssBone, .pool = low, .echo = echo}, use, 5);
                for (int s : {0, 1}) { auto more = use; more.insert(more.begin() + 1, {omen("Crystallisation", s), 1}); move({.kind = Kind::AbyssBone, .pool = low, .side = s, .echo = echo}, more, 5); }
            }
            for (int s : {0, 1}) {
                std::vector<std::pair<std::string, double>> use{{bone, 1}, {omen("Necromancy", s), 1}};
                move({.kind = Kind::Bone, .pool = p, .side = s, .other = b.other}, use, 5);
                move({.kind = Kind::BoneReplace, .pool = p, .side = s, .other = b.other}, use, 5);
            }
            if (q.item.liches && rareDesecrated) for (int l = 0; l < 3; l++) {
                bool use = false;
                for (int i = 0; i < n; i++) use |= isDesecrated[i] && lichOf[i] == l;
                if (!use) continue;
                move({.kind = Kind::Bone, .pool = p, .lich = l, .other = b.other}, {{bone, 1}, {OMEN[l], 1}}, 5);
                move({.kind = Kind::BoneReplace, .pool = p, .lich = l, .other = b.other}, {{bone, 1}, {OMEN[l], 1}}, 5);
            }
        }
        move({.kind = Kind::Fracture}, {{"Fracturing Orb", 1}});
        for (int g = 0; g < 3; g++) {
            if (q.item.forge[g].empty() || (!g && q.level > 64 && q.item.kind != "jewel")) continue;
            for (int s : {0, 1}) move({.kind = Kind::Forge, .pool = pool(RARE[g]), .side = s}, {{q.item.forge[g], 1}});
        }
        for (size_t v = 0; v < vials.size(); v++) if (std::any_of(vials[v].begin(), vials[v].end(), [&](int mod) { return std::any_of(q.targets.begin(), q.targets.end(), [&](auto& t) { return t.mod == mod; }); }))
            move({.kind = Kind::Blood, .second = (int)v}, {{vialNames[v], 1}});
        // Turning modifiers of another element into the wanted ones
        for (int g = 0; g < n; g++) {
            if (near[g]) move({.kind = Kind::Upgrade, .target = g}, {{q.item.upgrade, 1}});
            if (flux[g] && kinds[g]) move({.kind = Kind::Flux, .target = g}, {{q.turns[0].at(ELEMENTS[element[g]]), 1}});
        }
        for (int e = 0; e < 4; e++) {
            bool use = q.turn == e;
            for (int g = 0; g < n; g++) use |= q.turn < 0 && kinds[g] && !flux[g] && element[g] == e;
            if (auto at = q.turns[1].find(ELEMENTS[e]); use && at != q.turns[1].end()) move({.kind = Kind::Turn, .target = e}, {{at->second, 1}});
        }
        // The end, when it's to be corrupted
        if (q.corrupt()) {
            move({.kind = Kind::Vaal}, {{"Vaal Orb", 1}});
            if (q.item.id.rfind("Boots", 0) == 0) move({.kind = Kind::Vaal, .sure = true}, {{"Vaal Orb", 1}, {ALWAYS, 1}});
            if (q.enchant >= 0) move({.kind = Kind::Architect}, {{"Architect's Orb", 1}});
            if (q.upgraded) move({.kind = Kind::Sacrifice}, {{q.item.sacrifice, 1}});
            if (q.siphon) move({.kind = Kind::Siphon}, {{"Vaal Siphoner", 1}});
        }
        if (!q.item.bone.empty()) for (const char* grade : {"Gnawed ", "Preserved ", "Ancient "}) {
            int p = decay(grade);
            if (p >= 0 && (q.rot || q.corrupt())) move({.kind = Kind::Putrefy, .pool = p}, {{grade + q.item.bone, 1}, {"Omen of Putrefaction", 1}}, 15);
        }
        // Worth its price only on an item that's hard to get back
        std::vector<Move> seen;
        for (auto& k : moves) if ((k.kind == Kind::Annul && k.side < 0) || k.kind == Kind::Fracture || k.kind == Kind::Vaal || k.kind == Kind::Architect || (k.kind == Kind::Exalt && k.side < 0 && k.materials.size() == 1 && k.materials[0].first == "Perfect Exalted Orb")) seen.push_back(k);
        for (auto& k : seen) { k.lock = true; auto use = std::move(k.materials); use.push_back({LOCK, 1}); k.cost = 0; move(k, use, 3); }
    }
    // Six modifiers at once, three choices for each. Returns the pool, and fills in the chances. -1: the bone doesn't work here
    int decay(const std::string& grade) {
        if (grade[0] == 'G' && q.level > 64) return -1;
        int at = pool(grade[0] == 'A' ? 40 : 0);
        for (int k = 0; k < 4; k++) for (int more : {0, FOURTH_SUFFIX}) {
            int p = pools[at].with[k];
            if (rotten.count({p, more})) continue;
            State x;
            x.rare = 1;
            x.runes = uint8_t(more);
            Dist now{{x, 1}}, next;
            for (int s : {0, 1}) for (int i = room(x, s); i--;) {
                next.clear();
                for (auto& o : now) { State y = o.s; y.desecrated = 0; reveal(y, s, pools[p], 0, -1, o.p, next); }
                for (auto& o : next) o.s.desecrated = 0;
                now.clear();
                for (auto& o : next) put(now, o.s, o.p);
            }
            double sum = 0;
            for (auto& o : now) if (whole(o.s)) sum += o.p;
            rotten[{p, more}] = sum;
        }
        return at;
    }
};
