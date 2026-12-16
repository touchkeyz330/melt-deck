// sbc_decoder.h - SBC audio decoder (the codec phones use for Bluetooth A2DP), for Melt Box.
//
// SPDX-License-Identifier: MIT
//
// Written for this project from the Bluetooth A2DP specification (appendix B: frame format, bit
// allocation, reconstruction, joint stereo, polyphase synthesis). All modes: 16/32/44.1/48 kHz,
// 4/8/12/16 blocks, 4/8 subbands, mono/dual/stereo/joint, loudness/SNR allocation.
// No allocation, no globals; one Decoder per stream. Not used on the audio thread (Bluetooth thread).

#ifndef MELT_BOX_SBC_DECODER_H
#define MELT_BOX_SBC_DECODER_H

#include "sbc_tables.h"

#include <cmath>
#include <cstdint>
#include <cstring>

namespace meltbox
{
class SbcDecoder
{
public:
    SbcDecoder()
    {
        for (int M = 4; M <= 8; M += 4)
            for (int k = 0; k < 2 * M; ++k)
                for (int i = 0; i < M; ++i)
                    cosTab(M)[k * M + i] = (float)std::cos(((double)i + 0.5) * ((double)k + M / 2.0) * 3.14159265358979323846 / M);
        reset();
    }

    void reset() { std::memset(V_, 0, sizeof(V_)); }

    int sampleRate() const { return rate_; }
    int channels() const { return nch_; }

    // Decode one frame from data[0..len). Writes up to 128 frames of interleaved stereo float to out
    // (mono is duplicated). Returns bytes consumed (0 = not a valid frame / need more data), and sets *frames.
    int decode(const uint8_t* data, int len, float* out, int* frames)
    {
        *frames = 0;
        if (len < 4 || data[0] != 0x9C) return 0;
        static const int kRate[4] = {16000, 32000, 44100, 48000};
        const int fidx = data[1] >> 6;
        const int blocks = 4 * (((data[1] >> 4) & 3) + 1);
        const int mode = (data[1] >> 2) & 3;
        const int alloc = (data[1] >> 1) & 1;
        const int M = (data[1] & 1) ? 8 : 4;
        const int bitpool = data[2];
        const int nch = mode == 0 ? 1 : 2;
        // frame length check
        int bitsLen = 32 + 4 * M * nch;
        if (mode == 3) bitsLen += M;
        const int sampleBits = (mode == 0 || mode == 1) ? blocks * nch * bitpool : (mode == 3 ? 0 : 0) + blocks * bitpool;
        const int frameLen = (bitsLen + sampleBits + 7) / 8;
        if (frameLen > len) return 0;
        rate_ = kRate[fidx]; nch_ = nch;
        if (M != lastM_) { reset(); lastM_ = M; }

        BitReader br(data, len);
        br.skip(32);
        int join[8] = {0};
        if (mode == 3) for (int sb = 0; sb < M; ++sb) join[sb] = (int)br.get(1);
        int sf[2][8] = {{0}};
        for (int ch = 0; ch < nch; ++ch)
            for (int sb = 0; sb < M; ++sb) sf[ch][sb] = (int)br.get(4);

        int bits[2][8] = {{0}};
        allocate(sf, bits, nch, mode, alloc, fidx, M, bitpool);

        float sbs[16][2][8];
        for (int blk = 0; blk < blocks; ++blk)
            for (int ch = 0; ch < nch; ++ch)
                for (int sb = 0; sb < M; ++sb)
                {
                    const int nb = bits[ch][sb];
                    if (nb == 0) { sbs[blk][ch][sb] = 0.0f; continue; }
                    const uint32_t q = br.get(nb);
                    const double levels = (double)((1u << nb) - 1u);
                    const double scale = (double)(1u << (sf[ch][sb] + 1));
                    sbs[blk][ch][sb] = (float)(scale * ((2.0 * q + 1.0) / levels - 1.0));
                }
        if (br.overrun()) return 0;
        if (mode == 3)
            for (int blk = 0; blk < blocks; ++blk)
                for (int sb = 0; sb < M; ++sb)
                    if (join[sb])
                    {
                        const float a = sbs[blk][0][sb], b = sbs[blk][1][sb];
                        sbs[blk][0][sb] = a + b; sbs[blk][1][sb] = a - b;
                    }
        // synthesis
        const float* win = M == 4 ? kSbcWin4 : kSbcWin8;
        const float* N = cosTab(M);
        for (int blk = 0; blk < blocks; ++blk)
            for (int ch = 0; ch < nch; ++ch)
            {
                float* V = V_[ch];
                std::memmove(V + 2 * M, V, sizeof(float) * (size_t)(18 * M));
                for (int k = 0; k < 2 * M; ++k)
                {
                    float acc = 0.0f;
                    for (int i = 0; i < M; ++i) acc += N[k * M + i] * sbs[blk][ch][i];
                    V[k] = acc;
                }
                for (int j = 0; j < M; ++j)
                {
                    float x = 0.0f;
                    for (int i = 0; i < 5; ++i)
                    {
                        x += win[i * 2 * M + j] * V[i * 4 * M + j];
                        x += win[i * 2 * M + M + j] * V[i * 4 * M + 3 * M + j];
                    }
                    const int o = (blk * M + j) * 2;
                    if (nch == 1) { out[o] = x; out[o + 1] = x; }
                    else out[o + ch] = x;
                }
            }
        *frames = blocks * M;
        return frameLen + (mode == 2 || mode == 3 ? 0 : 0);
    }

