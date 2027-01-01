// Part of Model: a step the player thinks up, as the names of the materials they'd use.

struct Step {
    std::vector<Move> moves;  // what it can mean. The one that fits the item counts
    std::string start;  // or what it does to a white base
    bool whittle = false;  // the lowest modifier goes
    std::vector<std::string> unpriced;
};

static std::string either(int side, const char* a, const char* b) { return side ? b : a; }

// Throws the reason if these can't be used together on this kind of item.
Step step(std::vector<std::string> names) {
    Step out;
    Move m{.kind = Kind::Annul};
    auto has = [&](const std::string& name) { auto at = std::find(names.begin(), names.end(), name); if (at == names.end()) return false; names.erase(at); return true; };
    auto ends = [](const std::string& s, const std::string& with) { return s.size() >= with.size() && s.compare(s.size() - with.size(), with.size(), with) == 0; };
    auto fail = [](const std::string& why) { throw std::runtime_error(why); };
    for (auto& name : names) {
        double p = price(name);
        if (p < 0) out.unpriced.push_back(name);
        double uses = 1;
        for (auto& c : q.item.catalysts) if (c.second == name) uses = q.catalysts;
        m.cost += std::max(0., p) * uses;
        m.materials.push_back({name, uses});
    }
    auto sides = [&](const std::string& what) {
        bool a = has("Omen of Sinistral " + what), b = has("Omen of Dextral " + what);
        if (a && b) fail("Those two omens ask for opposite sides. Use one of them");
        m.side = a ? 0 : b ? 1 : -1;
    };
    // The one thing that changes the item. Everything else has to be an omen that goes with it.
    std::string main;
    std::vector<std::string> mains;
    for (auto& name : names) if (name.rfind("Omen of ", 0) && std::none_of(q.item.catalysts.begin(), q.item.catalysts.end(), [&](auto& c) { return c.second == name; })) mains.push_back(name);
    bool abyss = mains.size() == 2 && std::count(mains.begin(), mains.end(), "Essence of the Abyss");
    if (mains.empty()) fail("Omens and catalysts do nothing alone. Add the orb, essence or bone they change");
    if (mains.size() > (abyss ? 2 : 1)) fail("Use these one at a time: " + mains[0] + " first, then " + mains[1]);
    main = abyss && mains[0] == "Essence of the Abyss" ? mains[1] : mains[0];
    for (auto& name : mains) has(name);
    static const int BLUE[3] = {0, 44, 70}, RARE[3] = {0, 35, 50};
    int grade = main.rfind("Greater ", 0) == 0 ? 1 : main.rfind("Perfect ", 0) == 0 ? 2 : 0;
    std::string plain = grade ? main.substr(8) : main;
    bool found = true;
    if (plain == "Orb of Transmutation") out.start = main;
    else if (main == "Orb of Alchemy") { out.start = main; m.kind = Kind::Alchemy; out.moves = {m}; }
    else if (plain == "Orb of Augmentation") { m.kind = Kind::Augment; m.pool = pool(BLUE[grade]); out.moves = {m}; }
    else if (main == "Orb of Annulment") {
        if (has("Omen of Light")) m.kind = Kind::AnnulDesecrated; else sides("Annulment");
        out.moves = {m};
    } else if (main == "Fracturing Orb") { m.kind = Kind::Fracture; out.moves = {m}; }
    else if (plain == "Regal Orb") { m.kind = Kind::Regal; m.pool = pool(RARE[grade]); out.moves = {m}; }
    else if (plain == "Chaos Orb") {
        m.kind = Kind::Chaos;
        m.pool = pool(RARE[grade]);
        out.whittle = has("Omen of Whittling");
        sides("Erasure");
        out.moves = {m};
    } else if (plain == "Exalted Orb") {
        std::string tag;
        if (has("Omen of Catalysing Exaltation")) {
            for (auto& c : q.item.catalysts) if (tag.empty() && has(c.second)) tag = c.first;
            if (tag.empty()) fail("Omen of Catalysing Exaltation uses up the item's quality. Add the catalyst you'd use");
        }
        m.pool = pool(RARE[grade], tag);
        m.kind = has("Omen of Greater Exaltation") ? Kind::ExaltTwo : Kind::Exalt;
        sides("Exaltation");
        out.moves = {m};
        // The same with all the quality an item can have
        std::vector<std::pair<int, bool>> more;
        if (!tag.empty() && q.more) more.push_back({q.more, false});
        if (!tag.empty()) for (auto& e : q.item.essences) if (gives(e)) more.push_back({q.more + 20, true});
        for (auto [extra, quality] : more) {
            m.pool = pool(RARE[grade], tag, extra);
            m.quality = quality;
            for (auto& [name, uses] : m.materials) if (uses > 1) { m.cost += std::max(0., price(name)) * (q.usesAt(extra) - uses); uses = q.usesAt(extra); }
            out.moves.push_back(m);
        }
    } else if (main == RUNES[0] || main == RUNES[1]) {
        m.kind = Kind::Socket;
        m.target = main == RUNES[0] ? FOURTH_SUFFIX : SECOND_CRAFTED;
        if (!(q.runes & m.target)) fail("Solve the craft with " + main + " allowed first");
        out.moves = {m};
    } else found = false;
    for (int g = 0; g < 3 && !found; g++) if (!q.item.forge[g].empty() && q.item.forge[g] == main) {
        m.kind = Kind::Forge;
        m.pool = pool(RARE[g]);
        for (int s : {0, 1}) { m.side = s; out.moves.push_back(m); }
        found = true;
    }
    if (!found) for (auto& e : q.item.essences) if (e.name == main) {
        auto& mod = q.item.mods[e.mod];
        m.kind = e.swap ? Kind::Swap : Kind::UpgradeEssence;
        m.junk = mod.side;
        m.quality = gives(e);
        for (int i = 0; i < n; i++) {
            auto& t = q.item.mods[q.targets[i].mod];
            if (q.targets[i].mod == e.mod) { m.target = i; m.value = e.tier <= q.targets[i].tier ? 1 : 2; }
            else if (!t.desecrated && t.side == mod.side && t.family == mod.family) { m.target = i; m.value = 2; }
        }
        if (e.swap) sides("Crystallisation");
        out.moves = {m};
        found = true;
        break;
    }
    if (!found && !q.item.bone.empty() && ends(main, " " + q.item.bone)) {
        bool ancient = main.rfind("Ancient ", 0) == 0;
        if (main.rfind("Altered ", 0) == 0) fail("The planner doesn't know what " + main + " does yet");
        if (main.rfind("Gnawed ", 0) == 0 && q.level > 64) fail(main + " only works on items up to level 64");
        static const char* LORD[3] = {"Omen of the Liege", "Omen of the Blackblooded", "Omen of the Sovereign"};
        m.pool = pool(ancient ? 40 : 0);
        int omens = 0;
        if (has("Omen of Abyssal Echoes")) { m.echo = 1; omens++; }
        for (int l = 0; l < 3; l++) if (has(LORD[l])) {
            if (!q.item.liches) fail(std::string(LORD[l]) + " does nothing on this kind of item");
            m.lich = l;
            omens++;
        }
        if (abyss) {
            if (ancient) fail("The planner doesn't know what Essence of the Abyss does with an Ancient bone yet");
            m.pool = pool(int(.4 * q.level + .5));
            sides("Crystallisation");
            m.kind = Kind::AbyssBone;
            out.moves = {m};
        } else {
            sides("Necromancy");
            omens += m.side >= 0;
            m.kind = Kind::Bone;
            out.moves = {m};
            m.kind = Kind::BoneReplace;
            out.moves.push_back(m);
        }
        if (omens > 1) fail("Only one abyss omen works at a time");
        found = true;
    }
    if (!found) {
        if (main == "Essence of the Abyss") fail("Essence of the Abyss marks the item for the next bone. Add the bone to it");
        if (main == "Vaal Orb") fail("A Vaal Orb corrupts the item, and then nothing can be changed any more. Keep it for a finished item");
        if (main == "Divine Orb") fail("A Divine Orb only rolls the numbers again. The modifiers and their tiers stay");
        if (ends(main, " Flux")) fail("The planner can't work with fluxes yet");
        for (const char* bone : {" Rib", " Jawbone", " Collarbone", " Cranium"}) if (ends(main, bone)) fail(main + " doesn't work on this kind of item");
        if (main.find("Essence of ") != std::string::npos || ends(main, " Alloy")) fail(main + " has no modifier for this kind of item");
        fail(price(main) < 0 ? "There's no crafting material called " + main : main + " doesn't add or remove modifiers on this kind of item");
    }
    if (!names.empty()) fail(names[0] + " does nothing with " + main);
    for (auto& k : out.moves) if (!cap && k.kind != Kind::Augment && k.kind != Kind::Annul) fail("This kind of item can't be rare");
    for (auto& k : out.moves) k.effort = q.effort * (k.kind == Kind::Bone || k.kind == Kind::BoneReplace || k.kind == Kind::AbyssBone ? 5 : k.materials.size() > 2 && k.materials.back().second > 1 ? 9 : 1);
    return out;
}

