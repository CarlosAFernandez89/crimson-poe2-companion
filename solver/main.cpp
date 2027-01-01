// The crafting solver. Reads one JSON request per line and answers each with a line of JSON.
// See README.md.
#include <fstream>
#include <iostream>
#include <mutex>
#include <queue>
#include <sstream>
#ifdef _WIN32
#define NOMINMAX
#include <windows.h>
#undef near
#undef far
#endif

#include "simulate.h"

static std::mutex printing;
static void say(const std::string& line) { std::lock_guard lock(printing); std::cout << line << std::endl; }

static std::string lower(std::string s) { for (char& c : s) c = (char)tolower((unsigned char)c); return s; }
static std::string flat(std::string s) { for (char& c : s) if (c == '\n') c = ' '; return s; }

static Item readItem(const std::string& id, const Json& j) {
    Item it;
    it.id = id;
    it.name = j["name"].str();
    it.kind = j["kind"].str();
    it.bone = j["bone"].str();
    it.cap = (int)j["cap"].num();
    it.liches = (bool)j["liches"];
    for (size_t i = 0; i < 3 && i < j["forge"].list.size(); i++) it.forge[i] = j["forge"].list[i].str();
    for (auto& m : j["mods"].list) {
        Mod mod;
        mod.side = (int)m["side"].num();
        mod.family = m["family"].str();
        mod.lich = m["lich"].str();
        mod.desecrated = (bool)m["desecrated"];
        mod.only = (bool)m["only"];
        mod.other = (bool)m["other"];
        mod.rune = m["rune"].str();
        mod.made = m["made"].str();
        mod.kin = m["kin"].str();
        mod.element = m["element"].str();
        for (auto& v : m["blood"].list) mod.blood.push_back(v.str());
        for (auto& v : m["steps"].list) mod.steps.push_back((int)v.num());
        if (!mod.rune.empty() && !std::count(it.more.begin(), it.more.end(), mod.rune)) it.more.push_back(mod.rune);
        for (auto& t : m["tags"].list) mod.tags.push_back(t.str());
        for (auto& t : m["tiers"].list) mod.tiers.push_back({(int)t.list[0].num(), t.list[1].str(), t.list[2].num(), t.list[3].str()});
        it.mods.push_back(std::move(mod));
    }
    for (auto& e : j["essences"].list) it.essences.push_back({e["name"].str(), (bool)e["swap"], (int)e["mod"].num(), (int)e["tier"].num(), (bool)e["emotion"], (bool)e["either"]});
    for (auto& [tag, name] : j["catalysts"].map) it.catalysts.push_back({tag, name.str()});
    for (auto& e : j["enchants"].list) it.enchants.push_back({e["text"].str(), e["group"].str(), e["upgraded"].str()});
    it.upgrade = j["level_35"].str();
    it.sacrifice = j["sacrifice"].str();
    it.sockets = (int)j["sockets"].num();
    return it;
}

static const std::pair<std::string, Json>& findItem(const Json& data, const std::string& name) {
    const std::pair<std::string, Json>* part = nullptr;
    int parts = 0;
    for (auto& entry : data["items"].map) {
        if (lower(entry.first) == lower(name) || lower(entry.second["name"].str()) == lower(name)) return entry;
        if (lower(entry.first).find(lower(name)) != std::string::npos) { part = &entry; parts++; }
    }
    if (parts == 1) return *part;
    throw std::runtime_error((parts ? "More than one item type is called " : "There's no item type called ") + name);
}

// "12:2", or words of the modifier's text and how many tiers are good enough: "cold damage to attacks:2"
static Target findMod(const Item& it, std::string text) {
    int tier = 1;
    if (size_t at = text.rfind(':'); at != std::string::npos && at + 1 < text.size() && isdigit((unsigned char)text[at + 1])) { tier = atoi(text.c_str() + at + 1); text.resize(at); }
    int mod = -1;
    if (!text.empty() && std::all_of(text.begin(), text.end(), [](unsigned char c) { return isdigit(c); })) mod = atoi(text.c_str());
    else {
        std::vector<int> hits;
        for (size_t i = 0; i < it.mods.size(); i++) {
            std::string all = lower(flat(it.mods[i].tiers[0].text) + (it.mods[i].side ? " suffix" : " prefix") + (it.mods[i].desecrated ? " desecrated " : " ") + it.mods[i].rune + " " + it.mods[i].made);
            for (auto& vial : it.mods[i].blood) all += " " + lower(vial);
            std::istringstream words(lower(text));
            bool ok = true;
            for (std::string w; words >> w;) ok &= all.find(w) != std::string::npos;
            if (ok) hits.push_back((int)i);
        }
        // The one that needs nothing special is meant, unless the words say otherwise
        auto special = [&](int i) { auto& m = it.mods[(size_t)i]; return m.other || !m.rune.empty() || !m.blood.empty() || !m.made.empty(); };
        if (std::count_if(hits.begin(), hits.end(), special) == (long)hits.size() - 1) std::erase_if(hits, special);
        if (hits.size() > 1) {
            std::string list;
            for (int i : hits) list += "\n  " + std::to_string(i) + "  " + (it.mods[i].side ? "suffix  " : "prefix  ") + flat(it.mods[i].tiers[0].text);
            throw std::runtime_error("More than one modifier fits \"" + text + "\":" + list);
        }
        if (hits.size() == 1) mod = hits[0];
    }
    if (mod < 0 || mod >= (int)it.mods.size()) throw std::runtime_error("No modifier fits \"" + text + "\" on " + it.name);
    if (tier < 1 || tier > (int)it.mods[mod].tiers.size()) throw std::runtime_error("That modifier has " + std::to_string(it.mods[mod].tiers.size()) + " tiers: " + flat(it.mods[mod].tiers[0].text));
    return {mod, tier - 1};
}

