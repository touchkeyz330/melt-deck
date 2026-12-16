// MeltDry.cpp - one-knob de-reverb for the MPC, by Meltdown Empire.
//
// SPDX-License-Identifier: MIT
//
// Original design. Turn DRY up and the room (reverb tail, slap, "bathroom" sound) comes off a
// vocal or instrument recording while the voice itself stays in front. Classic signal processing,
// not a neural network: it runs live on the MPC with no model files.
//
// How it works (per frequency band, 75 %-overlap STFT, 1024 points at 44.1/48 kHz, 2048 above):
//   1. The late reverb you hear now is mostly what was sung a few tens of milliseconds ago, decaying
//      at the room's rate. So the plugin predicts it: Late(t) = Power(t - Td) * decay^Td, where the
//      decay comes from ROOM SIZE (reverb time RT60) and Td from MODE (Singing 50 ms, Speech 35 ms,
//      Instrument 70 ms). Sound earlier than Td (direct sound + earliest reflections) is never
//      predicted, so it is kept: that is what keeps the voice natural and "present".
//   2. That predicted tail is subtracted (Wiener-style gain with a floor). DRY sets how hard
//      (over-subtraction) and how deep (floor down to -30 dB).
//   3. The gain is smoothed across neighbouring bands and in time (opens instantly on new notes,
//      closes gently) so it doesn't "twinkle". SMOOTH trades sharpness for fewer artefacts.
//   4. MIX blends the original back in (in the spectrum, so it stays phase-aligned); OUTPUT trims.
//   ANALYSIS: Stereo Linked = both sides share one gain (image never moves); Dual Mono = each side
//   on its own (for two different mics).
// Meters: Removed (dB of energy taken out) and Room Left (estimated % of the output that is still
// reverb) - the skin's mist orb follows Room Left.
// Latency: one FFT frame (1024 samples at 44.1/48 kHz), reported to the host. CPU: about the same
// as Melt Clean.

#include "mpc_plugin.h"
#include "dsp/math.h"

#include <algorithm>
#include <cmath>
#include <complex>
#include <vector>

using namespace mpc::dsp;
using cfloat = std::complex<float>;

struct FFTPlan
{
    size_t n = 0;
    std::vector<uint32_t> rev;
    std::vector<float> cs, sn;
    void init(size_t size)
    {
        n = size; rev.assign(size, 0); cs.assign(size / 2, 0.0f); sn.assign(size / 2, 0.0f);
        int bits = 0; while ((size_t)1 << bits < n) ++bits;
        for (size_t i = 0; i < n; ++i) { uint32_t r = 0; for (int b = 0; b < bits; ++b) if (i & ((size_t)1 << b)) r |= 1u << (bits - 1 - b); rev[i] = r; }
        for (size_t k = 0; k < n / 2; ++k) { const double a = -2.0 * 3.14159265358979323846 * (double)k / (double)n; cs[k] = (float)std::cos(a); sn[k] = (float)std::sin(a); }
    }
    void run(cfloat* data, bool inverse) const
    {
        float* d = reinterpret_cast<float*>(data);
        for (size_t i = 0; i < n; ++i) if (i < rev[i]) { std::swap(d[2 * i], d[2 * rev[i]]); std::swap(d[2 * i + 1], d[2 * rev[i] + 1]); }
        const float sgn = inverse ? -1.0f : 1.0f;
        for (size_t len = 2; len <= n; len <<= 1)
        {
            const size_t half = len / 2, step = n / len;
            for (size_t i = 0; i < n; i += len)
                for (size_t k = 0; k < half; ++k)
                {
                    const float wr = cs[k * step], wi = sgn * sn[k * step];
                    float* u = d + 2 * (i + k); float* v = d + 2 * (i + k + half);
                    const float tr = v[0] * wr - v[1] * wi, ti = v[0] * wi + v[1] * wr;
                    v[0] = u[0] - tr; v[1] = u[1] - ti;
                    u[0] += tr; u[1] += ti;
                }
        }
        if (inverse) { const float s = 1.0f / (float)n; for (size_t i = 0; i < 2 * n; ++i) d[i] *= s; }
    }
};