// Why the game won't let you use a move on an item. Empty if it will.
std::string why(const State& x, const Move& m) const {
    int c[2] = {count(x, 0), count(x, 1)}, all = c[0] + c[1], full = room(x, 0) + room(x, 1), loose = all - (x.fractured > 0);
    static const char* FULL[2] = {"The prefixes are full", "The suffixes are full"};
    std::string gives = m.target >= 0 && x.t[m.target] ? "The item already has a modifier of the kind this gives" : "";
    switch (m.kind) {
        case Kind::Alchemy: return x.rare ? "Only works on a white or blue item" : "";
        case Kind::Augment: return x.rare ? "Only works on a blue item" : all >= full ? "This blue item has no room for another modifier" : "";
        case Kind::Regal: case Kind::UpgradeEssence: return x.rare ? "Only works on a blue item" : !all ? "The item needs a modifier first" : gives;
        case Kind::AnnulDesecrated: return x.desecrated ? "" : "Omen of Light needs a desecrated modifier, and this item has none";
        case Kind::Annul:
            if (!x.rare && m.side >= 0) return "This omen needs a rare item";
            [[fallthrough]];
        case Kind::Chaos:
            if (m.kind == Kind::Chaos && !x.rare) return "Only works on a rare item";
            if (!loose) return all ? "The only modifier is fractured, so it can't be removed" : "There's no modifier to remove";
            if (m.side >= 0 && c[m.side] - (x.fractured && sideOf(x.fractured) == m.side) < 1) return "There's no " + either(m.side, "prefix", "suffix") + " it could remove";
            return "";
        case Kind::Exalt: case Kind::ExaltTwo: {
            int need = m.kind == Kind::ExaltTwo ? 2 : 1;
            if (!x.rare) return "Only works on a rare item";
            if (m.quality && !(x.runes & MORE_QUALITY)) return "This item's quality stops at " + std::to_string(20 + q.more) + "%";
            if (m.side >= 0 && c[m.side] > room(x, m.side) - need) return need == 1 ? FULL[m.side] : "It needs two open " + either(m.side, "prefixes", "suffixes");
            return all > full - need ? need == 1 ? "The item is full" : "It needs two open places" : "";
        }
        case Kind::Bone: case Kind::BoneReplace:
            if (!x.rare) return "Only works on a rare item";
            if (x.desecrated) return "The item already has a desecrated modifier. Remove it first, for sure with an Orb of Annulment and an Omen of Light";
            if (m.side >= 0 && c[m.side] >= room(x, m.side) && all < full) return FULL[m.side];
            return !loose ? "There's no modifier to remove" : "";
        case Kind::AbyssBone:
            if (!x.rare) return "Only works on a rare item";
            if (x.desecrated) return "Nobody has tested this on an item that already has a desecrated modifier";
            [[fallthrough]];
        case Kind::Swap:
            if (!x.rare) return "Only works on a rare item";
            if (!canCraft(x)) return x.runes & SECOND_CRAFTED ? "The item already has two modifiers from essences or alloys" : "The item already has a modifier from an essence or alloy. It can only have one, or two with Astrid's Creativity";
            if (!loose) return "There's no modifier to remove";
            if (m.side >= 0 && c[m.side] - (x.fractured && sideOf(x.fractured) == m.side) < 1) return "There's no " + either(m.side, "prefix", "suffix") + " it could remove";
            if (!gives.empty()) return gives;
            if (m.quality && x.fractured) return "This gives a fractured modifier, and the item already has one";
            if (m.kind == Kind::Swap) if (int s = m.target >= 0 ? sides[m.target] : m.junk; c[s] >= room(x, s) && m.side != s)
                return std::string(FULL[s]) + ", and this gives " + either(s, "a prefix", "a suffix") + ". Add Omen of " + either(s, "Sinistral", "Dextral") + " Crystallisation";
            return "";
        case Kind::Fracture:
            return !x.rare ? "Only works on a rare item" : x.fractured ? "The item already has a fractured modifier" : all - (x.desecrated > 0) < 4 ? "It needs 4 modifiers, not counting a desecrated one" : "";
        case Kind::Socket: return x.runes & m.target ? "The item already has this rune" : !x.rare ? "Socket it once the item is rare" : "";
        case Kind::Forge:
            return !x.rare ? "Only works on a rare item" : x.fractured ? "The item already has a fractured modifier" : x.junk[m.side] ? "" : "There's no unwanted " + either(m.side, "prefix", "suffix") + " to replace";
    }
    return "";
}
int sideOf(int mark) const { return mark < 3 ? mark - 1 : sides[mark - 3]; }

