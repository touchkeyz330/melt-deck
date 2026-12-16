// MeltBox.cpp - live flip-sampler with a speaker section, for the MPC, by Meltdown Empire.
//
// SPDX-License-Identifier: MIT
//
// Original design. Put it on any track with audio coming through (your input, an audio track, a
// sample playing). It keeps the last ~30 s in memory all the time. Press GRAB and it takes the last
// 1/2/4/8 bars (cut on the bar line when the MPC is playing), chops them into 8/16/32 slices, and FLIP
// plays that loop back in time with the MPC while remixing it:
//
//   FLIP        Amount (how many steps get changed), Swap (play another slice), Rolls (retrigger 2x/4x),
//               Reverse.
//   FLIP FX     Pitch (octave/fifth jumps, varispeed), Filter (that step goes muffled), Short (cut the
//               step in half), Tape Stop (last step of a bar slows to a halt).
//   FLIP RULES  Keep (every Nth step stays original so the groove holds), Swap From (same position in
//               the beat / same bar / anywhere), Auto Flip (new pattern every N bars), Lock (freeze the
//               pattern), Re-Flip (new pattern now). Grab Bars, Slices.
//   PERFORM     Stutter (repeat the current slice at 1/4..1/32), DJ Filter (low-pass left, high-pass
//               right), Duck (pump on every beat), Blend (flip vs. live input).
//   SPEAKER     Off / Boombox / Pocket Radio / Cassette Deck / Phone / Car Trunk / Laptop, Spk Drive.
//
// Timing: follows the MPC's tempo and song position when it plays; free-runs at the MPC's tempo when
// stopped. If the tempo changes after a grab, the loop is varispeeded (pitch follows), like a record.
// Displays: Step and Slice (what's playing - drives the slice display), Grabbed (bars in memory).
// Not possible as an MPC effect: playing slices from pads (effects get no MIDI) and writing a resampled
// file (no file writing) - use the MPC's own resample/record for that.
// Memory: ~43 s recording ring + 31 s loop (about 28 MB at 48 kHz). CPU: low.

#include "mpc_plugin.h"
#include "dsp/math.h"
#include "dsp/biquad.h"
#include "speaker.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

using namespace mpc::dsp;

