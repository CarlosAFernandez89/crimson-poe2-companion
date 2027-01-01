// The crafting solver. Reads one JSON request per line and answers each with a line of JSON.
// See README.md.
#include <fstream>
#include <iostream>
#include <mutex>
#include <sstream>
#ifdef _WIN32
#define NOMINMAX
#include <windows.h>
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
        for (auto& t : m["tags"].list) mod.tags.push_back(t.str());
        for (auto& t : m["tiers"].list) mod.tiers.push_back({(int)t.list[0].num(), t.list[1].str(), t.list[2].num(), t.list[3].str()});
        it.mods.push_back(std::move(mod));
    }
    for (auto& e : j["essences"].list) it.essences.push_back({e["name"].str(), (bool)e["swap"], (int)e["mod"].num(), (int)e["tier"].num()});
    for (auto& [tag, name] : j["catalysts"].map) it.catalysts.push_back({tag, name.str()});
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
            std::string all = lower(flat(it.mods[i].tiers[0].text) + (it.mods[i].side ? " suffix" : " prefix") + (it.mods[i].desecrated ? " desecrated" : ""));
            std::istringstream words(lower(text));
            bool ok = true;
            for (std::string w; words >> w;) ok &= all.find(w) != std::string::npos;
            if (ok) hits.push_back((int)i);
        }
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
    q.untested = (bool)j["untested"];
    for (auto& [name, p] : data["prices"].map) q.prices[name] = p.num();
    for (auto& [name, p] : j["prices"].map) q.prices[name] = p.num();
    for (auto& name : j["without"].list) q.prices.erase(name.str());
    for (auto& w : j["want"].list) q.targets.push_back(w.kind == Json::List ? Target{(int)w.list[0].num(), (int)w.list[1].num() - 1} : findMod(q.item, w.kind == Json::Number ? number(w.num()) : w.str()));
    if (q.targets.empty() || q.targets.size() > MAX_TARGETS) throw std::runtime_error("Pick 1 to 6 modifiers");
    std::stable_sort(q.targets.begin(), q.targets.end(), [&](auto& a, auto& b) { return q.item.mods.at(a.mod).side < q.item.mods.at(b.mod).side; });
    int sides[2] = {}, most = q.item.cap ? q.item.cap : 1;
    for (size_t i = 0; i < q.targets.size(); i++) {
        auto& t = q.targets[i];
        auto& m = q.item.mods.at(t.mod);
        if (t.tier < 0 || t.tier >= (int)m.tiers.size()) throw std::runtime_error("There's no such tier of " + flat(m.tiers[0].text));
        if (++sides[m.side] > most) throw std::runtime_error("This item can't have more than " + std::to_string(most) + (m.side ? " suffixes" : " prefixes"));
        if (!m.only && m.tiers[t.tier].level > q.level) throw std::runtime_error(flat(m.tiers[t.tier].text) + " needs an item of level " + std::to_string(m.tiers[t.tier].level));
        for (size_t k = 0; k < i; k++) if (auto& o = q.item.mods[q.targets[k].mod]; o.family == m.family && o.side == m.side) throw std::runtime_error("An item can't have both " + flat(o.tiers[0].text) + " and " + flat(m.tiers[0].text));
    }
    int once[2] = {};
    for (auto& t : q.targets) { auto& m = q.item.mods[t.mod]; once[0] += m.desecrated; once[1] += m.only; }
    if (once[0] > 1) throw std::runtime_error("An item can only have one desecrated modifier");
    if (once[1] > 1) throw std::runtime_error("An item can only have one modifier from an essence or alloy");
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
    static const char* NAMES[] = {"augment", "regal", "essence", "annul", "annul_desecrated", "chaos", "exalt", "exalt_two", "bone", "bone_replace", "abyss_bone", "swap", "fracture", "forge"};
    return NAMES[(int)k];
}
static int goodMask(const State& s, int n) { int mask = 0; for (int i = 0; i < n; i++) mask |= (s.t[i] == 1) << i; return mask; }
static std::string maskList(const Model& m, int mask) {
    Out out('[');
    for (int i = 0; i < m.n; i++) if (mask >> i & 1) out.raw(number(m.q.targets[i].mod));
    return out.done();
}
static std::string describe(const Model& m, const State& s) {
    static const char* SIDE[] = {"prefix", "suffix"};
    Out out('{');
    int low = 0;
    for (int i = 0; i < m.n; i++) low |= (s.t[i] == 2) << i;
    auto mark = [&](const char* name, int v) { if (v) out.put(name, v < 3 ? quote(SIDE[v - 1]) : number(m.q.targets[v - 3].mod)); };
    out.put("rare", s.rare ? "true" : "false").put("good", maskList(m, goodMask(s, m.n))).put("low", maskList(m, low)).put("junk", "[" + number(s.junk[0]) + "," + number(s.junk[1]) + "]");
    mark("fractured", s.fractured);
    mark("desecrated", s.desecrated);
    mark("crafted", s.crafted);
    return out.done();
}
static std::string describe(const Model& m, const Move& k) {
    Out out('{');
    out.str("kind", kindName(k.kind)).put("use", materials(k)).num("cost", k.cost);
    if (k.side >= 0) out.str("side", k.side ? "suffix" : "prefix");
    if (k.target >= 0) out.num("gives", m.q.targets[k.target].mod);
    return out.done();
}

