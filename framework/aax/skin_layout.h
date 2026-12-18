// skin_layout.h - the MPC skin, flattened by tools/skin_to_layout.py, plus the window logic that does not
// depend on the operating system (what to draw for a value, what a click does). The Mac view
// (mpc_aax_gui_mac.mm) only paints and forwards mouse events.
//
// SPDX-License-Identifier: MIT

#pragma once

#include "mpc_plugin.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

namespace mpcskin {

enum class Kind { Image, Film, Knob, Button, Label, Menu };

struct Elem
{
    Kind kind = Kind::Image;
    std::string file, fileOff;     // image / film strip / button on+off
    int frames = 1;
    float x = 0, y = 0, w = 0, h = 0;
    int param = -1;
    int buttonId = 1, group = 1;
    std::string labelKind;         // Value | Name | Text
    uint32_t colour = 0xffffffff;  // AARRGGBB
    float fontHeight = 20.0f;
    int justH = 1;                 // 0 left, 1 centre, 2 right
    std::string text;
    bool contains(float px, float py) const { return px >= x && py >= y && px < x + w && py < y + h; }
};

struct Tab { std::string name; uint32_t bg = 0xff000000; std::vector<Elem> elems; };

struct Skin
{
    int width = 1280, height = 628;
    std::vector<Tab> tabs;

