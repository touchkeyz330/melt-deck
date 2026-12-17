// vocal_fx.h - building blocks for Melt Vocal: gate, de-esser, compressor, doubler, ping-pong delay,
// reverb. Original Meltdown Empire code (the reverb is Melt Rack's FDN). MIT. Realtime safe:
// buffers are sized in prepare(), nothing allocates while processing.

#ifndef MELT_VOCAL_FX_H
#define MELT_VOCAL_FX_H

#include "mpc_plugin.h"
#include "dsp/math.h"
#include "dsp/biquad.h"

#include <algorithm>
#include <cmath>
#include <vector>

namespace meltvocal
{
using mpc::dsp::Biquad;
using mpc::dsp::BiquadCoeffs;

inline float vocalClip(float u) { return u / (1.0f + std::fabs(u)); }

// ---- gate: downward expander (1:5 below the threshold), 1 ms open, 30 ms hold, ~60 ms close
class Gate
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr;
        att_ = std::exp(-1.0f / (0.0005f * sr_)); rel_ = std::exp(-1.0f / (0.015f * sr_));
        open_ = std::exp(-1.0f / (0.001f * sr_)); close_ = std::exp(-1.0f / (0.060f * sr_));
        hold_ = (int)(0.03f * sr_);
        reset();
    }
    void reset() { env_ = 0.0f; g_ = 1.0f; h_ = 0; }
    float process(float x, float thrLin)   // returns the gain; thrLin <= 0 = off
    {
        if (thrLin <= 0.0f) { g_ = 1.0f; return 1.0f; }
        const float a = std::fabs(x);
        env_ = a > env_ ? att_ * env_ + (1.0f - att_) * a : rel_ * env_ + (1.0f - rel_) * a;
        float t;
        if (env_ >= thrLin || (g_ > 0.9f && env_ > thrLin * 0.5f)) { h_ = hold_; t = 1.0f; }
        else if (h_ > 0) { --h_; t = 1.0f; }
        else { const float r = env_ / thrLin; const float r2 = r * r; t = std::max(0.001f, r2 * r2); }   // (env/thr)^4 = 1:5
        g_ = t > g_ ? open_ * g_ + (1.0f - open_) * t : close_ * g_ + (1.0f - close_) * t;
        return g_;
    }
private:
    float sr_ = 44100.0f, env_ = 0.0f, g_ = 1.0f, att_ = 0.9f, rel_ = 0.99f, open_ = 0.9f, close_ = 0.999f;
    int hold_ = 1000, h_ = 0;
};

// ---- de-esser: when the band above ~5 kHz gets loud relative to the whole voice, turn that band down
class DeEsser
{
public:
    void prepare(double sr)
    {
        hp_.setCoeffs(BiquadCoeffs::highpass(sr, std::min(5200.0f, 0.4f * (float)sr), 0.7071f));
        a_ = std::exp(-1.0f / (0.0008f * (float)sr)); r_ = std::exp(-1.0f / (0.05f * (float)sr));
        reset();
    }
    void reset() { hp_.reset(); eh_ = ef_ = 0.0f; gr_ = 1.0f; }
    // mono control signal in, returns the gain for the high band; split happens outside
    float process(float x, float hpSample, float amount)
    {
        const float ah = std::fabs(hpSample), af = std::fabs(x);
        eh_ = ah > eh_ ? a_ * eh_ + (1.0f - a_) * ah : r_ * eh_ + (1.0f - r_) * ah;
        ef_ = af > ef_ ? a_ * ef_ + (1.0f - a_) * af : r_ * ef_ + (1.0f - r_) * af;
        float t = 1.0f;
        if (amount > 0.0f && eh_ > 1.0e-5f)
        {
            const float ratio = eh_ / (ef_ + 1.0e-9f);
            const float lim = 0.45f - 0.33f * amount;               // allowed share of "s" energy
            if (ratio > lim) t = std::max(0.08f, lim / ratio);
        }
        gr_ = t < gr_ ? t : r_ * gr_ + (1.0f - r_) * t;
        return gr_;
    }
    Biquad hp_;
private:
    float eh_ = 0.0f, ef_ = 0.0f, gr_ = 1.0f, a_ = 0.9f, r_ = 0.999f;
};

