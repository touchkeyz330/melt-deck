// MeltPress.cpp - one-fader vocal compressor for the MPC, by Meltdown Empire.
//
// SPDX-License-Identifier: MIT
//
// Original design. Three faders, made for vocals (also great on bass, drums buses and samples):
//   GATE  - a gentle downward expander that turns the background down between lines (breaths,
//           headphone bleed, room). All the way down = off ("-Inf"). Higher = stricter.
//   COMP  - pull it down and the vocal gets thicker, louder and more upfront. One fader sets the
//           compressor threshold (soft-knee 4:1, release that follows the material), adds the
//           matching make-up gain automatically, and a fast look-ahead peak limiter catches what
//           gets through, so the output stays near full level while the dynamics shrink.
//   GAIN  - output level, with L/R output meters.
// Displays: Energy (input level the gate sees), Comp (total gain reduction), Out L / Out R.
//
// Signal flow (stereo-linked): input -> gate/expander -> compressor -> auto make-up ->
//   look-ahead limiter (ceiling -1 dBFS, 1.5 ms) -> Gain -> out.
// Latency: the limiter's 1.5 ms look-ahead, reported to the host. Gain curves run at a 8-sample
// control rate (no per-sample log/exp), so CPU is very low.

#include "mpc_plugin.h"
#include "dsp/math.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <string>

using namespace mpc::dsp;