// The usual way through the craft: which wanted modifiers come first, and what to do in between.
static std::string stages(const Model& m, const Solver& v) {
    struct Stage { double in = 0, value = 0, chance = 0, over = 0; std::map<int, double> flow; std::map<int, double> uses, up, down; std::map<int, std::pair<double, uint32_t>> typical; };
    std::map<int, Stage> all;
    auto id = [&](const State& s) { return goodMask(s, m.n) | s.rare << MAX_TARGETS; };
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
        if ((at & goal) == goal) break;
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
        one.put("rare", p >> MAX_TARGETS ? "true" : "false").put("good", maskList(m, p & goal)).num("left", g.value / g.in).num("finish", g.chance / g.in).num("give_up", g.over / g.in);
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
    if (auto& h = j["have"]; h.kind == Json::Map) {
        s.rare = (bool)h["rare"];
        for (int value : {1, 2}) for (auto& g : h[value == 1 ? "good" : "low"].list) if (int t = target((int)g.num()); t >= 0) s.t[t] = (uint8_t)value;
        for (int side : {0, 1}) if (h["junk"].list.size() == 2) s.junk[side] = (uint8_t)std::clamp(h["junk"].list[side].num(), 0., 3.);
        auto mark = [&](const char* name) {
            auto& v = h[name];
            if (v.kind == Json::Text) return uint8_t(v.text == "suffix" ? 2 : 1);
            return uint8_t(v.kind == Json::Number ? 3 + target((int)v.num()) : 0);
        };
        s.fractured = mark("fractured");
        s.desecrated = mark("desecrated");
        s.crafted = mark("crafted");
        return s;
    }
    s.rare = (bool)j["rare"];
    for (auto& h : j["mods"].list) {
        int mod = (int)h["mod"].num(-1), tier = (int)h["tier"].num(1) - 1, side = h["side"].str() == "suffix", t = -1;
        if (mod >= 0) {
            auto& has = m.q.item.mods.at(mod);
            side = has.side;
            t = target(mod);
            for (int i = 0; i < m.n && t < 0 && !has.desecrated; i++) if (auto& w = m.q.item.mods[m.q.targets[i].mod]; w.family == has.family && w.side == side) { t = i; tier = 999; }
        }
        uint8_t value = uint8_t(t >= 0 ? 3 + t : 1 + side);
        if (t >= 0) s.t[t] = tier <= m.q.targets[t].tier ? 1 : 2; else if (++s.junk[side] > 3) throw std::runtime_error("That item has too many modifiers");
        if (h["fractured"]) s.fractured = value;
        if (h["desecrated"]) s.desecrated = value;
        if (h["crafted"]) s.crafted = value;
    }
    int room = s.rare ? m.cap : 1;
    if (m.count(s, 0) > room || m.count(s, 1) > room) throw std::runtime_error("That item has too many modifiers");
    return s;
}

