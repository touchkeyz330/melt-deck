// MeltChoir.cpp - turns one voice into a choir (2 to 32 voices), by Meltdown Empire.
//
// SPDX-License-Identifier: MIT
//
// Original design. Signal flow:
//   IN:    (L+R)/2 into one delay line (shared by every voice)
//   VOICES (2-32): each voice reads the delay line at its own moving position:
//          base delay  = 4 ms + Timing x its own random offset (0-80 ms), so the voices come in
//                        a little early/late like real singers
//          pitch drift = a slow random-rate sweep (0.15-0.5 Hz) worth up to +-25 cents at Pitch 100,
//                        so no two voices sit exactly in tune
//          vibrato     = its own 4.6-6.4 Hz vibrato worth up to +-30 cents at Vibrato 100
//          a fixed small level difference, and a place in the stereo field (Stereo Spread)
//   WET:   voices summed (equal-power for the voice count), Low Cut high-pass to keep it clear
//   OUT:   Mix with the dry voice, Output gain
// Voices fade in/out when Choir Size changes, so switching never clicks.
// CPU: one interpolated delay read per voice per sample; the modulators run every 16 samples.
// 32 voices is the heaviest setting (about 3-4 % of a desktop core).

#include "mpc_plugin.h"
#include "dsp/math.h"
#include "dsp/biquad.h"
#include "dsp/smoother.h"

#include <algorithm>
#include <cmath>
#include <cstdint>

using namespace mpc::dsp;

