// Melt EQ - a six-band parametric EQ with a live curve and analyzer, for the MPC.
// Original design and code by Meltdown Empire, MIT licence.
//
// SIGNAL FLOW
//   input -> [analyzer tap: Pre] -> band 1 -> ... -> band 6 -> [analyzer tap: Post] -> Output -> meters -> out
//   Each band: Bell, Low Shelf, High Shelf, Low Cut, High Cut (6/12/24/36/48 dB per octave), Notch, Band Pass or
//   Tilt Shelf, on Stereo, Left, Right, Mid or Side. Zero latency (minimum-phase biquads). Frequency, gain and Q
//   glide over ~30 ms, and switching a band on or off crossfades, so moves never click.
//
// THE SCREEN
//   The MPC skin can't draw lines (SDK: "no way to draw arbitrary graphics from code"), so the shapes are made of
//   SDK parts: the curve LINE is 640 XY-pad dots placed at equal distances along the curve (an XY pad can sit at
//   any exact position, so the line is smooth, steep cuts included); the soft FILL under it is Meter widgets
//   (120 rising from the 0 dB line for boosts, 120 falling for cuts); the ANALYZER is 200 Meters.
//   The curve follows the settings; the analyzer and meters are written from the audio thread. Every band has a
//   dot (an XY pad on its Frequency and its "Marker" height); the selected band's pad sits on top, bound to the
//   selected band's Frequency (x) and "Node Y" (y = gain, scaled to the 12 dB / 30 dB display range).
//
// "SELECTED BAND" CONTROLS
//   Band, On, Shape, Freq, Gain, Q, Slope and Stereo on the main page always show the selected band.
//   Moving one writes the band's own parameter (which is what gets automated and saved); moving a band's own
//   parameter updates them. A/B keeps two complete EQ settings; Copy copies the current one to the other slot.

#include "mpc_plugin.h"
#include "dsp/math.h"
#include "eq_bands.h"

#include <array>
#include <atomic>
#include <cstdio>

using namespace melteq;

namespace {

const char* const kShapeNames[] = {"Bell", "Low Shelf", "High Shelf", "Low Cut", "High Cut", "Notch", "Band Pass", "Tilt Shelf"};
const char* const kSlopeNames[] = {"6 dB/oct", "12 dB/oct", "24 dB/oct", "36 dB/oct", "48 dB/oct"};
const char* const kPlaceNames[] = {"Stereo", "Left", "Right", "Mid", "Side"};

constexpr int kCurveCols = 120;
constexpr int kSpecBars = 200;
constexpr int kLineDots = 640;                 // the curve line: dots spread evenly along the curve's length
constexpr int kFine = 600;                     // curve points used to place them
constexpr float kGraphW = 1200.0f, kGraphH = 380.0f;   // the graph's size on screen (skin/make_skin.py GW, GH)
constexpr float kFMin = 20.0f, kFMax = 20000.0f;

// default band layout: low cut, four bells, high shelf; all off
const float kDefFreq[kBands] = {80.0f, 200.0f, 500.0f, 1500.0f, 4000.0f, 10000.0f};
const int kDefShape[kBands] = {LowCut, Bell, Bell, Bell, Bell, HighShelf};

inline float colFreq(int k) { return kFMin * std::pow(kFMax / kFMin, ((float)k + 0.5f) / (float)kCurveCols); }
inline float freqNorm(float hz) { return std::log(hz / kFMin) / std::log(kFMax / kFMin); }

} // namespace

