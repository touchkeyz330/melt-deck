// MeltBox.cpp - your MPC as a Bluetooth speaker that samples what it plays, by Meltdown Empire.
//
// SPDX-License-Identifier: MIT
//
// Original design. EXPERIMENTAL Bluetooth (see bt_receiver.h). An instrument plugin:
//   SPEAKER  Pair your phone (PAIR), play music: it comes out of the MPC. Title/artist, play/pause,
//            previous/next and the phone's volume are shown; BASS, TREBLE, MONO, LISTEN, OUTPUT.
//            The song's BPM is detected live.
//   GRAB     Takes the last 1/2/4/8/16 bars you heard, cut on the beat (downbeat to downbeat), and puts
//            them on the pads, chopped per beat, 1/8 or 1/16 (up to 128 slices).
//            Pads: A01 = C1 (MIDI 36) upward, one slice per note - set the MPC's Pad Perform to
//            Chromatic starting at C1 to reach slices beyond bank A.
//   KEYS     Plays one slice chromatically (C3 = original pitch).
//   Per voice: PITCH, ATTACK, RELEASE, PAD MODE (one shot / gate), SAMPLER level. 16 voices.
//
// Threads: the Bluetooth thread (BlueZ + SBC decode) and a worker (BPM + grab) never touch the audio
// thread's state except through lock-free rings/atomics. The audio thread never blocks or allocates.
// Latency: none reported (Bluetooth itself adds ~150 ms of buffering on the way in).

#include "mpc_plugin.h"
#include "dsp/math.h"
#include "dsp/biquad.h"

#include "beat.h"
#include "bt_receiver.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

using namespace mpc::dsp;

