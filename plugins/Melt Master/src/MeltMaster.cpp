// MeltMaster.cpp - a two-stage mastering processor for the MPC, by Meltdown Empire.
//
// SPDX-License-Identifier: MIT
//
// Original design. Signal flow (stereo-linked throughout):
//   DYNAMICS (Comp On): glue compressor. Peak/RMS-blend detector on max(|L|,|R|), soft knee (6 dB),
//            Threshold, Ratio, Attack; Release manual or Auto (fast recovery from short hits, slow
//            from sustained compression). Zero latency.
//   LEVEL (Level On):
//     Enhance - transient shaper on the lows (< 150 Hz): + = punchier kick/bass hits, - = softer
//     Detail  - transient shaper on the highs (> 4 kHz): + = crisper snares/hats, - = smoother
//     Impact  - parallel "upward" compression: quiet parts come up, loud parts stay - more density
//     Gain    - drives the mix into the limiter (louder), Ceiling - the absolute peak limit
//     Limiter - the Melt Max engine: 1.5 ms look-ahead, true-peak detection (4x), auto release
//     Dither  - TPDF to 24 or 16 bit (16 Shaped moves the hiss up out of the way)
//   Match Loudness: turns the output down by the loudness the processing added, so you can judge
//            the sound and not just "louder" (switch it off before you bounce).
//   Out Trim, meters: compressor and limiter gain reduction (VU needles) and output L/R (ladders).
// Latency: 3 ms (shaper + limiter look-ahead) + 11 samples, reported to the host. CPU: a few % of one MPC core.

#include "mpc_plugin.h"
#include "dsp/math.h"
#include "dsp/biquad.h"
#include "dsp/smoother.h"

#include <algorithm>
#include <cmath>
#include <cstdint>

using namespace mpc::dsp;

