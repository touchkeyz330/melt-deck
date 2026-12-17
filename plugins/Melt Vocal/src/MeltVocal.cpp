// MeltVocal.cpp - one-plugin vocal chain for the MPC, by Meltdown Empire.
//
// SPDX-License-Identifier: MIT
//
// Original design. Pick a VIBE and every knob moves to that sound; fine-tune with five big knobs
// (TUNE, CLARITY, COMPRESSION, REVERB, DELAY) and quick buttons (MORE TUNE, MORE SPACE, BRIGHTER,
// DRIER). Six sections can each be switched on/off: TUNE, CLEANUP, TONE, DYNAMICS, FX, SPACE.
//
// Signal flow (stereo):
//   CLEANUP  low cut (4th order) -> gate (downward expander) -> de-esser (dynamic band above ~5 kHz)
//   TUNE     Melt-Tune's engine: YIN pitch detection + PSOLA shifter, Key/Scale, Transpose
//   TONE     warmth (low shelf 180 Hz), mud cut (350 Hz), presence (3.5 kHz), air (10 kHz)
//   DYNAMICS compressor (RMS, soft knee, auto make-up) -> grit (soft saturation, level-matched)
//   FX       doubler (two detuned late copies, panned) and Lo-Fi (phone / radio / megaphone)
//   SPACE    ping-pong delay synced to the MPC tempo (filtered feedback) + reverb (FDN, pre-delay)
//   MIX, OUTPUT -> safety limiter (ceiling -0.5 dBFS, no latency) so the MPC never clips
// Displays: Message (the "ON IT." line), Note/Cents (what the tuner hears), Comp GR.

#include "mpc_plugin.h"
#include "dsp/math.h"
#include "dsp/biquad.h"

#include "tune_engine.h"
#include "vocal_fx.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace mpc::dsp;
using namespace meltvocal;

namespace
{
const char* const kVibeNames[] = {"Custom", "Astro Rage", "Silky Melodic", "Triplet Flow", "Bell Rage",
                                  "Clean Pop", "Rap Lead", "R&B Smooth", "Spacey Ad-Libs"};
constexpr int kNumVibes = 9;

struct Vibe
{
    float tune, clarity, comp, reverb, delay;
    float lowCut, deess, warmth, grit, doubler;
    int lofi, dtime; bool pingPong;
    float size, preDelay, width;
};
// index 0 (Custom) is never applied
const Vibe kVibes[kNumVibes] = {
    {50, 50, 50, 30, 20, 90, 30, 0, 0, 0, 0, 2, true, 50, 20, 70},
    // tune clar comp rev  dly  lowcut deess warm grit dbl  lofi dtime pp    size pre width
    {95,  55,  65,  55,  45,  120,   40,  -20,  18,  30,  0,   3,  true,  80,  25,  90},   // Astro Rage: hard tune, dark big space, grit
    {85,  70,  55,  42,  28,  100,   35,   15,   0,  45,  0,   2,  true,  55,  20,  95},   // Silky Melodic: smooth tune, airy, wide stack
    {60,  78,  78,  14,  12,  130,   45,    5,   6,  18,  0,   1,  false, 30,  10,  55},   // Triplet Flow: punchy, upfront, short space
    {100, 85,  82,  28,  22,  150,   50,  -10,  45,  25,  0,   0,  true,  45,  15,  70},   // Bell Rage: instant robotic tune, bright, distorted
    {45,  60,  50,  25,  10,   90,   35,    5,   0,   0,  0,   3,  true,  45,  30,  60},   // Clean Pop
    {20,  70,  70,  10,   8,  110,   40,   10,   8,  10,  0,   1,  false, 25,  10,  40},   // Rap Lead
    {50,  55,  55,  45,  25,   90,   40,   20,   0,  30,  0,   4,  true,  70,  35,  85},   // R&B Smooth
    {90,  60,  60,  80,  70,  200,   40,  -15,  10,  50,  0,   2,  true,  90,  40, 100},   // Spacey Ad-Libs
};

const char* const kMsg[] = {"", "ON IT.", "MORE TUNE", "MORE SPACE", "BRIGHTER", "DRIER", "MAXED OUT"};
}