class MeltChoir : public mpc::Plugin
{
public:
    enum Params { kOutput, kSize, kVibrato, kPitch, kTiming, kSpread, kMix, kLowCut, kNumParams };

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Melt Choir";
        i.vendor = "Meltdown Empire";
        i.uniqueId = MPC_FOURCC('M', '9', 'f', 'k');   // == "uid" in plugin.json
        i.version = 1000;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        return i;
    }

    MeltChoir() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        addParam(floatParam("out",    "Output", -24.0f, 12.0f, 0.0f, "dB", 1));
        addParam(choiceParam("size",  "Choir Size", {"2 Voices", "4 Voices", "8 Voices", "16 Voices", "32 Voices"}, 3));
        addParam(floatParam("vib",    "Vibrato", 0.0f, 100.0f, 40.0f, "", 0));
        addParam(floatParam("pitch",  "Pitch", 0.0f, 100.0f, 50.0f, "", 0));
        addParam(floatParam("timing", "Timing", 0.0f, 100.0f, 45.0f, "", 0));
        addParam(floatParam("spread", "Stereo Spread", 0.0f, 100.0f, 70.0f, "%", 0));
        addParam(floatParam("mix",    "Mix", 0.0f, 100.0f, 50.0f, "%", 0));
        addParam(logParam  ("lowcut", "Low Cut", 20.0f, 800.0f, 120.0f, "Hz", 0));
        if (numParams() != kNumParams) mpc::log("MeltChoir: parameter count mismatch");

        auto program = [this](const char* name, std::initializer_list<std::pair<int, float>> o)
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            for (const auto& p : o) v[(size_t)p.first] = p.second;
            addProgram(name, std::move(v));
        };
        program("Gospel Choir", {});
        program("Natural Double", {{kSize, 0}, {kVibrato, 15}, {kPitch, 35}, {kTiming, 30}, {kSpread, 80}, {kMix, 45}});
        program("Tight Stack", {{kSize, 2}, {kVibrato, 10}, {kPitch, 20}, {kTiming, 10}, {kSpread, 60}, {kMix, 40}});
        program("Stadium Crowd", {{kSize, 4}, {kVibrato, 70}, {kPitch, 80}, {kTiming, 75}, {kSpread, 100}, {kMix, 60}});
        program("Wide Pad", {{kSize, 4}, {kVibrato, 30}, {kPitch, 45}, {kTiming, 60}, {kSpread, 100}, {kMix, 70}, {kLowCut, 200}});
        program("Ghost Choir", {{kSize, 4}, {kVibrato, 85}, {kPitch, 100}, {kTiming, 90}, {kSpread, 100}, {kMix, 100}, {kLowCut, 300}});
    }

    void prepare(double sampleRate, int) override
    {
        sr_ = sampleRate;
        out_.setTime(20.0f, sampleRate);
        mix_.setTime(20.0f, sampleRate);
        // fixed per-voice character (same every time, so a song always sounds the same)
        uint32_t s = 0x1234567u;
        auto rnd = [&]() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return (float)(s >> 8) / 16777216.0f; };
        for (int v = 0; v < kVoices; ++v)
        {
            Voice& vc = voices_[v];
            vc.timeOff = rnd();
            vc.pRate = 0.15f + 0.35f * rnd();
            vc.vRate = 4.6f + 1.8f * rnd();
            vc.pPhase = rnd(); vc.vPhase = rnd();
            vc.level = 0.8f + 0.2f * rnd();
            vc.pSign = rnd() < 0.5f ? -1.0f : 1.0f;
        }
        lastCut_ = -1.0f;
        reset();
    }

    void reset() override
    {
        std::fill(std::begin(buf_), std::end(buf_), 0.0f);
        pos_ = 0; ctl_ = 0;
        for (auto& v : voices_) { v.gain = 0.0f; v.d0 = v.d1 = 0.0f; }
        hpL_.reset(); hpR_.reset();
        out_.snap(dbToGain(get(kOutput)));
        mix_.snap(get(kMix) * 0.01f);
        updateVoices(true);
    }

    void process(mpc::ProcessContext& ctx) override
    {
        out_.setTarget(dbToGain(get(kOutput)));
        mix_.setTarget(get(kMix) * 0.01f);
        const float cut = get(kLowCut);
        if (cut != lastCut_)
        {
            lastCut_ = cut;
            const BiquadCoeffs c = BiquadCoeffs::highpass(sr_, mpc::clamp(cut, 20.0f, 0.45f * (float)sr_), 0.7071f);
            hpL_.setCoeffs(c); hpR_.setCoeffs(c);
        }
        const int nch = ctx.numOutputs < 2 ? ctx.numOutputs : 2;
        for (int i = 0; i < ctx.numFrames; ++i)
        {
            const float inL = ctx.inputs[0][i];
            const float inR = nch > 1 && ctx.numInputs > 1 ? ctx.inputs[1][i] : inL;
            buf_[pos_] = 0.5f * (inL + inR);
            if (ctl_ == 0) updateVoices(false);
            const float t = (float)ctl_ * (1.0f / (float)kCtl);
            float wl = 0.0f, wr = 0.0f;
            for (int v = 0; v < kVoices; ++v)
            {
                Voice& vc = voices_[v];
                if (vc.gain <= 0.0f && vc.target <= 0.0f) continue;
                const float g = vc.gain + (vc.gainTo - vc.gain) * t;
                const float d = vc.d0 + (vc.d1 - vc.d0) * t;
                float rp = (float)pos_ - d;
                if (rp < 0.0f) rp += (float)kBuf;
                const int k = (int)rp;
                const float f = rp - (float)k;
                const float a = buf_[k & (kBuf - 1)], b = buf_[(k + 1) & (kBuf - 1)];
                const float x = (a + f * (b - a)) * g;
                wl += x * vc.panL; wr += x * vc.panR;
            }
            wl = hpL_.process(wl * norm_);
            wr = hpR_.process(wr * norm_);
            const float m = mix_.process(), og = out_.process();
            // Mix: 0 = dry only, 50 = voice + choir, 100 = choir only
            const float dryG = m <= 0.5f ? 1.0f : 2.0f * (1.0f - m);
            const float wetG = m >= 0.5f ? 1.0f : 2.0f * m;
            float oL = (inL * dryG + wl * wetG) * og, oR = (inR * dryG + wr * wetG) * og;
            if (std::fabs(oL) < 1.0e-20f) oL = 0.0f;
            if (std::fabs(oR) < 1.0e-20f) oR = 0.0f;
            ctx.outputs[0][i] = sanitize(oL);
            if (nch > 1) ctx.outputs[1][i] = sanitize(oR);
            pos_ = (pos_ + 1) & (kBuf - 1);
            ctl_ = (ctl_ + 1) % kCtl;
        }
    }

