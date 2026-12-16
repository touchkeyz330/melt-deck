// beat.h - tempo and beat finder for Melt Box (runs on a worker thread, never the audio thread).
//
// SPDX-License-Identifier: MIT
//
// Original design, classic method:
//   1. onset curve = spectral flux (log-magnitude rise per frequency bin, ~5 ms hop), plus a low-band
//      (< 150 Hz) flux used to find the "one" (kicks);
//   2. tempo = autocorrelation of the onset curve scored over 60-190 BPM with its harmonics
//      (period, 2x, 4x and the half period) and a broad preference around 120 BPM;
//   3. beat phase = comb over the onset curve; downbeat = the beat (of 4) with the most low-band onsets.
// Tested on synthetic grooves from 68 to 160 BPM (boom-bap, trap, house, swing, soul): tempo exact to 0.1 %
// except very slow songs, which can read double (a real ambiguity - the plugin has a x2 / /2 fix); beats
// within ~5-10 ms; the "one" right ~80 % of the time (kick-on-1-and-3 and four-on-the-floor grooves are
// the hard cases - the plugin's Start Beat control rotates the pads).

#ifndef MELT_BOX_BEAT_H
#define MELT_BOX_BEAT_H

#include <algorithm>
#include <cmath>
#include <complex>
#include <vector>

