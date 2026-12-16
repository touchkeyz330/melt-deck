// MeltVoice.cpp - low-latency voice isolator for the MPC, by Meltdown Empire.
//
// SPDX-License-Identifier: MIT
//
// Original design. One big ISOLATE knob: keeps the voice, pushes everything else back - steady
// noise (hiss, hum, fans, air-con) AND noise that keeps changing (traffic, crowd, clatter, wind
// gusts), with only ~12 ms of delay so you can use it while recording. Classic signal processing,
// not a neural network: no model files, runs live on the MPC.
//
// How (75 %-overlap STFT, 512 points at 44.1/48 kHz, 1024 above; 257 bands):
//   1. Noise tracker that follows changing noise: per band, the probability that voice is present
//      is worked out from how far the band stands above the current noise estimate (speech-presence
//      probability). Where voice is unlikely, the band updates the noise estimate quickly (~50 ms),
//      where voice is likely, it holds. So the estimate follows a passing car but not your vowels.
//   2. Gain per band: decision-directed Wiener filter (a-priori SNR smoothing - the standard way to
//      avoid "musical noise"), pushed harder and floored deeper as ISOLATE goes up.
//   3. Between words: a voice-presence detector (300-3400 Hz) closes an extra gap gate when nobody
//      is talking, so background between phrases drops further. Fast open, release set by VOICE TYPE.
//   4. VOICE TYPE: Broad (any voice, full range), Speech (tight gate, trims < 70 Hz and > 12 kHz),
//      Singing (gentle gate with long release so held notes and breaths aren't chopped).
//   5. ANALYSIS: Single = both sides share one gain (stereo image never moves); Dual = each side alone.
//   6. WIDTH: stereo width of the result (0 = mono, 100 % = as recorded).
// Meters: Voice (voice presence, drives the skin's aura) and Removed (dB taken out).
// Latency: one FFT frame (512 samples at 44.1/48 kHz = 11.6 / 10.7 ms), reported to the host.

#include "mpc_plugin.h"
#include "dsp/math.h"
#include "dsp/biquad.h"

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

// e^-x for x >= 0, cheap (no libm call per band): (1 - x/256)^256 via 8 squarings, good to ~1 % where it matters
static inline float expNeg(float x)
{
    if (x >= 60.0f) return 0.0f;
    float y = 1.0f - x * (1.0f / 256.0f);
    if (y <= 0.0f) return 0.0f;
    y *= y; y *= y; y *= y; y *= y; y *= y; y *= y; y *= y; y *= y;
    return y;
}