static Request readRequest(const Json& data, const Json& j) {
    Request q;
    std::string wantedItem = j["item"].str();
    auto& [id, item] = findItem(data, wantedItem);
    q.item = readItem(id, item);
    q.level = (int)j["level"].num(82);
    q.base = j["base"].num(5);
    q.effort = j["effort"].num(2);
    q.catalysts = j["catalysts"].num(20);
    q.boost = j["boost"].num(5);
    q.more = j["more_quality"].num(0);
    q.untested = (bool)j["untested"];
    q.careful = (bool)j["careful"];
    q.blue = (bool)j["blue"];
    for (auto& name : j["allow"].list) { q.breach |= name.str() == "Essence of the Breach"; q.rot |= name.str() == "Omen of Putrefaction"; }
    for (auto& [name, p] : data["prices"].map) q.prices[name] = p.num();
    for (auto& [name, p] : j["prices"].map) q.prices[name] = p.num();
    for (auto& name : j["without"].list) q.prices.erase(name.str());
    for (auto& w : j["want"].list) q.targets.push_back(w.kind == Json::List ? Target{(int)w.list[0].num(), (int)w.list[1].num() - 1} : findMod(q.item, w.kind == Json::Number ? number(w.num()) : w.str()));
    // What this base can never roll
    for (auto& index : j["never"].list) for (auto& t : q.item.mods.at((size_t)index.num()).tiers) t.weight = 0;
    if (q.targets.empty() || q.targets.size() > MAX_TARGETS) throw std::runtime_error("Pick 1 to 7 modifiers");
    std::stable_sort(q.targets.begin(), q.targets.end(), [&](auto& a, auto& b) { return q.item.mods.at(a.mod).side < q.item.mods.at(b.mod).side; });
    for (int s : {0, 1}) q.limits[s] = (int)std::clamp(j["limits"].list.size() == 2 ? j["limits"].list[s].num() : 0., -2., 2.);
    for (int damage : {0, 1}) for (auto& [element, name] : data["turns"][damage ? "damage" : "resistance"].map) q.turns[damage][element] = name.str();
    // The runes it may use: the ones the player allows, and the ones a wanted modifier or the item they have can't do without
    int must = 0, held = 0;
    auto rune = [&](const std::string& name) {
        for (int k : {0, 1}) { if (name == RUNES[k]) return 1 << k; if (k < (int)q.item.more.size() && name == q.item.more[k]) return ROLLS << k; }
        for (auto& [element, aldur] : q.turns[1]) if (name == aldur) return TURNED;
        return 0;
    };
    auto& from = j["from"];
    for (auto& name : (from["have"].kind == Json::Map ? from["have"] : from)["runes"].list) held |= rune(name.str());
    if (from["have"]["turned"] || from["turned"]) held |= TURNED;
    for (auto& t : q.targets) { auto& m = q.item.mods.at(t.mod); if (!m.rune.empty()) must |= rune(m.rune); if (!m.made.empty()) must |= TURNED; }
    auto& finish = j["finish"];
    if (auto& name = finish["rune"]; name) {
        for (auto& [element, aldur] : q.turns[1]) if (name.str() == aldur) q.turn = Model::elementIndex(element);
        if (q.turn < 0) throw std::runtime_error(name.str() + " isn't a rune that turns damage");
        if (must & TURNED) throw std::runtime_error("The item can only use one rune of Aldur, and a modifier you want needs one already");
        must |= TURNED;
    }
    if (q.item.cap && q.item.kind != "jewel") for (auto& name : j["runes"].list) q.runes |= rune(name.str());
    q.sockets = std::clamp((int)j["sockets"].num(q.item.sockets), 0, 6);
    q.sockets = std::max(q.sockets, std::popcount(unsigned(held)));
    if (std::popcount(unsigned(must | held)) > q.sockets) {
        std::string needs;
        for (auto& t : q.targets) { auto& m = q.item.mods[t.mod]; for (auto& name : {m.rune, m.made}) if (!name.empty() && needs.find(name) == std::string::npos) needs += (needs.empty() ? "" : " and ") + name; }
        if (q.turn >= 0) needs += (needs.empty() ? "" : " and ") + finish["rune"].str();
        throw std::runtime_error("This needs " + (needs.empty() ? "a rune" : needs) + ", and the item has " + (q.sockets ? "only " + std::to_string(q.sockets) + (q.sockets > 1 ? " augment sockets" : " augment socket") : "no augment socket") + " for it");
    }
    q.runes = q.sockets ? q.runes | must | held : 0;
    // The corrupted finish
    if (auto& e = finish["enchant"]; e.kind == Json::Number) {
        q.enchant = (int)e.num();
        if (q.enchant < 0 || q.enchant >= (int)q.item.enchants.size()) throw std::runtime_error("There's no such corruption enchantment for this kind of item");
        q.upgraded = (bool)finish["upgraded"];
        if (q.upgraded && q.item.enchants[(size_t)q.enchant].upgraded.empty()) throw std::runtime_error("That enchantment can't be upgraded");
    }
    q.siphon = (bool)finish["siphon"];
    if (q.siphon && q.item.id != "Rings" && q.item.id != "Amulets") throw std::runtime_error("A Vaal Siphoner only works on jewellery");
    if (q.siphon && q.upgraded) throw std::runtime_error("An Orb of Sacrifice and a Vaal Siphoner don't work on the same item");
    int sides[2] = {}, most[2];
    for (auto& t : q.targets) sides[q.item.mods.at(t.mod).side]++;
    for (int s : {0, 1}) most[s] = std::max(0, (q.item.cap ? q.item.cap : 1) + q.limits[s]) + (s && (q.runes & FOURTH_SUFFIX));
    // A liquid emotion can trade a place on one side for one on the other
    for (auto& e : q.item.essences) if (int bit = Model::grants(q.item.mods[e.mod]) & (FOURTH_SUFFIX | FOURTH_PREFIX)) {
        int side = bit == FOURTH_SUFFIX;
        bool mine = std::any_of(q.targets.begin(), q.targets.end(), [&](auto& t) { return t.mod == e.mod; });
        for (auto& h : from["mods"].list) mine |= h["mod"].num(-1) == e.mod;
        if (from["have"]["grown"]) mine |= from["have"]["grown"].str() == (side ? "suffix" : "prefix");
        if (mine || (sides[side] == most[side] + 1 && sides[1 - side] < most[1 - side] && !q.grown)) { q.grown |= bit; most[side]++; }
    }
    if (q.grown == (FOURTH_SUFFIX | FOURTH_PREFIX)) throw std::runtime_error("An item can only have one fractured modifier");
    sides[0] = sides[1] = 0;
    for (size_t i = 0; i < q.targets.size(); i++) {
        auto& t = q.targets[i];
        auto& m = q.item.mods.at(t.mod);
        if (t.tier < 0 || t.tier >= (int)m.tiers.size()) throw std::runtime_error("There's no such tier of " + flat(m.tiers[0].text));
        if (++sides[m.side] > most[m.side]) throw std::runtime_error("This item can't have more than " + std::to_string(most[m.side]) + (m.side ? " suffixes" : " prefixes"));
        if (!m.only && !m.desecrated && !m.tiers[t.tier].weight && std::none_of(q.item.essences.begin(), q.item.essences.end(), [&](auto& e) { return e.mod == t.mod && e.tier <= t.tier; }))
            throw std::runtime_error("This base can't roll " + flat(m.tiers[0].text));
        if (!m.only && m.tiers[t.tier].level > q.level) throw std::runtime_error(flat(m.tiers[t.tier].text) + " needs an item of level " + std::to_string(m.tiers[t.tier].level));
        for (size_t k = 0; k < i; k++) if (auto& o = q.item.mods[q.targets[k].mod]; o.family == m.family && o.side == m.side) throw std::runtime_error("An item can't have both " + flat(o.tiers[0].text) + " and " + flat(m.tiers[0].text));
    }
    int once[2] = {}, fractured = 0;
    for (auto& t : q.targets) { auto& m = q.item.mods[t.mod]; once[0] += m.desecrated; once[1] += m.crafted(); fractured += !m.blood.empty() || Model::grants(m); }
    if (fractured > 1) throw std::runtime_error("An item can only have one fractured modifier, and more than one of these always is");
    for (auto& t : q.targets) if (!q.item.mods[t.mod].blood.empty() && q.level < 65) throw std::runtime_error("Bloodvials need an item of level 65 or more");
    if (once[0] > 1) throw std::runtime_error("An item can only have one desecrated modifier");
    if (once[1] > (q.runes & SECOND_CRAFTED ? 2 : 1)) throw std::runtime_error(q.runes & SECOND_CRAFTED ? "An item can only have two modifiers from essences or alloys" : "An item can only have one modifier from an essence or alloy, or two with Astrid's Creativity");
    return q;
}

