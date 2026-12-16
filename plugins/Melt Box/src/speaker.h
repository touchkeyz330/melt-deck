// speaker.h - Melt Box speaker section: boombox / radio / cassette / phone / car trunk / laptop.
//
// SPDX-License-Identifier: MIT
//
// Original design. Per channel: speaker high-pass, two cabinet resonances, a small bass boost, an
// asymmetric soft clip (the little amp, DRIVE), the speaker's roll-off (steeper on small speakers).
// An automatic level match around the drive stage (slow, ~0.3 s) means Drive changes the sound,
// not the volume, and each model is level-matched on pink noise (within about 1 dB; Car Trunk is
// left ~2 dB darker/quieter on purpose). Small speakers (radio, phone, car) are mono.

#ifndef MELT_BOX_SPEAKER_H
#define MELT_BOX_SPEAKER_H

#include "dsp/biquad.h"
#include "dsp/math.h"

#include <algorithm>
#include <cmath>

namespace meltbox
{
struct SpeakerModel
{
    float hp, hpQ, p1f, p1q, p1g, p2f, p2q, p2g, lp, lpQ;
    bool steep, mono;
    float drive, makeupDb;
};

// index 0 = Boombox ... 5 = Laptop (the plugin's "Speaker" choice is this + 1; 0 there is Off)
static const SpeakerModel kSpeakers[6] = {
    // hp     Q     p1f    p1q  p1g   p2f     p2q  p2g   lp       lpQ  steep  mono   drive  makeup
    {70.f,   0.7f, 110.f,  1.0f, 5.f, 3000.f, 1.0f, 3.f,  9000.f,  0.7f, false, false, 0.25f, 0.8f},   // Boombox
    {450.f,  0.9f, 1200.f, 1.1f, 6.f, 2600.f, 2.0f, 3.f,  3800.f,  0.9f, true,  true,  0.50f, 0.5f},   // Pocket Radio
    {35.f,   0.7f, 85.f,   1.2f, 3.f, 6000.f, 0.7f, -2.f, 12500.f, 0.6f, false, false, 0.20f, 2.5f},   // Cassette Deck
    {320.f,  1.0f, 1500.f, 1.0f, 4.f, 2800.f, 2.0f, 2.f,  3400.f,  1.0f, true,  true,  0.35f, 1.3f},   // Phone
    {30.f,   0.7f, 60.f,   1.0f, 8.f, 180.f,  0.8f, 2.f,  260.f,   0.8f, true,  true,  0.30f, 2.0f},   // Car Trunk
    {260.f,  1.2f, 1000.f, 1.0f, 3.f, 4500.f, 1.5f, 4.f,  15000.f, 0.7f, false, false, 0.15f, 0.5f},   // Laptop
};

inline float boxClip(float u) { return u / (1.0f + std::fabs(u)); }

class Speaker
{
public:
    void prepare(float sr)
    {
        sr_ = sr;
        agcC_ = std::exp(-1.0f / (0.3f * sr));
        agcStep_ = 1.0f - std::exp(-1.0f / (0.05f * sr));
        model_ = -1;
        reset();
    }

    void reset()
    {
        for (int c = 0; c < 2; ++c) { hp_[c].reset(); p1_[c].reset(); p2_[c].reset(); bs_[c].reset(); lp1_[c].reset(); lp2_[c].reset(); }
        msIn_ = msOut_ = 0.0f; agc_ = agcT_ = -1.0f; cnt_ = 0;
    }

    // call once per block; model 0..5, drive 0..1
    void set(int model, float drive)
    {
        model = std::min(5, std::max(0, model));
        if (model != model_) setFilters(model);
        const SpeakerModel& M = kSpeakers[model];
        const float amt = std::min(1.2f, M.drive * 0.5f + drive);
        pre_ = mpc::dsp::dbToGain(30.0f * amt);
        bias_ = 0.15f * amt;
        bOff_ = boxClip(bias_);
        mk_ = mpc::dsp::dbToGain(M.makeupDb);
        steep_ = M.steep; mono_ = M.mono;
        if (agc_ < 0.0f) agc_ = agcT_ = (1.0f + bias_) * (1.0f + bias_) / pre_;
    }

    void process(float& l, float& r)
    {
        if (++cnt_ >= 32)
        {
            cnt_ = 0;
            agcT_ = std::min(2.0f, std::max(0.05f, std::sqrt((msIn_ + 1.0e-10f) / (msOut_ + 1.0e-10f / (pre_ * pre_)))));
        }
        agc_ += (agcT_ - agc_) * agcStep_;
        if (mono_) { const float m = 0.5f * (l + r); l = r = m; }
        float* io[2] = {&l, &r};
        for (int c = 0; c < (mono_ ? 1 : 2); ++c)
        {
            float v = hp_[c].process(*io[c]);
            v = p1_[c].process(v); v = p2_[c].process(v); v = bs_[c].process(v);
            const float vin = v;
            v = boxClip(v * pre_ + bias_) - bOff_;
            msIn_ = agcC_ * msIn_ + (1.0f - agcC_) * vin * vin;
            msOut_ = agcC_ * msOut_ + (1.0f - agcC_) * v * v;
            v *= agc_ * mk_;
            v = lp1_[c].process(v);
            if (steep_) v = lp2_[c].process(v);
            *io[c] = v;
        }
        if (mono_) r = l;
    }

private:
    void setFilters(int model)
    {
        using mpc::dsp::BiquadCoeffs;
        const SpeakerModel& M = kSpeakers[model];
        const double sr = sr_;
        const float nyq = 0.45f * sr_;
        for (int c = 0; c < 2; ++c)
        {
            hp_[c].setCoeffs(BiquadCoeffs::highpass(sr, std::min(M.hp, nyq), M.hpQ));
            p1_[c].setCoeffs(BiquadCoeffs::peak(sr, std::min(M.p1f, nyq), M.p1q, M.p1g));
            p2_[c].setCoeffs(BiquadCoeffs::peak(sr, std::min(M.p2f, nyq), M.p2q, M.p2g));
            bs_[c].setCoeffs(BiquadCoeffs::lowShelf(sr, std::min(std::max(M.hp * 1.6f, 110.0f), nyq), 0.7071f, 3.0f));
            lp1_[c].setCoeffs(BiquadCoeffs::lowpass(sr, std::min(M.lp, nyq), M.lpQ));
            lp2_[c].setCoeffs(BiquadCoeffs::lowpass(sr, std::min(M.lp * 1.15f, nyq), 0.6f));
        }
        model_ = model;
    }

    float sr_ = 44100.0f;
    int model_ = -1, cnt_ = 0;
    bool steep_ = false, mono_ = false;
    float pre_ = 1.0f, bias_ = 0.0f, bOff_ = 0.0f, mk_ = 1.0f;
    float msIn_ = 0.0f, msOut_ = 0.0f, agc_ = -1.0f, agcT_ = -1.0f, agcC_ = 0.9999f, agcStep_ = 0.001f;
    mpc::dsp::Biquad hp_[2], p1_[2], p2_[2], bs_[2], lp1_[2], lp2_[2];
};
}  // namespace meltbox

#endif