// Every set of materials step() knows for this item, the thing that changes the item first.
std::vector<std::vector<std::string>> steps() const {
    std::vector<std::vector<std::string>> out;
    auto with = [&](std::vector<std::string> main, std::vector<std::vector<std::string>> omens) {
        if (std::any_of(main.begin(), main.end(), [&](auto& name) { return price(name) < 0; })) return;
        out.push_back(main);
        for (auto& o : omens) if (std::none_of(o.begin(), o.end(), [&](auto& name) { return price(name) < 0; })) { auto all = main; all.insert(all.end(), o.begin(), o.end()); out.push_back(all); }
    };
    auto two = [](const std::string& what) { return std::vector<std::vector<std::string>>{{"Omen of Sinistral " + what}, {"Omen of Dextral " + what}}; };
    for (std::string g : {"", "Greater ", "Perfect "}) { with({g + "Orb of Transmutation"}, {}); with({g + "Orb of Augmentation"}, {}); }
    if (cap) {
        with({"Orb of Alchemy"}, {});
        for (std::string g : {"", "Greater ", "Perfect "}) with({g + "Regal Orb"}, {});
        for (std::string g : {"", "Greater ", "Perfect "}) {
            auto omens = two("Exaltation");
            omens.push_back({"Omen of Greater Exaltation"});
            for (auto& o : two("Exaltation")) omens.push_back({o[0], "Omen of Greater Exaltation"});
            for (auto& c : q.item.catalysts) { omens.push_back({"Omen of Catalysing Exaltation", c.second}); for (auto& o : two("Exaltation")) omens.push_back({o[0], "Omen of Catalysing Exaltation", c.second}); }
            with({g + "Exalted Orb"}, omens);
        }
        for (std::string g : {"", "Greater ", "Perfect "}) { auto omens = two("Erasure"); omens.push_back({"Omen of Whittling"}); with({g + "Chaos Orb"}, omens); }
    }
    auto annul = two("Annulment");
    annul.push_back({"Omen of Light"});
    with({"Orb of Annulment"}, cap ? annul : std::vector<std::vector<std::string>>{});
    if (!cap) return out;
    with({"Fracturing Orb"}, {});
    for (int k : {0, 1}) if (q.runes >> k & 1) with({RUNES[k]}, {});
    if (!q.item.bone.empty()) for (std::string g : {"Gnawed ", "Preserved ", "Ancient "}) {
        if (g[0] == 'G' && q.level > 64) continue;
        auto omens = two("Necromancy");
        omens.push_back({"Omen of Abyssal Echoes"});
        if (q.item.liches) for (const char* o : {"Omen of the Liege", "Omen of the Blackblooded", "Omen of the Sovereign"}) omens.push_back({o});
        with({g + q.item.bone}, omens);
        if (g[0] == 'A') continue;
        auto marks = two("Crystallisation");
        marks.push_back({"Omen of Abyssal Echoes"});
        for (auto& o : two("Crystallisation")) marks.push_back({o[0], "Omen of Abyssal Echoes"});
        with({g + q.item.bone, "Essence of the Abyss"}, marks);
    }
    for (auto& e : q.item.essences) with({e.name}, e.swap ? two("Crystallisation") : std::vector<std::vector<std::string>>{});
    for (int g = 0; g < 3; g++) if (!q.item.forge[g].empty()) with({q.item.forge[g]}, {});
    return out;
}