struct Session {
    std::unique_ptr<Model> model;
    std::unique_ptr<Solver> solver;
};

static std::string materials(const Move& m) {
    Out out('[');
    for (auto& [name, uses] : m.materials) out.raw("[" + quote(name) + "," + number(uses) + "]");
    return out.done();
}
static const char* kindName(Kind k) {
    static const char* NAMES[] = {"augment", "regal", "essence", "annul", "annul_desecrated", "chaos", "exalt", "exalt_two", "bone", "bone_replace", "abyss_bone", "swap", "fracture", "forge", "alchemy", "socket",
                                  "flux", "turn", "upgrade", "blood", "vaal", "architect", "sacrifice", "siphon", "putrefy", "transmute"};
    return NAMES[(int)k];
}
static int goodMask(const State& s, int n) { int mask = 0; for (int i = 0; i < n; i++) mask |= (s.t[i] == 1) << i; return mask; }
static std::string maskList(const Model& m, int mask) {
    Out out('[');
    for (int i = 0; i < m.n; i++) if (mask >> i & 1) out.raw(number(m.q.targets[i].mod));
    return out.done();
}
static const char* END[4] = {"", "corrupted", "enchanted", "finished"};
static std::string describe(const Model& m, const State& s) {
    static const char* SIDE[] = {"prefix", "suffix"};
    Out out('{');
    int low = 0, like = 0, near = 0;
    for (int i = 0; i < m.n; i++) { low |= (s.t[i] == LOW) << i; like |= (s.t[i] == LIKE) << i; near |= (s.t[i] == NEARLY) << i; }
    auto mark = [&](const char* name, int v) { if (v) out.put(name, v < 3 ? quote(SIDE[v - 1]) : number(m.q.targets[v - 3].mod)); };
    out.put("rare", s.rare ? "true" : "false").put("good", maskList(m, goodMask(s, m.n))).put("low", maskList(m, low)).put("junk", "[" + number(s.junk[0]) + "," + number(s.junk[1]) + "]");
    mark("fractured", s.fractured);
    mark("desecrated", s.desecrated);
    mark("crafted", s.crafted);
    mark("second", s.second);
    if (s.runes & MORE_QUALITY) out.put("more_quality", "true");
    if (like) out.put("like", maskList(m, like));
    if (near) out.put("near", maskList(m, near));
    if (int grown = s.runes & m.q.grown) out.str("grown", grown == FOURTH_SUFFIX ? "suffix" : "prefix");
    Out runes('[');
    bool any = false;
    for (int bit : {FOURTH_SUFFIX, SECOND_CRAFTED, ROLLS, ROLLS << 1}) if (s.runes & m.q.runes & bit) { runes.raw(quote(m.runeName(bit))); any = true; }
    if (any) out.put("runes", runes.done());
    if (s.runes & TURNED) out.put("turned", "true");
    if (s.end) out.str("end", END[s.end]);
    if (s.white) out.put("white", "true");
    return out.done();
}
// The warnings that go with a step
static void warn(Out& out, const Model& m, const State& s, const Dist& d) {
    auto r = m.risk(s, d);
    if (r.loses > 1e-6) out.num("loses", r.loses);
    if (r.takes > 1e-6) out.num("takes", r.takes).str("takes_side", r.side ? "suffix" : "prefix");
}
static std::string describe(const Model& m, const Move& k) {
    Out out('{');
    out.str("kind", kindName(k.kind)).put("use", materials(k)).num("cost", k.cost);
    if (k.side >= 0) out.str("side", k.side ? "suffix" : "prefix");
    if (k.target >= 0 && k.kind != Kind::Socket && k.kind != Kind::Turn) out.num("gives", m.q.targets[k.target].mod);
    if (k.also >= 0) out.num("or", m.q.targets[k.also].mod);
    if (k.lock) out.put("lock", "true");
    return out.done();
}

