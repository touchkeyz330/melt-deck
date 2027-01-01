// Melt EQ4 - a six-band "broad strokes" EQ: fixed Sub/40/160/650 Hz bells, a 2.5 kHz shelf and a boost-only AIR shelf.
// Original code by Meltdown Empire, MIT licence. Filter formulas: Robert Bristow-Johnson's Audio EQ Cookbook (public domain).
//
// SIGNAL FLOW
//   in -> [input meter] -> SUB 10 Hz bell -> 40 Hz bell -> 160 Hz bell -> 650 Hz bell -> 2.5 kHz shelf
//      -> AIR shelf (2.5 / 5 / 10 / 15 / 20 / 40 kHz, boost only) -> Level Trim -> [output meter, peak/signal LEDs] -> out
//   The bands are very wide and gentle, for shaping the whole sound rather than fixing one frequency.
//   IN/OUT crossfades to the dry signal. Zero latency.
//
// THE KNOBS
//   The band knobs turn from -5 to +5 like the scale printed round them, but the boost side is much stronger than
//   the cut side: full left = -4.5 dB (the 2.5 kHz shelf: -8 dB), full right = +15 dB. AIR GAIN 0..10 = 0..+15 dB.
//   An AIR corner above what the sample rate can carry (40 kHz at 44.1/48 kHz) becomes the part of that wide shelf
//   that reaches into the audible top octave, as an analog shelf would.

#include "mpc_plugin.h"
#include "dsp/math.h"

#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>

namespace {

struct Coeffs { float b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0; };
struct State
{
    float z1 = 0, z2 = 0;
    inline float run(const Coeffs& c, float x)
    {
        const float y = c.b0 * x + z1;
        z1 = c.b1 * x - c.a1 * y + z2;
        z2 = c.b2 * x - c.a2 * y;
        return y;
    }
    void flush() { if (std::fabs(z1) < 1e-20f) z1 = 0; if (std::fabs(z2) < 1e-20f) z2 = 0; }
    void reset() { z1 = z2 = 0; }
};

Coeffs norm(double b0, double b1, double b2, double a0, double a1, double a2)
{
    Coeffs c; const double i = 1.0 / a0;
    c.b0 = (float)(b0 * i); c.b1 = (float)(b1 * i); c.b2 = (float)(b2 * i); c.a1 = (float)(a1 * i); c.a2 = (float)(a2 * i);
    return c;
}
Coeffs peak(double sr, double hz, double q, double db)
{
    const double w = 2.0 * 3.14159265358979 * hz / sr, c = std::cos(w), al = std::sin(w) / (2.0 * q), A = std::pow(10.0, db / 40.0);
    return norm(1 + al * A, -2 * c, 1 - al * A, 1 + al / A, -2 * c, 1 - al / A);
}
Coeffs highShelf(double sr, double hz, double q, double db)
{
    const double w = 2.0 * 3.14159265358979 * hz / sr, c = std::cos(w), A = std::pow(10.0, db / 40.0), al = std::sin(w) / (2.0 * q), sa = 2.0 * std::sqrt(A) * al;
    return norm(A * ((A + 1) + (A - 1) * c + sa), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - sa),
                (A + 1) - (A - 1) * c + sa, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - sa);
}

// knob position (-5..+5) -> dB. cutDb is the full-left value.
inline float knobDb(float x, float cutDb) { return x >= 0.0f ? x * 3.0f : x * (std::fabs(cutDb) / 5.0f); }

const float kBellHz[4] = {10.0f, 40.0f, 160.0f, 650.0f};
const float kBellQ[4] = {0.70f, 0.60f, 0.60f, 0.60f};
const float kAirHz[7] = {0.0f, 2500.0f, 5000.0f, 10000.0f, 15000.0f, 20000.0f, 40000.0f};

} // namespace