// ---- compressor: RMS detector, soft knee, attack 5 ms, release 80 ms; gain computed every 8 samples
class Compressor
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr;
        rms_ = std::exp(-1.0f / (0.006f * sr_));
        att_ = std::exp(-8.0f / (0.005f * sr_)); rel_ = std::exp(-8.0f / (0.08f * sr_));
        reset();
    }
    void reset() { ms_ = 0.0f; gdb_ = 0.0f; g_ = 1.0f; step_ = 0.0f; cnt_ = 0; }
    void set(float thrDb, float ratio, float makeupDb) { thr_ = thrDb; ratio_ = std::max(1.0f, ratio); mk_ = makeupDb; }
    float process(float l, float r)    // returns the gain to apply
    {
        ms_ = rms_ * ms_ + (1.0f - rms_) * 0.5f * (l * l + r * r);
        if (++cnt_ >= 8)
        {
            cnt_ = 0;
            const float lvl = 10.0f * std::log10(ms_ * 2.0f + 1.0e-12f);
            const float over = lvl - thr_, knee = 6.0f, slope = 1.0f - 1.0f / ratio_;
            float want;
            if (over <= -knee * 0.5f) want = 0.0f;
            else if (over >= knee * 0.5f) want = -over * slope;
            else { const float t = over + knee * 0.5f; want = -slope * t * t / (2.0f * knee); }
            gdb_ = want < gdb_ ? att_ * gdb_ + (1.0f - att_) * want : rel_ * gdb_ + (1.0f - rel_) * want;
            step_ = (mpc::dsp::dbToGain(gdb_ + mk_) - g_) * 0.125f;
        }
        g_ += step_;
        return g_;
    }
    float reductionDb() const { return gdb_; }
private:
    float sr_ = 44100.0f, rms_ = 0.99f, att_ = 0.9f, rel_ = 0.99f;
    float thr_ = -18.0f, ratio_ = 3.0f, mk_ = 0.0f, ms_ = 0.0f, gdb_ = 0.0f, g_ = 1.0f, step_ = 0.0f;
    int cnt_ = 0;
};

// ---- doubler: two slightly detuned, slightly late copies, panned apart (sounds like a stacked take)
class Doubler
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr;
        size_t n = 1024; while ((float)n < 0.03f * sr_) n <<= 1;     // >= 30 ms, power of two
        buf_.assign(n, 0.0f); mask_ = (int)n - 1;
        reset();
    }
    void reset() { std::fill(buf_.begin(), buf_.end(), 0.0f); w_ = 0; ph_[0] = 0.0f; ph_[1] = 0.37f; }
    void process(float x, float& outA, float& outB)
    {
        buf_[(size_t)w_] = x;
        static const float baseMs[2] = {13.0f, 21.0f}, rate[2] = {0.23f, 0.31f};
        float o[2];
        for (int v = 0; v < 2; ++v)
        {
            ph_[v] += rate[v] / sr_; if (ph_[v] >= 1.0f) ph_[v] -= 1.0f;
            const float tri = 4.0f * std::fabs(ph_[v] - 0.5f) - 1.0f;            // -1..1, slow
            const float d = (baseMs[v] + 1.6f * tri) * 0.001f * sr_;              // ~ +-8 cents of drift
            float rp = (float)w_ - d; while (rp < 0.0f) rp += (float)buf_.size();
            const int i0 = (int)rp; const float f = rp - (float)i0;
            const float a = buf_[(size_t)i0], b = buf_[(size_t)((i0 + 1) & mask_)];
            o[v] = a + (b - a) * f;
        }
        w_ = (w_ + 1) & mask_;
        outA = o[0]; outB = o[1];
    }
private:
    float sr_ = 44100.0f;
    std::vector<float> buf_;
    int w_ = 0, mask_ = 4095;
    float ph_[2] = {0.0f, 0.0f};
};

// ---- ping-pong delay with filtered feedback
class PingPong
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr;
        const size_t n = (size_t)(2.6 * sr) + 4;
        bl_.assign(n, 0.0f); br_.assign(n, 0.0f);
        for (int c = 0; c < 2; ++c)
        {
            hp_[c].setCoeffs(BiquadCoeffs::highpass(sr, 280.0f, 0.7071f));
            lp_[c].setCoeffs(BiquadCoeffs::lowpass(sr, std::min(5500.0f, 0.4f * sr_), 0.7071f));
        }
        reset();
    }
    void reset()
    {
        std::fill(bl_.begin(), bl_.end(), 0.0f); std::fill(br_.begin(), br_.end(), 0.0f);
        w_ = 0; d_ = -1.0f;
        for (int c = 0; c < 2; ++c) { hp_[c].reset(); lp_[c].reset(); }
    }
    void process(float inL, float inR, float timeSamples, float feedback, bool pingPong, float& outL, float& outR)
    {
        timeSamples = std::min(std::max(timeSamples, 16.0f), (float)bl_.size() - 4.0f);
        if (d_ < 0.0f) d_ = timeSamples;
        d_ += (timeSamples - d_) * 0.0005f;                                       // glide on tempo changes
        float rp = (float)w_ - d_; while (rp < 0.0f) rp += (float)bl_.size();
        const int i0 = (int)rp; const float f = rp - (float)i0; const int i1 = (i0 + 1) % (int)bl_.size();
        const float yl = bl_[(size_t)i0] + (bl_[(size_t)i1] - bl_[(size_t)i0]) * f;
        const float yr = br_[(size_t)i0] + (br_[(size_t)i1] - br_[(size_t)i0]) * f;
        const float fl = lp_[0].process(hp_[0].process(yl)) * feedback, fr = lp_[1].process(hp_[1].process(yr)) * feedback;
        if (pingPong) { const float m = 0.5f * (inL + inR); bl_[(size_t)w_] = m + fr; br_[(size_t)w_] = fl; }
        else { bl_[(size_t)w_] = inL + fl; br_[(size_t)w_] = inR + fr; }
        if (++w_ >= (int)bl_.size()) w_ = 0;
        outL = yl; outR = yr;
    }