// The cost to finish, and what to do next, for an item in the table.
static void outlook(Out& out, const Solver& v, int64_t at) {
    int k = at < 0 ? -1 : v.policy[at];
    out.str("do", k == -2 ? "done" : k == -1 ? "start_over" : "use").num("left", k == -2 ? 0 : k == -1 ? v.fresh : v.value[at]).num("spend", k == -2 ? 0 : k == -1 ? v.freshSpend : v.spend[at]).num("finish", k == -2 ? 1 : k == -1 ? 0 : 1 - v.fail[at]);
}
static std::string solve(const Json& data, const Json& j, Session& session, std::atomic<bool>* stop) {
    auto model = std::make_unique<Model>(readRequest(data, j));
    int threads = (int)j["threads"].num();
    if (threads < 1) threads = std::max(1, (int)std::thread::hardware_concurrency() - 1);
    auto solver = std::make_unique<Solver>(*model, threads);
    solver->stop = stop;
    State given;
    if (j["from"]) { given = readState(j["from"], *model); solver->given = &given; }
    solver->explore();
    solver->solve();
    solver->count();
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
        for (auto& h : j["from"]["mods"].list) {
            int mod = (int)h["mod"].num(-1);
            mine.has.push_back({mod, (int)h["tier"].num(1) - 1, mod >= 0 ? m.q.item.mods.at(mod).side : h["side"].str() == "suffix", mod >= 0 ? sim.family[mod] : 255, (bool)h["desecrated"], (bool)h["crafted"], (bool)h["fractured"]});
        }
        sim.given = &mine;
    }
    auto began = std::chrono::steady_clock::now();
    auto runs = sim.many((int)j["runs"].num(2000), j["seconds"].num(1.5), (uint64_t)j["seed"].num(1));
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
    for (auto& mod : m.q.item.mods) for (auto& t : mod.tiers) if (!mod.desecrated && !mod.only && t.level <= m.q.level) { weight[mod.side] += t.weight; if (t.source == "unknown") unknown[mod.side] += t.weight; }
    for (auto& t : m.q.targets) {
        auto& mod = m.q.item.mods[t.mod];
        bool a = false, b = false;
        for (int i = 0; i <= t.tier; i++) { a |= mod.tiers[i].source == "unknown"; b |= mod.tiers[i].source == "borrowed"; }
        if (a) guessed.raw(number(t.mod)); else if (b) borrowed.raw(number(t.mod));
    }
    Out want('['), out('{');
    for (auto& t : m.q.targets) want.raw("[" + number(t.mod) + "," + number(t.tier + 1) + "]");
    out.put("ok", "true").str("item", m.q.item.id).num("level", m.q.level).put("want", want.done()).num("cost", currency).num("with_effort", v.fresh).num("clicks", clicks).num("bases", v.bases)
        .str("start", first.name).put("simulated", simulated.done()).put("materials", shopping.done()).put("stages", stages(m, v)).put("guessed", guessed.done()).put("borrowed", borrowed.done())
        .num("unknown_prefixes", weight[0] ? unknown[0] / weight[0] : 0).num("unknown_suffixes", weight[1] ? unknown[1] / weight[1] : 0)
        .num("items", (double)v.n).num("moves", (double)v.what.size()).num("threads", threads).num("explore_seconds", v.seconds[0]).num("solve_seconds", v.seconds[1]);
    if (v.given) {
        Out from('{');
        from.put("have", describe(m, given));
        outlook(from, v, v.find(given));
        out.put("from", from.done());
    }
    solver->given = nullptr;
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

// Every way on from an item, the cheapest first: what it costs, what can come of it, and what
// finishing costs on average if it's used now and the best ways after that.
static std::string nextMove(const Json& j, const Session& session) {
    if (!session.solver) throw std::runtime_error("Solve a craft first");
    auto& m = *session.model;
    auto& v = *session.solver;
    Out out('{'), ways('[');
    out.put("ok", "true");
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
    State s = readState(j, m);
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
            one.put("move", describe(m, m.moves[v.what[k]])).num("left", x).num("spend", v.spending(k)).num("ruined", v.ruined[k]).put("outcomes", outcomes(m, v, std::move(list)));
            ways.raw(one.done());
        }
    }
    return out.num("fresh", v.fresh).num("fresh_spend", v.freshSpend).put("ways", ways.done()).done();
}

int main(int argc, char** argv) {
#ifdef _WIN32
    SetPriorityClass(GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS);  // the game goes first
#endif
    std::ios::sync_with_stdio(false);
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
    for (std::string line; std::getline(std::cin, line);) {
        if (line.find_first_not_of(" \r\t") == std::string::npos) continue;
        std::string id;
        try {
            auto j = std::make_shared<Json>(Json::parse(line));
            if (auto& n = (*j)["id"]; n) id = "\"id\":" + number(n.num()) + ",";
            std::string cmd = (*j)["cmd"].str("solve");
            if (cmd == "quit") { finish(true); return 0; }
            if (cmd == "stop") { finish(true); say("{" + id + "\"ok\":true}"); continue; }
            finish(cmd == "solve");  // a new craft replaces the one that's being worked on
            if (cmd == "next") say("{" + id + nextMove(*j, session).substr(1));
            else if (cmd == "solve") worker = std::thread([&, j, id] {
                try { say("{" + id + solve(data, *j, session, &stop).substr(1)); }
                catch (Cancelled&) { failed(id, "stopped"); }
                catch (std::exception& e) { failed(id, e.what()); }
            });
            else throw std::runtime_error("There's no command called " + cmd);
        } catch (std::exception& e) { failed(id, e.what()); }
    }
    finish(false);
    return 0;
}
