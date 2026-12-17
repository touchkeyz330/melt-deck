// tune_engine.h - Melt-Tune's pitch-correction engine as a module, for Melt Vocal.
//
// SPDX-License-Identifier: MIT
//
// Same engine as Melt-Tune 1.1 (Meltdown Empire): YIN pitch detection at a quarter of the sample
// rate, nearest allowed note in Key/Scale with hysteresis, Retune / Humanize / Flex, and a
// pitch-synchronous overlap-add (PSOLA) shifter that keeps stereo. Realtime safe: no allocation.

#ifndef MELT_VOCAL_TUNE_ENGINE_H
#define MELT_VOCAL_TUNE_ENGINE_H

#include "mpc_plugin.h"
#include "dsp/math.h"
#include "dsp/biquad.h"

#include <algorithm>
#include <cmath>
#include <cstdint>

namespace meltvocal
{
class TuneEngine
{
public:
    struct Settings
    {
        int key = 0, scale = 0;           // scale: 0 chromatic, 1 major, 2 minor, 3 harm minor, 4 pent maj, 5 pent min, 6 blues, 7 dorian
        float retuneMs = 25.0f;           // 0 = instant (hard tune)
        float amount = 1.0f;              // 0..1
        float transpose = 0.0f;           // semitones
        float humanize = 0.0f, flex = 0.0f;
        int range = 1;                    // 0 low, 1 mid, 2 high voice
    };

    void prepare(double sampleRate)
    {
        sr_ = sampleRate;
        dsr_ = sampleRate / kDecim;
        const mpc::dsp::BiquadCoeffs a = mpc::dsp::BiquadCoeffs::lowpass(sampleRate, (float)(0.2 * dsr_), 0.5412f);
        const mpc::dsp::BiquadCoeffs b = mpc::dsp::BiquadCoeffs::lowpass(sampleRate, (float)(0.2 * dsr_), 1.3066f);
        aa1_.setCoeffs(a); aa2_.setCoeffs(b);
        for (int i = 0; i < kWinTable; ++i) hann_[i] = 0.5f - 0.5f * std::cos(2.0f * 3.14159265f * (float)i / (float)kWinTable);
        hann_[kWinTable] = hann_[0];
        margin_ = 0.001 * sampleRate;
        hopSec_ = (float)(kHop * kDecim / sampleRate);
        reset();
    }

    void reset()
    {
        aa1_.reset(); aa2_.reset();
        std::fill(std::begin(dec_), std::end(dec_), 0.0f);
        std::fill(std::begin(bufL_), std::end(bufL_), 0.0f);
        std::fill(std::begin(bufR_), std::end(bufR_), 0.0f);
        decPos_ = decCount_ = hopCount_ = 0;
        for (auto& g : grains_) g = Grain();
        now_ = 4096; untilGrain_ = 0.0; lastCentre_ = 0.0;
        f0_ = 0.0f; skipped_ = false; voiced_ = false; targetNote_ = -1000; shift_ = 0.0f; ratio_ = 1.0f;
        ctl_ = 0; heldSec_ = 0.0f; noteAvg_ = 60.0f; level_ = 0.0f;
        noteHist_[0] = noteHist_[1] = 60.0f;
    }

    // per block
    void set(const Settings& s)
    {
        s_ = s;
        const float heldW = mpc::clamp((heldSec_ - 0.12f) / 0.4f, 0.0f, 1.0f);
        const float effMs = s.retuneMs + s.humanize * heldW * 300.0f;
        effCoef_ = effMs <= 0.5f ? 1.0f : 1.0f - std::exp(-1000.0f * (float)kCtl / (effMs * (float)sr_));
    }

