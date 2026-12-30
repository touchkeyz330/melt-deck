// eq_bands.h - Melt EQ's band filters, their magnitude response (for the curve on screen), and the analyzer FFT.
// Original code, MIT licence. Filter formulas: Robert Bristow-Johnson's "Audio EQ Cookbook" (public domain),
// Butterworth section Qs for the steep cuts, and bilinear one-pole sections for 6 dB/oct.

#pragma once

#include <cmath>
#include <complex>
#include <cstring>

namespace melteq {

constexpr int kBands = 6;
constexpr int kMaxSections = 4;
constexpr float kPi = 3.14159265358979f;

enum Shape { Bell = 0, LowShelf, HighShelf, LowCut, HighCut, Notch, BandPass, TiltShelf, kNumShapes };
enum Slope { S6 = 0, S12, S24, S36, S48, kNumSlopes };
enum Place { Stereo = 0, Left, Right, Mid, Side, kNumPlaces };

struct Coeffs { float b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0; };

// One band = up to four biquad sections in series.
struct Design
{
    Coeffs s[kMaxSections];
    int n = 0;
};

namespace detail {
inline Coeffs norm(double b0, double b1, double b2, double a0, double a1, double a2)
{
    Coeffs c; const double i = 1.0 / a0;
    c.b0 = (float)(b0 * i); c.b1 = (float)(b1 * i); c.b2 = (float)(b2 * i); c.a1 = (float)(a1 * i); c.a2 = (float)(a2 * i);
    return c;
}
struct W { double w, c, s; };
inline W omega(double sr, double hz)
{
    const double nyq = 0.4975 * sr;
    hz = hz < 5.0 ? 5.0 : (hz > nyq ? nyq : hz);
    W r; r.w = 2.0 * 3.14159265358979 * hz / sr; r.c = std::cos(r.w); r.s = std::sin(r.w);
    return r;
}
inline Coeffs peak(double sr, double hz, double q, double db)
{
    const W o = omega(sr, hz); const double al = o.s / (2.0 * q), A = std::pow(10.0, db / 40.0);
    return norm(1 + al * A, -2 * o.c, 1 - al * A, 1 + al / A, -2 * o.c, 1 - al / A);
}
inline Coeffs shelf(double sr, double hz, double q, double db, bool high)
{
    const W o = omega(sr, hz); const double A = std::pow(10.0, db / 40.0), al = o.s / (2.0 * q), sa = 2.0 * std::sqrt(A) * al;
    if (!high)
        return norm(A * ((A + 1) - (A - 1) * o.c + sa), 2 * A * ((A - 1) - (A + 1) * o.c), A * ((A + 1) - (A - 1) * o.c - sa),
                    (A + 1) + (A - 1) * o.c + sa, -2 * ((A - 1) + (A + 1) * o.c), (A + 1) + (A - 1) * o.c - sa);
    return norm(A * ((A + 1) + (A - 1) * o.c + sa), -2 * A * ((A - 1) + (A + 1) * o.c), A * ((A + 1) + (A - 1) * o.c - sa),
                (A + 1) - (A - 1) * o.c + sa, 2 * ((A - 1) - (A + 1) * o.c), (A + 1) - (A - 1) * o.c - sa);
}
inline Coeffs pass2(double sr, double hz, double q, bool high)
{
    const W o = omega(sr, hz); const double al = o.s / (2.0 * q);
    if (high) return norm((1 + o.c) * 0.5, -(1 + o.c), (1 + o.c) * 0.5, 1 + al, -2 * o.c, 1 - al);
    return norm((1 - o.c) * 0.5, 1 - o.c, (1 - o.c) * 0.5, 1 + al, -2 * o.c, 1 - al);
}
inline Coeffs pass1(double sr, double hz, bool high)
{
    const double nyq = 0.4975 * sr; hz = hz < 5.0 ? 5.0 : (hz > nyq ? nyq : hz);
    const double k = std::tan(3.14159265358979 * hz / sr);
    if (high) return norm(1, -1, 0, 1 + k, k - 1, 0);
    return norm(k, k, 0, 1 + k, k - 1, 0);
}
} // namespace detail

// Butterworth section Qs (lowest first, highest last) for 2, 4, 6, 8 poles
inline const float* butterQs(int sections)
{
    static const float q1[] = {0.70711f};
    static const float q2[] = {0.54120f, 1.30656f};
    static const float q3[] = {0.51764f, 0.70711f, 1.93185f};
    static const float q4[] = {0.50980f, 0.60134f, 0.89998f, 2.56292f};
    switch (sections) { case 1: return q1; case 2: return q2; case 3: return q3; default: return q4; }
}

// gainDb already includes the global Gain Scale.
inline Design design(double sr, int shape, int slope, float hz, float q, float gainDb)
{
    using namespace detail;
    Design d;
    switch (shape)
    {
        case Bell:      d.s[0] = peak(sr, hz, q, gainDb); d.n = 1; break;
        case LowShelf:  d.s[0] = shelf(sr, hz, q, gainDb, false); d.n = 1; break;
        case HighShelf: d.s[0] = shelf(sr, hz, q, gainDb, true); d.n = 1; break;
        case Notch:
        {
            const W o = omega(sr, hz); const double al = o.s / (2.0 * q);
            d.s[0] = norm(1, -2 * o.c, 1, 1 + al, -2 * o.c, 1 - al); d.n = 1; break;
        }
        case BandPass:
        {
            const W o = omega(sr, hz); const double al = o.s / (2.0 * q);
            d.s[0] = norm(al, 0, -al, 1 + al, -2 * o.c, 1 - al); d.n = 1; break;     // 0 dB at the centre
        }
        case TiltShelf:
        {
            // a gentle shelf around the frequency: lows go down by half the gain, highs go up by half
            Coeffs c = shelf(sr, hz, 0.5, gainDb, true);
            const float g = (float)std::pow(10.0, -gainDb / 40.0);
            c.b0 *= g; c.b1 *= g; c.b2 *= g;
            d.s[0] = c; d.n = 1; break;
        }
        case LowCut:
        case HighCut:
        default:
        {
            const bool high = (shape == LowCut);          // a low cut is a high-pass
            if (slope == S6) { d.s[0] = pass1(sr, hz, high); d.n = 1; break; }
            const int sec = slope == S12 ? 1 : (slope == S24 ? 2 : (slope == S36 ? 3 : 4));
            const float* bq = butterQs(sec);
            const float res = q / 0.71f;                  // Q 0.71 (the default) = clean Butterworth; higher adds a bump
            for (int k = 0; k < sec; ++k)
                d.s[k] = pass2(sr, hz, k == sec - 1 ? bq[k] * res : bq[k], high);
            d.n = sec; break;
        }
    }
    return d;
}

// |H|^2 of one section, in the numerically stable form (phi = sin^2(w/2)), so low frequencies stay exact:
//   |N|^2 = (b0+b1+b2)^2 - 4 (b0 b1 + 4 b0 b2 + b1 b2) phi + 16 b0 b2 phi^2,  and the same for the poles (a0 = 1)
inline double mag2(const Coeffs& c, double phi)
{
    const double b0 = c.b0, b1 = c.b1, b2 = c.b2, a1 = c.a1, a2 = c.a2;
    const double sb = b0 + b1 + b2, sa = 1.0 + a1 + a2;
    const double num = sb * sb - 4.0 * (b0 * b1 + 4.0 * b0 * b2 + b1 * b2) * phi + 16.0 * b0 * b2 * phi * phi;
    const double den = sa * sa - 4.0 * (a1 + 4.0 * a2 + a1 * a2) * phi + 16.0 * a2 * phi * phi;
    return den > 1e-300 ? (num > 0.0 ? num : 0.0) / den : 1.0;
}

inline float designDb(const Design& d, double phi)
{
    double m = 1.0;
    for (int k = 0; k < d.n; ++k) m *= mag2(d.s[k], phi);
    return (float)(10.0 * std::log10(m > 1e-24 ? m : 1e-24));
}

// One section's running state (transposed direct form II)
struct State
{
    float z1 = 0, z2 = 0;
    inline float run(const Coeffs& c, float x)
    {
        const float y = c.b0 * x + z1;
        z1 = c.b1 * x - c.a1 * y + z2;
        z2 = c.b2 * x - c.a2 * y;
        return y;
    }
    void reset() { z1 = z2 = 0; }
    // tiny leftovers make some CPUs crawl ("denormals"); call once per sub-block
    void flush() { if (std::fabs(z1) < 1e-20f) z1 = 0.0f; if (std::fabs(z2) < 1e-20f) z2 = 0.0f; }
};

// ------------------------------------------------------------------------------------------------
// Radix-2 FFT (in place, N = 2048) for the analyzer
// ------------------------------------------------------------------------------------------------
class FFT
{
public:
    static constexpr int N = 2048;
    FFT()
    {
        for (int i = 0; i < N / 2; ++i) tw_[i] = std::polar(1.0f, -2.0f * kPi * (float)i / (float)N);
        int bits = 0; while ((1 << bits) < N) ++bits;
        for (int i = 0; i < N; ++i)
        {
            int r = 0; for (int b = 0; b < bits; ++b) if (i & (1 << b)) r |= 1 << (bits - 1 - b);
            rev_[i] = r;
        }
        for (int i = 0; i < N; ++i) win_[i] = 0.5f - 0.5f * std::cos(2.0f * kPi * (float)i / (float)(N - 1));
    }
    // in: N real samples (oldest first). out: N/2 power values.
    void power(const float* in, float* out)
    {
        for (int i = 0; i < N; ++i) buf_[rev_[i]] = std::complex<float>(in[i] * win_[i], 0.0f);
        for (int len = 2; len <= N; len <<= 1)
        {
            const int half = len >> 1, step = N / len;
            for (int i = 0; i < N; i += len)
                for (int j = 0; j < half; ++j)
                {
                    const std::complex<float> t = tw_[j * step] * buf_[i + j + half];
                    buf_[i + j + half] = buf_[i + j] - t;
                    buf_[i + j] += t;
                }
        }
        const float sc = 4.0f / ((float)N * (float)N * 0.25f);   // Hann coherent gain 0.5, one-sided: sine of amplitude 1 -> 1
        for (int k = 0; k < N / 2; ++k) out[k] = std::norm(buf_[k]) * sc;
    }
private:
    std::complex<float> tw_[N / 2];
    std::complex<float> buf_[N];
    int rev_[N];
    float win_[N];
};

} // namespace melteq