    bool load(const std::string& path)
    {
        FILE* f = std::fopen(path.c_str(), "rb");
        if (f == nullptr) return false;
        tabs.clear();
        char line[2048];
        while (std::fgets(line, sizeof(line), f) != nullptr)
        {
            std::vector<std::string> v;
            std::string cur;
            for (const char* q = line; *q && *q != '\n' && *q != '\r'; ++q)
            {
                if (*q == '\t') { v.push_back(cur); cur.clear(); } else cur += *q;
            }
            v.push_back(cur);
            if (v.empty()) continue;
            const std::string& t = v[0];
            auto F = [&](size_t i) { return i < v.size() ? (float)std::atof(v[i].c_str()) : 0.0f; };
            auto I = [&](size_t i) { return i < v.size() ? std::atoi(v[i].c_str()) : 0; };
            auto S = [&](size_t i) { return i < v.size() ? v[i] : std::string(); };
            if (t == "size") { width = I(1); height = I(2); continue; }
            if (t == "tab") { Tab tb; tb.name = S(1); tb.bg = (uint32_t)std::strtoul(S(2).c_str(), nullptr, 16); tabs.push_back(tb); continue; }
            if (tabs.empty()) tabs.push_back(Tab());
            Elem e;
            if (t == "img") { e.kind = Kind::Image; e.file = S(1); e.x = F(2); e.y = F(3); e.w = F(4); e.h = F(5); }
            else if (t == "film" || t == "knob")
            {
                e.kind = t == "film" ? Kind::Film : Kind::Knob;
                e.file = S(1); e.frames = I(2) > 0 ? I(2) : 1; e.x = F(3); e.y = F(4); e.w = F(5); e.h = F(6); e.param = I(7);
            }
            else if (t == "button")
            {
                e.kind = Kind::Button; e.file = S(1); e.fileOff = S(2);
                e.x = F(3); e.y = F(4); e.w = F(5); e.h = F(6); e.param = I(7); e.buttonId = I(8); e.group = I(9) > 0 ? I(9) : 1;
            }
            else if (t == "label")
            {
                e.kind = Kind::Label; e.labelKind = S(1); e.x = F(2); e.y = F(3); e.w = F(4); e.h = F(5); e.param = I(6);
                e.colour = (uint32_t)std::strtoul(S(7).c_str(), nullptr, 16); e.fontHeight = F(8);
                const std::string j = S(9);
                e.justH = j.find("left") != std::string::npos ? 0 : (j.find("right") != std::string::npos ? 2 : 1);
                e.text = S(10);
            }
            else if (t == "menu") { e.kind = Kind::Menu; e.x = F(1); e.y = F(2); e.w = F(3); e.h = F(4); e.param = I(5); }
            else continue;
            tabs.back().elems.push_back(e);
        }
        std::fclose(f);
        return !tabs.empty();
    }
};

// ------------------------------------------------------------------------------------------------
// What to show / what a click means, for a given plugin
// ------------------------------------------------------------------------------------------------
inline bool validParam(const mpc::Plugin& p, int i) { return i >= 0 && i < p.numParams(); }

inline int filmFrame(const mpc::Plugin& p, const Elem& e)
{
    if (!validParam(p, e.param) || e.frames <= 1) return 0;
    int f = (int)(p.getNormalised(e.param) * (float)(e.frames - 1) + 0.5f);
    return f < 0 ? 0 : (f >= e.frames ? e.frames - 1 : f);
}

inline bool buttonOn(const mpc::Plugin& p, const Elem& e)
{
    if (!validParam(p, e.param)) return false;
    if (e.group <= 1) return p.getNormalised(e.param) >= 0.5f;
    return p.getInt(e.param) == e.buttonId;
}

// normalised value a click on this button sets
inline float buttonClickValue(const mpc::Plugin& p, const Elem& e)
{
    if (!validParam(p, e.param)) return 0.0f;
    const mpc::Param& pr = p.param(e.param);
    if (e.group <= 1) return p.getNormalised(e.param) >= 0.5f ? 0.0f : 1.0f;
    return pr.toNormalised((float)e.buttonId);
}

inline std::string valueText(mpc::Plugin& p, int i)
{
    if (!validParam(p, i)) return std::string();
    std::string s = p.displayText(i);
    const mpc::Param& pr = p.param(i);
    if (!pr.unit.empty() && pr.kind != mpc::Param::Kind::Choice && pr.kind != mpc::Param::Kind::Bool)
        s += (pr.unit == "%" ? "" : " ") + pr.unit;
    return s;
}

inline std::string labelText(mpc::Plugin& p, const Elem& e)
{
    if (e.labelKind == "Name") return validParam(p, e.param) ? p.param(e.param).name : e.text;
    if (e.labelKind == "Value") return valueText(p, e.param);
    return e.text;
}

// the list a menu shows, and the normalised value for picking entry k
inline std::vector<std::string> menuItems(const mpc::Plugin& p, int i)
{
    std::vector<std::string> out;
    if (!validParam(p, i)) return out;
    const mpc::Param& pr = p.param(i);
    if (pr.kind == mpc::Param::Kind::Choice) return pr.choices;
    if (pr.kind == mpc::Param::Kind::Bool) return {"Off", "On"};
    if (pr.kind == mpc::Param::Kind::Int && pr.max - pr.min <= 256)
        for (int v = (int)pr.min; v <= (int)pr.max; ++v) out.push_back(std::to_string(v));
    return out;
}
inline float menuPickValue(const mpc::Plugin& p, int i, int k)
{
    const mpc::Param& pr = p.param(i);
    if (pr.kind == mpc::Param::Kind::Int) return pr.toNormalised(pr.min + (float)k);
    return pr.toNormalised((float)k);
}
inline int menuCurrent(const mpc::Plugin& p, int i)
{
    const mpc::Param& pr = p.param(i);
    return pr.kind == mpc::Param::Kind::Int ? p.getInt(i) - (int)pr.min : p.getInt(i);
}

// top-most element under the mouse that reacts to it (knob, button, menu), or -1
inline int hitTest(const Tab& t, float x, float y)
{
    for (int k = (int)t.elems.size() - 1; k >= 0; --k)
    {
        const Elem& e = t.elems[(size_t)k];
        if ((e.kind == Kind::Knob || e.kind == Kind::Button || e.kind == Kind::Menu) && e.param >= 0 && e.contains(x, y)) return k;
    }
    return -1;
}

// knob drag: pixels moved up -> new normalised value (fine = shift held)
inline float dragValue(float startNorm, float pixelsUp, bool fine)
{
    float v = startNorm + pixelsUp / (fine ? 1000.0f : 250.0f);
    return v < 0.0f ? 0.0f : (v > 1.0f ? 1.0f : v);
}

} // namespace mpcskin