private:
    float sr_ = 44100.0f, d_ = -1.0f;
    std::vector<float> bl_, br_;
    int w_ = 0;
    Biquad hp_[2], lp_[2];
};

// ---- safety limiter on the output: instant attack, ~80 ms release, ceiling -0.5 dBFS, plus a soft
//      knee clip for anything that still gets through (stereo-linked, no look-ahead, no latency)
class SafetyLimiter
{
public:
    void prepare(double sr) { rel_ = std::exp(-1.0f / (0.08f * (float)sr)); reset(); }
    void reset() { g_ = 1.0f; }
    void process(float& l, float& r)
    {
        const float pk = std::max(std::fabs(l), std::fabs(r));
        const float want = pk > kCeil ? kCeil / pk : 1.0f;
        g_ = want < g_ ? want : rel_ * g_ + (1.0f - rel_) * want;
        l *= g_; r *= g_;
        l = clip(l); r = clip(r);
    }
    float gain() const { return g_; }
private:
    static constexpr float kCeil = 0.944f;     // -0.5 dBFS
    static float clip(float x)
    {
        const float a = std::fabs(x);
        if (a <= 0.9f) return x;
        const float o = 0.9f + 0.09f * vocalClip((a - 0.9f) / 0.09f);   // smooth approach to 0.99
        return x < 0.0f ? -o : o;
    }
    float g_ = 1.0f, rel_ = 0.999f;
};

// ---- 8-line feedback delay network reverb (from Melt Rack) with pre-delay
class Reverb
{
public:
    void prepare(double sr)
    {
        sr_ = sr;
        static const float ms[8] = {29.7f, 37.1f, 41.1f, 43.7f, 53.3f, 59.9f, 67.7f, 73.1f};
        for (int i = 0; i < 8; ++i) { len_[i] = (int)(ms[i] * 0.001 * sr); line_[i].assign((size_t)len_[i], 0.0f); }
        static const float ap[2] = {4.7f, 11.3f};
        for (int i = 0; i < 2; ++i) { apLen_[i] = (int)(ap[i] * 0.001 * sr); apBuf_[i].assign((size_t)apLen_[i], 0.0f); }
        pre_.assign((size_t)(0.12 * sr) + 4, 0.0f);
        reset();
    }
    void reset()
    {
        for (int i = 0; i < 8; ++i) { std::fill(line_[i].begin(), line_[i].end(), 0.0f); pos_[i] = 0; lp_[i] = 0; }
        for (int i = 0; i < 2; ++i) { std::fill(apBuf_[i].begin(), apBuf_[i].end(), 0.0f); apPos_[i] = 0; }
        std::fill(pre_.begin(), pre_.end(), 0.0f); pw_ = 0;
    }
    void set(float seconds, float damp, float preDelayMs)
    {
        for (int i = 0; i < 8; ++i) g_[i] = std::pow(10.0f, -3.0f * (float)len_[i] / (std::max(0.1f, seconds) * (float)sr_));
        damp_ = mpc::clamp(damp, 0.0f, 0.95f);
        preN_ = std::min((int)pre_.size() - 1, std::max(0, (int)(preDelayMs * 0.001 * sr_)));
    }
    void process(float in, float& outL, float& outR)
    {
        pre_[(size_t)pw_] = in;
        int rp = pw_ - preN_; if (rp < 0) rp += (int)pre_.size();
        float x = pre_[(size_t)rp];
        if (++pw_ >= (int)pre_.size()) pw_ = 0;
        for (int a = 0; a < 2; ++a)
        {
            float& d = apBuf_[a][(size_t)apPos_[a]];
            const float y = d - 0.6f * x;
            d = x + 0.6f * y;
            x = y;
            if (++apPos_[a] >= apLen_[a]) apPos_[a] = 0;
        }
        float o[8], sum = 0.0f;
        for (int i = 0; i < 8; ++i) { o[i] = line_[i][(size_t)pos_[i]]; sum += o[i]; }
        const float hh = sum * 0.25f;
        outL = (o[0] - o[2] + o[4] - o[6]) * 0.5f;
        outR = (o[1] - o[3] + o[5] - o[7]) * 0.5f;
        for (int i = 0; i < 8; ++i)
        {
            const float fb = (o[i] - hh) * g_[i];
            lp_[i] = fb + damp_ * (lp_[i] - fb);
            line_[i][(size_t)pos_[i]] = lp_[i] + x;
            if (++pos_[i] >= len_[i]) pos_[i] = 0;
        }
    }
private:
    double sr_ = 44100.0;
    std::vector<float> line_[8], apBuf_[2], pre_;
    int len_[8] = {}, pos_[8] = {}, apLen_[2] = {}, apPos_[2] = {}, pw_ = 0, preN_ = 0;
    float g_[8] = {}, lp_[8] = {}, damp_ = 0.3f;
};
}  // namespace meltvocal

#endif