// The usual way through the craft: which wanted modifiers come first, and what to do in between.
static std::string stages(const Model& m, const Solver& v) {
    struct Stage { double in = 0, value = 0, chance = 0, over = 0; std::map<int, double> flow; std::map<int, double> uses, up, down; std::map<int, std::pair<double, uint32_t>> typical; };
    std::map<int, Stage> all;
    auto id = [&](const State& s) { return goodMask(s, m.n) | s.rare << MAX_TARGETS | s.end << (MAX_TARGETS + 1); };
    auto alive = [&](uint32_t s) { return 1 - v.fail[s]; };
    std::map<int, double> begin;
    if (v.given && v.policy[v.find(*v.given)] != -1) begin[id(*v.given)] = 1;
    else for (auto& o : m.starts[v.start].d) begin[id(o.s)] += o.p * alive((uint32_t)v.find(o.s));
    for (uint32_t s = 0; s < v.n; s++) {
        double u = v.visits[s];
        if (u <= 0) continue;
        State x = v.state(v.keys[s]);
        int a = id(x), k = v.policy[s];
        Stage& g = all[a];
        g.in += u;
        g.value += u * v.value[s];
        g.chance += u * alive(s);
        if (k == -1) g.over += u;
        if (k < 0) continue;
        int w = v.what[k];
        g.uses[w] += u;
        auto& t = g.typical[w];
        if (u > t.first) t = {u, s};
        for (uint32_t o = v.outAt[k]; o < v.outAt[k + 1]; o++) {
            State y = v.state(v.keys[v.to[o]]);
            int b = id(y), ga = goodMask(x, m.n), gb = goodMask(y, m.n);
            if (b != a) g.flow[b] += u * v.chance[o] * alive(v.to[o]);
            if (ga & ~gb) g.down[w] += u * v.chance[o];
            else if (gb & ~ga) g.up[w] += u * v.chance[o];
        }
        g.down[w] += u * v.ruined[k];
    }
    int goal = (1 << m.n) - 1;
    std::vector<int> path;
    int at = std::max_element(begin.begin(), begin.end(), [](auto& a, auto& b) { return a.second < b.second; })->first;
    while (std::find(path.begin(), path.end(), at) == path.end()) {
        path.push_back(at);
        int next = -1;
        double best = 0;
        for (auto& [b, f] : all[at].flow) {
            auto back = all[b].flow.find(at);
            double net = f - (back == all[b].flow.end() ? 0 : back->second);
            if (net > best && std::find(path.begin(), path.end(), b) == path.end()) { best = net; next = b; }
        }
        if (next < 0) break;
        at = next;
    }
    Out out('[');
    for (int p : path) {
        Stage& g = all[p];
        Out one('{');
        if (int end = p >> (MAX_TARGETS + 1)) one.str("end", END[end]);
        one.put("rare", p >> MAX_TARGETS & 1 ? "true" : "false").put("good", maskList(m, p & goal)).num("left", g.value / g.in).num("finish", g.chance / g.in).num("give_up", g.over / g.in);
        std::vector<std::pair<double, int>> order;
        double total = 0;
        for (auto& [w, u] : g.uses) { order.push_back({u, w}); total += u; }
        std::sort(order.rbegin(), order.rend());
        Out moves('[');
        for (size_t i = 0; i < order.size() && i < 6; i++) {
            auto [u, w] = order[i];
            if (i && u < total * .03) break;
            Out one_('{');
            one_.put("move", describe(m, m.moves[w])).num("uses", u).num("up", g.up[w] / u).num("down", g.down[w] / u).put("on", describe(m, v.state(v.keys[g.typical[w].second])));
            moves.raw(one_.done());
        }
        out.raw(one.put("moves", moves.done()).done());
    }
    return out.done();
}

// An item as describe() writes it, or as a list of its modifiers.
static State readState(const Json& j, const Model& m) {
    State s;
    auto target = [&](int mod) { for (int i = 0; i < m.n; i++) if (m.q.targets[i].mod == mod) return i; return -1; };
    auto runes = [&](const Json& h) {
        for (auto& name : h["runes"].list) {
            for (int bit : {FOURTH_SUFFIX, SECOND_CRAFTED, ROLLS, ROLLS << 1}) if (name.str() == m.runeName(bit)) s.runes |= uint8_t(bit & m.q.runes);
            for (auto& [element, aldur] : m.q.turns[1]) if (name.str() == aldur) s.runes |= uint8_t(TURNED & m.q.runes);
        }
        if (h["turned"]) s.runes |= uint8_t(TURNED & m.q.runes);
        if (m.q.corrupt()) for (int i : {1, 2, 3}) if (h["end"].str() == END[i]) s.end = (uint8_t)i;
    };
    if (auto& h = j["have"]; h.kind == Json::Map) {
        s.rare = (bool)h["rare"];
        static const char* VALUE[] = {"", "good", "low", "like", "near"};
        for (int value : {GOOD, LOW, LIKE, NEARLY}) for (auto& g : h[VALUE[value]].list) if (int t = target((int)g.num()); t >= 0) s.t[t] = (uint8_t)(value < m.values(t) ? value : LOW);
        for (int side : {0, 1}) if (h["junk"].list.size() == 2) s.junk[side] = (uint8_t)std::clamp(h["junk"].list[side].num(), 0., (double)m.most(side));
        auto mark = [&](const char* name) {
            auto& v = h[name];
            if (v.kind == Json::Text) return uint8_t(v.text == "suffix" ? 2 : 1);
            return uint8_t(v.kind == Json::Number ? 3 + target((int)v.num()) : 0);
        };
        s.fractured = mark("fractured");
        s.desecrated = mark("desecrated");
        s.crafted = mark("crafted");
        s.second = mark("second");
        runes(h);
        if (auto& side = h["grown"]; side) s.runes |= uint8_t((side.str() == "suffix" ? FOURTH_SUFFIX : FOURTH_PREFIX) & m.q.grown);
        if (h["more_quality"]) s.runes |= MORE_QUALITY;
        s.white = (bool)h["white"];
        return s;
    }
    s.rare = (bool)j["rare"];
    s.white = (bool)j["white"];
    runes(j);
    std::vector<Model::Has> has;
    for (auto& h : j["mods"].list) {
        int mod = (int)h["mod"].num(-1);
        has.push_back({mod, (int)h["tier"].num(1) - 1, mod >= 0 ? m.q.item.mods.at(mod).side : h["side"].str() == "suffix", 255, (bool)h["desecrated"], (bool)h["crafted"], (bool)h["fractured"]});
        if (has.back().crafted && !m.canCraft(s)) throw std::runtime_error("That item has too many crafted modifiers");
        if (has.back().crafted) Model::craft(s, 1);
        if (mod >= 0) s.runes |= uint8_t(Model::grants(m.q.item.mods[mod]) & (MORE_QUALITY | m.q.grown));
    }
    s.crafted = s.second = 0;
    for (int side : {0, 1}) if (std::count_if(has.begin(), has.end(), [&](auto& h) { return h.side == side; }) > m.room(s, side)) throw std::runtime_error("That item has too many modifiers");
    m.place(s, has);
    if (m.count(s, 0) > m.room(s, 0) || m.count(s, 1) > m.room(s, 1)) throw std::runtime_error("That item has too many modifiers");
    return s;
}