class MeltPress : public mpc::Plugin
{
public:
    enum Params { kGain = 0, kGate, kComp, kEnergy, kCompGR, kOutL, kOutR, kNumParams };

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Melt Press";
        i.vendor = "Meltdown Empire";
        i.uniqueId = MPC_FOURCC('M', 'e', 't', 'H');   // == "uid" in plugin.json
        i.version = 1000;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.latencySamples = 66;
        return i;
    }

    MeltPress() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        addParam(floatParam("gain", "Gain", -24.0f, 12.0f, 0.0f, "dB", 1));       // output level (param 0: harmless)
        addParam(floatParam("gate", "Gate", -80.0f, 0.0f, -80.0f, "dB", 1));      // -80 = off ("-Inf")
        addParam(floatParam("comp", "Comp", -36.0f, 0.0f, -12.0f, "dB", 1));      // threshold; lower = more squeeze
        const char* disp[4][2] = {{"energy", "Energy"}, {"cgr", "Comp GR"}, {"outl", "Out L"}, {"outr", "Out R"}};
        for (int m = 0; m < 4; ++m)
        {
            Param p = floatParam(disp[m][0], disp[m][1], m == 1 ? -36.0f : -80.0f, 0.0f, m == 1 ? 0.0f : -80.0f, "dB", 1);
            p.automatable = false;
            addParam(p);
        }
        if (numParams() != kNumParams) mpc::log("MeltPress: parameter count mismatch");

        auto program = [this](const char* name, float gate, float comp, float gain)
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            v[kGate] = gate; v[kComp] = comp; v[kGain] = gain;
            addProgram(name, std::move(v));
        };
        program("Vocal Upfront", -80.0f, -12.0f, 0.0f);
        program("Rap Lead", -55.0f, -18.0f, 0.0f);
        program("Smooth Singer", -80.0f, -9.0f, 0.0f);
        program("Background Vox", -50.0f, -20.0f, -4.0f);
        program("Podcast Voice", -48.0f, -15.0f, 0.0f);
        program("Squash It", -80.0f, -28.0f, -2.0f);
        program("Bass Glue", -80.0f, -10.0f, 0.0f);
    }

    bool formatValue(int index, float plain, std::string& out) override
    {
        if ((index == kGate || index == kEnergy || index == kOutL || index == kOutR) && plain <= -79.5f) { out = "-Inf"; return true; }
        return false;
    }

    void prepare(double sampleRate, int) override
    {
        sr_ = (float)sampleRate;
        look_ = std::min(kMaxLook - 1, std::max(8, (int)std::lround(0.0015 * sampleRate)));
        setLatency(look_);
        const float cr = sr_ / (float)kCtl;                 // control rate
        auto c = [cr](float sec) { return std::exp(-1.0f / (sec * cr)); };
        gateDetA_ = coefS(0.0005f); gateDetR_ = coefS(0.015f);
        gateOpen_ = c(0.001f); gateClose_ = c(0.040f);
        holdLen_ = (int)(0.030f * cr);
        rmsC_ = coefS(0.005f);
        compAtk_ = c(0.003f); relFast_ = c(0.060f); relSlow_ = c(0.400f); avgC_ = c(0.250f);
        limRel_ = coefS(0.080f);
        meterRel_ = coefS(0.300f);
        reset();
    }

    void reset() override
    {
        std::fill(dl_[0], dl_[0] + kMaxLook, 0.0f); std::fill(dl_[1], dl_[1] + kMaxLook, 0.0f);
        std::fill(pk_, pk_ + kMaxLook, 0.0f);
        wpos_ = 0; ctl_ = 0;
        gateEnv_ = 0.0f; gateGdb_ = -60.0f; hold_ = 0;
        ms_ = 0.0f; compGdb_ = 0.0f; avgGR_ = 0.0f;
        gNow_ = 1.0f; gStep_ = 0.0f; limG_ = 1.0f;
        energy_ = 0.0f; outPk_[0] = outPk_[1] = 0.0f; grMeter_ = 0.0f; outGain_ = -1.0f;
        meterHold_ = (int)(0.5f * sr_);
    }

    void process(mpc::ProcessContext& ctx) override
    {
        const float gateThr = get(kGate);
        const bool gateOn = gateThr > -79.5f;
        const float thr = get(kComp);
        const float target = dbToGain(get(kGain));
        if (outGain_ < 0.0f) outGain_ = target;
        const int nf = ctx.numFrames;
        const float oStep = (target - outGain_) / (float)std::max(1, nf);
        // automatic make-up: what a 4:1 knee takes off a signal sitting ~6 dB over the threshold, plus
        // the threshold itself scaled - keeps perceived level roughly steady as you pull Comp down
        const float makeup = dbToGain(-thr * 0.62f);
        const float ceil = dbToGain(-1.0f);

        float* out[2] = {ctx.outputs[0], ctx.numOutputs > 1 ? ctx.outputs[1] : nullptr};
        const float* in[2] = {ctx.numInputs > 0 ? ctx.inputs[0] : nullptr, ctx.numInputs > 1 ? ctx.inputs[1] : nullptr};
        if (!in[1]) in[1] = in[0];
        float grLim = 1.0f;
        for (int i = 0; i < nf; ++i)
        {
            const float xl = in[0] ? in[0][i] : 0.0f, xr = in[1] ? in[1][i] : xl;
            const float a = std::max(std::fabs(xl), std::fabs(xr));
            // detectors (linear domain, per sample)
            gateEnv_ = a > gateEnv_ ? gateDetA_ * gateEnv_ + (1.0f - gateDetA_) * a : gateDetR_ * gateEnv_ + (1.0f - gateDetR_) * a;
            energy_ = std::max(a, energy_ * meterRel_);
            // control rate: gain computers in dB
            if (++ctl_ >= kCtl)
            {
                ctl_ = 0;
                controlStep(gateOn, gateThr, thr);
            }
            // compressor input is the gated signal: run its RMS detector on (gate gain * input)
            const float g = gNow_; gNow_ += gStep_;
            const float gl = xl * gateG_, gr = xr * gateG_;
            const float sq = 0.5f * (gl * gl + gr * gr);
            ms_ = rmsC_ * ms_ + (1.0f - rmsC_) * sq;
            // processed (pre-limiter) sample into the look-ahead line
            const float yl = xl * g * makeup, yr = xr * g * makeup;
            dl_[0][wpos_] = yl; dl_[1][wpos_] = yr;
            pk_[wpos_] = std::max(std::fabs(yl), std::fabs(yr));
            // limiter: peak over the look-ahead window -> needed gain; attack spread over the window
            float m = 0.0f;
            for (int k = 0; k < look_; ++k) { int j = wpos_ - k; if (j < 0) j += kMaxLook; m = std::max(m, pk_[j]); }
            const float need = m > ceil ? ceil / m : 1.0f;
            if (need < limG_) limG_ += (need - limG_) * (2.0f / (float)look_);
            else limG_ = limRel_ * limG_ + (1.0f - limRel_) * need;
            int rd = wpos_ - (look_ - 1); if (rd < 0) rd += kMaxLook;
            if (++wpos_ >= kMaxLook) wpos_ = 0;
            outGain_ += oStep;
            float ol = dl_[0][rd] * limG_, orr = dl_[1][rd] * limG_;
            // final safety: never exceed the ceiling even if the ramp was too slow
            ol = std::max(-ceil, std::min(ceil, ol)) * outGain_;
            orr = std::max(-ceil, std::min(ceil, orr)) * outGain_;
            grLim = std::min(grLim, limG_);
            outPk_[0] = std::max(std::fabs(ol), outPk_[0] * meterRel_);
            outPk_[1] = std::max(std::fabs(orr), outPk_[1] * meterRel_);
            out[0][i] = sanitize(ol);
            if (out[1]) out[1][i] = sanitize(orr);
        }
        outGain_ = target;
        // meters
        const float grDb = compGdb_ + gainToDb(std::max(grLim, 1.0e-4f));
        grMeter_ = grDb < grMeter_ ? grDb : grMeter_ + (grDb - grMeter_) * 0.15f;
        if (meterHold_ > 0) { meterHold_ -= nf; return; }
        set(kEnergy, std::max(-80.0f, gainToDb(std::max(energy_, 1.0e-5f))));
        set(kCompGR, std::max(-36.0f, std::min(0.0f, grMeter_)));
        set(kOutL, std::max(-80.0f, gainToDb(std::max(outPk_[0], 1.0e-5f))));
        set(kOutR, std::max(-80.0f, gainToDb(std::max(outPk_[1], 1.0e-5f))));
    }