class MeltDry : public mpc::Plugin
{
public:
    enum Params { kOutput = 0, kDry, kMode, kRoom, kAnalysis, kSmooth, kMix, kRemoved, kRoomLeft, kNumParams };

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Melt Dry";
        i.vendor = "Meltdown Empire";
        i.uniqueId = MPC_FOURCC('M', 'e', 'L', 'j');   // == "uid" in plugin.json
        i.version = 1000;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.latencySamples = 1024;
        return i;
    }

    MeltDry() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        addParam(floatParam("out",    "Output", -12.0f, 12.0f, 0.0f, "dB", 1));          // master level (param 0: harmless)
        addParam(floatParam("dry",    "Dry", 0.0f, 100.0f, 50.0f, "%", 0));              // how much room to remove
        addParam(choiceParam("mode",  "Mode", {"Singing", "Speech", "Instrument"}, 0));  // how much early sound to protect
        addParam(logParam  ("room",   "Room Size", 0.2f, 4.0f, 1.2f, "s", 2));           // reverb time (RT60) of the room
        addParam(choiceParam("link",  "Analysis", {"Stereo Linked", "Dual Mono"}, 0));
        addParam(floatParam("smooth", "Smooth", 0.0f, 100.0f, 50.0f, "%", 0));          // fewer artefacts <-> sharper
        addParam(floatParam("mix",    "Mix", 0.0f, 100.0f, 100.0f, "%", 0));
        Param rm = floatParam("removed", "Removed", -30.0f, 0.0f, 0.0f, "dB", 1);  rm.automatable = false; addParam(rm);
        Param rl = floatParam("roomleft", "Room Left", 0.0f, 100.0f, 0.0f, "%", 0); rl.automatable = false; addParam(rl);
        if (numParams() != kNumParams) mpc::log("MeltDry: parameter count mismatch");

        auto program = [this](const char* name, std::initializer_list<std::pair<int, float>> o)
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            for (const auto& p : o) v[(size_t)p.first] = p.second;
            addProgram(name, std::move(v));
        };
        program("Vocal Booth Fix", {});
        program("Bedroom Vocal", {{kDry, 65}, {kRoom, 0.7f}});
        program("Big Room Vocal", {{kDry, 75}, {kRoom, 2.0f}, {kSmooth, 65}});
        program("Podcast / Speech", {{kDry, 70}, {kMode, 1}, {kRoom, 0.8f}});
        program("Instrument Dry-Up", {{kDry, 55}, {kMode, 2}, {kRoom, 1.5f}});
        program("Sample De-Room", {{kDry, 85}, {kRoom, 1.8f}, {kSmooth, 70}});
        program("Subtle Tighten", {{kDry, 30}, {kRoom, 1.0f}});
    }

    void prepare(double sampleRate, int) override
    {
        sr_ = sampleRate;
        N_ = sampleRate > 60000.0 ? 2048 : 1024;
        H_ = N_ / 4; B_ = N_ / 2 + 1;
        plan_.init((size_t)N_);
        win_.assign((size_t)N_, 0.0f);
        for (int i = 0; i < N_; ++i) win_[(size_t)i] = std::sqrt(0.5f - 0.5f * std::cos(6.2831853f * (float)i / (float)N_));
        // history long enough for the longest Td (70 ms) at any rate
        hist_ = std::max(4, (int)std::ceil(0.21 * sampleRate / (double)H_) + 1);   // longest look-back: RT60 4 s / 20
        for (int c = 0; c < 2; ++c)
        {
            in_[c].assign((size_t)N_, 0.0f); out_[c].assign((size_t)N_, 0.0f); spec_[c].assign((size_t)N_, cfloat());
            ps_[c].assign((size_t)B_, 0.0f); hp_[c].assign((size_t)B_ * (size_t)hist_, 0.0f); hs_[c].assign((size_t)B_ * (size_t)hist_, 0.0f);
            graw_[c].assign((size_t)B_, 1.0f); sd_[c].assign((size_t)B_, 0.0f); xs_[c].assign((size_t)B_, 0.0f); tailE_[c].assign((size_t)B_, 0.0f); gain_[c].assign((size_t)B_, 1.0f); late_[c].assign((size_t)B_, 0.0f);
        }
        rise_.assign((size_t)B_, 0);
        meterRel_ = std::exp(-1.0f / (0.3f * (float)sampleRate / (float)H_));
        setLatency(N_);
        reset();
    }

    void reset() override
    {
        for (int c = 0; c < 2; ++c)
        {
            std::fill(in_[c].begin(), in_[c].end(), 0.0f); std::fill(out_[c].begin(), out_[c].end(), 0.0f);
            std::fill(ps_[c].begin(), ps_[c].end(), 0.0f); std::fill(hp_[c].begin(), hp_[c].end(), 0.0f); std::fill(hs_[c].begin(), hs_[c].end(), 0.0f);
            std::fill(gain_[c].begin(), gain_[c].end(), 1.0f); std::fill(graw_[c].begin(), graw_[c].end(), 1.0f);
            std::fill(late_[c].begin(), late_[c].end(), 0.0f); std::fill(sd_[c].begin(), sd_[c].end(), 0.0f); std::fill(xs_[c].begin(), xs_[c].end(), 0.0f);
        }
        idx_ = 0; hpos_ = 0; meter_ = 0.0f; room_ = 0.0f; outGain_ = -1.0f;
        meterHold_ = (int)(0.5 * sr_);
    }

    void process(mpc::ProcessContext& ctx) override
    {
        dry_ = get(kDry) * 0.01f;
        mode_ = (int)std::lround(get(kMode));
        rt60_ = mpc::clamp(get(kRoom), 0.2f, 4.0f);
        dual_ = get(kAnalysis) > 0.5f;
        smooth_ = get(kSmooth) * 0.01f;
        mix_ = get(kMix) * 0.01f;
        const float target = dbToGain(get(kOutput));
        if (outGain_ < 0.0f) outGain_ = target;
        const float gStep = (target - outGain_) / (float)std::max(1, ctx.numFrames);

        const int nf = ctx.numFrames;
        float* io[2] = {ctx.outputs[0], ctx.numOutputs > 1 ? ctx.outputs[1] : nullptr};
        const float* ins[2] = {ctx.numInputs > 0 ? ctx.inputs[0] : nullptr, ctx.numInputs > 1 ? ctx.inputs[1] : nullptr};
        if (!ins[1]) ins[1] = ins[0];
        for (int i = 0; i < nf; ++i)
        {
            const float xl = ins[0] ? ins[0][i] : 0.0f, xr = ins[1] ? ins[1][i] : xl;   // read both before writing (in place)
            const int w = N_ - H_ + idx_;
            in_[0][(size_t)w] = xl; in_[1][(size_t)w] = xr;
            outGain_ += gStep;
            float yl = out_[0][(size_t)idx_] * outGain_, yr = out_[1][(size_t)idx_] * outGain_;
            if (std::fabs(yl) < 1.0e-20f) yl = 0.0f;
            if (std::fabs(yr) < 1.0e-20f) yr = 0.0f;
            io[0][i] = sanitize(yl);
            if (io[1]) io[1][i] = sanitize(yr);
            if (++idx_ == H_) { idx_ = 0; frame(); }
        }
        outGain_ = target;
        if (meterHold_ > 0) meterHold_ -= nf;
        else
        {
            set(kRemoved, std::max(-30.0f, meter_));
            set(kRoomLeft, mpc::clamp(room_, 0.0f, 100.0f));
        }
    }