class MeltVocal : public mpc::Plugin
{
public:
    enum Params
    {
        kOutput = 0, kVibe, kKey, kScale,
        kTune, kClarity, kComp, kReverb, kDelay,
        kTuneOn, kCleanOn, kToneOn, kDynOn, kSpaceOn, kFxOn,
        kLowCut, kGate, kDeEss, kWarmth, kGrit, kDoubler, kLoFi, kDelayTime, kPingPong, kSize, kPreDelay, kWidth, kTranspose, kMix,
        kMoreTune, kMoreSpace, kBrighter, kDrier,
        kMessage, kNote, kCents, kGR, kNumParams
    };

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Melt Vocal";
        i.vendor = "Meltdown Empire";
        i.uniqueId = MPC_FOURCC('M', 'd', 'c', 'R');   // == "uid" in plugin.json
        i.version = 1000;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        return i;
    }

    MeltVocal() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        addParam(floatParam("out", "Output", -24.0f, 12.0f, 0.0f, "dB", 1));     // param 0: harmless
        Param vb = choiceParam("vibe", "Vibe", std::vector<std::string>(kVibeNames, kVibeNames + kNumVibes), 0); vb.automatable = false; addParam(vb);
        addParam(choiceParam("key", "Key", {"C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"}, 0));
        addParam(choiceParam("scale", "Scale", {"Chromatic", "Major", "Minor", "Harm Minor", "Pent Major", "Pent Minor", "Blues", "Dorian"}, 2));
        addParam(floatParam("tune", "Tune", 0.0f, 100.0f, 50.0f, "%", 0));
        addParam(floatParam("clarity", "Clarity", 0.0f, 100.0f, 50.0f, "%", 0));
        addParam(floatParam("comp", "Compression", 0.0f, 100.0f, 50.0f, "%", 0));
        addParam(floatParam("reverb", "Reverb", 0.0f, 100.0f, 30.0f, "%", 0));
        addParam(floatParam("delay", "Delay", 0.0f, 100.0f, 20.0f, "%", 0));
        const char* secId[6] = {"tuneon", "cleanon", "toneon", "dynon", "spaceon", "fxon"};
        const char* secName[6] = {"Tune On", "Cleanup On", "Tone On", "Dynamics On", "Space On", "FX On"};
        for (int k = 0; k < 6; ++k) addParam(boolParam(secId[k], secName[k], true));
        addParam(logParam("lowcut", "Low Cut", 20.0f, 300.0f, 90.0f, "Hz", 0));
        addParam(floatParam("gate", "Gate", -80.0f, -20.0f, -80.0f, "dB", 0));
        addParam(floatParam("deess", "De-Ess", 0.0f, 100.0f, 30.0f, "%", 0));
        addParam(floatParam("warmth", "Warmth", -100.0f, 100.0f, 0.0f, "", 0));
        addParam(floatParam("grit", "Grit", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("doubler", "Doubler", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(choiceParam("lofi", "Lo-Fi", {"Off", "Phone", "Radio", "Megaphone"}, 0));
        addParam(choiceParam("dtime", "Delay Time", {"1/16", "1/8", "1/8 Dotted", "1/4", "1/4 Dotted", "1/2"}, 2));
        addParam(boolParam("pingpong", "Ping-Pong", true));
        addParam(floatParam("size", "Reverb Size", 0.0f, 100.0f, 50.0f, "%", 0));
        addParam(floatParam("predelay", "Pre-Delay", 0.0f, 100.0f, 20.0f, "ms", 0));
        addParam(floatParam("width", "Width", 0.0f, 100.0f, 70.0f, "%", 0));
        addParam(intParam("transp", "Transpose", -12, 12, 0, "st"));
        addParam(floatParam("mix", "Mix", 0.0f, 100.0f, 100.0f, "%", 0));
        const char* qbId[4] = {"moretune", "morespace", "brighter", "drier"};
        const char* qbName[4] = {"More Tune", "More Space", "Brighter", "Drier"};
        for (int k = 0; k < 4; ++k) { Param b = boolParam(qbId[k], qbName[k], false); b.automatable = false; addParam(b); }
        Param ms = floatParam("msg", "Message", 0.0f, 100.0f, 0.0f, "", 0); ms.automatable = false; addParam(ms);
        Param nd = floatParam("note", "Note", 0.0f, 12.0f, 0.0f, "", 0); nd.automatable = false; addParam(nd);
        Param cd = floatParam("cents", "Cents", -100.0f, 100.0f, 0.0f, "c", 0); cd.automatable = false; addParam(cd);
        Param gr = floatParam("gr", "Comp GR", -30.0f, 0.0f, 0.0f, "dB", 1); gr.automatable = false; addParam(gr);
        if (numParams() != kNumParams) mpc::log("MeltVocal: parameter count mismatch");

        // built-in programs = the vibes (plus a neutral start)
        for (int v = 0; v < kNumVibes; ++v)
        {
            std::vector<float> p((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) p[(size_t)i] = param(i).def;
            if (v > 0) { p[kVibe] = (float)v; fillVibe(p, v); }
            addProgram(v == 0 ? "Start Here" : kVibeNames[v], std::move(p));
        }
    }

    // ---- vibes and quick buttons (UI thread) ----
    void parameterChanged(int index, float plain) override
    {
        if (busy_) return;
        busy_ = true;
        if (index == kVibe)
        {
            const int v = (int)std::lround(plain);
            if (v != lastVibe_ && v > 0 && v < kNumVibes)
            {
                std::vector<float> p((size_t)numParams());
                for (int i = 0; i < numParams(); ++i) p[(size_t)i] = get(i);
                fillVibe(p, v);
                for (int i : kVibeParams) { set(i, p[(size_t)i]); notifyHostParameterChanged(i); }
                say(1);
            }
            lastVibe_ = v;
        }
        else if (index >= kMoreTune && index <= kDrier && plain > 0.5f)
        {
            bool maxed = false;
            auto bump = [&](int i, float d) { const float o = get(i); const float n = mpc::clamp(o + d, 0.0f, 100.0f); if (n == o) maxed = true; set(i, n); notifyHostParameterChanged(i); };
            if (index == kMoreTune) { bump(kTune, 15.0f); set(kTuneOn, 1.0f); notifyHostParameterChanged(kTuneOn); }
            if (index == kMoreSpace) { bump(kReverb, 12.0f); bump(kDelay, 10.0f); set(kSpaceOn, 1.0f); notifyHostParameterChanged(kSpaceOn); }
            if (index == kBrighter) bump(kClarity, 12.0f);
            if (index == kDrier) { bump(kReverb, -15.0f); bump(kDelay, -15.0f); }
            say(maxed ? 6 : 2 + (index - kMoreTune));
            set(index, 0.0f); notifyHostParameterChanged(index);            // spring back: a momentary button
        }
        busy_ = false;
    }

    // A restored project re-applies its saved Vibe value before the saved knob values (which then win);
    // the marker below lets us cancel the "ON IT." flash that would cause once the load has finished.
    void saveExtraState(std::vector<uint8_t>& out) override { out = {'M', 'V', 1}; }
    void loadExtraState(const uint8_t*, size_t) override
    {
        msgCode_.store(0); msgSaid_.store(false); adoptMsg_.store(true);
        lastVibe_ = getInt(kVibe);
    }

    bool formatValue(int index, float plain, std::string& out) override
    {
        if (index == kMessage)
        {
            const int c = msgCode_.load();
            if (c > 0 && c < (int)(sizeof(kMsg) / sizeof(kMsg[0]))) out = kMsg[c];
            else { const int v = mpc::clamp(getInt(kVibe), 0, kNumVibes - 1); out = v == 0 ? "PICK A VIBE" : kVibeNames[v]; }
            return true;
        }
        if (index == kNote)
        {
            static const char* nm[] = {"--", "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"};
            out = nm[mpc::clamp((int)std::lround(plain), 0, 12)];
            return true;
        }
        return false;
    }

    void prepare(double sampleRate, int) override
    {
        sr_ = sampleRate;
        tune_.prepare(sampleRate);
        gate_.prepare(sampleRate); dess_.prepare(sampleRate); comp_.prepare(sampleRate);
        dbl_.prepare(sampleRate); delay_.prepare(sampleRate); verb_.prepare(sampleRate); lim_.prepare(sampleRate);
        for (int c = 0; c < 2; ++c)
        {
            revHp_[c].setCoeffs(BiquadCoeffs::highpass(sampleRate, 250.0f, 0.7071f));
            revLp_[c].setCoeffs(BiquadCoeffs::lowpass(sampleRate, std::min(9000.0f, 0.4f * (float)sampleRate), 0.7071f));
            dsHp_[c].setCoeffs(BiquadCoeffs::highpass(sampleRate, std::min(5200.0f, 0.4f * (float)sampleRate), 0.7071f));
        }
        last_ = Cache();
        tuneMix_ = -1.0f;
        reset();
    }

    void reset() override
    {
        tune_.reset(); gate_.reset(); dess_.reset(); comp_.reset(); dbl_.reset(); delay_.reset(); verb_.reset(); lim_.reset();
        for (int c = 0; c < 2; ++c)
        {
            lc1_[c].reset(); lc2_[c].reset(); warm_[c].reset(); mud_[c].reset(); pres_[c].reset(); air_[c].reset();
            lf1_[c].reset(); lf2_[c].reset(); lf3_[c].reset(); revHp_[c].reset(); revLp_[c].reset(); dsHp_[c].reset();
        }
        outGain_ = -1.0f; mixS_ = -1.0f;
    }

    void process(mpc::ProcessContext& ctx) override
    {
        const int nf = ctx.numFrames;
        // ---- read settings
        const float t = get(kTune) * 0.01f, clar = get(kClarity) * 0.01f, k = get(kComp) * 0.01f;
        const float rv = get(kReverb) * 0.01f, dl = get(kDelay) * 0.01f;
        const bool tuneOn = getBool(kTuneOn), cleanOn = getBool(kCleanOn), toneOn = getBool(kToneOn);
        const bool dynOn = getBool(kDynOn), spaceOn = getBool(kSpaceOn), fxOn = getBool(kFxOn);
        const float transpose = (float)getInt(kTranspose);
        const float gateDb = get(kGate);
        const float gateThr = (cleanOn && gateDb > -79.5f) ? dbToGain(gateDb) : 0.0f;
        const float deess = cleanOn ? get(kDeEss) * 0.01f * (0.6f + 0.6f * clar) : 0.0f;
        const float grit = dynOn ? get(kGrit) * 0.01f : 0.0f;
        const float dblAmt = fxOn ? get(kDoubler) * 0.01f : 0.0f;
        const int lofi = fxOn ? getInt(kLoFi) : 0;
        const float width = get(kWidth) * 0.01f;
        updateFilters(cleanOn ? get(kLowCut) : 0.0f, toneOn ? get(kWarmth) * 0.01f : 0.0f, toneOn ? clar : -1.0f, lofi);

        // tune macro -> engine settings
        TuneEngine::Settings ts;
        ts.key = getInt(kKey); ts.scale = getInt(kScale); ts.transpose = transpose;
        ts.amount = mpc::clamp(t * 3.0f, 0.0f, 1.0f);
        ts.retuneMs = 400.0f * std::pow(1.0f - t, 2.2f);
        ts.humanize = std::max(0.0f, 0.5f - t) * 0.8f;
        ts.flex = std::max(0.0f, 0.45f - t);
        tune_.set(ts);
        const float tuneTarget = (tuneOn && (t > 0.005f || transpose != 0.0f)) ? 1.0f : 0.0f;
        if (tuneMix_ < 0.0f) tuneMix_ = tuneTarget;
        const float tuneStep = 1.0f / (0.02f * (float)sr_);

        // dynamics
        const float thr = -6.0f - 26.0f * k, ratio = 2.0f + 6.0f * k;
        comp_.set(thr, ratio, -thr * (1.0f - 1.0f / ratio) * 0.4f);
        const float gd = 1.0f + 12.0f * grit * std::sqrt(grit);
        const float gNorm = 0.25f / vocalClip(0.25f * gd);

        // space
        const double bpm = (ctx.transport.valid && ctx.transport.tempoValid && ctx.transport.bpm > 20.0) ? ctx.transport.bpm : 120.0;
        static const float kBeats[6] = {0.25f, 0.5f, 0.75f, 1.0f, 1.5f, 2.0f};
        const float dTime = (float)(kBeats[mpc::clamp(getInt(kDelayTime), 0, 5)] * 60.0 / bpm * sr_);
        const float dFb = 0.12f + 0.6f * dl, dWet = spaceOn ? 0.65f * dl : 0.0f;
        const bool pp = getBool(kPingPong);
        verb_.set(0.5f + 4.5f * get(kSize) * 0.01f, 0.45f, get(kPreDelay));
        const float rWet = spaceOn ? 0.6f * rv : 0.0f;

        const float target = dbToGain(get(kOutput)), mixT = get(kMix) * 0.01f;
        if (outGain_ < 0.0f) outGain_ = target;
        if (mixS_ < 0.0f) mixS_ = mixT;
        const float oStep = (target - outGain_) / (float)std::max(1, nf), mStep = (mixT - mixS_) / (float)std::max(1, nf);

        float* outs[2] = {ctx.outputs[0], ctx.numOutputs > 1 ? ctx.outputs[1] : nullptr};
        const float* ins[2] = {ctx.numInputs > 0 ? ctx.inputs[0] : nullptr, ctx.numInputs > 1 ? ctx.inputs[1] : nullptr};
        if (!ins[1]) ins[1] = ins[0];
        for (int i = 0; i < nf; ++i)
        {
            const float dryL = ins[0] ? ins[0][i] : 0.0f, dryR = ins[1] ? ins[1][i] : dryL;
            float l = dryL, r = dryR;
            // CLEANUP
            if (cleanOn)
            {
                if (lowCutOn_) { l = lc2_[0].process(lc1_[0].process(l)); r = lc2_[1].process(lc1_[1].process(r)); }
                const float g = gate_.process(0.5f * (l + r), gateThr);
                l *= g; r *= g;
                if (deess > 0.0f)
                {
                    const float hl = dsHp_[0].process(l), hr = dsHp_[1].process(r);
                    const float gr = dess_.process(0.5f * (l + r), 0.5f * (hl + hr), deess);
                    l += hl * (gr - 1.0f); r += hr * (gr - 1.0f);
                }
            }
            // TUNE (always running so switching is seamless; crossfaded)
            {
                float tl = l, tr = r;
                tune_.process(tl, tr);
                tuneMix_ += mpc::clamp(tuneTarget - tuneMix_, -tuneStep, tuneStep);
                l += (tl - l) * tuneMix_; r += (tr - r) * tuneMix_;
            }
            // TONE
            if (toneOn)
            {
                l = air_[0].process(pres_[0].process(mud_[0].process(warm_[0].process(l))));
                r = air_[1].process(pres_[1].process(mud_[1].process(warm_[1].process(r))));
            }
            // DYNAMICS
            if (dynOn)
            {
                const float g = comp_.process(l, r);
                l *= g; r *= g;
                if (grit > 0.0f)
                {
                    const float w = std::min(1.0f, 2.0f * grit);
                    l += (vocalClip(l * gd) * gNorm - l) * w;
                    r += (vocalClip(r * gd) * gNorm - r) * w;
                }
            }
            // FX
            if (lofi > 0)
            {
                static const float kDrv[4] = {1.0f, 3.0f, 1.6f, 6.0f}, kLvl[4] = {1.0f, 1.6f, 1.3f, 1.8f};
                const float d = kDrv[lofi];
                l = lf3_[0].process(lf2_[0].process(lf1_[0].process(l)));
                r = lf3_[1].process(lf2_[1].process(lf1_[1].process(r)));
                l = vocalClip(l * d) / d * kLvl[lofi] * (1.0f + 0.25f * d);
                r = vocalClip(r * d) / d * kLvl[lofi] * (1.0f + 0.25f * d);
            }
            if (dblAmt > 0.0f)
            {
                float a, b;
                dbl_.process(0.5f * (l + r), a, b);
                const float g = 0.75f * dblAmt, pa = 0.5f + 0.5f * width, pb = 0.5f - 0.5f * width;
                l += g * (a * pa + b * pb);
                r += g * (b * pa + a * pb);
            }
            // SPACE (parallel sends)
            float yl = l, yr = r;
            if (dWet > 0.0f || spaceOn)
            {
                float el, er;
                delay_.process(l, r, dTime, dFb, pp, el, er);
                float vl, vr;
                const float vin = revLp_[0].process(revHp_[0].process(0.5f * (l + r)));
                verb_.process(vin, vl, vr);
                const float vm = 0.5f * (vl + vr), vs = 0.5f * (vl - vr) * (0.4f + 1.2f * width);
                yl += el * dWet + (vm + vs) * rWet;
                yr += er * dWet + (vm - vs) * rWet;
            }
            outGain_ += oStep; mixS_ += mStep;
            float ol = (dryL + (yl - dryL) * mixS_) * outGain_, orr = (dryR + (yr - dryR) * mixS_) * outGain_;
            lim_.process(ol, orr);
            outs[0][i] = sanitize(ol);
            if (outs[1]) outs[1][i] = sanitize(orr);
        }
        outGain_ = target; mixS_ = mixT;

        // displays
        if (msgSaid_.exchange(false)) msgLeft_ = (int)(1.4 * sr_);
        else if (msgCode_.load() > 0) { msgLeft_ -= nf; if (msgLeft_ <= 0) msgCode_.store(0); }
        const int mv = msgCode_.load() == 0 ? 0 : 1 + msgCounter_.load() % 99;   // only touch it when it changes
        if (adoptMsg_.exchange(false)) lastMsgVal_ = mv;                          // just loaded: keep the restored value
        else if (mv != lastMsgVal_) { lastMsgVal_ = mv; set(kMessage, (float)mv); }
        if ((meter_++ & 15) == 0)
        {
            const bool show = tuneMix_ > 0.5f && tune_.voiced();
            const int tn = tune_.targetNote();
            set(kNote, show ? (float)(((tn % 12) + 12) % 12 + 1) : 0.0f);
            set(kCents, show ? mpc::clamp((tune_.sungNote() - (float)tn) * 100.0f, -100.0f, 100.0f) : 0.0f);
            set(kGR, dynOn ? std::max(-30.0f, comp_.reductionDb()) : 0.0f);
        }
    }

private:
    static constexpr int kVibeParams[19] = {kTune, kClarity, kComp, kReverb, kDelay, kLowCut, kDeEss, kWarmth, kGrit, kDoubler,
                                            kLoFi, kDelayTime, kPingPong, kSize, kPreDelay, kWidth, kTuneOn, kSpaceOn, kFxOn};

    void fillVibe(std::vector<float>& p, int v) const
    {
        const Vibe& V = kVibes[v];
        p[kTune] = V.tune; p[kClarity] = V.clarity; p[kComp] = V.comp; p[kReverb] = V.reverb; p[kDelay] = V.delay;
        p[kLowCut] = V.lowCut; p[kDeEss] = V.deess; p[kWarmth] = V.warmth; p[kGrit] = V.grit; p[kDoubler] = V.doubler;
        p[kLoFi] = (float)V.lofi; p[kDelayTime] = (float)V.dtime; p[kPingPong] = V.pingPong ? 1.0f : 0.0f;
        p[kSize] = V.size; p[kPreDelay] = V.preDelay; p[kWidth] = V.width;
        p[kTuneOn] = 1.0f; p[kSpaceOn] = 1.0f; p[kFxOn] = 1.0f;
    }

    void say(int code) { msgCode_.store(code); msgCounter_.fetch_add(1); msgSaid_.store(true); }

    struct Cache { float lowCut = -1, warmth = -9, clar = -9; int lofi = -1; };

    void updateFilters(float lowCut, float warmth, float clar, int lofi)
    {
        if (lowCut != last_.lowCut)
        {
            lowCutOn_ = lowCut > 20.5f;
            const float f = std::min(lowCut, 0.4f * (float)sr_);
            for (int c = 0; c < 2; ++c)
            {
                lc1_[c].setCoeffs(BiquadCoeffs::highpass(sr_, f, 0.5412f));
                lc2_[c].setCoeffs(BiquadCoeffs::highpass(sr_, f, 1.3066f));
            }
            last_.lowCut = lowCut;
        }
        if (warmth != last_.warmth || clar != last_.clar)
        {
            const float c = std::max(0.0f, clar);
            for (int ch = 0; ch < 2; ++ch)
            {
                warm_[ch].setCoeffs(BiquadCoeffs::lowShelf(sr_, 180.0f, 0.7071f, 5.0f * warmth));
                mud_[ch].setCoeffs(BiquadCoeffs::peak(sr_, 350.0f, 1.2f, -4.0f * c));
                pres_[ch].setCoeffs(BiquadCoeffs::peak(sr_, 3500.0f, 0.8f, 6.0f * c - 1.0f));
                air_[ch].setCoeffs(BiquadCoeffs::highShelf(sr_, std::min(10000.0f, 0.42f * (float)sr_), 0.7071f, 7.0f * c - 1.5f));
            }
            last_.warmth = warmth; last_.clar = clar;
        }
        if (lofi != last_.lofi)
        {
            static const float hp[4] = {20, 400, 250, 700}, lp[4] = {20000, 3400, 5000, 2800};
            for (int ch = 0; ch < 2; ++ch)
            {
                lf1_[ch].setCoeffs(BiquadCoeffs::highpass(sr_, hp[lofi], 0.9f));
                lf2_[ch].setCoeffs(BiquadCoeffs::lowpass(sr_, std::min(lp[lofi], 0.4f * (float)sr_), 0.9f));
                lf3_[ch].setCoeffs(BiquadCoeffs::peak(sr_, 1500.0f, 1.0f, lofi == 3 ? 6.0f : 2.0f));
            }
            last_.lofi = lofi;
        }
    }

    double sr_ = 44100.0;
    TuneEngine tune_;
    Gate gate_; DeEsser dess_; Compressor comp_; Doubler dbl_; PingPong delay_; Reverb verb_; SafetyLimiter lim_;
    Biquad lc1_[2], lc2_[2], warm_[2], mud_[2], pres_[2], air_[2], lf1_[2], lf2_[2], lf3_[2], revHp_[2], revLp_[2], dsHp_[2];
    Cache last_;
    bool lowCutOn_ = true, busy_ = false;
    int lastVibe_ = 0;
    float tuneMix_ = -1.0f, outGain_ = -1.0f, mixS_ = -1.0f;
    std::atomic<int> msgCode_{0};
    std::atomic<bool> msgSaid_{false}, adoptMsg_{false};
    std::atomic<int> msgCounter_{0};
    int msgLeft_ = 0, lastMsgVal_ = 0;
    unsigned meter_ = 0;
};

constexpr int MeltVocal::kVibeParams[19];

MPC_PLUGIN_ENTRY(MeltVocal)