namespace meltbox
{
struct BeatInfo
{
    bool ok = false;
    double bpm = 0.0;
    double beatLen = 0.0;      // samples (at the analysed rate)
    double lastBeat = 0.0;     // sample index (from the start of the analysed span) of the last beat
    int barPhase = 0;          // the downbeat is barPhase beats before lastBeat
    float confidence = 0.0f;
};

class BeatFinder
{
public:
    // mono samples x[0..n) at rate sr
    BeatInfo analyse(const float* x, size_t n, double sr)
    {
        BeatInfo bi;
        const int N = sr > 60000.0 ? 2048 : 1024;
        const int hop = std::max(64, (int)std::lround(sr / 187.5));
        if (n < (size_t)(N + hop * 400)) return bi;
        const size_t frames = (n - (size_t)N) / (size_t)hop;
        prepareFft(N);
        const int bins = N / 2;
        const int lowBins = std::max(2, (int)std::lround(150.0 * N / sr));
        prev_.assign((size_t)bins, 0.0f);
        flux_.assign(frames, 0.0f); low_.assign(frames, 0.0f);
        bands_.assign(frames * kBands, 0.0f);
        int bandOf[4096];
        for (int k = 0; k < bins && k < 4096; ++k)
        {
            const double hz = (double)k * sr / N;
            bandOf[k] = (hz < 150.0 || hz > 4000.0) ? -1 : std::min(kBands - 1, (int)(kBands * std::log(hz / 150.0) / std::log(4000.0 / 150.0)));
        }
        for (size_t f = 0; f < frames; ++f)
        {
            const float* s = x + f * (size_t)hop;
            for (int i = 0; i < N; ++i) buf_[(size_t)i] = std::complex<float>(s[i] * win_[(size_t)i], 0.0f);
            fft(buf_.data(), N);
            float fl = 0.0f, lo = 0.0f;
            for (int k = 1; k < bins; ++k)
            {
                const float m = std::log1p(100.0f * std::abs(buf_[(size_t)k]));
                if (k < 4096 && bandOf[k] >= 0) bands_[f * kBands + (size_t)bandOf[k]] += m;
                const float d = m - prev_[(size_t)k];
                prev_[(size_t)k] = m;
                if (d > 0.0f) { fl += d; if (k <= lowBins) lo += d; }
            }
            if (f > 0) { flux_[f] = fl; low_[f] = lo; }
        }
        // local mean removal (~0.35 s)
        std::vector<float> o(frames);
        {
            const int w = 32;
            std::vector<double> cs(frames + 1, 0.0);
            for (size_t f = 0; f < frames; ++f) cs[f + 1] = cs[f] + flux_[f];
            for (size_t f = 0; f < frames; ++f)
            {
                const size_t a = f >= (size_t)w ? f - (size_t)w : 0, b = std::min(frames, f + (size_t)w + 1);
                o[f] = std::max(0.0f, flux_[f] - (float)((cs[b] - cs[a]) / (double)(b - a)));
            }
        }
        // autocorrelation up to the 60 BPM period x4
        const double fps = sr / hop;
        const int maxLag = std::min((int)frames - 2, (int)std::ceil(fps * 60.0 / 60.0 * 4.0) + 2);
        ac_.assign((size_t)maxLag + 2, 0.0);
        for (int L = 1; L <= maxLag; ++L)
        {
            double s = 0;
            for (size_t f = (size_t)L; f < frames; ++f) s += (double)o[f] * o[f - (size_t)L];
            ac_[(size_t)L] = s / (double)(frames - (size_t)L);
        }
        auto A = [&](double L) -> double
        {
            if (L < 1.0 || L >= (double)maxLag) return 0.0;
            const int i = (int)L; const double fr = L - i;
            return ac_[(size_t)i] * (1.0 - fr) + ac_[(size_t)i + 1] * fr;
        };
        double best = -1.0, bestBpm = 120.0, sum = 0.0; int cnt = 0;
        for (double bpm = 60.0; bpm <= 190.0; bpm += 0.1)
        {
            const double L = 60.0 * fps / bpm;
            const double lg = std::log2(bpm / 120.0);
            const double s = (A(L) + A(2 * L) + A(4 * L) + 0.5 * A(L / 2)) * std::exp(-0.5 * lg * lg);
            sum += s; ++cnt;
            if (s > best) { best = s; bestBpm = bpm; }
        }
        const double P = 60.0 * fps / bestBpm;     // frames per beat
        // phase: comb over the whole curve, sub-frame steps
        double bestS = -1.0, bestPh = 0.0;
        for (double ph = 0.0; ph < P; ph += 0.25)
        {
            double s = 0.0;
            for (double t = (double)frames - 1 - ph; t >= 0.0; t -= P)
            {
                const size_t i = (size_t)t; const double fr = t - (double)i;
                s += o[i] * (1.0 - fr) + (i + 1 < frames ? o[i + 1] * fr : 0.0);
            }
            if (s > bestS) { bestS = s; bestPh = ph; }
        }
        const double lastBeatFrame = (double)frames - 1 - bestPh;
        // downbeat: kicks (low-band onsets) and harmony changes (chords usually change on the "one")
        double kickS[4] = {0, 0, 0, 0}, chgS[4] = {0, 0, 0, 0};
        std::vector<float> cur(kBands), prv(kBands);
        bool havePrev = false;
        int k = 0;
        for (double t = lastBeatFrame; t >= 0.0; t -= P, ++k)
        {
            const long i = (long)std::lround(t);
            double v = 0; for (long d = -2; d <= 2; ++d) { const long j = i + d; if (j >= 0 && j < (long)frames) v += low_[(size_t)j]; }
            kickS[k % 4] += v;
            // median band spectrum over the beat that starts here (the median ignores short drum hits,
            // so what's left is the sustained harmony), then its shape (mean removed, unit length)
            const long a = std::max(0L, i), b = std::min((long)frames, (long)std::lround(t + P));
            if (b - a > 4)
            {
                for (int q = 0; q < kBands; ++q)
                {
                    col_.clear();
                    for (long j = a; j < b; ++j) col_.push_back(bands_[(size_t)j * kBands + (size_t)q]);
                    std::nth_element(col_.begin(), col_.begin() + (long)col_.size() / 2, col_.end());
                    cur[(size_t)q] = col_[col_.size() / 2];
                }
                double mu = 0; for (float c : cur) mu += c; mu /= kBands;
                double nn = 0; for (float& c : cur) { c -= (float)mu; nn += (double)c * c; }
                nn = nn > 1e-12 ? 1.0 / std::sqrt(nn) : 0.0;
                for (float& c : cur) c *= (float)nn;
            }
            if (havePrev && b - a > 4)
            {
                // prv holds the beat AFTER this one (we walk backwards): how much the harmony changes into it
                double dot = 0; for (int q = 0; q < kBands; ++q) dot += (double)prv[(size_t)q] * cur[(size_t)q];
                chgS[(k - 1) % 4] += 1.0 - dot;
            }
            prv = cur; havePrev = (b - a > 4);
        }
        double kMax = 1e-12, cMax = 1e-12;
        for (int i = 0; i < 4; ++i) { kMax = std::max(kMax, kickS[i]); cMax = std::max(cMax, chgS[i]); }
        double dbs[4];
        for (int i = 0; i < 4; ++i) dbs[i] = kickS[i] / kMax + kChangeWeight * chgS[i] / cMax;
        int db = 0; for (int i = 1; i < 4; ++i) if (dbs[i] > dbs[db]) db = i;
        bi.ok = true;
        bi.bpm = bestBpm;
        bi.beatLen = P * hop;
        // frame f covers samples [f*hop, f*hop+N); its onset is centred around f*hop + N/2
        bi.lastBeat = lastBeatFrame * hop + N * 0.5;
        bi.barPhase = db;
        bi.confidence = (float)(cnt > 0 && sum > 0 ? best / (sum / cnt) : 0.0);
        return bi;
    }

private:
    void prepareFft(int N)
    {
        if ((int)win_.size() == N) return;
        win_.assign((size_t)N, 0.0f); buf_.assign((size_t)N, std::complex<float>());
        for (int i = 0; i < N; ++i) win_[(size_t)i] = 0.5f - 0.5f * std::cos(6.2831853f * (float)i / (float)N);
        tw_.assign((size_t)N / 2, std::complex<float>());
        for (int k = 0; k < N / 2; ++k) tw_[(size_t)k] = std::polar(1.0f, -6.2831853f * (float)k / (float)N);
    }

    void fft(std::complex<float>* d, int N) const
    {
        for (int i = 1, j = 0; i < N; ++i)
        {
            int bit = N >> 1;
            for (; j & bit; bit >>= 1) j ^= bit;
            j ^= bit;
            if (i < j) std::swap(d[i], d[j]);
        }
        for (int len = 2; len <= N; len <<= 1)
        {
            const int half = len / 2, step = N / len;
            for (int i = 0; i < N; i += len)
                for (int k = 0; k < half; ++k)
                {
                    const std::complex<float> t = d[i + k + half] * tw_[(size_t)(k * step)];
                    d[i + k + half] = d[i + k] - t;
                    d[i + k] += t;
                }
        }
    }

    static constexpr int kBands = 24;
    static constexpr double kChangeWeight = 0.3;   // tuned on 20 grooves: kicks lead, harmony breaks ties
    std::vector<float> win_, prev_, flux_, low_, bands_, col_;
    std::vector<std::complex<float>> buf_, tw_;
    std::vector<double> ac_;
};
}  // namespace meltbox

#endif