class MeltVoice : public mpc::Plugin
{
public:
    enum Params { kOutput = 0, kIsolate, kType, kAnalysis, kWidth, kVoice, kRemoved, kNumParams };

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Melt Voice";
        i.vendor = "Meltdown Empire";
        i.uniqueId = MPC_FOURCC('M', 'E', 'O', 'h');   // == "uid" in plugin.json
        i.version = 1000;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.latencySamples = 512;
        return i;
    }

    MeltVoice() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        addParam(floatParam("out",     "Output", -12.0f, 12.0f, 0.0f, "dB", 1));          // master level (param 0: harmless)
        addParam(floatParam("isolate", "Isolate", 0.0f, 100.0f, 60.0f, "%", 0));         // how hard the background is pushed back
        addParam(choiceParam("type",   "Voice Type", {"Broad", "Speech", "Singing"}, 0));
        addParam(choiceParam("link",   "Analysis", {"Single", "Dual"}, 0));
        addParam(floatParam("width",   "Width", 0.0f, 100.0f, 100.0f, "%", 0));
        Param vp = floatParam("voice", "Voice", 0.0f, 100.0f, 0.0f, "%", 0);     vp.automatable = false; addParam(vp);
        Param rm = floatParam("removed", "Removed", -40.0f, 0.0f, 0.0f, "dB", 1); rm.automatable = false; addParam(rm);
        if (numParams() != kNumParams) mpc::log("MeltVoice: parameter count mismatch");

        auto program = [this](const char* name, std::initializer_list<std::pair<int, float>> o)
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            for (const auto& p : o) v[(size_t)p.first] = p.second;
            addProgram(name, std::move(v));
        };
        program("Clean Vocal Take", {});
        program("Noisy Room Vocal", {{kIsolate, 80}});
        program("Phone / Street Voice", {{kIsolate, 85}, {kType, 1}});
        program("Podcast Speech", {{kIsolate, 70}, {kType, 1}});
        program("Live Singer", {{kIsolate, 55}, {kType, 2}});
        program("Gentle Polish", {{kIsolate, 30}});
        program("Mono Vocal Focus", {{kIsolate, 70}, {kWidth, 0}});
    }

    void prepare(double sampleRate, int) override
    {
        sr_ = sampleRate;
        N_ = sampleRate > 60000.0 ? 1024 : 512;
        H_ = N_ / 4; B_ = N_ / 2 + 1;
        plan_.init((size_t)N_);
        win_.assign((size_t)N_, 0.0f);
        for (int i = 0; i < N_; ++i) win_[(size_t)i] = std::sqrt(0.5f - 0.5f * std::cos(6.2831853f * (float)i / (float)N_));
        for (int c = 0; c < 2; ++c)
        {
            in_[c].assign((size_t)N_, 0.0f); out_[c].assign((size_t)N_, 0.0f); spec_[c].assign((size_t)N_, cfloat());
            noise_[c].assign((size_t)B_, 0.0f); pbar_[c].assign((size_t)B_, 0.0f); gPrev_[c].assign((size_t)B_, 1.0f);
            gamPrev_[c].assign((size_t)B_, 1.0f); graw_[c].assign((size_t)B_, 1.0f); gain_[c].assign((size_t)B_, 1.0f);
            pres_[c].assign((size_t)B_, 0.0f);
        }
        const float hopSec = (float)H_ / (float)sampleRate;
        aN_ = std::pow(0.8f, hopSec / 0.016f);          // noise update: 0.8 per 16 ms where voice is absent
        aP_ = std::pow(0.9f, hopSec / 0.016f);          // smoothed presence (stagnation guard)
        beta_ = std::pow(0.98f, hopSec / 0.016f);       // decision-directed smoothing
        meterRel_ = std::exp(-hopSec / 0.3f);
        vAtk_ = std::exp(-hopSec / 0.008f);
        k300_ = std::max(1, (int)std::lround(300.0 * N_ / sampleRate));
        k3400_ = std::min(B_ - 1, (int)std::lround(3400.0 * N_ / sampleRate));
        k70_ = std::max(1, (int)std::lround(70.0 * N_ / sampleRate));
        k10k_ = std::min(B_ - 1, (int)std::lround(12000.0 * N_ / sampleRate));
        // pitch-periodicity detector: mono, low-passed, decimated to ~11 kHz
        dec_ = std::max(1, (int)std::lround(sampleRate / 11025.0));
        const double srd = sampleRate / dec_;
        for (int i = 0; i < 2; ++i) aa_[i].setCoeffs(BiquadCoeffs::lowpass(sampleRate, 2000.0f, 0.7071f));
        lagMin_ = std::max(2, (int)std::floor(srd / 600.0));
        lagMax_ = std::min(kRing - kWin - 2, (int)std::ceil(srd / 75.0));
        setLatency(N_);
        reset();
    }

    void reset() override
    {
        for (int c = 0; c < 2; ++c)
        {
            std::fill(in_[c].begin(), in_[c].end(), 0.0f); std::fill(out_[c].begin(), out_[c].end(), 0.0f);
            std::fill(noise_[c].begin(), noise_[c].end(), 0.0f); std::fill(pbar_[c].begin(), pbar_[c].end(), 0.0f);
            std::fill(gPrev_[c].begin(), gPrev_[c].end(), 1.0f); std::fill(gamPrev_[c].begin(), gamPrev_[c].end(), 1.0f);
            std::fill(graw_[c].begin(), graw_[c].end(), 1.0f); std::fill(gain_[c].begin(), gain_[c].end(), 1.0f);
            std::fill(pres_[c].begin(), pres_[c].end(), 0.0f);
        }
        for (int i = 0; i < 2; ++i) aa_[i].reset();
        std::fill(ring_, ring_ + kRing, 0.0f); ringPos_ = 0; decCnt_ = 0; harm_ = 0.0f; onsetEnv_ = 0.0f; hopCnt_ = 0;
        idx_ = 0; frames_ = 0; voiceEnv_ = 0.0f; voiceMeter_ = 0.0f; meter_ = 0.0f; outGain_ = -1.0f; width_ = -1.0f;
        meterHold_ = (int)(0.5 * sr_);
    }

    void process(mpc::ProcessContext& ctx) override
    {
        iso_ = get(kIsolate) * 0.01f;
        type_ = std::min(2, std::max(0, (int)std::lround(get(kType))));
        dual_ = get(kAnalysis) > 0.5f;
        const float tGain = dbToGain(get(kOutput)), tWidth = get(kWidth) * 0.01f;
        if (outGain_ < 0.0f) outGain_ = tGain;
        if (width_ < 0.0f) width_ = tWidth;
        const int nf = ctx.numFrames;
        const float inv = 1.0f / (float)std::max(1, nf);
        const float gStep = (tGain - outGain_) * inv, wStep = (tWidth - width_) * inv;

        float* io[2] = {ctx.outputs[0], ctx.numOutputs > 1 ? ctx.outputs[1] : nullptr};
        const float* ins[2] = {ctx.numInputs > 0 ? ctx.inputs[0] : nullptr, ctx.numInputs > 1 ? ctx.inputs[1] : nullptr};
        if (!ins[1]) ins[1] = ins[0];
        for (int i = 0; i < nf; ++i)
        {
            const float xl = ins[0] ? ins[0][i] : 0.0f, xr = ins[1] ? ins[1][i] : xl;   // read both before writing (in place)
            const int w = N_ - H_ + idx_;
            in_[0][(size_t)w] = xl; in_[1][(size_t)w] = xr;
            const float dm = aa_[1].process(aa_[0].process(0.5f * (xl + xr)));
            if (++decCnt_ >= dec_) { decCnt_ = 0; ring_[ringPos_] = dm; ringPos_ = (ringPos_ + 1) & (kRing - 1); }
            outGain_ += gStep; width_ += wStep;
            const float l = out_[0][(size_t)idx_], r = out_[1][(size_t)idx_];
            const float m = 0.5f * (l + r), s = 0.5f * (l - r) * width_;
            float yl = (m + s) * outGain_, yr = (m - s) * outGain_;
            if (std::fabs(yl) < 1.0e-20f) yl = 0.0f;
            if (std::fabs(yr) < 1.0e-20f) yr = 0.0f;
            io[0][i] = sanitize(yl);
            if (io[1]) io[1][i] = sanitize(yr);
            if (++idx_ == H_) { idx_ = 0; frame(); }
        }
        outGain_ = tGain; width_ = tWidth;
        if (meterHold_ > 0) meterHold_ -= nf;
        else
        {
            set(kVoice, mpc::clamp(voiceMeter_ * 100.0f, 0.0f, 100.0f));
            set(kRemoved, std::max(-40.0f, meter_));
        }
    }