class MeltEQ : public mpc::Plugin
{
public:
    enum Params
    {
        kOutput = 0, kSel, kSelOn, kSelShape, kSelFreq, kSelGain, kSelQ, kSelSlope, kSelPlace, kNodeY,
        kAnalyzer, kRange, kGainScale, kAB, kCopy,
        kBand0,                                          // 7 per band: On, Shape, Freq, Gain, Q, Slope, Stereo
        kCurve0 = kBand0 + 7 * kBands,                   // 120 boost columns: how far the curve rises above 0 dB (display)
        kCut0 = kCurve0 + kCurveCols,                    // 120 cut columns: how far it dips below 0 dB (display)
        kSpec0 = kCut0 + kCurveCols,                     // 200 analyzer columns (display)
        kLineX0 = kSpec0 + kSpecBars,                    // 640 curve-line dots: x (display)
        kLineY0 = kLineX0 + kLineDots,                   // 640 curve-line dots: y (display)
        kMark0 = kLineY0 + kLineDots,                    // 6 band markers (display)
        kMeterL = kMark0 + kBands, kMeterR,
        kNumParams
    };
    enum Field { fOn = 0, fShape, fFreq, fGain, fQ, fSlope, fPlace, kFields };
    static int bp(int band, int field) { return kBand0 + band * kFields + field; }
    static constexpr int kSlotSize = 7 * kBands + 1;     // every band value + Gain Scale

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Melt EQ";
        i.vendor = "Meltdown Empire";
        i.uniqueId = MPC_FOURCC('M', 'E', '0', 'z');     // == "uid" in plugin.json
        i.version = 1200;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        return i;
    }

    MeltEQ() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        const std::vector<std::string> shapes(kShapeNames, kShapeNames + kNumShapes);
        const std::vector<std::string> slopes(kSlopeNames, kSlopeNames + kNumSlopes);
        const std::vector<std::string> places(kPlaceNames, kPlaceNames + kNumPlaces);
        auto ui = [](Param p) { p.automatable = false; return p; };

        addParam(floatParam("out", "Output", -24.0f, 24.0f, 0.0f, "dB", 1));                 // 0: harmless
        addParam(ui(choiceParam("sel", "Band", {"1", "2", "3", "4", "5", "6"}, 0)));
        addParam(ui(boolParam("son", "Band On", false)));
        addParam(ui(choiceParam("sshape", "Shape", shapes, kDefShape[0])));
        addParam(ui(logParam("sfreq", "Freq", kFMin, kFMax, kDefFreq[0], "Hz", 1)));
        addParam(ui(floatParam("sgain", "Gain", -30.0f, 30.0f, 0.0f, "dB", 1)));
        addParam(ui(logParam("sq", "Q", 0.1f, 18.0f, 0.71f, "", 2)));
        addParam(ui(choiceParam("sslope", "Slope", slopes, S24)));
        addParam(ui(choiceParam("splace", "Stereo", places, Stereo)));
        addParam(ui(floatParam("nodey", "Node Y", 0.0f, 1.0f, 0.5f, "", 3)));
        addParam(choiceParam("anlz", "Analyzer", {"Off", "Post", "Pre"}, 1));
        addParam(choiceParam("range", "Range", {"12 dB", "30 dB"}, 0));
        addParam(floatParam("gscale", "Gain Scale", -200.0f, 200.0f, 100.0f, "%", 0));
        addParam(ui(choiceParam("ab", "A/B", {"A", "B"}, 0)));
        addParam(ui(boolParam("copy", "Copy", false)));
        for (int b = 0; b < kBands; ++b)
        {
            char id[16], nm[32];
            auto mk = [&](const char* fid, const char* fname) { std::snprintf(id, sizeof id, "b%d%s", b + 1, fid); std::snprintf(nm, sizeof nm, "B%d %s", b + 1, fname); };
            mk("on", "On");        addParam(boolParam(id, nm, false));
            mk("shape", "Shape");  addParam(choiceParam(id, nm, shapes, kDefShape[b]));
            mk("freq", "Freq");    addParam(logParam(id, nm, kFMin, kFMax, kDefFreq[b], "Hz", 1));
            mk("gain", "Gain");    addParam(floatParam(id, nm, -30.0f, 30.0f, 0.0f, "dB", 1));
            mk("q", "Q");          addParam(logParam(id, nm, 0.1f, 18.0f, b == 0 ? 0.71f : 1.0f, "", 2));
            mk("slope", "Slope");  addParam(choiceParam(id, nm, slopes, S24));
            mk("place", "Stereo"); addParam(choiceParam(id, nm, places, Stereo));
        }
        char id[16], nm[32];
        for (int k = 0; k < kCurveCols; ++k)
        { std::snprintf(id, sizeof id, "cu%03d", k); std::snprintf(nm, sizeof nm, "Boost %d", k + 1); addParam(ui(floatParam(id, nm, 0, 1, 0, "", 3))); }
        for (int k = 0; k < kCurveCols; ++k)
        { std::snprintf(id, sizeof id, "cd%03d", k); std::snprintf(nm, sizeof nm, "Cut %d", k + 1); addParam(ui(floatParam(id, nm, 0, 1, 0, "", 3))); }
        for (int k = 0; k < kSpecBars; ++k)
        { std::snprintf(id, sizeof id, "sq%03d", k); std::snprintf(nm, sizeof nm, "Spectrum %d", k + 1); addParam(ui(floatParam(id, nm, 0, 1, 0, "", 3))); }
        for (int k = 0; k < kLineDots; ++k)
        { std::snprintf(id, sizeof id, "lx%03d", k); std::snprintf(nm, sizeof nm, "Line X %d", k + 1); addParam(ui(floatParam(id, nm, 0, 1, (k + 0.5f) / kLineDots, "", 3))); }
        for (int k = 0; k < kLineDots; ++k)
        { std::snprintf(id, sizeof id, "ly%03d", k); std::snprintf(nm, sizeof nm, "Line Y %d", k + 1); addParam(ui(floatParam(id, nm, 0, 1, 0.5f, "", 3))); }
        for (int b = 0; b < kBands; ++b)
        { std::snprintf(id, sizeof id, "mk%d", b + 1); std::snprintf(nm, sizeof nm, "Dot %d", b + 1); addParam(ui(floatParam(id, nm, 0, 1, 0, "", 3))); }
        addParam(ui(floatParam("mtl", "Meter L", 0, 1, 0, "", 3)));
        addParam(ui(floatParam("mtr", "Meter R", 0, 1, 0, "", 3)));
        if (numParams() != kNumParams) mpc::log("MeltEQ: parameter count mismatch");

        for (int s = 0; s < 2; ++s) slot_[s] = currentSlot();
        lastAB_ = 0;
        setCurveRate(48000.0);
        recomputeCurve();
        buildPrograms();
    }

    // ---------------------------------------------------------------------------------------------
    // Text
    // ---------------------------------------------------------------------------------------------
    bool formatValue(int index, float plain, std::string& out) override
    {
        char b[32];
        const bool isFreq = index == kSelFreq || (index >= kBand0 && index < kCurve0 && (index - kBand0) % kFields == fFreq);
        const bool isGain = index == kSelGain || (index >= kBand0 && index < kCurve0 && (index - kBand0) % kFields == fGain);
        const bool isQ = index == kSelQ || (index >= kBand0 && index < kCurve0 && (index - kBand0) % kFields == fQ);
        if (isFreq)
        {
            if (plain < 100.0f) std::snprintf(b, sizeof b, "%.1f Hz", plain);
            else if (plain < 1000.0f) std::snprintf(b, sizeof b, "%.0f Hz", plain);
            else if (plain < 10000.0f) std::snprintf(b, sizeof b, "%.2f kHz", plain * 0.001f);
            else std::snprintf(b, sizeof b, "%.1f kHz", plain * 0.001f);
            out = b; return true;
        }
        if (isGain) { std::snprintf(b, sizeof b, "%+.1f dB", plain); if (std::fabs(plain) < 0.05f) out = "0.0 dB"; else out = b; return true; }
        if (isQ) { std::snprintf(b, sizeof b, "%.2f", plain); out = b; return true; }
        if (index == kOutput) { std::snprintf(b, sizeof b, "%+.1f dB", plain); out = std::fabs(plain) < 0.05f ? "0.0 dB" : b; return true; }
        if (index == kGainScale) { std::snprintf(b, sizeof b, "%.0f%%", plain); out = b; return true; }
        return false;
    }

    // ---------------------------------------------------------------------------------------------
    // Selected-band controls, A/B, Copy
    // ---------------------------------------------------------------------------------------------
    void parameterChanged(int index, float plain) override
    {
        if (busy_) return;
        busy_ = true;
        const int sel = clampBand(getInt(kSel));
        auto put = [&](int i, float v) { if (get(i) != v) { set(i, v); notifyHostParameterChanged(i); } };

        if (index == kSel) syncProxies(sel, put);
        else if (index >= kSelOn && index <= kSelPlace)
        {
            static const int map[] = {fOn, fShape, fFreq, fGain, fQ, fSlope, fPlace};
            put(bp(sel, map[index - kSelOn]), plain);
            if (index == kSelGain) put(kNodeY, nodeYFor(plain));
            if (index == kSelShape) applyShapeDefaults(sel, (int)plain, put);
        }
        else if (index == kNodeY)
        {
            const float range = rangeDb();
            const float g = mpc::clamp((plain - 0.5f) * 2.0f * range, -30.0f, 30.0f);
            put(bp(sel, fGain), g); put(kSelGain, g);
            if (!getBool(bp(sel, fOn))) { put(bp(sel, fOn), 1.0f); put(kSelOn, 1.0f); }   // grabbing a node turns it on
        }
        else if (index == kRange) put(kNodeY, nodeYFor(get(kSelGain)));
        else if (index >= kBand0 && index < kCurve0)
        {
            const int b = (index - kBand0) / kFields;
            if (b == sel) syncProxies(sel, put);
        }
        else if (index == kAB)
        {
            const int now = (int)plain;
            if (now != lastAB_ && (now == 0 || now == 1))
            {
                slot_[lastAB_] = currentSlot();
                loadSlot(slot_[now], put);
                lastAB_ = now;
                syncProxies(sel, put);
            }
        }
        else if (index == kCopy && plain > 0.5f)
        {
            slot_[1 - lastAB_] = currentSlot();
            set(kCopy, 0.0f); notifyHostParameterChanged(kCopy);
        }
        if (index < kCurve0 && index != kAnalyzer && index != kOutput) recomputeCurve();
        busy_ = false;
    }

    void saveExtraState(std::vector<uint8_t>& out) override
    {
        // both A/B slots. The one showing is in the parameters too, but the parameters load in index order and
        // A/B (index 13) comes before the bands, so loadExtraState() puts the showing slot back at the end.
        out = {'M', 'Q', 2};
        const std::array<float, kSlotSize> cur = currentSlot();
        const std::array<float, kSlotSize>& other = slot_[1 - lastAB_];
        const uint8_t* p = reinterpret_cast<const uint8_t*>(cur.data());
        out.insert(out.end(), p, p + sizeof(float) * kSlotSize);
        p = reinterpret_cast<const uint8_t*>(other.data());
        out.insert(out.end(), p, p + sizeof(float) * kSlotSize);
    }
    void loadExtraState(const uint8_t* data, size_t size) override
    {
        holdDisplay_.store(16);                     // keep the loaded analyzer/meter picture for a moment
        lastAB_ = mpc::clamp(getInt(kAB), 0, 1);
        const size_t n = sizeof(float) * kSlotSize;
        if (size == 3 + 2 * n && data[0] == 'M' && data[1] == 'Q' && data[2] == 2)
        {
            std::array<float, kSlotSize> cur;
            std::memcpy(cur.data(), data + 3, n);
            std::memcpy(slot_[1 - lastAB_].data(), data + 3 + n, n);
            busy_ = true;
            for (int i = 0; i < 7 * kBands; ++i) set(kBand0 + i, cur[(size_t)i]);
            set(kGainScale, cur[kSlotSize - 1]);
            const int sel = clampBand(getInt(kSel));
            auto put = [&](int i, float v) { set(i, v); };
            syncProxies(sel, put);
            busy_ = false;        // the saved curve picture (loaded with the parameters) already matches
        }
        else
            slot_[1 - lastAB_] = currentSlot();
        slot_[lastAB_] = currentSlot();
    }

    // ---------------------------------------------------------------------------------------------
    // Audio
    // ---------------------------------------------------------------------------------------------
    void prepare(double sampleRate, int) override
    {
        sr_ = sampleRate;
        if (curveSr_ != sampleRate) { setCurveRate(sampleRate); recomputeCurve(); }
        smoothA_ = 1.0f - std::exp(-(float)kSub / (0.03f * (float)sr_));
        rampStep_ = (float)kSub / (0.02f * (float)sr_);
        meterDecay_ = 24.0f / (float)sr_;           // dB per sample
        specDecay_ = 30.0f * (float)kHop / (float)sr_;
        // analyzer bin ranges
        const float binHz = (float)sr_ / (float)FFT::N;
        for (int j = 0; j < kSpecBars; ++j)
        {
            const float lo = kFMin * std::pow(kFMax / kFMin, (float)j / kSpecBars);
            const float hi = kFMin * std::pow(kFMax / kFMin, (float)(j + 1) / kSpecBars);
            const float fc = std::sqrt(lo * hi);
            specPos_[j] = fc / binHz;                                     // fractional bin at the column centre
            int a = (int)std::ceil(lo / binHz), z = (int)std::floor(hi / binHz) + 1;
            a = mpc::clamp(a, 1, FFT::N / 2 - 1); z = mpc::clamp(z, a, FFT::N / 2);
            binLo_[j] = a; binHi_[j] = z;                                 // empty (a == z) where bins are sparse
            specTilt_[j] = 4.5f * std::log2(fc / 1000.0f);
        }
        reset();
    }

    void reset() override
    {
        for (auto& b : run_) { for (auto& lane : b.st) for (auto& s : lane) s.reset(); b.primed = false; b.en = 0.0f; }
        outGain_ = -1.0f;
        std::memset(ring_, 0, sizeof ring_); ringPos_ = 0; hopCount_ = 0;
        for (float& v : specDb_) v = -120.0f;
        meterDb_[0] = meterDb_[1] = -90.0f;
        blocks_ = 0;
    }

    void process(mpc::ProcessContext& ctx) override
    {
        const int nf = ctx.numFrames;
        float* L = ctx.outputs[0];
        float* R = ctx.outputs[ctx.numOutputs > 1 ? 1 : 0];
        if (ctx.inputs[0] != L) std::memcpy(L, ctx.inputs[0], sizeof(float) * (size_t)nf);
        if (ctx.numOutputs > 1 && ctx.inputs[ctx.numInputs > 1 ? 1 : 0] != R)
            std::memcpy(R, ctx.inputs[ctx.numInputs > 1 ? 1 : 0], sizeof(float) * (size_t)nf);

        // ---- targets
        const float scale = get(kGainScale) * 0.01f;
        Target tg[kBands];
        for (int b = 0; b < kBands; ++b)
        {
            Target& t = tg[b];
            t.on = getBool(bp(b, fOn));
            t.shape = mpc::clamp(getInt(bp(b, fShape)), 0, kNumShapes - 1);
            t.slope = mpc::clamp(getInt(bp(b, fSlope)), 0, kNumSlopes - 1);
            t.place = mpc::clamp(getInt(bp(b, fPlace)), 0, kNumPlaces - 1);
            t.logf = std::log(mpc::clamp(get(bp(b, fFreq)), kFMin, kFMax));
            t.gain = mpc::clamp(get(bp(b, fGain)) * scale, -60.0f, 60.0f);
            t.q = mpc::clamp(get(bp(b, fQ)), 0.1f, 18.0f);
        }
        const int anlz = getInt(kAnalyzer);
        const float outT = mpc::dsp::dbToGain(get(kOutput));
        if (outGain_ < 0.0f) outGain_ = outT;

        // ---- audio, in sub-blocks so the filters glide
        for (int off = 0; off < nf; off += kSub)
        {
            const int m = std::min(kSub, nf - off);
            for (int b = 0; b < kBands; ++b) updateBand(b, tg[b]);
            float* l = L + off; float* r = R + off;
            if (anlz == 2) feedAnalyzer(l, r, m);
            for (int b = 0; b < kBands; ++b)
            {
                Run& u = run_[b];
                if (u.en <= 0.0f && !tg[b].on) continue;
                const float e0 = u.en;
                const float e1 = tg[b].on ? std::min(1.0f, u.en + rampStep_) : std::max(0.0f, u.en - rampStep_);
                u.en = e1;
                processBand(u, tg[b].place, l, r, m, e0, e1);
                for (auto& lane : u.st) for (int k = 0; k < u.d.n; ++k) lane[k].flush();
            }
            if (anlz == 1) feedAnalyzer(l, r, m);
            const float g0 = outGain_, g1 = outGain_ + (outT - outGain_) * smoothA_;
            outGain_ = g1;
            for (int i = 0; i < m; ++i)
            {
                const float g = g0 + (g1 - g0) * ((float)(i + 1) / (float)m);
                l[i] *= g; r[i] *= g;
            }
        }

        // ---- meters
        const bool hold = holdDisplay_.load() > 0;
        if (hold) holdDisplay_.fetch_sub(1);
        float pk[2] = {0, 0};
        for (int i = 0; i < nf; ++i) { pk[0] = std::max(pk[0], std::fabs(L[i])); pk[1] = std::max(pk[1], std::fabs(R[i])); }
        for (int c = 0; c < 2; ++c)
        {
            const float db = 20.0f * std::log10(std::max(pk[c], 1e-6f));
            meterDb_[c] = std::max(db, meterDb_[c] - meterDecay_ * (float)nf);
            if (!hold) show(kMeterL + c, mpc::clamp((meterDb_[c] + 60.0f) / 66.0f, 0.0f, 1.0f));
        }

        // ---- analyzer bars (every other block). The curve and markers follow the settings (recomputeCurve).
        if ((++blocks_ & 1) == 0 && !hold)
            for (int j = 0; j < kSpecBars; ++j)
                show(kSpec0 + j, anlz == 0 ? 0.0f : mpc::clamp((specDb_[j] + 90.0f) / 90.0f, 0.0f, 1.0f));
    }