// The cost to finish, and what to do next, for an item in the table.
static void outlook(Out& out, const Solver& v, int64_t at) {
    int k = at < 0 ? -1 : v.policy[at];
    out.str("do", k == -2 ? "done" : k == -1 ? "start_over" : "use").num("left", k == -2 ? 0 : k == -1 ? v.fresh : v.value[at]).num("spend", k == -2 ? 0 : k == -1 ? v.freshSpend : v.spend[at]).num("finish", k == -2 ? 1 : k == -1 ? 0 : 1 - v.fail[at]);
    if (k >= 0) { Out use('['); for (auto& part : v.m.moves[v.what[k]].materials) use.raw(quote(part.first)); out.put("then", use.done()); }
}
// A plan that keeps its items blue must never have to give one up
static void checkBlue(const Solver& v) {
    for (size_t s = 0; s < v.n; s++) if (v.over(s) && v.visits[s] > 0 && v.policy[s] == -1)
        throw std::runtime_error(v.m.q.careful ? "Keeping the item blue can take an Orb of Annulment, which may remove a modifier you want. Allow steps that can lose one" : "There's no way to keep this item blue until they're on");
}
// Only what a craft costs, with another way of doing it, say. The solved craft stays as it is.
static std::string compare(const Json& data, const Json& j, std::atomic<bool>* stop) {
    Request request = readRequest(data, j);
    auto model = std::make_unique<Model>(request);
    if (Solver(*model, 1).size() > Solver::MOST) { request.kin = false; model = std::make_unique<Model>(request); }
    Solver v(*model, std::max(1, (int)std::thread::hardware_concurrency() - 1));
    v.stop = stop;
    v.explore();
    v.solve();
    v.count();
    checkBlue(v);
    v.priceOnly();
    return Out('{').put("ok", "true").num("cost", v.freshSpend).num("with_effort", v.fresh).num("stay", model->stay).done();
}

static std::string solve(const Json& data, const Json& j, Session& session, std::atomic<bool>* stop) {
    Request request = readRequest(data, j);
    auto model = std::make_unique<Model>(request);
    // Modifiers of other elements make a big craft too big. They only help a bit
    if (Solver(*model, 1).size() > Solver::MOST) { request.kin = false; model = std::make_unique<Model>(request); }
    int threads = (int)j["threads"].num();
    if (threads < 1) threads = std::max(1, (int)std::thread::hardware_concurrency() - 1);
    auto solver = std::make_unique<Solver>(*model, threads);
    solver->stop = stop;
    State given;
    if (j["from"]) { given = readState(j["from"], *model); solver->given = &given; }
    solver->explore();
    solver->solve();
    solver->count();
    checkBlue(*solver);
    solver->priceOnly();
    auto& m = *model;
    auto& v = *solver;
    auto& first = m.starts[v.start];
    double currency = v.bases * (m.q.base + first.cost), clicks = v.bases;
    std::map<std::string, double> uses{{first.name, v.bases}};
    for (size_t s = 0; s < v.n; s++) if (double u = v.visits[s]; u > 0 && v.policy[s] >= 0) {
        auto& move = m.moves[v.what[v.policy[s]]];
        currency += u * move.cost;
        clicks += u;
        for (auto& [name, k] : move.materials) uses[name] += u * k;
    }
    Simulator sim(v);
    Simulator::Craft mine;
    if (v.given) {
        mine.rare = given.rare;
        mine.runes = given.runes;
        mine.end = given.end;
        mine.white = given.white;
        for (auto& h : j["from"]["mods"].list) {
            int mod = (int)h["mod"].num(-1);
            mine.has.push_back({mod, (int)h["tier"].num(1) - 1, mod >= 0 ? m.q.item.mods.at(mod).side : h["side"].str() == "suffix", mod >= 0 ? sim.family[(size_t)mod] : 255, (bool)h["desecrated"], (bool)h["crafted"], (bool)h["fractured"]});
        }
        sim.given = &mine;
    }
    auto began = std::chrono::steady_clock::now();
    auto runs = sim.many(std::max(1, (int)j["runs"].num(2000)), j["seconds"].num(1.5), (uint64_t)j["seed"].num(1));
    std::vector<double> cost;
    double sum = 0, squares = 0, clicked = 0;
    for (auto& r : runs) { cost.push_back(r.currency); sum += r.currency; squares += r.currency * r.currency; clicked += r.clicks; }
    std::sort(cost.begin(), cost.end());
    double k = (double)cost.size(), mean = sum / k;
    Out simulated('{');
    simulated.num("runs", k).num("mean", mean).num("error", std::sqrt(std::max(0., squares / k - mean * mean) / k)).num("lucky", cost[size_t(k * .1)]).num("half", cost[size_t(k * .5)]).num("unlucky", cost[size_t(k * .9)]).num("clicks", clicked / k).num("lost", (double)sim.lost)
        .num("seconds", std::chrono::duration<double>(std::chrono::steady_clock::now() - began).count());
    std::vector<std::pair<double, std::string>> order;
    for (auto& [name, u] : uses) order.push_back({u * std::max(0., m.price(name)), name});
    std::sort(order.rbegin(), order.rend());
    Out shopping('[');
    for (auto& [ex, name] : order) shopping.raw("[" + quote(name) + "," + number(uses[name]) + "," + number(ex) + "]");
    // Weights nobody has measured make the odds a guess.
    Out guessed('['), borrowed('[');
    double unknown[2] = {}, weight[2] = {};
    for (auto& mod : m.q.item.mods) for (auto& t : mod.tiers) if (m.rolls(mod, m.q.runes / ROLLS & 3) && t.level <= m.q.level) { weight[mod.side] += t.weight; if (t.source == "unknown") unknown[mod.side] += t.weight; }
    for (auto& t : m.q.targets) {
        auto& mod = m.q.item.mods[t.mod];
        bool a = false, b = false;
        for (int i = 0; i <= t.tier; i++) { a |= mod.tiers[i].source == "unknown"; b |= mod.tiers[i].source == "borrowed"; }
        if (a) guessed.raw(number(t.mod)); else if (b) borrowed.raw(number(t.mod));
    }
    Out want('['), out('{');
    for (auto& t : m.q.targets) want.raw("[" + number(t.mod) + "," + number(t.tier + 1) + "]");
    out.put("ok", "true").str("item", m.q.item.id).num("level", m.q.level).put("want", want.done()).num("cost", currency).num("with_effort", v.fresh).num("clicks", clicks).num("bases", v.bases).num("stay", m.stay)
        .str("start", first.name).put("simulated", simulated.done()).put("materials", shopping.done()).put("stages", stages(m, v)).put("guessed", guessed.done()).put("borrowed", borrowed.done())
        .num("unknown_prefixes", weight[0] ? unknown[0] / weight[0] : 0).num("unknown_suffixes", weight[1] ? unknown[1] / weight[1] : 0)
        .num("items", (double)v.n).num("moves", (double)v.what.size()).num("threads", threads).num("explore_seconds", v.seconds[0]).num("solve_seconds", v.seconds[1]);
    if (v.given) {
        Out from('{');
        from.put("have", describe(m, given));
        outlook(from, v, v.find(given));
        out.put("from", from.done());
    }
    if (solver->given) solver->also.push_back(given);
    solver->given = nullptr;
    solver->stop = nullptr;
    session.solver = std::move(solver);
    session.model = std::move(model);
    return out.done();
}