    // frame length in bytes from a header (0 if not a header)
    static int frameLength(const uint8_t* d, int len)
    {
        if (len < 3 || d[0] != 0x9C) return 0;
        const int blocks = 4 * (((d[1] >> 4) & 3) + 1), mode = (d[1] >> 2) & 3, M = (d[1] & 1) ? 8 : 4, bitpool = d[2];
        const int nch = mode == 0 ? 1 : 2;
        int bitsLen = 32 + 4 * M * nch + (mode == 3 ? M : 0);
        const int sampleBits = (mode == 0 || mode == 1) ? blocks * nch * bitpool : blocks * bitpool;
        return (bitsLen + sampleBits + 7) / 8;
    }

private:
    struct BitReader
    {
        const uint8_t* d; int len; int pos = 0; bool over = false;
        BitReader(const uint8_t* data, int l) : d(data), len(l) {}
        void skip(int n) { pos += n; }
        uint32_t get(int n)
        {
            uint32_t v = 0;
            for (int i = 0; i < n; ++i)
            {
                const int byte = pos >> 3;
                if (byte >= len) { over = true; return 0; }
                v = (v << 1) | ((d[byte] >> (7 - (pos & 7))) & 1u);
                ++pos;
            }
            return v;
        }
        bool overrun() const { return over; }
    };

    static void allocate(const int sf[2][8], int bits[2][8], int nch, int mode, int alloc, int fidx, int M, int bitpool)
    {
        static const int off4[4][4] = {{-1, 0, 0, 0}, {-2, 0, 0, 1}, {-2, 0, 0, 1}, {-2, 0, 0, 1}};
        static const int off8[4][8] = {{-2, 0, 0, 0, 0, 0, 0, 1}, {-3, 0, 0, 0, 0, 0, 1, 2}, {-4, 0, 0, 0, 0, 0, 1, 2}, {-4, 0, 0, 0, 0, 0, 1, 2}};
        int bn[2][8];
        for (int ch = 0; ch < nch; ++ch)
            for (int sb = 0; sb < M; ++sb)
            {
                if (alloc == 1) bn[ch][sb] = sf[ch][sb];
                else if (sf[ch][sb] == 0) bn[ch][sb] = -5;
                else
                {
                    const int l = sf[ch][sb] - (M == 4 ? off4[fidx][sb] : off8[fidx][sb]);
                    bn[ch][sb] = l > 0 ? l / 2 : l;
                }
            }
        auto run = [&](int c0, int c1)
        {
            int mx = -100;
            for (int c = c0; c <= c1; ++c) for (int sb = 0; sb < M; ++sb) if (bn[c][sb] > mx) mx = bn[c][sb];
            int bitcount = 0, slicecount = 0, bitslice = mx + 1;
            do
            {
                --bitslice; bitcount += slicecount; slicecount = 0;
                for (int c = c0; c <= c1; ++c)
                    for (int sb = 0; sb < M; ++sb)
                    {
                        if (bn[c][sb] > bitslice + 1 && bn[c][sb] < bitslice + 16) ++slicecount;
                        else if (bn[c][sb] == bitslice + 1) slicecount += 2;
                    }
            } while (bitcount + slicecount < bitpool);
            if (bitcount + slicecount == bitpool) { bitcount += slicecount; --bitslice; }
            for (int c = c0; c <= c1; ++c)
                for (int sb = 0; sb < M; ++sb)
                    bits[c][sb] = bn[c][sb] < bitslice + 2 ? 0 : (bn[c][sb] - bitslice < 16 ? bn[c][sb] - bitslice : 16);
            int c = c0, sb = 0;
            while (bitcount < bitpool && sb < M)
            {
                if (bits[c][sb] >= 2 && bits[c][sb] < 16) { ++bits[c][sb]; ++bitcount; }
                else if (bn[c][sb] == bitslice + 1 && bitpool > bitcount + 1) { bits[c][sb] = 2; bitcount += 2; }
                if (c == c1) { c = c0; ++sb; } else ++c;
            }
            c = c0; sb = 0;
            while (bitcount < bitpool && sb < M)
            {
                if (bits[c][sb] < 16) { ++bits[c][sb]; ++bitcount; }
                if (c == c1) { c = c0; ++sb; } else ++c;
            }
        };
        if (mode == 0 || mode == 1) { for (int ch = 0; ch < nch; ++ch) run(ch, ch); }
        else run(0, 1);
    }

    float* cosTab(int M) { return M == 4 ? cos4_ : cos8_; }
    const float* cosTab(int M) const { return M == 4 ? cos4_ : cos8_; }

    float cos4_[8 * 4], cos8_[16 * 8];
    float V_[2][160];
    int rate_ = 44100, nch_ = 2, lastM_ = 0;
};
}  // namespace meltbox

#endif