class MeltBox : public mpc::Plugin
{
public:
    enum Params
    {
        kOutput = 0, kFlip, kGrab, kBars, kSlices,
        kAmount, kSwap, kRolls, kReverse, kPitch, kFilter, kShort, kTapeStop,
        kKeep, kSwapFrom, kAuto, kLock, kReflip,
        kStutter, kDJ, kDuck, kSpeaker, kSpkDrive, kBlend,
        kStepDisp, kSliceDisp, kGrabbed, kNumParams
    };

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Melt Box";
        i.vendor = "Meltdown Empire";
        i.uniqueId = MPC_FOURCC('M', 'J', 'L', 'g');   // == "uid" in plugin.json
        i.version = 1000;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        return i;
    }

    MeltBox() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        addParam(floatParam("out", "Output", -24.0f, 12.0f, 0.0f, "dB", 1));   // master level (param 0: harmless)
        addParam(boolParam("flip", "Flip", true));
        addParam(boolParam("grab", "Grab", false));                              // every press grabs
        addParam(choiceParam("bars", "Grab Bars", {"1 Bar", "2 Bars", "4 Bars", "8 Bars"}, 1));
        addParam(choiceParam("slices", "Slices", {"8", "16", "32"}, 1));
        addParam(floatParam("amount", "Amount", 0.0f, 100.0f, 50.0f, "%", 0));
        addParam(floatParam("swap", "Swap", 0.0f, 100.0f, 50.0f, "%", 0));
        addParam(floatParam("rolls", "Rolls", 0.0f, 100.0f, 40.0f, "%", 0));
        addParam(floatParam("rev", "Reverse", 0.0f, 100.0f, 30.0f, "%", 0));
        addParam(floatParam("pitch", "Pitch", 0.0f, 100.0f, 25.0f, "%", 0));
        addParam(floatParam("filt", "Filter", 0.0f, 100.0f, 20.0f, "%", 0));
        addParam(floatParam("short", "Short", 0.0f, 100.0f, 15.0f, "%", 0));
        addParam(floatParam("tstop", "Tape Stop", 0.0f, 100.0f, 20.0f, "%", 0));
        addParam(choiceParam("keep", "Keep", {"Off", "1 in 2", "1 in 4", "1 in 8", "1 in 16"}, 3));
        addParam(choiceParam("from", "Swap From", {"Same Beat", "Same Bar", "Anywhere"}, 0));
        addParam(choiceParam("auto", "Auto Flip", {"Off", "1 Bar", "2 Bars", "4 Bars", "8 Bars"}, 3));
        addParam(boolParam("lock", "Lock", false));
        addParam(boolParam("reflip", "Re-Flip", false));                         // every press = new pattern
        addParam(choiceParam("stut", "Stutter", {"Off", "1/4", "1/8", "1/16", "1/32"}, 0));
        addParam(floatParam("dj", "DJ Filter", -100.0f, 100.0f, 0.0f, "", 0));
        addParam(floatParam("duck", "Duck", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(choiceParam("spk", "Speaker", {"Off", "Boombox", "Pocket Radio", "Cassette Deck", "Phone", "Car Trunk", "Laptop"}, 0));
        addParam(floatParam("sdrive", "Spk Drive", 0.0f, 100.0f, 30.0f, "%", 0));
        addParam(floatParam("blend", "Blend", 0.0f, 100.0f, 100.0f, "%", 0));
        Param sd = floatParam("step", "Step", 0.0f, 32.0f, 0.0f, "", 0);     sd.automatable = false; addParam(sd);
        Param sl = floatParam("slice", "Slice", 0.0f, 32.0f, 0.0f, "", 0);   sl.automatable = false; addParam(sl);
        Param gb = floatParam("grabbed", "Grabbed", 0.0f, 8.0f, 0.0f, "", 0); gb.automatable = false; addParam(gb);
        if (numParams() != kNumParams) mpc::log("MeltBox: parameter count mismatch");

        auto program = [this](const char* name, std::initializer_list<std::pair<int, float>> o)
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            for (const auto& p : o) v[(size_t)p.first] = p.second;
            addProgram(name, std::move(v));
        };
        program("Just Vibe", {});
        program("Subtle Flip", {{kAmount, 25}, {kRolls, 20}, {kPitch, 0}, {kTapeStop, 10}, {kKeep, 2}});
        program("Chop Shop", {{kAmount, 75}, {kSwap, 70}, {kRolls, 50}, {kReverse, 35}, {kSwapFrom, 2}, {kAuto, 2}});
        program("Dusty Boombox", {{kSpeaker, 1}, {kSpkDrive, 45}, {kAmount, 40}, {kTapeStop, 30}});
        program("Radio Flip", {{kSpeaker, 2}, {kAmount, 60}, {kFilter, 35}});
        program("Glitch Rolls", {{kAmount, 70}, {kRolls, 80}, {kShort, 40}, {kSlices, 2}, {kSwapFrom, 1}});
        program("Pitch Games", {{kAmount, 55}, {kPitch, 70}, {kReverse, 20}});
        program("Phone Loop", {{kSpeaker, 4}, {kAmount, 45}, {kDuck, 30}});
    }

    void prepare(double sampleRate, int) override
    {
        sr_ = (float)sampleRate;
        capFrames_ = (int)std::ceil(31.0 * sampleRate);
        ringFrames_ = capFrames_ + (int)std::ceil(12.0 * sampleRate);
        for (int c = 0; c < 2; ++c) { ring_[c].assign((size_t)ringFrames_, 0.0f); loop_[c].assign((size_t)capFrames_, 0.0f); }
        spk_.prepare(sr_);
        xf_ = std::max(16.0f, 0.0025f * sr_);
        for (int c = 0; c < 2; ++c) stepLP_[c].setCoeffs(BiquadCoeffs::lowpass(sampleRate, 750.0f, 0.9f));
        mixK_ = 1.0f - std::exp(-1.0f / (0.004f * sr_));
        djLast_ = 1.0e9f;
        reset();
    }

    void reset() override
    {
        for (int c = 0; c < 2; ++c) { std::fill(ring_[c].begin(), ring_[c].end(), 0.0f); stepLP_[c].reset(); dj_[c].reset(); }
        wpos_ = 0; recorded_ = 0; hasLoop_ = false; loopLen_ = 0; copied_ = 0;
        curStep_ = -1; curBar_ = -1; freeBeat_ = 0.0; pendingReroll_ = false; stutterOn_ = false;
        lpMix_ = 0.0f; outGain_ = -1.0f; firstBlock_ = true;
        spk_.reset();
        for (int s = 0; s < 32; ++s) pat_[s] = Step{s, false, 1, 0, false, false, false};
    }

    void process(mpc::ProcessContext& ctx) override
    {
        const int nf = ctx.numFrames;
        const mpc::Transport& tr = ctx.transport;
        const double bpm = (tr.valid && tr.tempoValid && tr.bpm > 20.0) ? tr.bpm : 90.0;
        const double barBeats = std::max(1.0, (double)tr.timeSigNumerator * 4.0 / (double)std::max(1, tr.timeSigDenominator));
        const bool sync = tr.valid && tr.playing && tr.ppqValid;

        // --- triggers: every change of the Grab / Re-Flip buttons is a press
        const bool grabV = get(kGrab) > 0.5f, reflipV = get(kReflip) > 0.5f;
        if (firstBlock_) { lastGrab_ = grabV; lastReflip_ = reflipV; firstBlock_ = false; }
        if (grabV != lastGrab_) { lastGrab_ = grabV; doGrab(tr, bpm, barBeats); }
        if (reflipV != lastReflip_) { lastReflip_ = reflipV; pendingReroll_ = true; }

        // --- settings for this block
        const bool flip = get(kFlip) > 0.5f && hasLoop_;
        const int slices = 8 << std::min(2, std::max(0, (int)std::lround(get(kSlices))));
        if (slices != slices_) { slices_ = slices; pendingReroll_ = true; }
        static const int kAutoBars[5] = {0, 1, 2, 4, 8};
        const int autoN = kAutoBars[std::min(4, std::max(0, (int)std::lround(get(kAuto))))];
        const bool lock = get(kLock) > 0.5f;
        static const double kStutBeats[5] = {0.0, 1.0, 0.5, 0.25, 0.125};
        const double stutBeats = kStutBeats[std::min(4, std::max(0, (int)std::lround(get(kStutter))))];
        const float duck = get(kDuck) * 0.01f;
        const float blend = get(kBlend) * 0.01f;
        const int spkModel = (int)std::lround(get(kSpeaker));
        if (spkModel > 0) spk_.set(spkModel - 1, get(kSpkDrive) * 0.01f);
        updateDJ(get(kDJ));
        const float target = dbToGain(get(kOutput));
        if (outGain_ < 0.0f) outGain_ = target;
        const float oStep = (target - outGain_) / (float)std::max(1, nf);

        // --- copy the grabbed region out of the ring (amortised: 8x real time)
        if (hasLoop_ && copied_ < loopLen_)
        {
            const int n = std::min(loopLen_ - copied_, 8 * nf + 2048);
            for (int c = 0; c < 2; ++c)
                for (int k = 0; k < n; ++k)
                {
                    int ri = loopRingStart_ + copied_ + k; if (ri >= ringFrames_) ri -= ringFrames_;
                    loop_[c][(size_t)(copied_ + k)] = ring_[c][(size_t)ri];
                }
            copied_ += n;
        }

        const double bps = bpm / 60.0 / (double)sr_;                 // beats per sample
        double beat = sync ? tr.ppqPos : freeBeat_;
        const double srcPerBeat = hasLoop_ ? (double)loopLen_ / loopBeats_ : 1.0;   // loop frames per beat (grab tempo)

        float* out[2] = {ctx.outputs[0], ctx.numOutputs > 1 ? ctx.outputs[1] : nullptr};
        const float* in[2] = {ctx.numInputs > 0 ? ctx.inputs[0] : nullptr, ctx.numInputs > 1 ? ctx.inputs[1] : nullptr};
        if (!in[1]) in[1] = in[0];

        for (int i = 0; i < nf; ++i, beat += bps)
        {
            const float xl = in[0] ? in[0][i] : 0.0f, xr = in[1] ? in[1][i] : xl;
            // always recording
            ring_[0][(size_t)wpos_] = xl; ring_[1][(size_t)wpos_] = xr;
            if (++wpos_ >= ringFrames_) wpos_ = 0;
            if (recorded_ < ringFrames_) ++recorded_;

            float yl = xl, yr = xr;
            if (flip)
            {
                // where are we in the loop?
                double lb = std::fmod(beat, loopBeats_); if (lb < 0.0) lb += loopBeats_;
                const double stepBeats = loopBeats_ / (double)slices_;
                const int step = std::min(slices_ - 1, (int)(lb / stepBeats));
                const long long bar = (long long)std::floor(beat / barBeats);
                if (bar != curBar_)
                {
                    const bool autoTime = autoN > 0 && curBar_ >= 0 && (bar % autoN) == 0;
                    curBar_ = bar;
                    if (!lock && autoTime) pendingReroll_ = true;
                }
                if (step != curStep_)
                {
                    if (pendingReroll_) { if (!lock) reroll(); pendingReroll_ = false; }
                    curStep_ = step;
                }
                // stutter: hold the step that was playing when it was switched on
                if (stutBeats > 0.0 && !stutterOn_) { stutterOn_ = true; stutStep_ = curStep_; stutStartBeat_ = beat; }
                if (stutBeats <= 0.0) stutterOn_ = false;

                const int ps = stutterOn_ ? stutStep_ : curStep_;
                const Step& S = pat_[ps];
                const double sliceLen = (double)loopLen_ / (double)slices_;
                const double stepSrc = stepBeats * srcPerBeat;         // source frames in one step at grab tempo
                double t;                                              // source frames since the (segment) start
                double segLen;
                float env = 1.0f;
                if (stutterOn_)
                {
                    segLen = stutBeats * srcPerBeat;
                    t = std::fmod((beat - stutStartBeat_) * srcPerBeat, segLen);
                }
                else
                {
                    t = (lb - (double)step * stepBeats) * srcPerBeat;
                    segLen = stepSrc;
                    if (S.shortCut) env *= (float)std::min(1.0, std::max(0.0, (0.5 * stepSrc - t) / xf_));   // cut at half, with a fade
                    if (S.tapeStop) t = t - t * t / (2.0 * stepSrc);                                         // rate falls to 0 at the end
                    if (S.roll > 1) { segLen = stepSrc / (double)S.roll; t = std::fmod(t, segLen); }
                }
                // declick: fades at the edges of every segment that doesn't join seamlessly to its neighbours
                const bool plain = !stutterOn_ && isPlain(ps) && isPlain((ps + slices_ - 1) % slices_) && isPlain((ps + 1) % slices_);
                if (!plain) env *= std::min(1.0f, std::max(0.0f, (float)std::min(t, segLen - t) / xf_));
                double rt = t * semisRatio(S.semis);
                rt = std::fmod(rt, sliceLen);
                if (S.reverse) rt = std::max(0.0, sliceLen - 1.0 - rt);
                float fl, fr;
                readLoop((double)S.src * sliceLen + rt, fl, fr);
                fl *= env; fr *= env;
                // per-step muffled filter (smoothly blended)
                const float lpT = (!stutterOn_ && S.filter) ? 1.0f : 0.0f;
                lpMix_ += (lpT - lpMix_) * mixK_;
                const float ll = stepLP_[0].process(fl), lr = stepLP_[1].process(fr);
                fl += (ll - fl) * lpMix_; fr += (lr - fr) * lpMix_;
                yl = fl * blend + xl * (1.0f - blend);
                yr = fr * blend + xr * (1.0f - blend);
                lastSrc_ = S.src;
            }
            else
            {
                curStep_ = -1; stutterOn_ = false;
            }
            // perform: DJ filter, duck, speaker
            if (djOn_) { yl = dj_[0].process(yl); yr = dj_[1].process(yr); }
            if (duck > 0.0f)
            {
                const double ph = beat - std::floor(beat);
                const float u = (float)std::min(1.0, ph / 0.45);
                const float g = 1.0f - duck * (1.0f - u * u * (3.0f - 2.0f * u));
                yl *= g; yr *= g;
            }
            if (spkModel > 0) spk_.process(yl, yr);
            outGain_ += oStep;
            out[0][i] = sanitize(yl * outGain_);
            if (out[1]) out[1][i] = sanitize(yr * outGain_);
        }
        outGain_ = target;
        if (!sync) freeBeat_ = std::fmod(beat, 4096.0);
        const bool showing = flip && curStep_ >= 0;
        set(kStepDisp, showing ? (float)((stutterOn_ ? stutStep_ : curStep_) + 1) : 0.0f);
        set(kSliceDisp, showing ? (float)(lastSrc_ + 1) : 0.0f);
        set(kGrabbed, hasLoop_ ? (float)grabBars_ : 0.0f);
    }