static std::string outcomes(const Model& m, const Solver& v, std::vector<std::pair<double, int64_t>> list) {
    std::sort(list.rbegin(), list.rend());
    Out all('[');
    for (auto& [p, at] : list) {
        Out one('{');
        one.num("chance", p).put("item", describe(m, v.state(v.keys[at])));
        outlook(one, v, at);
        all.raw(one.done());
    }
    return all.done();
}

// A step the player thinks up: whether the game allows it, and if so what it does.
struct Own { std::string why; std::vector<std::pair<Move, Dist>> can; std::vector<std::string> unpriced; };
static Own ownStep(Model& m, const State* s, const Json& item, std::vector<std::string> names) {
    Own own;
    Dist tmp;
    try {
        auto step = m.step(std::move(names));
        own.unpriced = step.unpriced;
        State base;
        base.white = 1;
        if (!s) {  // the base has to be bought too
            s = &base;
            for (auto& k : step.moves) { k.cost += m.q.base; k.effort += m.q.effort; }
        }
        for (auto& k : step.moves) {
            auto why = m.why(*s, k);
            // An essence can also clash with an unwanted modifier, which only the item itself shows
            if (why.empty() && (k.kind == Kind::Swap || k.kind == Kind::UpgradeEssence)) for (auto& e : m.q.item.essences) if (e.name == k.materials[0].first && !e.either) for (auto& h : item["mods"].list)
                if (int mod = (int)h["mod"].num(-1); mod >= 0 && m.q.item.mods.at(mod).side == m.q.item.mods[e.mod].side && m.q.item.mods[mod].family == m.q.item.mods[e.mod].family) why = "The item already has a modifier of the kind this gives";
            State x = *s;
            if (why.empty() && step.whittle) {
                // The modifier with the lowest level goes, so the item has to say which ones it has
                const Json* lowest = nullptr;
                int least = 999;
                for (auto& h : item["mods"].list) {
                    int mod = (int)h["mod"].num(-1);
                    if (mod < 0) { lowest = nullptr; least = -1; break; }
                    if (auto& has = m.q.item.mods.at(mod); !h["fractured"] && (k.side < 0 || has.side == k.side)) if (int level = has.tiers.at((size_t)h["tier"].num(1) - 1).level; level < least) { least = level; lowest = &h; }
                }
                if (!lowest) why = "Omen of Whittling removes the modifier with the lowest level. Import the item, so the planner knows which one that is";
                else {
                    std::string rest;
                    for (auto& h : item["mods"].list) if (&h != lowest) {
                        Out one('{');
                        one.num("mod", h["mod"].num()).num("tier", h["tier"].num(1));
                        for (const char* mark : {"fractured", "desecrated", "crafted"}) if (h[mark]) one.put(mark, "true");
                        rest += (rest.empty() ? "" : ",") + one.done();
                    }
                    x = readState(Json::parse("{\"rare\":true,\"mods\":[" + rest + "]}"), m);
                    int from = MORE_QUALITY | m.q.grown;
                    x.runes = uint8_t((s->runes & ~from) | (x.runes & from));
                }
            }
            if (!why.empty()) { if (own.why.empty() || own.why == "There's no modifier to remove") own.why = why; continue; }
            Dist out;
            if (step.whittle) m.add(x, m.with(k.pool, x), -1, 1, out);
            else if (!m.apply(x, k, out, tmp, false)) { if (own.why.empty()) own.why = "Nothing could come of this on that item"; continue; }
            own.can.push_back({k, std::move(out)});
        }
        if (!own.can.empty()) own.why.clear();
    } catch (std::runtime_error& e) { own.why = e.what(); }
    return own;
}
// Solves again with items the plan never leads to
static void include(Session& session, const std::vector<State>& missing, std::atomic<bool>* stop) {
    if (missing.empty()) return;
    auto more = std::make_unique<Solver>(*session.model, session.solver->threads);
    more->stop = stop;
    more->also = session.solver->also;
    more->also.insert(more->also.end(), missing.begin(), missing.end());
    more->explore();
    more->solve();
    more->count();
    more->priceOnly();
    more->stop = nullptr;
    session.solver = std::move(more);
}
static std::string ownAnswer(Session& session, const State* s, const Json& item, const std::vector<std::string>& names, std::atomic<bool>* stop) {
    auto& m = *session.model;
    Own own = ownStep(m, s, item, names);
    Out out('{');
    if (own.can.empty()) return out.put("possible", "false").str("why", own.why).done();
    // It can lead to items the plan never would. Those are worked out now.
    std::vector<State> missing;
    for (auto& [k, d] : own.can) for (auto& o : d) if (session.solver->find(o.s) < 0) missing.push_back(o.s);
    include(session, missing, stop);
    auto& v = *session.solver;
    double least = 1e300;
    std::string best;
    for (auto& [k, d] : own.can) {
        double sum = 0, left = k.cost + k.effort, spend = k.cost;
        std::vector<std::pair<double, int64_t>> list;
        for (auto& o : d) { auto at = v.find(o.s); list.push_back({o.p, at}); sum += o.p; left += o.p * v.value[at]; spend += o.p * v.spend[at]; }
        double ruined = sum > 1 - 1e-9 ? 0 : 1 - sum;
        left += ruined * v.fresh;
        spend += ruined * v.freshSpend;
        if (left >= least) continue;
        least = left;
        Out one('{');
        one.put("possible", "true").put("move", describe(m, k)).num("left", left).num("spend", spend).num("ruined", ruined);
        if (s) warn(one, m, *s, d);
        one.put("outcomes", outcomes(m, v, std::move(list)));
        if (!own.unpriced.empty()) { Out no('['); for (auto& name : own.unpriced) no.raw(quote(name)); one.put("unpriced", no.done()); }
        best = one.done();
    }
    return best;
}