class MeltMaster : public mpc::Plugin
{
public:
    enum Params { kTrim = 0, kCompOn, kAttack, kRelease, kAutoRel, kRatio, kThreshold,
                  kLevelOn, kGain, kEnhance, kDetail, kImpact, kCeiling, kDither, kMatch,
                  kCompGR, kLimGR, kOutL, kOutR, kNumParams };

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Melt Master";
        i.vendor = "Meltdown Empire";
        i.uniqueId = MPC_FOURCC('M', 'g', 'X', 'n');   // == "uid" in plugin.json
        i.version = 1000;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.latencySamples = 66 + 66 + kInterpDelay - 1;
        return i;
    }

    MeltMaster() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        addParam(floatParam("trim",   "Out Trim", -12.0f, 6.0f, 0.0f, "dB", 1));
        addParam(boolParam ("compon", "Comp On", true));
        addParam(logParam  ("att",    "Attack", 0.1f, 100.0f, 10.0f, "ms", 1));
        addParam(logParam  ("rel",    "Release", 20.0f, 1000.0f, 150.0f, "ms", 0));
        addParam(boolParam ("auto",   "Auto Rel", true));
        addParam(logParam  ("ratio",  "Ratio", 1.0f, 20.0f, 2.0f, ":1", 1));
        addParam(floatParam("thr",    "Threshold", -40.0f, 0.0f, -10.0f, "dB", 1));
        addParam(boolParam ("levon",  "Level On", true));
        addParam(floatParam("gain",   "Gain", 0.0f, 18.0f, 3.0f, "dB", 1));
        addParam(floatParam("enh",    "Enhance", -10.0f, 10.0f, 0.0f, "", 1));
        addParam(floatParam("det",    "Detail", -10.0f, 10.0f, 0.0f, "", 1));
        addParam(floatParam("imp",    "Impact", 0.0f, 10.0f, 0.0f, "", 1));
        addParam(floatParam("ceil",   "Ceiling", -3.0f, 0.0f, -0.3f, "dB", 1));
        addParam(choiceParam("dither", "Dither", {"Off", "24-bit", "16 Shaped"}, 0));
        addParam(boolParam ("match",  "Match Loud", false));
        const char* meters[4][2] = {{"cgr", "Comp GR"}, {"lgr", "Limit GR"}, {"outl", "Out L"}, {"outr", "Out R"}};
        for (int m = 0; m < 4; ++m)
        {
            Param p = floatParam(meters[m][0], meters[m][1], m < 2 ? -20.0f : -40.0f, 0.0f, m < 2 ? 0.0f : -40.0f, "dB", 1);
            p.automatable = false;
            addParam(p);
        }
        if (numParams() != kNumParams) mpc::log("MeltMaster: parameter count mismatch");

        auto program = [this](const char* name, std::initializer_list<std::pair<int, float>> o)
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            for (const auto& p : o) v[(size_t)p.first] = p.second;
            addProgram(name, std::move(v));
        };
        program("Clean Master", {});
        program("Loud & Punchy", {{kGain, 7}, {kEnhance, 4}, {kDetail, 2}, {kImpact, 3}, {kRatio, 2.5f}, {kThreshold, -14}});
        program("Trap Slam", {{kGain, 9}, {kEnhance, 6}, {kDetail, 3}, {kImpact, 5}, {kAttack, 20}, {kRatio, 3}, {kThreshold, -16}, {kCeiling, -0.1f}});
        program("Gentle Glue", {{kGain, 2}, {kRatio, 1.5f}, {kThreshold, -18}, {kAttack, 30}, {kRelease, 300}, {kAutoRel, 0}});
        program("Smooth Vocal Bus", {{kGain, 2}, {kDetail, -3}, {kRatio, 3}, {kThreshold, -20}, {kAttack, 5}, {kImpact, 2}});
        program("Streaming Safe", {{kGain, 4}, {kCeiling, -1.0f}, {kRatio, 2}, {kThreshold, -12}});
        program("16-bit Bounce", {{kGain, 5}, {kDither, 2}});

        // 4x interpolator for true-peak detection (Kaiser-windowed sinc, 96 taps, 24 per phase)
        auto i0 = [](double x) { double s = 1, t = 1; for (int k = 1; k < 40; ++k) { t *= (x / (2 * k)) * (x / (2 * k)); s += t; } return s; };
        const double beta = 6.0, c = 47.5;
        for (int n = 0; n < 96; ++n)
        {
            const double x = (n - c) / 4.0;
            const double sinc = std::fabs(x) < 1e-12 ? 1.0 : std::sin(3.14159265358979 * x) / (3.14159265358979 * x);
            const double r = (n - c) / c;
            fir_[n % 4][n / 4] = (float)(sinc * i0(beta * std::sqrt(std::max(0.0, 1.0 - r * r))) / i0(beta));
        }
        for (int p = 0; p < 4; ++p) { float s = 0; for (int k = 0; k < 24; ++k) s += fir_[p][k]; for (int k = 0; k < 24; ++k) fir_[p][k] /= s; }
    }

    void prepare(double sampleRate, int) override
    {
        sr_ = sampleRate;
        look_ = std::min(kMaxLook - 1, std::max(16, (int)std::lround(0.0015 * sampleRate)));
        sLook_ = std::min(kSD - 1, (int)std::lround(0.0015 * sampleRate));
        setLatency(look_ + kInterpDelay - 1 + sLook_);
        fastRel_ = coef(0.012f); slowAtk_ = coef(0.080f); slowRel_ = coef(0.600f); slowUp_ = coef(0.250f);
        meterRel_ = std::exp(-1.0f / (0.300f * (float)sampleRate));
        // band splitters for Enhance (lows) and Detail (highs)
        for (int c = 0; c < 2; ++c)
        {
            lowF_[c].setCoeffs(BiquadCoeffs::lowpass(sampleRate, 150.0f, 0.7071f));
            highF_[c].setCoeffs(BiquadCoeffs::highpass(sampleRate, 4000.0f, 0.7071f));
        }
        envFa_ = coef(0.001f); envFr_ = coef(0.020f); envSa_ = coef(0.020f); envSr_ = coef(0.200f);
        impA_ = coef(0.005f); impR_ = coef(0.080f);
        trim_.setTime(20.0f, sampleRate); gainS_.setTime(30.0f, sampleRate); match_.setTime(200.0f, sampleRate);
        reset();
    }

    void reset() override
    {
        std::fill(&dly_[0][0], &dly_[0][0] + 2 * kDly, 0.0f);
        std::fill(&hist_[0][0], &hist_[0][0] + 2 * 32, 0.0f);
        std::fill(std::begin(req_), std::end(req_), 1.0f);
        std::fill(std::begin(minq_), std::end(minq_), 0LL);
        qHead_ = qTail_ = 0;
        std::fill(std::begin(boxBuf_), std::end(boxBuf_), 1.0f);
        boxSum_ = (double)look_;
        pos_ = hpos_ = boxPos_ = 0; t_ = 0;
        g_ = slow_ = 1.0f; prevPk_ = 0.0f;
        compGrDb_ = 0.0f; compSlowDb_ = 0.0f; rms_ = 0.0f;
        for (int c = 0; c < 2; ++c) { lowF_[c].reset(); highF_[c].reset(); }
        for (int b = 0; b < 2; ++b) { envF_[b] = envS_[b] = 0.0f; tg_[b] = 1.0f; }
        impEnv_ = 0.0f;
        std::fill(&sdl_[0][0], &sdl_[0][0] + 2 * kSD, 0.0f); std::fill(&sdb_[0][0][0], &sdb_[0][0][0] + 4 * kSD, 0.0f); spos_ = 0;
        mComp_ = mLim_ = 0.0f; mOut_[0] = mOut_[1] = -40.0f;
        meterHold_ = (int)(0.5 * sr_);
        err_[0][0] = err_[0][1] = err_[1][0] = err_[1][1] = 0.0f;
        rng_ = 0x12345678u;
        trim_.snap(dbToGain(get(kTrim)));
        gainS_.snap(dbToGain(getBool(kLevelOn) ? get(kGain) : 0.0f));
        match_.snap(1.0f);
    }

    void process(mpc::ProcessContext& ctx) override
    {
        const bool compOn = getBool(kCompOn), levelOn = getBool(kLevelOn), autoRel = getBool(kAutoRel);
        const float thr = get(kThreshold), ratio = std::max(1.0f, get(kRatio));
        const float slope = 1.0f - 1.0f / ratio, knee = 6.0f;
        const float atkC = coef(get(kAttack) * 0.001f), relC = coef(get(kRelease) * 0.001f);
        const float autoFast = coef(0.08f), autoSlow = coef(1.2f);
        const float enh = levelOn ? get(kEnhance) * 0.1f : 0.0f, det = levelOn ? get(kDetail) * 0.1f : 0.0f;
        const float imp = levelOn ? get(kImpact) * 0.1f : 0.0f;
        const float ceil = levelOn ? dbToGain(get(kCeiling)) : 1.0f;
        const int dither = getInt(kDither);
        gainS_.setTarget(dbToGain(levelOn ? get(kGain) : 0.0f));
        trim_.setTarget(dbToGain(get(kTrim)));
        const int n = ctx.numFrames;
        const float* inL = ctx.inputs && ctx.numInputs > 0 ? ctx.inputs[0] : nullptr;
        const float* inR = ctx.inputs && ctx.numInputs > 1 ? ctx.inputs[1] : inL;
        float* oL = ctx.outputs[0];
        float* oR = ctx.numOutputs > 1 ? ctx.outputs[1] : nullptr;
        float blockMinG = 1.0f, blockComp = 0.0f, pkOut[2] = {0.0f, 0.0f};

        for (int i = 0; i < n; ++i)
        {
            float x[2] = {inL ? inL[i] : 0.0f, 0.0f};
            x[1] = inR ? inR[i] : x[0];

            // ---------------- DYNAMICS
            if (compOn)
            {
                const float pk = std::max(std::fabs(x[0]), std::fabs(x[1]));
                rms_ += 0.002f * (pk * pk - rms_);
                const float lvl = 20.0f * std::log10(std::max(1.0e-6f, 0.5f * pk + 0.5f * std::sqrt(rms_ * 2.0f)));
                const float over = lvl - thr;
                float want = 0.0f;   // gain reduction in dB (<= 0)
                if (over > knee * 0.5f) want = -slope * over;
                else if (over > -knee * 0.5f) { const float o = over + knee * 0.5f; want = -slope * o * o / (2.0f * knee); }
                if (want < compGrDb_) compGrDb_ += (want - compGrDb_) * atkC;
                else if (autoRel)
                {
                    // auto: quick back to the average reduction, then slowly
                    const float tgt = std::min(want, compSlowDb_);
                    compGrDb_ += (compGrDb_ < compSlowDb_ ? (tgt - compGrDb_) * autoFast : (want - compGrDb_) * autoSlow);
                }
                else compGrDb_ += (want - compGrDb_) * relC;
                compSlowDb_ += (compGrDb_ - compSlowDb_) * autoSlow;
                const float g = dbToGain(compGrDb_);
                x[0] *= g; x[1] *= g;
                blockComp = std::min(blockComp, compGrDb_);
            }

            // ---------------- LEVEL: transient shaping (lows / highs) and Impact
            // the shaper looks 1.5 ms ahead: detect on the live signal, apply to the delayed one,
            // so the gain change lands on the transient itself (always delayed, so timing never moves)
            float bands[2][2] = {{lowF_[0].process(x[0]), lowF_[1].process(x[1])},
                                 {highF_[0].process(x[0]), highF_[1].process(x[1])}};
            float bandD[2][2];
            for (int c = 0; c < 2; ++c)
            {
                sdl_[c][spos_] = x[c]; sdb_[0][c][spos_] = bands[0][c]; sdb_[1][c][spos_] = bands[1][c];
                const int r = (spos_ - sLook_ + kSD) & (kSD - 1);
                x[c] = sdl_[c][r]; bandD[0][c] = sdb_[0][c][r]; bandD[1][c] = sdb_[1][c][r];
            }
            spos_ = (spos_ + 1) & (kSD - 1);
            if (levelOn)
            {
                const float amt[2] = {enh, det};
                for (int b = 0; b < 2; ++b)
                {
                    if (amt[b] == 0.0f && tg_[b] == 1.0f) continue;
                    const float e = std::max(std::fabs(bands[b][0]), std::fabs(bands[b][1]));
                    envF_[b] += (e > envF_[b] ? envFa_ : envFr_) * (e - envF_[b]);
                    envS_[b] += (e > envS_[b] ? envSa_ : envSr_) * (e - envS_[b]);
                    const float tr = mpc::clamp(envF_[b] / (envS_[b] + 1.0e-6f) - 1.0f, 0.0f, 2.0f);   // > 0 on attacks
                    const float target = mpc::clamp(1.0f + amt[b] * 0.9f * tr, 0.25f, 2.8f);
                    tg_[b] += (target - tg_[b]) * 0.02f;
                    x[0] += bandD[b][0] * (tg_[b] - 1.0f);
                    x[1] += bandD[b][1] * (tg_[b] - 1.0f);
                }
                if (imp > 0.0f)
                {
                    // parallel heavy compressor (-30 dB, 10:1) mixed back in: lifts the quiet parts
                    const float e = std::max(std::fabs(x[0]), std::fabs(x[1]));
                    impEnv_ += (e > impEnv_ ? impA_ : impR_) * (e - impEnv_);
                    const float lv = 20.0f * std::log10(std::max(1.0e-6f, impEnv_));
                    const float gdb = lv > -30.0f ? -(lv + 30.0f) * 0.9f : 0.0f;
                    const float pg = dbToGain(gdb + 8.0f) * imp * 0.6f;
                    x[0] += x[0] * pg; x[1] += x[1] * pg;
                }
            }

            // ---------------- LIMITER (look-ahead, true peak)
            const float gIn = gainS_.process();
            x[0] *= gIn; x[1] *= gIn;
            float y[2];
            if (levelOn)
            {
                float pk = 0.0f;
                for (int c = 0; c < 2; ++c)
                {
                    hist_[c][hpos_] = x[c];
                    for (int p = 0; p < 4; ++p)
                    {
                        float acc = 0.0f;
                        for (int k = 0; k < 24; ++k) acc += fir_[p][k] * hist_[c][(hpos_ - k + 32) & 31];
                        pk = std::max(pk, std::fabs(acc) * kTpMargin);
                    }
                    pk = std::max(pk, std::fabs(hist_[c][(hpos_ - kInterpDelay + 32) & 31]));
                    pk = std::max(pk, std::fabs(hist_[c][(hpos_ - kInterpDelay + 1 + 32) & 31]));
                }
                hpos_ = (hpos_ + 1) & 31;
                const float pk2 = std::max(pk, prevPk_);
                prevPk_ = pk;
                const float need = pk2 > ceil ? ceil / pk2 : 1.0f;
                req_[t_ & (kMaxLook - 1)] = need;
                while (qTail_ > qHead_ && req_[minq_[(qTail_ - 1) & (kMaxLook - 1)] & (kMaxLook - 1)] >= need) --qTail_;
                minq_[qTail_ & (kMaxLook - 1)] = t_;
                ++qTail_;
                while (t_ - minq_[qHead_ & (kMaxLook - 1)] >= look_) ++qHead_;
                const float wmin = req_[minq_[qHead_ & (kMaxLook - 1)] & (kMaxLook - 1)];
                ++t_;
                boxSum_ += (double)wmin - (double)boxBuf_[boxPos_];
                boxBuf_[boxPos_] = wmin;
                boxPos_ = boxPos_ + 1 >= look_ ? 0 : boxPos_ + 1;
                if (boxPos_ == 0) { double s = 0; for (int k = 0; k < look_; ++k) s += boxBuf_[k]; boxSum_ = s; }
                const float target = std::min(1.0f, (float)(boxSum_ / (double)look_));
                if (target < g_) g_ = target;
                else if (g_ < slow_) g_ += (std::min(target, slow_) - g_) * fastRel_;
                else g_ += (target - g_) * slowUp_;
                g_ = std::min(g_, target);
                slow_ += (target < slow_ ? slowAtk_ : slowRel_) * (target - slow_);
                blockMinG = std::min(blockMinG, g_);
            }
            // delay both paths by the look-ahead so turning Level off never shifts the timing
            const int d = look_ + kInterpDelay - 1;
            for (int c = 0; c < 2; ++c)
            {
                dly_[c][pos_] = x[c];
                float v = dly_[c][(pos_ - d + kDly) & (kDly - 1)];
                if (levelOn) { v *= g_; v = std::max(-ceil, std::min(ceil, v)); }
                y[c] = v;
            }
            pos_ = (pos_ + 1) & (kDly - 1);

            // ---------------- output: Match Loudness, trim, dither
            const float addDb = levelOn ? 20.0f * std::log10(std::max(1.0e-4f, gIn * slow_)) : 0.0f;
            match_.setTarget(getBool(kMatch) ? dbToGain(-std::max(0.0f, addDb)) : 1.0f);
            const float og = trim_.process() * match_.process();
            y[0] *= og; y[1] *= og;
            if (dither > 0) ditherStereo(y, dither == 1 ? 1 : 3, levelOn ? ceil : 1.0f);
            for (int c = 0; c < 2; ++c) pkOut[c] = std::max(pkOut[c], std::fabs(y[c]));
            oL[i] = sanitize(y[0]);
            if (oR) oR[i] = sanitize(y[1]);
        }

        // ---------------- meters (fast up, ~300 ms fall)
        const float fall = 1.0f - std::pow(meterRel_, (float)n);
        const float limDb = 20.0f * std::log10(std::max(blockMinG, 1.0e-4f));
        mComp_ = blockComp < mComp_ ? blockComp : mComp_ + (blockComp - mComp_) * fall;
        mLim_ = limDb < mLim_ ? limDb : mLim_ + (limDb - mLim_) * fall;
        for (int c = 0; c < 2; ++c)
        {
            const float db = 20.0f * std::log10(std::max(pkOut[c], 1.0e-4f));
            mOut_[c] = db > mOut_[c] ? db : mOut_[c] + (db - mOut_[c]) * fall;
        }
        if (meterHold_ > 0) meterHold_ -= n;
        else
        {
            set(kCompGR, std::max(-20.0f, mComp_));
            set(kLimGR, std::max(-20.0f, mLim_));
            set(kOutL, mpc::clamp(mOut_[0], -40.0f, 0.0f));
            set(kOutR, mpc::clamp(mOut_[1], -40.0f, 0.0f));
        }
    }