private:
    static constexpr int kSub = 32;
    static constexpr int kHop = 1024;

    struct Target { bool on; int shape, slope, place; float logf, gain, q; };
    struct Run
    {
        bool primed = false;
        int shape = -1, slope = -1;
        float logf = 0, gain = 0, q = 1;
        float en = 0.0f;
        Design d;
        State st[2][kMaxSections];
    };

    // ---- helpers for the selected-band controls
    static int clampBand(int b) { return mpc::clamp(b, 0, kBands - 1); }
    float rangeDb() const { return getInt(kRange) == 1 ? 30.0f : 12.0f; }
    float nodeYFor(float gain) const { return mpc::clamp(0.5f + gain / (2.0f * rangeDb()), 0.0f, 1.0f); }

    template <class Put> void syncProxies(int b, Put& put)
    {
        put(kSelOn, get(bp(b, fOn)));
        put(kSelShape, get(bp(b, fShape)));
        put(kSelFreq, get(bp(b, fFreq)));
        put(kSelGain, get(bp(b, fGain)));
        put(kSelQ, get(bp(b, fQ)));
        put(kSelSlope, get(bp(b, fSlope)));
        put(kSelPlace, get(bp(b, fPlace)));
        put(kNodeY, nodeYFor(get(bp(b, fGain))));
    }
    // picking a cut from a bell gives it a flat-corner Q; picking a bell from a cut gives a musical Q
    template <class Put> void applyShapeDefaults(int b, int shape, Put& put)
    {
        const float q = get(bp(b, fQ));
        if ((shape == LowCut || shape == HighCut) && std::fabs(q - 1.0f) < 0.01f) { put(bp(b, fQ), 0.71f); put(kSelQ, 0.71f); }
        if (shape != LowCut && shape != HighCut && std::fabs(q - 0.71f) < 0.01f) { put(bp(b, fQ), 1.0f); put(kSelQ, 1.0f); }
    }

    std::array<float, kSlotSize> currentSlot() const
    {
        std::array<float, kSlotSize> s{};
        for (int i = 0; i < 7 * kBands; ++i) s[(size_t)i] = get(kBand0 + i);
        s[kSlotSize - 1] = get(kGainScale);
        return s;
    }
    template <class Put> void loadSlot(const std::array<float, kSlotSize>& s, Put& put)
    {
        for (int i = 0; i < 7 * kBands; ++i) put(kBand0 + i, s[(size_t)i]);
        put(kGainScale, s[kSlotSize - 1]);
    }

    // ---- filters
    void updateBand(int b, const Target& t)
    {
        Run& u = run_[b];
        bool redesign = false;
        if (!u.primed || t.shape != u.shape || t.slope != u.slope)
        {
            if (u.primed && (t.shape != u.shape || t.slope != u.slope))
                for (auto& lane : u.st) for (auto& s : lane) s.reset();
            u.shape = t.shape; u.slope = t.slope; u.logf = t.logf; u.gain = t.gain; u.q = t.q;
            u.primed = true; redesign = true;
        }
        else
        {
            const float df = t.logf - u.logf, dg = t.gain - u.gain, dq = t.q - u.q;
            if (std::fabs(df) > 1e-4f || std::fabs(dg) > 1e-3f || std::fabs(dq) > 1e-4f)
            {
                u.logf += df * smoothA_; u.gain += dg * smoothA_; u.q += dq * smoothA_;
                if (std::fabs(t.logf - u.logf) < 2e-4f) u.logf = t.logf;
                if (std::fabs(t.gain - u.gain) < 2e-3f) u.gain = t.gain;
                if (std::fabs(t.q - u.q) < 2e-4f) u.q = t.q;
                redesign = true;
            }
        }
        if (redesign) u.d = design(sr_, u.shape, u.slope, std::exp(u.logf), u.q, u.gain);
    }

    void processBand(Run& u, int place, float* l, float* r, int m, float e0, float e1)
    {
        const Design& d = u.d;
        const bool fade = (e0 != 1.0f || e1 != 1.0f);
        for (int i = 0; i < m; ++i)
        {
            const float e = fade ? e0 + (e1 - e0) * ((float)(i + 1) / (float)m) : 1.0f;
            float a, c;
            if (place == Mid || place == Side) { a = 0.5f * (l[i] + r[i]); c = 0.5f * (l[i] - r[i]); }
            else { a = l[i]; c = r[i]; }
            float ya = a, yc = c;
            const bool doA = place == Stereo || place == Left || place == Mid;
            const bool doC = place == Stereo || place == Right || place == Side;
            if (doA) for (int k = 0; k < d.n; ++k) ya = u.st[0][k].run(d.s[k], ya);
            if (doC) for (int k = 0; k < d.n; ++k) yc = u.st[1][k].run(d.s[k], yc);
            ya = a + (ya - a) * e; yc = c + (yc - c) * e;
            if (place == Mid || place == Side) { l[i] = ya + yc; r[i] = ya - yc; }
            else { l[i] = ya; r[i] = yc; }
        }
    }

    // ---- analyzer
    void feedAnalyzer(const float* l, const float* r, int m)
    {
        for (int i = 0; i < m; ++i)
        {
            ring_[ringPos_] = 0.5f * (l[i] + r[i]);
            ringPos_ = (ringPos_ + 1) & (FFT::N - 1);
            if (++hopCount_ >= kHop) { hopCount_ = 0; analyze(); }
        }
    }
    void analyze()
    {
        for (int i = 0; i < FFT::N; ++i) frame_[i] = ring_[(ringPos_ + i) & (FFT::N - 1)];
        fft_.power(frame_, power_);
        float raw[kSpecBars];   // power per column
        for (int j = 0; j < kSpecBars; ++j)
        {
            float p = 0.0f;
            if (binHi_[j] > binLo_[j])
            {
                for (int k = binLo_[j]; k < binHi_[j]; ++k) p = std::max(p, power_[k]);   // loudest bin in the column
            }
            else   // low frequencies: fewer bins than columns, so interpolate between the two nearest bins
            {
                const float x = mpc::clamp(specPos_[j], 1.0f, (float)(FFT::N / 2 - 2));
                const int k = (int)x; const float t = x - (float)k;
                p = power_[k] * (1.0f - t) + power_[k + 1] * t;
            }
            raw[j] = p * std::pow(10.0f, 0.1f * specTilt_[j]);                       // power, with the tilt
        }
        for (int j = 0; j < kSpecBars; ++j)      // smoothing across columns (1-4-6-4-1), so it reads as one soft shape
        {
            auto at = [&](int k) { return raw[k < 0 ? 0 : (k >= kSpecBars ? kSpecBars - 1 : k)]; };
            const float sm = (at(j - 2) + 4.0f * at(j - 1) + 6.0f * at(j) + 4.0f * at(j + 1) + at(j + 2)) * (1.0f / 16.0f);
            const float db = 10.0f * std::log10(std::max(sm, 1e-14f));
            specDb_[j] = std::max(db, specDb_[j] - specDecay_);
        }
    }

    // ---- display values
    void show(int i, float norm)
    {
        if (std::fabs(get(i) - norm) > 1e-4f) set(i, norm);
    }

    void setCurveRate(double sr)
    {
        curveSr_ = sr;
        for (int k = 0; k < kCurveCols; ++k)
        {
            const float f = std::min(colFreq(k), 0.499f * (float)sr);
            const double sw = std::sin(3.14159265358979 * (double)f / sr);
            phi_[k] = sw * sw;
        }
        for (int i = 0; i < kFine; ++i)
        {
            const double f = std::min((double)kFMin * std::pow((double)(kFMax / kFMin), (i + 0.5) / kFine), 0.499 * sr);
            const double sw = std::sin(3.14159265358979 * f / sr);
            phiFine_[i] = sw * sw;
        }
    }

    // the curve and band markers, from the settings (UI thread; also once in prepare())
    void recomputeCurve()
    {
        const float scale = get(kGainScale) * 0.01f, range = rangeDb();
        Design d[kBands];
        bool on[kBands];
        for (int b = 0; b < kBands; ++b)
        {
            on[b] = getBool(bp(b, fOn));
            if (on[b])
                d[b] = design(curveSr_, mpc::clamp(getInt(bp(b, fShape)), 0, kNumShapes - 1), mpc::clamp(getInt(bp(b, fSlope)), 0, kNumSlopes - 1),
                              mpc::clamp(get(bp(b, fFreq)), kFMin, kFMax), mpc::clamp(get(bp(b, fQ)), 0.1f, 18.0f),
                              mpc::clamp(get(bp(b, fGain)) * scale, -60.0f, 60.0f));
        }
        for (int k = 0; k < kCurveCols; ++k)
        {
            float db = 0.0f;
            for (int b = 0; b < kBands; ++b) if (on[b]) db += designDb(d[b], phi_[k]);
            curveDb_[k] = db;
            show(kCurve0 + k, mpc::clamp(db / range, 0.0f, 1.0f));     // boost: 0 = on the 0 dB line, 1 = top
            show(kCut0 + k, mpc::clamp(-db / range, 0.0f, 1.0f));      // cut: 0 = on the 0 dB line, 1 = bottom
        }
        // the line: the curve at 600 points in screen pixels, then 640 dots at equal distances along it, so steep
        // cuts and notches get as many dots as gentle slopes and the line stays unbroken
        float px[kFine], py[kFine], len[kFine];
        for (int i = 0; i < kFine; ++i)
        {
            float db = 0.0f;
            for (int b = 0; b < kBands; ++b) if (on[b]) db += designDb(d[b], phiFine_[i]);
            px[i] = (i + 0.5f) / kFine * kGraphW;
            py[i] = mpc::clamp((0.5f - db / (2.0f * range)) * kGraphH, 0.0f, kGraphH);
            len[i] = i == 0 ? 0.0f : len[i - 1] + std::hypot(px[i] - px[i - 1], py[i] - py[i - 1]);
        }
        const float total = len[kFine - 1];
        int seg = 1;
        for (int k = 0; k < kLineDots; ++k)
        {
            const float t = total * (k + 0.5f) / kLineDots;
            while (seg < kFine - 1 && len[seg] < t) ++seg;
            const float a = len[seg - 1], z = len[seg];
            const float u = z > a ? (t - a) / (z - a) : 0.0f;
            const float x = px[seg - 1] + (px[seg] - px[seg - 1]) * u, y = py[seg - 1] + (py[seg] - py[seg - 1]) * u;
            show(kLineX0 + k, mpc::clamp(x / kGraphW, 0.0f, 1.0f));
            show(kLineY0 + k, mpc::clamp(1.0f - y / kGraphH, 0.0f, 1.0f));
        }
        // each band's dot height on the graph: its gain for bells/shelves/tilt, the 0 dB line for the rest
        for (int b = 0; b < kBands; ++b)
        {
            const int sh = getInt(bp(b, fShape));
            const bool hasGain = sh == Bell || sh == LowShelf || sh == HighShelf || sh == TiltShelf;
            show(kMark0 + b, hasGain ? nodeYFor(get(bp(b, fGain)) * scale) : 0.5f);
        }
    }

    // ---- built-in programs
    void buildPrograms()
    {
        struct B { int band, shape; float freq, gain, q; int slope; };
        struct P { const char* name; std::vector<B> bands; };
        const std::vector<P> presets = {
            {"Default Setting", {}},
            {"Vocal Presence", {{0, LowCut, 90, 0, 0.71f, S24}, {2, Bell, 300, -2.5f, 1.2f, S24}, {4, Bell, 3200, 2.5f, 0.9f, S24}, {5, HighShelf, 10000, 3.0f, 0.7f, S24}}},
            {"Vocal De-Mud", {{0, LowCut, 120, 0, 0.71f, S24}, {1, Bell, 250, -3.5f, 1.4f, S24}, {2, Bell, 500, -2.0f, 2.0f, S24}, {5, HighShelf, 12000, 2.0f, 0.7f, S24}}},
            {"Kick Punch", {{0, LowCut, 30, 0, 0.71f, S24}, {1, Bell, 60, 3.0f, 1.2f, S24}, {2, Bell, 350, -4.0f, 1.5f, S24}, {4, Bell, 4000, 3.0f, 1.0f, S24}}},
            {"808 Clean", {{0, LowCut, 25, 0, 0.71f, S36}, {1, Bell, 50, 2.0f, 0.9f, S24}, {2, Bell, 220, -3.0f, 1.4f, S24}, {5, HighCut, 8000, 0, 0.71f, S12}}},
            {"Snare Crack", {{0, LowCut, 90, 0, 0.71f, S24}, {1, Bell, 200, 2.5f, 1.2f, S24}, {2, Bell, 800, -2.5f, 1.6f, S24}, {4, Bell, 5000, 3.0f, 1.0f, S24}}},
            {"Hi-Hat Smooth", {{0, LowCut, 400, 0, 0.71f, S24}, {4, Bell, 7000, -3.0f, 2.0f, S24}, {5, HighShelf, 12000, 1.5f, 0.7f, S24}}},
            {"Master Air", {{0, LowCut, 25, 0, 0.71f, S12}, {1, LowShelf, 100, 1.0f, 0.7f, S24}, {3, Bell, 3000, -0.8f, 0.8f, S24}, {5, HighShelf, 14000, 2.0f, 0.6f, S24}}},
            {"Telephone", {{0, LowCut, 400, 0, 0.71f, S48}, {3, Bell, 1500, 4.0f, 1.0f, S24}, {5, HighCut, 3200, 0, 0.71f, S48}}},
        };
        for (const P& pr : presets)
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            for (const B& b : pr.bands)
            {
                v[(size_t)bp(b.band, fOn)] = 1.0f; v[(size_t)bp(b.band, fShape)] = (float)b.shape;
                v[(size_t)bp(b.band, fFreq)] = b.freq; v[(size_t)bp(b.band, fGain)] = b.gain;
                v[(size_t)bp(b.band, fQ)] = b.q; v[(size_t)bp(b.band, fSlope)] = (float)b.slope;
            }
            // the main page shows band 1
            v[kSelOn] = v[(size_t)bp(0, fOn)]; v[kSelShape] = v[(size_t)bp(0, fShape)]; v[kSelFreq] = v[(size_t)bp(0, fFreq)];
            v[kSelGain] = v[(size_t)bp(0, fGain)]; v[kSelQ] = v[(size_t)bp(0, fQ)]; v[kSelSlope] = v[(size_t)bp(0, fSlope)];
            v[kSelPlace] = v[(size_t)bp(0, fPlace)]; v[kNodeY] = 0.5f;
            addProgram(pr.name, std::move(v));
        }
    }

    double sr_ = 48000.0;
    bool busy_ = false;
    int lastAB_ = 0;
    std::array<float, kSlotSize> slot_[2];

    Run run_[kBands];
    float smoothA_ = 0.1f, rampStep_ = 0.05f, outGain_ = -1.0f;
    double phi_[kCurveCols];
    double phiFine_[kFine];
    float curveDb_[kCurveCols];
    double curveSr_ = 0.0;
    unsigned blocks_ = 0;
    std::atomic<int> holdDisplay_{0};

    FFT fft_;
    float ring_[FFT::N], frame_[FFT::N], power_[FFT::N / 2];
    int ringPos_ = 0, hopCount_ = 0;
    int binLo_[kSpecBars], binHi_[kSpecBars];
    float specPos_[kSpecBars];
    float specTilt_[kSpecBars], specDb_[kSpecBars], specDecay_ = 1.0f;
    float meterDb_[2] = {-90.0f, -90.0f}, meterDecay_ = 0.0005f;
};

MPC_PLUGIN_ENTRY(MeltEQ)