// Every way on from an item, the cheapest first: what it costs, what can come of it, and what
// finishing costs on average if it's used now and the best ways after that.
static std::string nextMove(const Json& j, Session& session, std::atomic<bool>* stop) {
    if (!session.solver) throw std::runtime_error("Solve a craft first");
    auto& m = *session.model;
    Out out('{'), ways('[');
    out.put("ok", "true");
    State s;
    if (!j["fresh"]) {
        s = readState(j, m);
        if (session.solver->find(s) < 0) include(session, {s}, stop);
    }
    // The player's own step first: it may have to work out more items
    if (auto& use = j["use"]; use.kind == Json::List) {
        std::vector<std::string> names;
        for (auto& name : use.list) names.push_back(name.str());
        out.put("yours", ownAnswer(session, j["fresh"] ? nullptr : &s, j, names, stop));
    } else if (use) {  // "all": every step there is
        Out all('[');
        for (auto& names : m.steps()) {
            Out set('['), one('{');
            for (auto& name : names) set.raw(quote(name));
            all.raw(one.put("use", set.done()).put("yours", ownAnswer(session, j["fresh"] ? nullptr : &s, j, names, stop)).done());
        }
        out.put("yours", all.done());
    }
    auto& v = *session.solver;
    size_t most = (size_t)std::clamp(j["ways"].num(12), 1., 255.);
    if (j["fresh"]) {  // a white base
        out.str("do", "use").num("left", v.fresh).num("spend", v.freshSpend);
        std::vector<std::pair<double, size_t>> order;
        for (size_t i = 0; i < m.starts.size(); i++) {
            double x = m.q.base + m.starts[i].cost + 2 * m.q.effort;
            for (auto& o : m.starts[i].d) x += o.p * v.value[v.find(o.s)];
            order.push_back({x, i});
        }
        std::sort(order.begin(), order.end());
        for (auto& [x, i] : order) {
            auto& s = m.starts[i];
            std::vector<std::pair<double, int64_t>> list;
            double y = m.q.base + s.cost;
            for (auto& o : s.d) { list.push_back({o.p, v.find(o.s)}); y += o.p * v.spend[list.back().second]; }
            Out one('{');
            one.put("move", "{\"kind\":\"start\",\"use\":[[" + quote(s.name) + ",1]],\"cost\":" + number(s.cost + m.q.base) + "}").num("left", x).num("spend", y).num("ruined", 0).put("outcomes", outcomes(m, v, std::move(list)));
            ways.raw(one.done());
        }
        return out.put("ways", ways.done()).done();
    }
    out.put("have", describe(m, s));
    auto at = v.find(s);
    if (m.done(s)) { out.str("do", "done").num("left", 0).num("spend", 0).num("finish", 1); return out.put("ways", ways.done()).done(); }
    outlook(out, v, at);
    if (at >= 0) {
        std::vector<std::pair<double, uint32_t>> order;
        for (uint32_t k = v.moveAt[at]; k < v.moveAt[at + 1]; k++) order.push_back({v.worth(k, v.fresh), k});
        std::sort(order.begin(), order.end());
        // The plan's own choice goes first, also where others tie with it
        if (int32_t best = v.policy[at]; best >= 0) std::stable_partition(order.begin(), order.end(), [&](auto& o) { return o.second == (uint32_t)best; });
        if (order.size() > most) order.resize(most);
        for (auto& [x, k] : order) {
            std::vector<std::pair<double, int64_t>> list;
            for (uint32_t o = v.outAt[k]; o < v.outAt[k + 1]; o++) list.push_back({v.chance[o], v.to[o]});
            Out one('{');
            one.put("move", describe(m, m.moves[v.what[k]])).num("left", x).num("spend", v.spending(k)).num("ruined", v.ruined[k]);
            Dist d;
            for (uint32_t o = v.outAt[k]; o < v.outAt[k + 1]; o++) d.push_back({v.state(v.keys[v.to[o]]), v.chance[o]});
            warn(one, m, s, d);
            one.put("outcomes", outcomes(m, v, std::move(list)));
            ways.raw(one.done());
        }
    }
    return out.num("fresh", v.fresh).num("fresh_spend", v.freshSpend).put("ways", ways.done()).done();
}