class MeltBox : public mpc::Plugin
{
public:
    enum Params
    {
        kOutput = 0, kListen, kPair, kPlay, kPrev, kNext, kBass, kTreble, kMono,
        kGrab, kBars, kChop, kStartBeat, kBpmFix, kPadMode, kKeys, kKeySlice, kPitch, kAttack, kRelease, kSampVol,
        kStatus, kTitle, kArtist, kPhoneVol, kBpm, kSlices, kNumParams
    };

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Melt Box";
        i.vendor = "Meltdown Empire";
        i.uniqueId = MPC_FOURCC('M', 'b', 'B', 'x');   // == "uid" in plugin.json
        i.version = 2000;
        i.isInstrument = true;
        i.numInputs = 0;
        i.numOutputs = 2;
        return i;
    }

    MeltBox() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        addParam(floatParam("out", "Output", -24.0f, 12.0f, 0.0f, "dB", 1));       // master level (param 0: harmless)
        addParam(boolParam("listen", "Listen", true));                              // hear the phone through the MPC
        addParam(boolParam("pair", "Pair", false));                                 // every press: 3 minutes of pairing
        addParam(boolParam("play", "Play/Pause", false));                           // every press = command
        addParam(boolParam("prev", "Previous", false));
        addParam(boolParam("next", "Next", false));
        addParam(floatParam("bass", "Bass", -12.0f, 12.0f, 0.0f, "dB", 1));
        addParam(floatParam("treble", "Treble", -12.0f, 12.0f, 0.0f, "dB", 1));
        addParam(boolParam("mono", "Mono", false));
        addParam(boolParam("grab", "Grab", false));                                 // every press grabs
        addParam(choiceParam("bars", "Grab Bars", {"1 Bar", "2 Bars", "4 Bars", "8 Bars", "16 Bars"}, 1));
        addParam(choiceParam("chop", "Chop", {"Beats", "1/8", "1/16"}, 1));
        addParam(choiceParam("start", "Start Beat", {"Auto", "+1 Beat", "+2 Beats", "+3 Beats"}, 0));   // rotate which beat is pad A01
        addParam(choiceParam("bpmfix", "BPM Fix", {"Auto", "x2", "/2"}, 0));                         // for double/half-time reads
        addParam(choiceParam("padmode", "Pad Mode", {"One Shot", "Gate"}, 0));
        addParam(boolParam("keys", "Keys", false));
        addParam(intParam("keyslice", "Key Slice", 1, 128, 1));
        addParam(floatParam("pitch", "Pitch", -24.0f, 24.0f, 0.0f, "st", 1));
        addParam(floatParam("atk", "Attack", 0.0f, 200.0f, 1.0f, "ms", 0));
        addParam(floatParam("rel", "Release", 5.0f, 2000.0f, 40.0f, "ms", 0));
        addParam(floatParam("svol", "Sampler", -24.0f, 12.0f, 0.0f, "dB", 1));
        const char* disp[6] = {"Status", "Title", "Artist", "Phone Vol", "Song BPM", "Slices"};
        const float mx[6] = {(float)meltbox::BtReceiver::kNumStatus, 100000.0f, 100000.0f, 128.0f, 300.0f, 128.0f};
        for (int k = 0; k < 6; ++k)
        {
            Param p = floatParam(disp[k] == std::string("Status") ? "status" : disp[k] == std::string("Title") ? "title" :
                                 disp[k] == std::string("Artist") ? "artist" : disp[k] == std::string("Phone Vol") ? "phonevol" :
                                 disp[k] == std::string("Song BPM") ? "bpm" : "slices", disp[k], 0.0f, mx[k], 0.0f, "", 0);
            p.automatable = false;
            addParam(p);
        }
        if (numParams() != kNumParams) mpc::log("MeltBox: parameter count mismatch");

        auto program = [this](const char* name, std::initializer_list<std::pair<int, float>> o)
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            for (const auto& p : o) v[(size_t)p.first] = p.second;
            addProgram(name, std::move(v));
        };
        program("Speaker + Chops", {});
        program("Beat Chops (1/16)", {{kChop, 2}, {kBars, 1}});
        program("Loop Grab (4 bars, beats)", {{kChop, 0}, {kBars, 2}});
        program("Keys Mode", {{kKeys, 1}, {kPadMode, 1}, {kRelease, 300}});
        program("Warm Speaker", {{kBass, 4}, {kTreble, -2}});
    }

    ~MeltBox() override
    {
        quitWorker_ = true;
        if (worker_.joinable()) worker_.join();
        rx_.stop();
    }

    // value text for the display parameters (UI thread)
    bool formatValue(int index, float plain, std::string& out) override
    {
        char b[32];
        switch (index)
        {
            case kStatus: out = rx_.statusText(); return true;
            case kTitle: { const std::string t = rx_.title(); out = t.empty() ? std::string("-") : t; return true; }
            case kArtist: { const std::string a = rx_.artist(); out = a.empty() ? std::string("-") : a; return true; }
            case kPhoneVol: { const int v = rx_.phoneVolume(); if (v < 0) out = "-"; else { std::snprintf(b, sizeof(b), "%d%%", (v * 100 + 63) / 127); out = b; } return true; }
            case kBpm: if (plain < 1.0f) out = "--"; else { std::snprintf(b, sizeof(b), "%.1f", plain); out = b; } return true;
            case kSlices: if (plain < 0.5f) out = "empty"; else { std::snprintf(b, sizeof(b), "%d", (int)std::lround(plain)); out = b; } return true;
            default: return false;
        }
    }

    void prepare(double sampleRate, int) override
    {
        std::lock_guard<std::mutex> l(bufMx_);      // the worker is not touching the buffers while we resize
        sr_ = sampleRate;
        histLen_ = (size_t)std::ceil(64.0 * sampleRate);
        sampCap_ = (size_t)std::ceil(48.0 * sampleRate);
        hist_.assign(histLen_ * 2, 0);
        for (int b = 0; b < 2; ++b) samp_[b].assign(sampCap_ * 2, 0);
        histW_.store(0);
        for (int c = 0; c < 2; ++c) { bass_[c].reset(); treb_[c].reset(); }
        lastBass_ = lastTreb_ = 1e9f;
        releaseAll(true);
        rx_.start();
        if (!worker_.joinable()) { quitWorker_ = false; worker_ = std::thread([this] { work(); }); }
        reset();
    }

    void reset() override
    {
        rsPos_ = 0.0; prebuffer_ = true; lastGen_ = rx_.streamGeneration(); ratioAdj_ = 1.0;
        outGain_ = -1.0f; firstBlock_ = true;
        releaseAll(true);
    }

    void process(mpc::ProcessContext& ctx) override
    {
        const int nf = ctx.numFrames;
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : nullptr;

        // ---- buttons: every change is a press
        const bool pairV = get(kPair) > 0.5f, playV = get(kPlay) > 0.5f, prevV = get(kPrev) > 0.5f, nextV = get(kNext) > 0.5f, grabV = get(kGrab) > 0.5f;
        if (firstBlock_) { lPair_ = pairV; lPlay_ = playV; lPrev_ = prevV; lNext_ = nextV; lGrab_ = grabV; firstBlock_ = false; }
        if (pairV != lPair_) { lPair_ = pairV; rx_.pair(); }
        if (playV != lPlay_) { lPlay_ = playV; rx_.playPause(); }
        if (prevV != lPrev_) { lPrev_ = prevV; rx_.previous(); }
        if (nextV != lNext_) { lNext_ = nextV; rx_.next(); }
        if (grabV != lGrab_) { lGrab_ = grabV; grabAt_.store(histW_.load(std::memory_order_relaxed)); grabReq_.store(true); }

        // ---- new sample set from the worker?
        const int pub = published_.load(std::memory_order_acquire);
        if (pub != active_) { releaseAll(true); active_ = pub; activeAck_.store(pub, std::memory_order_release); }

        // ---- per-block settings
        const bool listen = get(kListen) > 0.5f, mono = get(kMono) > 0.5f;
        updateEq(get(kBass), get(kTreble));
        const float target = dbToGain(get(kOutput));
        if (outGain_ < 0.0f) outGain_ = target;
        const float oStep = (target - outGain_) / (float)std::max(1, nf);
        const float sampVol = dbToGain(get(kSampVol));
        const bool gate = get(kPadMode) > 0.5f, keys = get(kKeys) > 0.5f;
        const int keySlice = std::max(0, (int)std::lround(get(kKeySlice)) - 1);
        const double pitch = get(kPitch);
        const int startBeat = std::max(0, std::min(3, (int)std::lround(get(kStartBeat))));
        const float atkS = std::max(0.0005f, get(kAttack) * 0.001f), relS = std::max(0.005f, get(kRelease) * 0.001f);
        const float atkInc = 1.0f / (atkS * (float)sr_), relMul = std::exp(-5.0f / (relS * (float)sr_));

        // ---- Bluetooth stream: (re)buffer, then resample with gentle drift control
        const uint32_t gen = rx_.streamGeneration();
        if (gen != lastGen_) { lastGen_ = gen; prebuffer_ = true; rsPos_ = 0.0; }
        const double srcRate = (double)rx_.sourceRate();
        const size_t targetFill = (size_t)(0.12 * srcRate);
        size_t avail = rx_.available();
        if (prebuffer_ && avail >= targetFill) prebuffer_ = false;
        if (!prebuffer_ && avail < 4) prebuffer_ = true;
        if (!prebuffer_)
        {
            const double err = ((double)avail - (double)targetFill) / (double)targetFill;
            ratioAdj_ += (1.0 + 0.004 * std::max(-1.0, std::min(1.0, err)) - ratioAdj_) * 0.02;
        }
        const double step = srcRate / sr_ * ratioAdj_;

        const mpc::MidiEvent* ev = ctx.midi;
        int evi = 0;
        const Sample& S = sampleSet_[active_];
        for (int i = 0; i < nf; ++i)
        {
            while (evi < ctx.numMidiEvents && ev[evi].sampleOffset <= i) { midi(ev[evi], S, gate, keys, keySlice, pitch, startBeat); ++evi; }
            // speaker
            float bl = 0.0f, br = 0.0f;
            if (!prebuffer_)
            {
                const size_t ip = (size_t)rsPos_;
                if (ip + 3 < rx_.available())
                {
                    const float t = (float)(rsPos_ - (double)ip);
                    float l0, r0, l1, r1, l2, r2, l3, r3;
                    rx_.peek(ip, l0, r0); rx_.peek(ip + 1, l1, r1); rx_.peek(ip + 2, l2, r2); rx_.peek(ip + 3, l3, r3);
                    bl = hermite(l0, l1, l2, l3, t); br = hermite(r0, r1, r2, r3, t);
                    rsPos_ += step;
                    const size_t used = (size_t)rsPos_;
                    if (used > 0) { rx_.consume(used); rsPos_ -= (double)used; }
                }
                else prebuffer_ = true;
            }
            // history (what you heard, before tone controls) for GRAB
            const size_t w = histW_.load(std::memory_order_relaxed);
            const size_t hi = (w % histLen_) * 2;
            hist_[hi] = toI16(bl); hist_[hi + 1] = toI16(br);
            histW_.store(w + 1, std::memory_order_release);
            // tone
            float sl = bass_[0].process(bl), sr = bass_[1].process(br);
            sl = treb_[0].process(sl); sr = treb_[1].process(sr);
            if (mono) { const float m = 0.5f * (sl + sr); sl = sr = m; }
            if (!listen) { sl = sr = 0.0f; }
            // sampler voices
            float vl = 0.0f, vr = 0.0f;
            for (Voice& v : voices_)
            {
                if (!v.on) continue;
                const double p = v.pos;
                if (p >= v.end - 1.0) { v.on = false; continue; }
                const size_t i0 = (size_t)p; const float fr = (float)(p - (double)i0);
                const int16_t* d = samp_[S.buf].data();
                const float a0 = d[i0 * 2] * kI16, a1 = d[i0 * 2 + 2] * kI16, b0 = d[i0 * 2 + 1] * kI16, b1 = d[i0 * 2 + 3] * kI16;
                // envelope: attack ramp, release, plus a 3 ms fade before the slice ends
                if (v.releasing) { v.env *= relMul; if (v.env < 1.0e-4f) { v.on = false; continue; } }
                else if (v.env < 1.0f) v.env = std::min(1.0f, v.env + atkInc);
                const float tail = (float)std::min(1.0, (v.end - p) / (0.003 * sr_));
                const float g = v.env * v.vel * tail;
                vl += (a0 + (a1 - a0) * fr) * g; vr += (b0 + (b1 - b0) * fr) * g;
                v.pos += v.rate;
            }
            outGain_ += oStep;
            const float yl = (sl + vl * sampVol) * outGain_, yr = (sr + vr * sampVol) * outGain_;
            outL[i] = sanitize(yl);
            if (outR) outR[i] = sanitize(yr);
        }
        while (evi < ctx.numMidiEvents) { midi(ev[evi], S, gate, keys, keySlice, pitch, startBeat); ++evi; }
        outGain_ = target;

        // ---- displays (the text itself comes from formatValue)
        set(kStatus, (float)rx_.status());
        const uint32_t mv = rx_.metaVersion() % 100000u;
        set(kTitle, (float)mv); set(kArtist, (float)mv);
        set(kPhoneVol, (float)std::max(0, rx_.phoneVolume()));
        set(kBpm, (float)liveBpm_.load());
        set(kSlices, (float)S.count);
    }