private:
    static constexpr int kMaxLook = 256, kCtl = 8;

    float coefS(float sec) const { return std::exp(-1.0f / (sec * sr_)); }

    void controlStep(bool gateOn, float gateThr, float thr)
    {
        // gate / downward expander: 1:5 below the threshold, -60 dB floor, 30 ms hold, 6 dB hysteresis
        float gT = 0.0f;
        if (gateOn)
        {
            const float e = gainToDb(std::max(gateEnv_, 1.0e-6f));
            const bool above = e > gateThr || (gateGdb_ > -1.0f && e > gateThr - 6.0f);
            if (above) hold_ = holdLen_;
            else if (hold_ > 0) --hold_;
            gT = (above || hold_ > 0) ? 0.0f : std::max(-60.0f, (e - gateThr) * 4.0f);
        }
        gateGdb_ = gT > gateGdb_ ? gateOpen_ * gateGdb_ + (1.0f - gateOpen_) * gT : gateClose_ * gateGdb_ + (1.0f - gateClose_) * gT;
        if (!gateOn) gateGdb_ = 0.0f;
        gateG_ = dbToGain(gateGdb_);
        // compressor: RMS level of the gated signal, 4:1 with a 10 dB soft knee
        const float lvl = 10.0f * std::log10(std::max(ms_ * 2.0f, 1.0e-12f));   // sine RMS*2 ~ peak power
        const float over = lvl - thr, knee = 10.0f;
        float want;
        if (over <= -knee * 0.5f) want = 0.0f;
        else if (over >= knee * 0.5f) want = -over * 0.75f;
        else { const float t = over + knee * 0.5f; want = -0.75f * t * t / (2.0f * knee); }
        // program-dependent release: quick after short peaks, slow when it's been squeezing for a while
        avgGR_ = avgC_ * avgGR_ + (1.0f - avgC_) * compGdb_;
        const float w = mpc::clamp(-avgGR_ / 8.0f, 0.0f, 1.0f);
        const float rel = relFast_ + (relSlow_ - relFast_) * w;
        compGdb_ = want < compGdb_ ? compAtk_ * compGdb_ + (1.0f - compAtk_) * want : rel * compGdb_ + (1.0f - rel) * want;
        const float tgt = dbToGain(gateGdb_ + compGdb_);
        gStep_ = (tgt - gNow_) / (float)kCtl;
    }

    float sr_ = 44100.0f;
    int look_ = 66, wpos_ = 0, ctl_ = 0, holdLen_ = 165, hold_ = 0, meterHold_ = 0;
    float dl_[2][kMaxLook] = {}, pk_[kMaxLook] = {};
    float gateDetA_ = 0.9f, gateDetR_ = 0.99f, gateOpen_ = 0.5f, gateClose_ = 0.99f, rmsC_ = 0.99f;
    float compAtk_ = 0.9f, relFast_ = 0.99f, relSlow_ = 0.999f, avgC_ = 0.999f, limRel_ = 0.9999f, meterRel_ = 0.9999f;
    float gateEnv_ = 0.0f, gateGdb_ = 0.0f, gateG_ = 1.0f, ms_ = 0.0f, compGdb_ = 0.0f, avgGR_ = 0.0f;
    float gNow_ = 1.0f, gStep_ = 0.0f, limG_ = 1.0f;
    float energy_ = 0.0f, outPk_[2] = {0.0f, 0.0f}, grMeter_ = 0.0f, outGain_ = -1.0f;
};

MPC_PLUGIN_ENTRY(MeltPress)