// The shortest list of steps that ends with the item: what the plan does from here when each step goes
// well. It's the likeliest way through without doing anything twice, so misses are only told, not followed.
static std::string route(const Json& j, Session& session, std::atomic<bool>* stop) {
    if (!session.solver) throw std::runtime_error("Solve a craft first");
    auto& m = *session.model;
    State s;
    if (!j["fresh"]) {
        s = readState(j, m);
        if (!m.done(s) && session.solver->find(s) < 0) include(session, {s}, stop);
    }
    auto& v = *session.solver;
    bool fresh = (bool)j["fresh"], over = !fresh && !m.done(s) && v.policy[v.find(s)] == -1;
    Out out('{'), steps('[');
    out.put("ok", "true").put("over", over ? "true" : "false");
    if (!fresh && m.done(s)) return out.num("left", 0).num("spend", 0).put("steps", steps.done()).done();
    fresh |= over;
    // Dijkstra, where an unlikely step is a long one. The last place is the white base
    const size_t base = v.n;
    std::vector<double> reach(v.n + 1, 1e300);
    std::vector<int64_t> from(v.n + 1, -1);
    std::priority_queue<std::pair<double, size_t>, std::vector<std::pair<double, size_t>>, std::greater<>> next;
    size_t at = fresh ? base : (size_t)v.find(s), end = base;
    reach[at] = 0;
    next.push({0, at});
    auto& first = m.starts[v.start];
    while (!next.empty()) {
        auto [length, a] = next.top();
        next.pop();
        if (length > reach[a]) continue;
        if (a != base && v.policy[a] == -2) { end = a; break; }
        auto go = [&](size_t b, double p) {
            if (double x = length - std::log(p) + .01; p > 0 && x < reach[b]) { reach[b] = x; from[b] = (int64_t)a; next.push({x, b}); }
        };
        if (a == base) { for (auto& o : first.d) go((size_t)v.find(o.s), o.p); }
        else if (int k = v.policy[a]; k >= 0) for (uint32_t o = v.outAt[k]; o < v.outAt[k + 1]; o++) go(v.to[o], v.chance[o]);
    }
    if (end == base) throw std::runtime_error("There's no way to finish this item");
    std::vector<size_t> path;
    for (int64_t a = (int64_t)end; a >= 0; a = from[a]) path.push_back((size_t)a);
    std::reverse(path.begin(), path.end());
    for (size_t i = 0; i + 1 < path.size(); i++) {
        size_t a = path[i];
        std::vector<std::pair<double, int64_t>> list;
        Out one('{');
        if (a == base) {
            for (auto& o : first.d) list.push_back({o.p, v.find(o.s)});
            one.put("move", "{\"kind\":\"start\",\"use\":[[" + quote(first.name) + ",1]],\"cost\":" + number(first.cost + m.q.base) + "}").num("left", v.fresh).num("spend", v.freshSpend).num("ruined", 0);
        } else {
            int k = v.policy[a];
            for (uint32_t o = v.outAt[k]; o < v.outAt[k + 1]; o++) list.push_back({v.chance[o], v.to[o]});
            one.put("have", describe(m, v.state(v.keys[a]))).put("move", describe(m, m.moves[v.what[k]])).num("left", v.value[a]).num("spend", v.spend[a]).num("ruined", v.ruined[k]);
        }
        one.put("goal", describe(m, v.state(v.keys[path[i + 1]]))).put("outcomes", outcomes(m, v, std::move(list)));
        steps.raw(one.done());
    }
    bool white = path[0] == base;
    return out.num("left", white ? v.fresh : v.value[path[0]]).num("spend", white ? v.freshSpend : v.spend[path[0]]).num("effort", m.q.effort).put("steps", steps.done()).done();
}

int main(int argc, char** argv) {
#ifdef _WIN32
    SetPriorityClass(GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS);  // the game goes first
#endif
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);  // reading would flush what a worker is still writing, and say it twice
    auto failed = [](const std::string& id, const std::string& why) { say("{" + id + "\"ok\":false,\"error\":" + quote(why) + "}"); };
    Json data;
    try {
        if (argc < 2) throw std::runtime_error("Usage: craft crafting.json, then one JSON request per line");
        std::ifstream file(argv[1], std::ios::binary);
        if (!file) throw std::runtime_error("Can't open the crafting data");
        std::stringstream text;
        text << file.rdbuf();
        data = Json::parse(text.str());
    } catch (std::exception& e) { failed("", e.what()); return 1; }
    Session session;
    std::atomic<bool> stop{false};
    std::thread worker;
    auto finish = [&](bool cancel) { if (worker.joinable()) { if (cancel) stop = true; worker.join(); } stop = false; };
    bool idle = false;  // what's running can wait: anything else goes first
    for (std::string line; std::getline(std::cin, line);) {
        if (line.find_first_not_of(" \r\t") == std::string::npos) continue;
        std::string id;
        try {
            auto j = std::make_shared<Json>(Json::parse(line));
            if (auto& n = (*j)["id"]; n) id = "\"id\":" + number(n.num()) + ",";
            std::string cmd = (*j)["cmd"].str("solve");
            if (cmd == "quit") { finish(true); return 0; }
            if (cmd == "stop") { finish(true); say("{" + id + "\"ok\":true}"); continue; }
            finish(cmd == "solve" || idle);  // a new craft replaces the one that's being worked on
            idle = cmd == "compare";
            if (cmd == "steps") {
                if (!session.model) throw std::runtime_error("Solve a craft first");
                Out all('[');
                for (auto& names : session.model->steps()) { Out one('['); for (auto& name : names) one.raw(quote(name)); all.raw(one.done()); }
                say("{" + id + "\"ok\":true,\"steps\":" + all.done() + "}");
            } else if (cmd == "solve" || cmd == "next" || cmd == "route" || cmd == "compare") worker = std::thread([&, j, id, cmd] {
                try { say("{" + id + (cmd == "next" ? nextMove(*j, session, &stop) : cmd == "route" ? route(*j, session, &stop) : cmd == "compare" ? compare(data, *j, &stop) : solve(data, *j, session, &stop)).substr(1)); }
                catch (Cancelled&) { failed(id, "stopped"); }
                catch (std::exception& e) { failed(id, e.what()); }
            });
            else throw std::runtime_error("There's no command called " + cmd);
        } catch (std::exception& e) { failed(id, e.what()); }
    }
    finish(false);
    return 0;
}