private:
    static constexpr int kVoices = 32, kBuf = 16384, kCtl = 16;
    struct Voice
    {
        float timeOff = 0, pRate = 0.3f, vRate = 5.5f, pPhase = 0, vPhase = 0, level = 1, pSign = 1;
        float gain = 0, gainTo = 0, target = 0, panL = 0.707f, panR = 0.707f, d0 = 0, d1 = 0;
    };

    // Control rate: move each voice's delay, gain and pan one step (16 samples) along.
    void updateVoices(bool snap)
    {
        static const int counts[5] = {2, 4, 8, 16, 32};
        const int n = counts[mpc::clamp(getInt(kSize), 0, 4)];
        const float vib = get(kVibrato) * 0.01f, pit = get(kPitch) * 0.01f, tim = get(kTiming) * 0.01f;
        const float spread = get(kSpread) * 0.01f;
        const float dt = (float)kCtl / (float)sr_;
        const float k = (float)sr_ / (1731.0f * 6.2831853f);   // delay depth per (cent / Hz)
        norm_ = 1.0f / std::sqrt((float)n);
        for (int v = 0; v < kVoices; ++v)
        {
            Voice& vc = voices_[v];
            vc.target = v < n ? 1.0f : 0.0f;
            // fade 30 ms toward on/off
            const float step = dt / 0.03f;
            vc.gain = vc.gainTo;
            vc.gainTo = snap ? vc.target * vc.level : vc.gainTo + mpc::clamp(vc.target * vc.level - vc.gainTo, -step, step);
            if (vc.gain <= 0.0f && vc.gainTo <= 0.0f) continue;
            // place in the stereo field: alternate sides, outer voices widest
            const float slot = n > 1 ? (float)(v < n ? v : n - 1) / (float)(n - 1) : 0.5f;
            const float side = (v & 1) ? 1.0f : -1.0f;
            const float pos = mpc::clamp(0.5f + 0.5f * side * spread * (0.25f + 0.75f * slot), 0.0f, 1.0f);
            vc.panL = std::cos(pos * 1.5707963f); vc.panR = std::sin(pos * 1.5707963f);
            // modulators
            vc.pPhase += vc.pRate * dt; if (vc.pPhase >= 1.0f) vc.pPhase -= 1.0f;
            vc.vPhase += vc.vRate * dt; if (vc.vPhase >= 1.0f) vc.vPhase -= 1.0f;
            const float pDepth = 25.0f * pit * k / vc.pRate;   // samples of sweep for +-25 cents
            const float vDepth = 30.0f * vib * k / vc.vRate;
            const float base = (0.004f + 0.080f * tim * vc.timeOff) * (float)sr_;
            const float d = base + pDepth * (1.0f + vc.pSign * std::sin(6.2831853f * vc.pPhase))
                                 + vDepth * (1.0f + std::sin(6.2831853f * vc.vPhase)) + 2.0f;
            vc.d0 = snap ? d : vc.d1;
            vc.d1 = mpc::clamp(d, 2.0f, (float)kBuf - 4.0f);
            if (snap) vc.d0 = vc.d1;
        }
    }

    double sr_ = 44100.0;
    float buf_[kBuf] = {0};
    int pos_ = 0, ctl_ = 0;
    Voice voices_[kVoices];
    float norm_ = 0.25f, lastCut_ = -1.0f;
    Biquad hpL_, hpR_;
    Smoother out_, mix_;
};

MPC_PLUGIN_ENTRY(MeltChoir)