    // per sample, in place
    void process(float& l, float& r)
    {
        static const float fmin[] = {60.0f, 80.0f, 150.0f}, fmax[] = {500.0f, 900.0f, 1500.0f};
        const float inL = l, inR = r;
        const float lp = aa2_.process(aa1_.process(0.5f * (inL + inR)));
        if (++decCount_ >= kDecim)
        {
            decCount_ = 0;
            dec_[decPos_] = lp;
            decPos_ = (decPos_ + 1) & (kDecBuf - 1);
            level_ += 0.01f * (lp * lp - level_);
            if (++hopCount_ >= kHop) { hopCount_ = 0; const int rg = mpc::clamp(s_.range, 0, 2); detect(fmin[rg], fmax[rg]); decide(); heldSec_ += hopSec_; }
        }
        if (ctl_ == 0)
        {
            float want = s_.transpose;
            if (voiced_ && targetNote_ > -1000)
            {
                const float dev = (float)targetNote_ - sungNote_;
                float w = 1.0f;
                if (s_.flex > 0.0f)
                {
                    const float thr = (1.0f - s_.flex) * 0.6f + 0.05f;
                    w = mpc::clamp(1.0f - (std::fabs(dev) - thr) / 0.25f, 0.0f, 1.0f);
                }
                want += s_.amount * w * dev;
            }
            shift_ += effCoef_ * (want - shift_);
            ratio_ = mpc::dsp::semitonesToRatio(mpc::clamp(shift_, -24.0f, 24.0f));
        }
        ctl_ = (ctl_ + 1) % kCtl;

        bufL_[now_ & (kBuf - 1)] = inL; bufR_[now_ & (kBuf - 1)] = inR;
        if (--untilGrain_ <= 0.0) spawnGrain();
        float wl = 0.0f, wr = 0.0f;
        for (int gI = 0; gI < kGrains; ++gI)
        {
            Grain& gr = grains_[gI];
            if (gr.len <= 0.0) continue;
            const float w = win((float)(gr.pos / gr.len)) * gr.gain;
            const double src = gr.start + gr.pos;
            const int64_t k = (int64_t)std::floor(src);
            const float f = (float)(src - (double)k);
            const float l0 = bufL_[k & (kBuf - 1)], l1 = bufL_[(k + 1) & (kBuf - 1)];
            const float r0 = bufR_[k & (kBuf - 1)], r1 = bufR_[(k + 1) & (kBuf - 1)];
            wl += w * (l0 + f * (l1 - l0));
            wr += w * (r0 + f * (r1 - r0));
            gr.pos += 1.0;
            if (gr.pos >= gr.len) gr.len = 0.0;
        }
        ++now_;
        l = wl; r = wr;
    }

    // displays
    bool voiced() const { return voiced_ && targetNote_ > -1000; }
    int targetNote() const { return targetNote_; }
    float sungNote() const { return sungNote_; }

private:
    static constexpr int kDecim = 4, kDecBuf = 1024, kDetWin = 384, kHop = 64, kBuf = 8192, kCtl = 32, kWinTable = 1024, kGrains = 16;
    static constexpr float kLead = 0.015f;

    float win(float p) const
    {
        const float x = p * (float)kWinTable;
        const int k = (int)x;
        return hann_[k] + (x - (float)k) * (hann_[k + 1] - hann_[k]);
    }

    void spawnGrain()
    {
        const double P = mpc::clamp(voiced_ && f0_ > 0.0f ? sr_ / (double)f0_ : 0.006 * sr_, 0.0015 * sr_, 0.02 * sr_);
        const double r = mpc::clamp((double)ratio_, 0.25, 4.0);
        const double S = P / r;
        const double L = 2.0 * std::max(P, S);
        const double target = (double)now_ - 0.5 * L - margin_ - 2.0;
        double c = lastCentre_ + P * std::round((target - lastCentre_) / P);
        if (c > target) c -= P;
        if (c < target - 4.0 * P - L || c > target) c = target;
        lastCentre_ = c;
        for (int gI = 0; gI < kGrains; ++gI)
            if (grains_[gI].len <= 0.0)
            {
                Grain& gr = grains_[gI];
                gr.start = c - 0.5 * L; gr.len = L; gr.pos = -untilGrain_; gr.gain = (float)(2.0 * S / L);
                break;
            }
        untilGrain_ += S;
    }

    void detect(float fmin, float fmax)
    {
        const int tauMax = std::min(kDecBuf - kDetWin - 2, (int)(dsr_ / fmin));
        const int tauMin = std::max(2, (int)(dsr_ / fmax));
        const int n = kDetWin + tauMax;
        const int start = (decPos_ - n) & (kDecBuf - 1);
        for (int j = 0; j < n; ++j) frame_[j] = dec_[(start + j) & (kDecBuf - 1)];
        if (level_ < 1.0e-5f) { voiced_ = false; return; }
        float running = 0.0f;
        cmnd_[0] = 1.0f;
        for (int tau = 1; tau <= tauMax; ++tau)
        {
            float d = 0.0f;
            const float* a = frame_; const float* b = frame_ + tau;
            for (int j = 0; j < kDetWin; ++j) { const float e = a[j] - b[j]; d += e * e; }
            running += d;
            cmnd_[tau] = running > 0.0f ? d * (float)tau / running : 1.0f;
        }
        int best = -1;
        for (int tau = tauMin; tau < tauMax; ++tau)
            if (cmnd_[tau] < 0.12f) { while (tau + 1 < tauMax && cmnd_[tau + 1] < cmnd_[tau]) ++tau; best = tau; break; }
        if (best < 0)
        {
            int m = tauMin;
            for (int tau = tauMin; tau < tauMax; ++tau) if (cmnd_[tau] < cmnd_[m]) m = tau;
            if (cmnd_[m] > 0.3f) { voiced_ = false; return; }
            best = m;
        }
        float t = (float)best;
        if (best > 1 && best < tauMax - 1)
        {
            const float a = cmnd_[best - 1], b = cmnd_[best], c = cmnd_[best + 1];
            const float den = a - 2.0f * b + c;
            if (std::fabs(den) > 1.0e-9f) t += 0.5f * (a - c) / den;
        }
        const float f = (float)dsr_ / t;
        const float note = 69.0f + 12.0f * std::log2(f / 440.0f);
        if (voiced_ && std::fabs(note - noteHist_[0]) > 5.0f && std::fabs(note - noteHist_[1]) > 5.0f && !skipped_) { skipped_ = true; return; }
        skipped_ = false;
        noteHist_[1] = voiced_ ? noteHist_[0] : note;
        noteHist_[0] = note;
        f0_ = f;
        voiced_ = true;
    }

