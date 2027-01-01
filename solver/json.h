// A small JSON reader and the few helpers needed to write it.
#pragma once
#include <charconv>
#include <cstdint>
#include <cstdio>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

struct Json {
    enum Kind { Null, Bool, Number, Text, List, Map } kind = Null;
    double number = 0;
    std::string text;
    std::vector<Json> list;
    std::vector<std::pair<std::string, Json>> map;

    const Json* find(std::string_view key) const {
        for (auto& [name, value] : map) if (name == key) return &value;
        return nullptr;
    }
    const Json& operator[](std::string_view key) const {
        static const Json none;
        auto* hit = find(key);
        return hit ? *hit : none;
    }
    explicit operator bool() const { return kind != Null && !((kind == Bool || kind == Number) && !number); }
    double num(double otherwise = 0) const { return kind == Number || kind == Bool ? number : otherwise; }
    std::string str(std::string otherwise = "") const { return kind == Text ? text : otherwise; }

    static Json parse(std::string_view s) {
        Reader r{s, 0};
        Json out = r.value();
        r.space();
        if (r.at != s.size()) throw std::runtime_error("JSON: something after the end");
        return out;
    }

private:
    struct Reader {
        std::string_view s;
        size_t at;
        int depth = 0;
        [[noreturn]] void fail() const { throw std::runtime_error("JSON: can't read it at " + std::to_string(at)); }
        void space() { while (at < s.size() && (s[at] == ' ' || s[at] == '\n' || s[at] == '\r' || s[at] == '\t')) ++at; }
        bool take(char c) { space(); if (at < s.size() && s[at] == c) { ++at; return true; } return false; }
        void word(std::string_view w) { if (s.substr(at, w.size()) != w) fail(); at += w.size(); }
        unsigned hex() {
            if (at + 4 > s.size()) fail();
            unsigned v = 0;
            auto r = std::from_chars(s.data() + at, s.data() + at + 4, v, 16);
            if (r.ptr != s.data() + at + 4) fail();
            at += 4;
            return v;
        }
        std::string string() {
            std::string out;
            while (true) {
                if (at >= s.size()) fail();
                char c = s[at++];
                if (c == '"') return out;
                if (c != '\\') { out += c; continue; }
                if (at >= s.size()) fail();
                c = s[at++];
                switch (c) {
                    case 'n': out += '\n'; break;
                    case 't': out += '\t'; break;
                    case 'r': out += '\r'; break;
                    case 'b': out += '\b'; break;
                    case 'f': out += '\f'; break;
                    case 'u': {
                        unsigned v = hex();
                        if (v >= 0xD800 && v < 0xDC00 && s.substr(at, 2) == "\\u") { at += 2; v = 0x10000 + ((v - 0xD800) << 10) + (hex() - 0xDC00); }
                        if (v < 0x80) out += char(v);
                        else if (v < 0x800) { out += char(0xC0 | v >> 6); out += char(0x80 | (v & 63)); }
                        else if (v < 0x10000) { out += char(0xE0 | v >> 12); out += char(0x80 | (v >> 6 & 63)); out += char(0x80 | (v & 63)); }
                        else { out += char(0xF0 | v >> 18); out += char(0x80 | (v >> 12 & 63)); out += char(0x80 | (v >> 6 & 63)); out += char(0x80 | (v & 63)); }
                        break;
                    }
                    default: out += c;
                }
            }
        }
        Json value() {
            space();
            if (at >= s.size() || depth > 64) fail();
            Json j;
            char c = s[at];
            if (c == '{') {
                ++at; ++depth; j.kind = Map;
                if (!take('}')) do {
                    if (!take('"')) fail();
                    std::string key = string();
                    if (!take(':')) fail();
                    j.map.emplace_back(std::move(key), value());
                } while (take(',') || (take('}') ? false : (fail(), false)));
                --depth;
            } else if (c == '[') {
                ++at; ++depth; j.kind = List;
                if (!take(']')) do j.list.push_back(value()); while (take(',') || (take(']') ? false : (fail(), false)));
                --depth;
            } else if (c == '"') { ++at; j.kind = Text; j.text = string(); }
            else if (c == 't') { word("true"); j.kind = Bool; j.number = 1; }
            else if (c == 'f') { word("false"); j.kind = Bool; }
            else if (c == 'n') word("null");
            else {
                j.kind = Number;
                auto r = std::from_chars(s.data() + at, s.data() + s.size(), j.number);
                if (r.ec != std::errc()) fail();
                at = r.ptr - s.data();
            }
            return j;
        }
    };
};

inline std::string quote(std::string_view s) {
    std::string out = "\"";
    for (char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += c; }
        else if (c == '\n') out += "\\n";
        else if ((unsigned char)c < 32) { char b[8]; snprintf(b, sizeof b, "\\u%04x", c); out += b; }
        else out += c;
    }
    return out + '"';
}
inline std::string number(double v) {
    char b[40];
    snprintf(b, sizeof b, "%.6g", v);
    return b;
}
// Builds {"a":1,...} or [1,...] piece by piece.
struct Out {
    std::string s;
    char close;
    explicit Out(char open) : s(1, open), close(open == '{' ? '}' : ']') {}
    Out& raw(std::string_view v) { if (s.size() > 1) s += ','; s += v; return *this; }
    Out& put(std::string_view key, std::string_view rawValue) { return raw(quote(key) + ":" + std::string(rawValue)); }
    Out& num(std::string_view key, double v) { return put(key, number(v)); }
    Out& str(std::string_view key, std::string_view v) { return put(key, quote(v)); }
    std::string done() const { return s + close; }
};