private:
    void frame()
    {
        for (int c = 0; c < 2; ++c)
        {
            for (int i = 0; i < N_; ++i) spec_[c][(size_t)i] = cfloat(in_[c][(size_t)i] * win_[(size_t)i], 0.0f);
            plan_.run(spec_[c].data(), false);
        }

        // mode: Td (protected early part), strength scale, deepest floor
        static const float kTd[3] = {0.050f, 0.035f, 0.070f};
        static const float kOver[3] = {1.0f, 1.2f, 0.8f};
        static const float kFloorDb[3] = {-24.0f, -30.0f, -18.0f};
        const int m = mode_ < 0 ? 0 : (mode_ > 2 ? 2 : mode_);
        const float hopSec = (float)H_ / (float)sr_;
        const float f = std::pow(10.0f, -6.0f * hopSec / rt60_);   // reverb power decay per hop (60 dB in RT60)
        // (1) sustain model: L(t) = f L(t-1) + c Direct(t-D); assumes a mild late/direct ratio rho
        const int D = std::min(hist_ - 1, std::max(1, (int)std::lround(kTd[m] / hopSec)));
        const float fD = std::pow(f, (float)D);
        const float a = dry_;
        const float rho = 0.35f * a;
        const float c = rho * (1.0f - f) / fD;
        // (2) tail detector: compare with the power a "3 dB of room decay" ago (RT60/20, at least Td).
        //     Steady note: ratio ~1. Reverb tail: power fell exactly like the room -> flagged.
        const int D2 = std::min(hist_ - 1, std::max(D, (int)std::lround(rt60_ / 20.0f / hopSec)));
        const float fD2 = std::pow(f, (float)D2);
        const float tailDepth = 1.0f - dbToGain(kFloorDb[m] * std::pow(a, 0.7f));   // how far a detected tail is pulled down
        const float holdK = std::pow(f, 0.5f);                 // flagged tail fades out over ~RT60/10 if not confirmed
        const float floorG = dbToGain(kFloorDb[m] * std::min(1.0f, a * 1.4f) * kOver[m]);
        const float closeK = 0.55f + 0.35f * smooth_;           // gain closing speed per frame
        const float sideW = 0.15f + 0.2f * smooth_;            // neighbour weight in frequency smoothing
        const int nch = dual_ ? 2 : 1;
        const int rd = (hpos_ - D + hist_) % hist_, rd2 = (hpos_ - D2 + hist_) % hist_;

        for (int ch = 0; ch < nch; ++ch)
        {
            float* hcur = &hp_[ch][(size_t)hpos_ * (size_t)B_];
            const float* hold = &hp_[ch][(size_t)rd * (size_t)B_];
            float* scur = &hs_[ch][(size_t)hpos_ * (size_t)B_];
            const float* sold = &hs_[ch][(size_t)rd2 * (size_t)B_];
            float* L = late_[ch].data();
            float* sd = sd_[ch].data();
            float* xs = xs_[ch].data();
            for (int k = 0; k < B_; ++k)
            {
                const float p = dual_ ? std::norm(spec_[ch][(size_t)k]) + 1.0e-24f
                                      : std::norm(spec_[0][(size_t)k]) + std::norm(spec_[1][(size_t)k]) + 1.0e-24f;
                float& s = ps_[ch][(size_t)k];
                s = 0.5f * s + 0.5f * p;                            // light smoothing of the power
                L[k] = std::min(f * L[k] + c * hold[k], s);
                hcur[k] = std::max(0.0f, s - L[k]);                 // direct-sound estimate
                const float prev = sd[k];
                sd[k] = 0.75f * sd[k] + 0.25f * p;                  // steadier power for the tail detector
                rise_[(size_t)k] = sd[k] > 1.3f * prev ? 1 : 0;      // something new started in this band
                scur[k] = sd[k];
            }
            // tail detector on 5-band neighbourhoods: fall = power D2 ago / power now.
            // Steady note: ~1. Reverb tail: ~1/fD2 (3 dB). Flagged tails are held until the band rises again.
            const float hi = std::pow(fD2, -0.7f);
            const float inv = 1.0f / (hi - 1.15f);
            for (int k = 0; k < B_; ++k)
            {
                const int k0 = std::max(0, k - 2), k1 = std::min(B_ - 1, k + 2);
                float so = 0.0f, sn = 0.0f;
                for (int j = k0; j <= k1; ++j) { so += sold[j]; sn += scur[j]; }
                const float x = mpc::clamp((so / (sn + 1.0e-30f) - 1.15f) * inv, 0.0f, 1.0f);
                xs[k] = rise_[(size_t)k] ? x : std::max(x, xs[k] * holdK);
                const float s = ps_[ch][(size_t)k];
                const float gTail = 1.0f - tailDepth * xs[k];
                const float gSus = 1.0f - L[k] / s;
                graw_[ch][(size_t)k] = std::max(floorG, std::min(gTail, gSus));
                tailE_[ch][(size_t)k] = std::max(L[k], xs[k] * s);   // for the Room Left meter
            }
        }
        hpos_ = (hpos_ + 1) % hist_;
        double eIn = 0.0, eOut = 0.0, eLate = 0.0;
        for (int c = 0; c < nch; ++c)
        {
            const std::vector<float>& gr = graw_[c];
            std::vector<float>& gs = gain_[c];
            for (int k = 0; k < B_; ++k)
            {
                const float gl = gr[(size_t)std::max(0, k - 1)], gh = gr[(size_t)std::min(B_ - 1, k + 1)];
                const float gf = sideW * (gl + gh) + (1.0f - 2.0f * sideW) * gr[(size_t)k];
                float& g = gs[(size_t)k];
                g = gf > g ? gf : closeK * g + (1.0f - closeK) * gf;   // open instantly on new sound, close gently
                const float ge = a <= 0.0f ? 1.0f : mix_ * g + (1.0f - mix_);
                const int c0 = dual_ ? c : 0, c1 = dual_ ? c : 1;
                const float p = dual_ ? std::norm(spec_[c][(size_t)k]) : std::norm(spec_[0][(size_t)k]) + std::norm(spec_[1][(size_t)k]);
                eIn += p; eOut += p * ge * ge; eLate += std::min(tailE_[c][(size_t)k], p) * ge * ge;
                spec_[c0][(size_t)k] *= ge;
                if (c1 != c0) spec_[c1][(size_t)k] *= ge;
                if (k > 0 && k < N_ / 2)
                {
                    spec_[c0][(size_t)(N_ - k)] = std::conj(spec_[c0][(size_t)k]);
                    if (c1 != c0) spec_[c1][(size_t)(N_ - k)] = std::conj(spec_[c1][(size_t)k]);
                }
            }
        }
        const float grDb = eIn > 1.0e-18 ? (float)(10.0 * std::log10(std::max(eOut / eIn, 1.0e-6))) : 0.0f;
        meter_ = grDb < meter_ ? grDb : meter_ + (grDb - meter_) * (1.0f - meterRel_);
        const float rl = eIn > 1.0e-12 ? (float)(100.0 * std::min(1.0, 1.4 * eLate / eIn)) : 0.0f;   // remaining room vs. what came in
        room_ += (rl - room_) * (1.0f - meterRel_);

        for (int c = 0; c < 2; ++c)
        {
            plan_.run(spec_[c].data(), true);
            std::vector<float>& o = out_[c];
            std::copy(o.begin() + H_, o.end(), o.begin());
            std::fill(o.end() - H_, o.end(), 0.0f);
            for (int i = 0; i < N_; ++i) o[(size_t)i] += spec_[c][(size_t)i].real() * win_[(size_t)i] * 0.5f;
            std::copy(in_[c].begin() + H_, in_[c].end(), in_[c].begin());
        }
    }

    double sr_ = 44100.0;
    int N_ = 1024, H_ = 256, B_ = 513, idx_ = 0, hist_ = 16, hpos_ = 0, meterHold_ = 0, mode_ = 0;
    float dry_ = 0.5f, rt60_ = 1.2f, smooth_ = 0.5f, mix_ = 1.0f, outGain_ = -1.0f;
    bool dual_ = false;
    float meter_ = 0.0f, room_ = 0.0f, meterRel_ = 0.9f;
    FFTPlan plan_;
    std::vector<float> win_, in_[2], out_[2], ps_[2], hp_[2], hs_[2], graw_[2], gain_[2], late_[2], sd_[2], xs_[2], tailE_[2];
    std::vector<unsigned char> rise_;
    std::vector<cfloat> spec_[2];
};

MPC_PLUGIN_ENTRY(MeltDry)