    void decide()
    {
        if (!voiced_) return;
        const float slope = (noteHist_[0] - noteHist_[1]) / hopSec_;
        sungNote_ = noteHist_[0] + mpc::clamp(slope * kLead, -1.0f, 1.0f);
        static const uint16_t masks[] = {
            0xFFF,
            (1 << 0) | (1 << 2) | (1 << 4) | (1 << 5) | (1 << 7) | (1 << 9) | (1 << 11),
            (1 << 0) | (1 << 2) | (1 << 3) | (1 << 5) | (1 << 7) | (1 << 8) | (1 << 10),
            (1 << 0) | (1 << 2) | (1 << 3) | (1 << 5) | (1 << 7) | (1 << 8) | (1 << 11),
            (1 << 0) | (1 << 2) | (1 << 4) | (1 << 7) | (1 << 9),
            (1 << 0) | (1 << 3) | (1 << 5) | (1 << 7) | (1 << 10),
            (1 << 0) | (1 << 3) | (1 << 5) | (1 << 6) | (1 << 7) | (1 << 10),
            (1 << 0) | (1 << 2) | (1 << 3) | (1 << 5) | (1 << 7) | (1 << 9) | (1 << 10)};
        const uint16_t mask = masks[mpc::clamp(s_.scale, 0, 7)];
        const int key = s_.key;
        auto allowed = [&](int n) { return (mask >> (((n - key) % 12 + 12) % 12)) & 1; };
        int best = -1000; float bestD = 1e9f;
        const int c = (int)std::lround(sungNote_);
        for (int n = c - 12; n <= c + 12; ++n)
            if (allowed(n)) { const float d = std::fabs((float)n - sungNote_); if (d < bestD) { bestD = d; best = n; } }
        if (targetNote_ > -1000 && allowed(targetNote_) && best != targetNote_)
            if (std::fabs((float)targetNote_ - sungNote_) < bestD + 0.15f) best = targetNote_;
        if (std::fabs(sungNote_ - noteAvg_) > 0.75f) { heldSec_ = 0.0f; noteAvg_ = sungNote_; }
        else noteAvg_ += 0.08f * (sungNote_ - noteAvg_);
        targetNote_ = best;
    }

    Settings s_;
    double sr_ = 44100.0, dsr_ = 11025.0;
    mpc::dsp::Biquad aa1_, aa2_;
    float dec_[kDecBuf] = {0}, frame_[kDecBuf] = {0}, cmnd_[kDecBuf] = {0};
    int decPos_ = 0, decCount_ = 0, hopCount_ = 0;
    float level_ = 0.0f, f0_ = 0.0f, sungNote_ = 60.0f, noteHist_[2] = {60.0f, 60.0f}, hopSec_ = 0.0058f;
    bool skipped_ = false, voiced_ = false;
    int targetNote_ = -1000;
    float heldSec_ = 0.0f, noteAvg_ = 60.0f, shift_ = 0.0f, ratio_ = 1.0f, effCoef_ = 1.0f;
    int ctl_ = 0;
    struct Grain { double start = 0.0, len = 0.0, pos = 0.0; float gain = 1.0f; };
    Grain grains_[kGrains];
    double untilGrain_ = 0.0, lastCentre_ = 0.0, margin_ = 44.0;
    int64_t now_ = 0;
    float bufL_[kBuf] = {0}, bufR_[kBuf] = {0};
    float hann_[kWinTable + 1] = {0};
};
}  // namespace meltvocal

#endif