private:
    struct Step { int src; bool reverse; int roll; int semis; bool filter; bool shortCut; bool tapeStop; };

    static float semisRatio(int s)
    {
        switch (s)
        {
            case -12: return 0.5f; case -7: return 0.66742f; case -5: return 0.74915f;
            case 5: return 1.33484f; case 7: return 1.49831f; case 12: return 2.0f; default: return 1.0f;
        }
    }

    uint32_t rnd() { rng_ ^= rng_ << 13; rng_ ^= rng_ >> 17; rng_ ^= rng_ << 5; return rng_; }
    float rnd01() { return (float)(rnd() >> 8) * (1.0f / 16777216.0f); }

    bool isPlain(int s) const
    {
        const Step& a = pat_[s];
        return a.src == s && !a.reverse && a.roll == 1 && a.semis == 0 && !a.tapeStop && !a.shortCut;
    }

    void reroll()
    {
        const float amount = get(kAmount) * 0.01f, pSwap = get(kSwap) * 0.01f, pRoll = get(kRolls) * 0.01f;
        const float pRev = get(kReverse) * 0.01f, pPitch = get(kPitch) * 0.01f, pFilt = get(kFilter) * 0.01f;
        const float pShort = get(kShort) * 0.01f, pStop = get(kTapeStop) * 0.01f;
        static const int kKeepN[5] = {0, 2, 4, 8, 16};
        const int keep = kKeepN[std::min(4, std::max(0, (int)std::lround(get(kKeep))))];
        const int from = std::min(2, std::max(0, (int)std::lround(get(kSwapFrom))));
        const int n = slices_;
        const double stepsPerBeatD = (double)n / loopBeats_;
        const int perBeat = std::max(1, (int)std::lround(stepsPerBeatD));
        const int perBar = std::min(n, std::max(1, (int)std::lround(stepsPerBeatD * barBeatsAtGrab_)));
        static const int kSemis[6] = {-12, 12, -12, 7, -5, 5};
        for (int s = 0; s < 32; ++s) pat_[s] = Step{s, false, 1, 0, false, false, false};
        for (int s = 0; s < n; ++s)
        {
            Step& S = pat_[s];
            if (keep > 0 && (s % std::min(keep, n)) == 0) continue;     // anchors keep the groove
            if (rnd01() >= amount) continue;
            if (rnd01() < pSwap)
            {
                int cand;
                if (from == 0)        // same position inside a beat, any beat
                {
                    const int beats = std::max(1, n / perBeat);
                    cand = (int)(rnd() % (uint32_t)beats) * perBeat + (s % perBeat);
                }
                else if (from == 1)   // anywhere in the same bar
                    cand = (s / perBar) * perBar + (int)(rnd() % (uint32_t)perBar);
                else
                    cand = (int)(rnd() % (uint32_t)n);
                S.src = std::min(n - 1, std::max(0, cand));
            }
            if (rnd01() < pRoll) S.roll = rnd01() < 0.6f ? 2 : 4;
            if (rnd01() < pRev) S.reverse = true;
            if (rnd01() < pPitch) S.semis = kSemis[rnd() % 6u];
            if (rnd01() < pFilt) S.filter = true;
            if (rnd01() < pShort) S.shortCut = true;
            const bool lastOfBar = ((s + 1) % perBar) == 0;
            if (lastOfBar && rnd01() < pStop) { S.tapeStop = true; S.roll = 1; S.shortCut = false; }
        }
    }

    void doGrab(const mpc::Transport& tr, double bpm, double barBeats)
    {
        static const int kBarsN[4] = {1, 2, 4, 8};
        int bars = kBarsN[std::min(3, std::max(0, (int)std::lround(get(kBars))))];
        const double spb = 60.0 / bpm * (double)sr_;               // samples per beat
        // fit what's possible: the 31 s loop memory, and what has actually been recorded so far
        while (bars > 1 && bars * barBeats * spb > (double)std::min(capFrames_, recorded_)) bars /= 2;
        const int len = std::min(capFrames_, (int)std::lround(bars * barBeats * spb));
        // end on the last bar line if the MPC is playing, else "now"
        int back = 0;
        if (tr.valid && tr.playing && tr.ppqValid)
        {
            double into = std::fmod(tr.ppqPos - tr.barStartPpq, barBeats);
            if (!(into >= 0.0 && into < barBeats)) into = std::fmod(tr.ppqPos, barBeats);
            if (into < 0.0) into += barBeats;
            back = (int)std::lround(into * spb);
        }
        if (len < 64) return;
        if (back + len > recorded_) { if (len > recorded_) return; back = recorded_ - len; }
        int end = wpos_ - back; while (end < 0) end += ringFrames_;
        int start = end - len; while (start < 0) start += ringFrames_;
        loopRingStart_ = start; loopLen_ = len; copied_ = 0;
        loopBeats_ = bars * barBeats; barBeatsAtGrab_ = barBeats; grabBars_ = bars;
        hasLoop_ = true;
        rng_ ^= ((uint32_t)wpos_ * 2654435761u) | 1u;
        if (rng_ == 0) rng_ = 0x2545F491u;
        reroll(); pendingReroll_ = false; curStep_ = -1;
    }

    void readLoop(double pos, float& l, float& r) const
    {
        if (pos >= (double)loopLen_ || pos < 0.0) { pos = std::fmod(pos, (double)loopLen_); if (pos < 0.0) pos += (double)loopLen_; }
        const int i0 = std::min(loopLen_ - 1, (int)pos);
        const float fr = (float)(pos - (double)i0);
        const int i1 = i0 + 1 < loopLen_ ? i0 + 1 : 0;
        const float a0 = at(0, i0), b0 = at(1, i0);
        l = a0 + (at(0, i1) - a0) * fr;
        r = b0 + (at(1, i1) - b0) * fr;
    }

    float at(int c, int idx) const
    {
        if (idx < copied_) return loop_[c][(size_t)idx];
        int ri = loopRingStart_ + idx; if (ri >= ringFrames_) ri -= ringFrames_;
        return ring_[c][(size_t)ri];
    }

    void updateDJ(float v)
    {
        if (std::fabs(v - djLast_) < 0.25f) return;
        djLast_ = v;
        djOn_ = std::fabs(v) > 2.0f;
        if (!djOn_) return;
        const double sr = sr_;
        const BiquadCoeffs c = v < 0.0f ? BiquadCoeffs::lowpass(sr, std::min(0.45f * sr_, 20000.0f * std::pow(0.01f, -v / 100.0f)), 0.9f)
                                        : BiquadCoeffs::highpass(sr, std::min(0.45f * sr_, 20.0f * std::pow(200.0f, v / 100.0f)), 0.9f);
        dj_[0].setCoeffs(c); dj_[1].setCoeffs(c);
    }

    float sr_ = 44100.0f, xf_ = 110.0f, mixK_ = 0.01f, lpMix_ = 0.0f, outGain_ = -1.0f, djLast_ = 1.0e9f;
    int capFrames_ = 0, ringFrames_ = 0, wpos_ = 0, recorded_ = 0;
    int loopRingStart_ = 0, loopLen_ = 0, copied_ = 0, grabBars_ = 0, slices_ = 16;
    double loopBeats_ = 8.0, barBeatsAtGrab_ = 4.0, freeBeat_ = 0.0, stutStartBeat_ = 0.0;
    bool hasLoop_ = false, pendingReroll_ = false, stutterOn_ = false, lastGrab_ = false, lastReflip_ = false, firstBlock_ = true, djOn_ = false;
    int curStep_ = -1, stutStep_ = 0, lastSrc_ = 0;
    long long curBar_ = -1;
    uint32_t rng_ = 0x2545F491u;
    Step pat_[32];
    std::vector<float> ring_[2], loop_[2];
    Biquad stepLP_[2], dj_[2];
    meltbox::Speaker spk_;
};

MPC_PLUGIN_ENTRY(MeltBox)