private:
    static constexpr float kI16 = 1.0f / 32768.0f;
    static int16_t toI16(float v) { v = std::max(-1.0f, std::min(1.0f, v)); return (int16_t)std::lround(v * 32767.0f); }
    static float hermite(float y0, float y1, float y2, float y3, float t)
    {
        const float c1 = 0.5f * (y2 - y0), c2 = y0 - 2.5f * y1 + 2.0f * y2 - 0.5f * y3, c3 = 0.5f * (y3 - y0) + 1.5f * (y1 - y2);
        return ((c3 * t + c2) * t + c1) * t + y1;
    }

    struct Sample
    {
        int buf = 0;                 // which samp_ buffer
        int count = 0;               // slices
        int perBeat = 1;             // slices per beat
        double start[129] = {0};     // slice boundaries (frames), count+1 entries
    };
    struct Voice { bool on = false, releasing = false, gate = false; int note = -1; double pos = 0, end = 0, rate = 1; float env = 0, vel = 1; };

    void midi(const mpc::MidiEvent& e, const Sample& S, bool gate, bool keys, int keySlice, double pitch, int startBeat)
    {
        if (e.isNoteOn())
        {
            if (S.count <= 0) return;
            const int note = e.data[1];
            int slice; double semis = pitch;
            if (keys) { slice = std::min(keySlice, S.count - 1); semis += note - 60; }
            else
            {
                slice = note - 36;
                if (slice < 0 || slice >= S.count) return;
                slice = (slice + startBeat * S.perBeat) % S.count;     // Start Beat rotates the pads
            }
            // same pad again: let the old voice go quickly
            for (Voice& v : voices_) if (v.on && v.note == note && !v.releasing) v.releasing = true;
            Voice* best = nullptr;
            for (Voice& v : voices_) if (!v.on) { best = &v; break; }
            if (!best) { best = &voices_[0]; for (Voice& v : voices_) if (v.env < best->env) best = &v; }
            Voice& v = *best;
            v.on = true; v.releasing = false; v.note = note; v.env = 0.0f;
            v.vel = std::pow((float)e.data[2] / 127.0f, 1.2f);
            v.pos = S.start[slice]; v.end = S.start[slice + 1];
            v.rate = std::pow(2.0, semis / 12.0) * sampleRate_[active_] / sr_;
            v.gate = gate;
        }
        else if (e.isNoteOff())
        {
            for (Voice& v : voices_) if (v.on && v.note == e.data[1] && v.gate) v.releasing = true;
        }
    }

    void releaseAll(bool hard) { for (Voice& v : voices_) { if (hard) v.on = false; else v.releasing = true; } }

    void updateEq(float bass, float treble)
    {
        if (bass == lastBass_ && treble == lastTreb_) return;
        lastBass_ = bass; lastTreb_ = treble;
        for (int c = 0; c < 2; ++c)
        {
            bass_[c].setCoeffs(BiquadCoeffs::lowShelf(sr_, 110.0f, 0.7071f, bass));
            treb_[c].setCoeffs(BiquadCoeffs::highShelf(sr_, std::min(7500.0f, 0.4f * (float)sr_), 0.7071f, treble));
        }
    }

    // ---- worker thread: live BPM every ~2 s, and grabs ----
    void work()
    {
        std::vector<float> mono;
        meltbox::BeatFinder bf;
        long long ticks = 0;
        while (!quitWorker_)
        {
            std::this_thread::sleep_for(std::chrono::milliseconds(50));
            ++ticks;
            std::lock_guard<std::mutex> l(bufMx_);
            if (hist_.empty()) continue;
            if (grabReq_.exchange(false)) doGrab(bf, mono);
            else if (ticks % 40 == 0 && rx_.status() == meltbox::BtReceiver::kPlaying)
            {
                const size_t end = histW_.load(std::memory_order_acquire);
                const size_t len = (size_t)(12.0 * sr_);
                if (end < len) continue;
                monoOf(end - len, len, mono);
                const meltbox::BeatInfo bi = bf.analyse(mono.data(), len, sr_);
                const int fix = (int)std::lround(get(kBpmFix));
                if (bi.ok && bi.confidence > 1.2f) liveBpm_.store((float)(bi.bpm * (fix == 1 ? 2.0 : fix == 2 ? 0.5 : 1.0)));
            }
        }
    }

    void monoOf(size_t from, size_t len, std::vector<float>& mono) const
    {
        mono.resize(len);
        for (size_t k = 0; k < len; ++k) { const size_t i = ((from + k) % histLen_) * 2; mono[k] = (hist_[i] + hist_[i + 1]) * (0.5f * kI16); }
    }

    void doGrab(meltbox::BeatFinder& bf, std::vector<float>& mono)
    {
        const size_t at = grabAt_.load();
        static const int kBarsN[5] = {1, 2, 4, 8, 16};
        int bars = kBarsN[std::min(4, std::max(0, (int)std::lround(get(kBars))))];
        static const int kPer[3] = {1, 2, 4};
        const int perBeat = kPer[std::min(2, std::max(0, (int)std::lround(get(kChop))))];
        // analyse the last ~16 s before the press
        const size_t alen = std::min(at, (size_t)(16.0 * sr_));
        if (alen < (size_t)(3.0 * sr_)) return;
        monoOf(at - alen, alen, mono);
        meltbox::BeatInfo bi = bf.analyse(mono.data(), alen, sr_);
        double beatLen, endPos;
        const int fix = (int)std::lround(get(kBpmFix));
        if (bi.ok && fix == 1) { bi.bpm *= 2.0; bi.beatLen *= 0.5; bi.barPhase = 0; }
        if (bi.ok && fix == 2) { bi.bpm *= 0.5; bi.beatLen *= 2.0; }
        if (bi.ok)
        {
            beatLen = bi.beatLen;
            const double downbeat = (double)(at - alen) + bi.lastBeat - bi.barPhase * beatLen;   // the most recent "one"
            endPos = downbeat;
            liveBpm_.store((float)bi.bpm);
        }
        else { beatLen = sr_ * 0.5; endPos = (double)at; }    // no beat found: 120 BPM grid ending now
        // fit: buffer size, what was recorded, max 128 slices
        while (bars > 1 && (bars * 4 * beatLen > (double)sampCap_ - 8 || bars * 4 * beatLen > endPos || bars * 4 * perBeat > 128)) bars /= 2;
        const double len = bars * 4 * beatLen;
        if (len > endPos || len >= (double)sampCap_ - 8) return;
        const double startPos = endPos - len;
        // write the buffer the audio thread is not playing (wait until it has picked up the previous grab)
        for (int t = 0; t < 100 && activeAck_.load(std::memory_order_acquire) != published_.load(std::memory_order_acquire); ++t)
            std::this_thread::sleep_for(std::chrono::milliseconds(5));
        if (activeAck_.load() != published_.load()) return;
        const int target = 1 - published_.load();
        Sample& S = sampleSet_[target];
        S.buf = target;
        const size_t n = (size_t)std::ceil(len) + 2;
        const size_t s0 = (size_t)std::floor(startPos);
        int16_t* d = samp_[target].data();
        for (size_t k = 0; k < n; ++k) { const size_t i = ((s0 + k) % histLen_) * 2; d[k * 2] = hist_[i]; d[k * 2 + 1] = hist_[i + 1]; }
        const int count = bars * 4 * perBeat;
        const double sl = len / count, off = startPos - (double)s0;
        for (int k = 0; k <= count; ++k) S.start[k] = off + sl * k;
        S.count = count;
        S.perBeat = perBeat;
        sampleRate_[target] = sr_;
        published_.store(target, std::memory_order_release);
    }

    double sr_ = 44100.0;
    meltbox::BtReceiver rx_;
    // resampler
    double rsPos_ = 0.0, ratioAdj_ = 1.0;
    bool prebuffer_ = true;
    uint32_t lastGen_ = 0;
    // tone
    Biquad bass_[2], treb_[2];
    float lastBass_ = 1e9f, lastTreb_ = 1e9f, outGain_ = -1.0f;
    // buttons
    bool firstBlock_ = true, lPair_ = false, lPlay_ = false, lPrev_ = false, lNext_ = false, lGrab_ = false;
    // history + samples
    std::vector<int16_t> hist_, samp_[2];
    size_t histLen_ = 0, sampCap_ = 0;
    std::atomic<size_t> histW_{0}, grabAt_{0};
    std::atomic<bool> grabReq_{false};
    Sample sampleSet_[2];
    double sampleRate_[2] = {44100.0, 44100.0};
    std::atomic<int> published_{0};
    int active_ = 0;
    std::atomic<int> activeAck_{0};
    Voice voices_[16];
    // worker
    std::thread worker_;
    std::atomic<bool> quitWorker_{false};
    std::mutex bufMx_;
    std::atomic<float> liveBpm_{0.0f};
};

MPC_PLUGIN_ENTRY(MeltBox)