class MeltEQ4 : public mpc::Plugin
{
public:
    enum Params { kTrim = 0, kSub, k40, k160, k650, k2k5, kAirFreq, kAirGain, kIn, kMeterIn, kMeterOut, kPeak, kSignal, kNumParams };

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Melt EQ4";
        i.vendor = "Meltdown Empire";
        i.uniqueId = MPC_FOURCC('M', 'B', '6', 'M');     // == "uid" in plugin.json
        i.version = 1000;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        return i;
    }

    MeltEQ4() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto ui = [](Param p) { p.automatable = false; return p; };
        addParam(floatParam("trim", "Level Trim", -12.0f, 12.0f, 0.0f, "dB", 1));     // 0: harmless
        addParam(floatParam("sub", "Sub", -5.0f, 5.0f, 0.0f, "", 1));
        addParam(floatParam("b40", "40 Hz", -5.0f, 5.0f, 0.0f, "", 1));
        addParam(floatParam("b160", "160 Hz", -5.0f, 5.0f, 0.0f, "", 1));
        addParam(floatParam("b650", "650 Hz", -5.0f, 5.0f, 0.0f, "", 1));
        addParam(floatParam("b2k5", "2.5 kHz", -5.0f, 5.0f, 0.0f, "", 1));
        addParam(choiceParam("airf", "Air Freq", {"Off", "2.5 kHz", "5 kHz", "10 kHz", "15 kHz", "20 kHz", "40 kHz"}, 0));
        addParam(floatParam("airg", "Air Gain", 0.0f, 10.0f, 0.0f, "", 1));
        addParam(boolParam("in", "In", true));
        addParam(ui(floatParam("mtin", "Meter In", 0, 1, 0, "", 3)));
        addParam(ui(floatParam("mtout", "Meter Out", 0, 1, 0, "", 3)));
        addParam(ui(boolParam("peak", "Peak", false)));
        addParam(ui(boolParam("sig", "Signal", false)));

        struct Pre { const char* name; float sub, b40, b160, b650, b2k5; int airf; float airg, trim; };
        const Pre pre[] = {
            {"Flat",            0, 0, 0, 0, 0, 0, 0, 0},
            {"Vocal Air",       0, 0, -0.8f, 0, 0.6f, 4, 4.0f, -1.0f},
            {"Vocal Body",      0, 0, 0.8f, -0.6f, 0.4f, 3, 2.5f, -1.0f},
            {"Master Sheen",    0.5f, 0.3f, 0, -0.3f, 0.2f, 6, 4.0f, -1.5f},
            {"808 Weight",      1.5f, 1.0f, -0.6f, -0.4f, 0, 0, 0, -2.5f},
            {"Kick Thump",      0.6f, 1.2f, -1.0f, 0, 0.5f, 3, 2.0f, -2.0f},
            {"Drum Bus Open",   0.3f, 0.5f, -0.5f, -0.5f, 0.5f, 5, 3.0f, -1.5f},
            {"Dark to Bright",  0, 0, -0.5f, -0.8f, 1.0f, 2, 3.0f, -2.0f},
        };
        for (const Pre& p : pre)
            addProgram(p.name, {p.trim, p.sub, p.b40, p.b160, p.b650, p.b2k5, (float)p.airf, p.airg, 1.0f, 0, 0, 0, 0});
    }

    bool formatValue(int index, float plain, std::string& out) override
    {
        char b[32];
        float db;
        if (index >= kSub && index <= k650) db = knobDb(plain, -4.5f);
        else if (index == k2k5) db = knobDb(plain, -8.0f);
        else if (index == kAirGain) db = plain * 1.5f;
        else if (index == kTrim) db = plain;
        else return false;
        if (std::fabs(db) < 0.05f) out = "0.0 dB";
        else { std::snprintf(b, sizeof b, "%+.1f dB", db); out = b; }
        return true;
    }

    void loadExtraState(const uint8_t*, size_t) override { hold_.store(16); }
    void saveExtraState(std::vector<uint8_t>& out) override { out = {'E', '4', 1}; }

    void prepare(double sampleRate, int) override
    {
        sr_ = sampleRate;
        sm_ = 1.0f - std::exp(-(float)kBlock / (0.03f * (float)sr_));
        inStep_ = (float)kBlock / (0.02f * (float)sr_);
        decay_ = 18.0f / (float)sr_;
        reset();
    }
    void reset() override
    {
        for (auto& ch : st_) for (auto& s : ch) s.reset();
        primed_ = false;
        inMix_ = getBool(kIn) ? 1.0f : 0.0f;
        trimG_ = -1.0f;
        mIn_ = mOut_ = -90.0f; peakHold_ = 0;
    }

    void process(mpc::ProcessContext& ctx) override
    {
        const int nf = ctx.numFrames;
        float* L = ctx.outputs[0];
        float* R = ctx.outputs[ctx.numOutputs > 1 ? 1 : 0];
        const float* iL = ctx.inputs[0];
        const float* iR = ctx.inputs[ctx.numInputs > 1 ? 1 : 0];

        // targets (dB)
        float tg[kStages];
        for (int b = 0; b < 4; ++b) tg[b] = knobDb(mpc::clamp(get(kSub + b), -5.0f, 5.0f), -4.5f);
        tg[4] = knobDb(mpc::clamp(get(k2k5), -5.0f, 5.0f), -8.0f);
        // a new AIR frequency: glide the AIR boost down, switch while it's silent, glide back up (no click)
        const int airf = mpc::clamp(getInt(kAirFreq), 0, 6);
        if (airf != airf_ && (!primed_ || cur_[5] < 0.05f)) airf_ = airf;
        tg[5] = (airf != airf_ || airf_ == 0) ? 0.0f : mpc::clamp(get(kAirGain), 0.0f, 10.0f) * 1.5f;
        const float trimT = mpc::dsp::dbToGain(get(kTrim));
        if (trimG_ < 0.0f) trimG_ = trimT;
        const bool in = getBool(kIn);

        float pkIn = 0.0f, pkOut = 0.0f;
        for (int off = 0; off < nf; off += kBlock)
        {
            const int m = std::min(kBlock, nf - off);
            // glide the gains, redesign when they move
            bool redo = !primed_;
            for (int k = 0; k < kStages; ++k)
            {
                if (!primed_) cur_[k] = tg[k];
                else if (std::fabs(tg[k] - cur_[k]) > 1e-3f)
                {
                    cur_[k] += (tg[k] - cur_[k]) * sm_;
                    if (std::fabs(tg[k] - cur_[k]) < 2e-3f) cur_[k] = tg[k];
                    redo = true;
                }
            }
            if (airf != airf_ && cur_[5] < 0.05f)
            {
                airf_ = airf; redo = true;
                tg[5] = airf_ == 0 ? 0.0f : mpc::clamp(get(kAirGain), 0.0f, 10.0f) * 1.5f;
            }
            for (int k = 0; k < kStages; ++k) { prev_[k] = c_[k]; prevFlat_[k] = flat_[k]; }
            if (redo) { design(); if (!primed_) for (int k = 0; k < kStages; ++k) { prev_[k] = c_[k]; prevFlat_[k] = flat_[k]; } primed_ = true; }
            bool glide[kStages];
            for (int k = 0; k < kStages; ++k) glide[k] = redo && std::memcmp(&prev_[k], &c_[k], sizeof(Coeffs)) != 0;
            const float g0 = trimG_, g1 = trimG_ + (trimT - trimG_) * sm_;
            trimG_ = g1;
            const float e0 = inMix_, e1 = in ? std::min(1.0f, inMix_ + inStep_) : std::max(0.0f, inMix_ - inStep_);
            inMix_ = e1;
            for (int i = 0; i < m; ++i)
            {
                const float t = (float)(i + 1) / (float)m;
                const float xl = iL[off + i], xr = iR[off + i];
                pkIn = std::max(pkIn, std::max(std::fabs(xl), std::fabs(xr)));
                float yl = xl, yr = xr;
                for (int k = 0; k < kStages; ++k)
                {
                    if (flat_[k] && prevFlat_[k]) continue;
                    if (glide[k])
                    {
                        // slide the filter settings sample by sample across the block (no zipper)
                        const Coeffs& a = prev_[k]; const Coeffs& z = c_[k];
                        Coeffs c;
                        c.b0 = a.b0 + (z.b0 - a.b0) * t; c.b1 = a.b1 + (z.b1 - a.b1) * t; c.b2 = a.b2 + (z.b2 - a.b2) * t;
                        c.a1 = a.a1 + (z.a1 - a.a1) * t; c.a2 = a.a2 + (z.a2 - a.a2) * t;
                        yl = st_[0][k].run(c, yl); yr = st_[1][k].run(c, yr);
                    }
                    else { yl = st_[0][k].run(c_[k], yl); yr = st_[1][k].run(c_[k], yr); }
                }
                const float g = g0 + (g1 - g0) * t, e = e0 + (e1 - e0) * t;
                yl = xl + (yl * g - xl) * e;        // OUT = dry; IN = EQ + trim
                yr = xr + (yr * g - xr) * e;
                L[off + i] = yl; R[off + i] = yr;
                pkOut = std::max(pkOut, std::max(std::fabs(yl), std::fabs(yr)));
            }
            for (auto& ch : st_) for (auto& s : ch) s.flush();
        }

        // meters and lights (display)
        const float dIn = 20.0f * std::log10(std::max(pkIn, 1e-6f)), dOut = 20.0f * std::log10(std::max(pkOut, 1e-6f));
        mIn_ = std::max(dIn, mIn_ - decay_ * (float)nf);
        mOut_ = std::max(dOut, mOut_ - decay_ * (float)nf);
        if (pkOut >= 0.944f) peakHold_ = (int)(0.4 * sr_);                // -0.5 dBFS, lit for 0.4 s
        else peakHold_ = std::max(0, peakHold_ - nf);
        if (hold_.load() > 0) { hold_.fetch_sub(1); return; }
        show(kMeterIn, mpc::clamp((mIn_ + 48.0f) / 54.0f, 0.0f, 1.0f));      // -48 .. +6 dBFS
        show(kMeterOut, mpc::clamp((mOut_ + 48.0f) / 54.0f, 0.0f, 1.0f));
        show(kPeak, peakHold_ > 0 ? 1.0f : 0.0f);
        show(kSignal, mIn_ > -40.0f ? 1.0f : 0.0f);
    }