private:
    static constexpr int kMaxLook = 512, kDly = 1024, kInterpDelay = 12, kSD = 256;
    static constexpr float kTpMargin = 1.0593f;   // +0.5 dB

    float coef(float seconds) const { return 1.0f - std::exp(-1.0f / (std::max(1.0e-4f, seconds) * (float)sr_)); }
    float rnd() { rng_ ^= rng_ << 13; rng_ ^= rng_ >> 17; rng_ ^= rng_ << 5; return (float)(rng_ >> 8) / 16777216.0f; }

    void ditherStereo(float* y, int mode, float ceil)
    {
        const float q = mode == 1 ? 1.0f / 8388608.0f : 1.0f / 32768.0f;
        for (int c = 0; c < 2; ++c)
        {
            float v = y[c];
            if (mode == 3) v -= 1.5f * err_[c][0] - 0.6f * err_[c][1];
            const float d = (rnd() - rnd()) * q;
            float out = std::round((v + d) / q) * q;
            const float top = std::floor(ceil / q) * q;
            out = std::max(-top, std::min(top, out));
            if (mode == 3) { err_[c][1] = err_[c][0]; err_[c][0] = out - v; }
            y[c] = out;
        }
    }

    double sr_ = 44100.0;
    int look_ = 66;
    float fir_[4][24] = {};
    float hist_[2][32] = {};
    int hpos_ = 0;
    float req_[kMaxLook] = {};
    long long minq_[kMaxLook] = {};
    long long qHead_ = 0, qTail_ = 0, t_ = 0;
    float boxBuf_[kMaxLook] = {};
    double boxSum_ = 0.0;
    int boxPos_ = 0;
    float dly_[2][kDly] = {};
    int pos_ = 0;
    float g_ = 1.0f, slow_ = 1.0f, prevPk_ = 0.0f;
    float slowUp_ = 0.0001f, fastRel_ = 0.01f, slowAtk_ = 0.001f, slowRel_ = 0.0001f, meterRel_ = 0.999f;
    float compGrDb_ = 0.0f, compSlowDb_ = 0.0f, rms_ = 0.0f;
    Biquad lowF_[2], highF_[2];
    float envF_[2] = {}, envS_[2] = {}, tg_[2] = {1.0f, 1.0f};
    float envFa_ = 0.1f, envFr_ = 0.01f, envSa_ = 0.01f, envSr_ = 0.001f;
    float impEnv_ = 0.0f, impA_ = 0.01f, impR_ = 0.001f;
    float sdl_[2][kSD] = {}, sdb_[2][2][kSD] = {};
    int spos_ = 0, sLook_ = 66;
    float mComp_ = 0.0f, mLim_ = 0.0f, mOut_[2] = {-40.0f, -40.0f};
    int meterHold_ = 0;
    float err_[2][2] = {};
    uint32_t rng_ = 0x12345678u;
    Smoother trim_, gainS_, match_;
};

MPC_PLUGIN_ENTRY(MeltMaster)