private:
    static constexpr int kRing = 512, kWin = 256;

    // normalised autocorrelation peak over pitch lags 75-600 Hz on the newest kWin decimated samples:
    // ~0.8-0.95 on sung/spoken vowels, < 0.4 on noise, clatter, traffic.
    float periodicity()
    {
        float x[kRing];
        for (int i = 0; i < kRing; ++i) x[i] = ring_[(ringPos_ + i) & (kRing - 1)];   // oldest .. newest
        const int n1 = kRing, n0 = kRing - kWin;
        // whiten (2nd-order prediction error filter fitted to this window): rumble, pink noise and
        // clatter lose their "short-lag" correlation, the pitch period of a voice survives
        {
            float r0 = 1.0e-20f, r1 = 0.0f, r2 = 0.0f;
            for (int n = n0; n < n1; ++n) { r0 += x[n] * x[n]; r1 += x[n] * x[n - 1]; r2 += x[n] * x[n - 2]; }
            const float k1 = r1 / r0;
            const float den = r0 - r1 * k1;
            const float k2 = den > 1.0e-20f ? (r2 - k1 * r1) / den : 0.0f;
            const float a1 = k1 - k2 * k1, a2 = k2;
            for (int n = kRing - 1; n >= 2; --n) x[n] = x[n] - a1 * x[n - 1] - a2 * x[n - 2];
            x[0] = x[1] = 0.0f;
        }
        float e0 = 0.0f;
        for (int n = n0; n < n1; ++n) e0 += x[n] * x[n];
        if (e0 < 1.0e-7f * (float)kWin) return 0.0f;                 // too quiet to judge
        float el = 0.0f;
        for (int n = n0 - lagMin_; n < n1 - lagMin_; ++n) el += x[n] * x[n];
        float best = 0.0f;
        for (int l = lagMin_; l <= lagMax_; ++l)
        {
            float acc = 0.0f;
            for (int n = n0; n < n1; ++n) acc += x[n] * x[n - l];
            const float r = 2.0f * acc / (e0 + el + 1.0e-20f);
            best = std::max(best, r);
            el += x[n0 - l - 1] * x[n0 - l - 1] - x[n1 - l - 1] * x[n1 - l - 1];   // slide to lag l+1
        }
        return best;
    }

    void frame()
    {
        if ((hopCnt_++ & 1) == 0) harm_ = periodicity();
        const float voiced = mpc::clamp((harm_ - 0.38f) * (1.0f / 0.25f), 0.0f, 1.0f);
        for (int c = 0; c < 2; ++c)
        {
            for (int i = 0; i < N_; ++i) spec_[c][(size_t)i] = cfloat(in_[c][(size_t)i] * win_[(size_t)i], 0.0f);
            plan_.run(spec_[c].data(), false);
        }
        const float a = iso_;
        const int nch = dual_ ? 2 : 1;
        const float xiH1 = 31.62f;                          // assumed voice-to-noise ratio when voice is present (15 dB)
        const float kExp = xiH1 / (1.0f + xiH1);
        const float over = 1.0f + 2.0f * a;                 // noise over-estimation
        const float xiMin = std::pow(10.0f, (-15.0f - 15.0f * a) * 0.1f);   // a-priori SNR floor (power ratio)
        const float floorG = dbToGain(-40.0f * std::pow(a, 0.8f));
        const bool init = frames_ < 8;
        float vSum = 0.0f;

        for (int ch = 0; ch < nch; ++ch)
        {
            float* nz = noise_[ch].data(); float* pb = pbar_[ch].data(); float* gp = gPrev_[ch].data();
            float* gm = gamPrev_[ch].data(); float* gr = graw_[ch].data(); float* pr = pres_[ch].data();
            for (int k = 0; k < B_; ++k)
            {
                const float p = (dual_ ? std::norm(spec_[ch][(size_t)k]) : std::norm(spec_[0][(size_t)k]) + std::norm(spec_[1][(size_t)k])) + 1.0e-20f;
                // 1. noise tracking (speech-presence-probability weighted)
                if (init) nz[k] = frames_ == 0 ? p : nz[k] + (p - nz[k]) / (float)(frames_ + 1);
                const float post = p / std::max(nz[k], 1.0e-20f);
                float P = 1.0f / (1.0f + (1.0f + xiH1) * expNeg(post * kExp));
                pb[k] = aP_ * pb[k] + (1.0f - aP_) * P;
                if (pb[k] > 0.99f) P = std::min(P, 0.99f);
                pr[k] = P;
                const float en = (1.0f - P) * p + P * nz[k];
                nz[k] = aN_ * nz[k] + (1.0f - aN_) * en;
                // 2. decision-directed Wiener gain
                const float n2 = over * nz[k];
                const float gam = p / n2;
                const float xi = std::max(xiMin, beta_ * gp[k] * gp[k] * gm[k] + (1.0f - beta_) * std::max(gam - 1.0f, 0.0f));
                const float g = xi / (1.0f + xi);
                gp[k] = g; gm[k] = gam;
                gr[k] = g;
                if (ch == 0 && k >= k300_ && k <= k3400_) vSum += P;
            }
        }
        ++frames_;

        // 3. voice presence (fraction of the speech band that holds voice) -> gap gate
        static const float kRel[3] = {0.09f, 0.07f, 0.25f};     // gate release per voice type (s)
        static const float kGap[3] = {-30.0f, -36.0f, -18.0f};
        static const float kOnset[3] = {0.8f, 0.9f, 0.8f};       // how far a consonant onset opens the gate    // extra cut between phrases at full Isolate
        // voice = periodic (pitched) AND standing out of the noise in the speech band
        const float vBand = mpc::clamp((vSum / (float)(k3400_ - k300_ + 1) - 0.05f) * 4.0f, 0.0f, 1.0f);
        const float vRaw = voiced * vBand;
        const float rel = std::exp(-((float)H_ / (float)sr_) / kRel[type_]);
        voiceEnv_ = vRaw > voiceEnv_ ? vAtk_ * voiceEnv_ + (1.0f - vAtk_) * vRaw : rel * voiceEnv_ + (1.0f - rel) * vRaw;
        voiceMeter_ += (voiceEnv_ - voiceMeter_) * 0.35f;
        // consonants (s, t, k...) aren't pitched: a sudden lift in the speech band cracks the gate open
        // briefly so word starts aren't clipped; if no pitched voice follows it closes again within ~60 ms
        const float onsetRel = std::exp(-((float)H_ / (float)sr_) / 0.06f);
        onsetEnv_ = vBand > onsetEnv_ ? vBand : onsetRel * onsetEnv_;
        const float open = std::max(mpc::clamp(voiceEnv_ * 1.8f, 0.0f, 1.0f), kOnset[type_] * (1.0f - 0.6f * a * a) * onsetEnv_);   // higher Isolate = stricter
        const float gapG = 1.0f - (1.0f - dbToGain(kGap[type_] * a)) * (1.0f - open);
        const float bandCut = dbToGain(-18.0f * a);

        double eIn = 0.0, eOut = 0.0;
        for (int ch = 0; ch < nch; ++ch)
        {
            const std::vector<float>& gr = graw_[ch];
            std::vector<float>& gs = gain_[ch];
            for (int k = 0; k < B_; ++k)
            {
                // light smoothing across neighbours and in time (open fast, close a little slower)
                const float gf = 0.2f * gr[(size_t)std::max(0, k - 1)] + 0.6f * gr[(size_t)k] + 0.2f * gr[(size_t)std::min(B_ - 1, k + 1)];
                float& g = gs[(size_t)k];
                g = gf > g ? gf : 0.5f * g + 0.5f * gf;
                float ge = std::max(floorG, g * gapG);
                if (type_ == 1 && (k < k70_ || k > k10k_)) ge *= bandCut;   // Speech: trim rumble and fizz
                if (a <= 0.0f) ge = 1.0f;
                const int c0 = dual_ ? ch : 0, c1 = dual_ ? ch : 1;
                const float p = dual_ ? std::norm(spec_[ch][(size_t)k]) : std::norm(spec_[0][(size_t)k]) + std::norm(spec_[1][(size_t)k]);
                eIn += p; eOut += p * ge * ge;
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
    int N_ = 512, H_ = 128, B_ = 257, idx_ = 0, type_ = 0, meterHold_ = 0;
    int k300_ = 3, k3400_ = 40, k70_ = 1, k10k_ = 116;
    long long frames_ = 0;
    Biquad aa_[2];
    float ring_[kRing] = {};
    int ringPos_ = 0, decCnt_ = 0, dec_ = 4, lagMin_ = 18, lagMax_ = 147, hopCnt_ = 0;
    float harm_ = 0.0f, onsetEnv_ = 0.0f;
    bool dual_ = false;
    float iso_ = 0.6f, outGain_ = -1.0f, width_ = -1.0f;
    float aN_ = 0.8f, aP_ = 0.9f, beta_ = 0.98f, vAtk_ = 0.5f, meterRel_ = 0.9f;
    float voiceEnv_ = 0.0f, voiceMeter_ = 0.0f, meter_ = 0.0f;
    FFTPlan plan_;
    std::vector<float> win_, in_[2], out_[2], noise_[2], pbar_[2], gPrev_[2], gamPrev_[2], graw_[2], gain_[2], pres_[2];
    std::vector<cfloat> spec_[2];
};

MPC_PLUGIN_ENTRY(MeltVoice)