private:
    static constexpr int kBlock = 32;
    static constexpr int kStages = 6;

    void show(int i, float v) { if (std::fabs(get(i) - v) > 1e-4f) set(i, v); }

    void design()
    {
        for (int b = 0; b < 4; ++b) { c_[b] = peak(sr_, kBellHz[b], kBellQ[b], cur_[b]); flat_[b] = std::fabs(cur_[b]) < 0.01f; }
        c_[4] = highShelf(sr_, 2500.0, 0.5, cur_[4]); flat_[4] = std::fabs(cur_[4]) < 0.01f;
        // AIR: a wide, gentle boost shelf. Above the clamp, keep only the part of the analog shelf that is audible.
        double hz = kAirHz[airf_], db = cur_[5];
        const double clampHz = 0.42 * sr_;
        if (airf_ > 0 && hz > clampHz && db > 0.0)
        {
            // a wide analog shelf centred at hz has, at clampHz, roughly db / (1 + (hz/clampHz)^2) of its boost
            const double r = hz / clampHz;
            const double atClamp = db / (1.0 + r * r);
            db = std::min(db, 2.0 * atClamp);       // a digital shelf gives half its gain at its corner
            hz = clampHz;
        }
        c_[5] = airf_ > 0 ? highShelf(sr_, hz > 0 ? hz : 10000.0, 0.45, db) : Coeffs();
        flat_[5] = airf_ == 0 || db < 0.01;
    }

    double sr_ = 48000.0;
    float sm_ = 0.1f, inStep_ = 0.05f, decay_ = 0.0004f;
    bool primed_ = false;
    int airf_ = 0;
    float cur_[kStages] = {0, 0, 0, 0, 0, 0};
    Coeffs c_[kStages], prev_[kStages];
    bool flat_[kStages] = {true, true, true, true, true, true};
    bool prevFlat_[kStages] = {true, true, true, true, true, true};
    State st_[2][kStages];
    float inMix_ = 1.0f, trimG_ = -1.0f;
    float mIn_ = -90.0f, mOut_ = -90.0f;
    int peakHold_ = 0;
    std::atomic<int> hold_{0};
};

MPC_PLUGIN_ENTRY(MeltEQ4)
