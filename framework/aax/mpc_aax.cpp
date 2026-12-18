// mpc_aax.cpp - runs an mpc::Plugin (the same class you build for the MPC) as an AAX plug-in for Pro Tools.
//
// SPDX-License-Identifier: MIT   (this file)
// The AAX SDK it links against is used under its GPLv3 option, so a binary built from this file and the AAX SDK
// is distributed under the GPLv3. Your plugin's own source can stay MIT.
//
// How it works
//   * Describe: one Effect with three native configurations - mono in/out, mono in/stereo out, stereo in/out.
//     Instruments get one configuration: no audio in, stereo out, plus a MIDI input node.
//   * Data model (MpcAaxParameters): one AAX parameter per mpc::Param, stored normalised 0..1 with a linear taper,
//     so AAX normalised value == mpc normalised value. Display text comes from the plugin's own formatting.
//     Host -> plugin: UpdateParameterNormalizedValue() pushes the value into the plugin.
//     Plugin -> host (a vibe button moving other knobs, momentary buttons springing back, display read-outs):
//     TimerWakeup() on the main thread compares every plugin value with its AAX parameter and sends the
//     differences to the host. Nothing is sent from the audio thread.
//   * Algorithm: one native callback. A private-data field holds a pointer to the instance's data model, which
//     owns the mpc::Plugin. The callback copies audio into two scratch channels, runs internalProcess() in
//     slices of at most kMaxSlice frames, and copies back (mono out = (L + R) / 2).
//   * State: one chunk ('MPCs') holding exactly what the MPC saves (mpc::Plugin::internalSaveState()).
//   * Transport: the plugin's audioMasterGetTime request is answered from AAX_ITransport.
//   * Window (Mac): the plugin's MPC skin, flattened to layout.txt by tools/skin_to_layout.py and drawn by
//     mpc_aax_gui_mac.mm. Without a skin Pro Tools shows its generic parameter window.
//
// Build: compile this file together with the plugin's .cpp (with -DMPC_TARGET_AAX), the AAX SDK's AAXLibrary
// sources, Interfaces/AAX_Exports.cpp and Interfaces/ACF/CACFClassFactory.cpp. tools/build_aax.py does all that.

#include "mpc_plugin.h"

#include "AAX.h"
#include "AAX_CEffectParameters.h"
#include "AAX_CParameter.h"
#include "AAX_CLinearTaperDelegate.h"
#include "AAX_CBinaryTaperDelegate.h"
#include "AAX_CBinaryDisplayDelegate.h"
#include "AAX_IDisplayDelegate.h"
#include "AAX_ICollection.h"
#include "AAX_IComponentDescriptor.h"
#include "AAX_IEffectDescriptor.h"
#include "AAX_IPropertyMap.h"
#include "AAX_IController.h"
#include "AAX_ITransport.h"
#include "AAX_IMIDINode.h"
#include "AAX_CString.h"
#include "AAX_Errors.h"

#include <algorithm>
#include <atomic>
#include <cstring>
#include <memory>
#include <string>
#include <vector>

mpc::Plugin* mpcCreatePlugin();   // defined by MPC_PLUGIN_ENTRY(YourClass) when MPC_TARGET_AAX is set

#ifndef MPC_AAX_MANUFACTURER_ID
#define MPC_AAX_MANUFACTURER_ID 'MltE'     // Meltdown Empire
#endif
#ifndef MPC_AAX_EFFECT_ID_PREFIX
#define MPC_AAX_EFFECT_ID_PREFIX "com.meltdownempire."
#endif
#ifndef MPC_AAX_CATEGORY
#define MPC_AAX_CATEGORY 0                 // 0 = choose automatically (instrument -> SW Generators, effect -> Effect)
#endif

namespace {

const AAX_CTypeID kChunkID = 'MPCs';
const int kMaxSlice = 1024;                // frames per internalProcess() call; longer host buffers are sliced

// ------------------------------------------------------------------------------------------------
// Display delegate: text for a normalised value, using the plugin's own formatting
// ------------------------------------------------------------------------------------------------
class MpcDisplay : public AAX_IDisplayDelegate<float>
{
public:
    MpcDisplay(mpc::Plugin* p, int index) : p_(p), index_(index) {}
    AAX_IDisplayDelegate<float>* Clone() const AAX_OVERRIDE { return new MpcDisplay(*this); }

    bool ValueToString(float value, AAX_CString* out) const AAX_OVERRIDE { return ValueToString(value, 64, out); }
    bool ValueToString(float value, int32_t maxChars, AAX_CString* out) const AAX_OVERRIDE
    {
        if (out == nullptr) return false;
        const mpc::Param& pr = p_->param(index_);
        const float plain = pr.toPlain(value);
        std::string s;
        if (!p_->formatValue(index_, plain, s)) s = pr.display(plain);
        if (!pr.unit.empty() && pr.kind != mpc::Param::Kind::Choice && pr.kind != mpc::Param::Kind::Bool) s += " " + pr.unit;
        if (maxChars > 0 && (int32_t)s.size() > maxChars)
        {
            // drop the unit first, then cut
            if (!pr.unit.empty()) { const size_t sp = s.rfind(' '); if (sp != std::string::npos) s.resize(sp); }
            if ((int32_t)s.size() > maxChars) s.resize((size_t)maxChars);
        }
        out->Set(s.c_str());
        return true;
    }
    bool StringToValue(const AAX_CString& str, float* value) const AAX_OVERRIDE
    {
        if (value == nullptr) return false;
        const mpc::Param& pr = p_->param(index_);
        const std::string s = str.StdString();
        if (pr.kind == mpc::Param::Kind::Choice)
        {
            for (size_t i = 0; i < pr.choices.size(); ++i)
                if (pr.choices[i] == s) { *value = pr.toNormalised((float)i); return true; }
            return false;
        }
        if (pr.kind == mpc::Param::Kind::Bool)
        {
            if (s == "On" || s == "on" || s == "1") { *value = 1.0f; return true; }
            if (s == "Off" || s == "off" || s == "0") { *value = 0.0f; return true; }
            return false;
        }
        char* end = nullptr;
        const double v = std::strtod(s.c_str(), &end);
        if (end == s.c_str()) return false;
        *value = pr.toNormalised((float)v);
        return true;
    }
private:
    mpc::Plugin* p_;
    int index_;
};

std::string paramId(const mpc::Param& p)
{
    // AAX parameter ids must be unique and short; the mpc ids already are (and never change).
    std::string s = p.id.substr(0, 31);
    if (s == cDefaultMasterBypassID) s = "p_" + s;
    return s;
}

// ------------------------------------------------------------------------------------------------
// Algorithm context
// ------------------------------------------------------------------------------------------------
class MpcAaxParameters;

struct MpcPrivate { MpcAaxParameters* owner; };

struct MpcContext
{
    float**         in;          // audio inputs  (unused for instruments)
    float**         out;         // audio outputs
    int32_t*        bufferSize;
    MpcPrivate*     priv;
    AAX_IMIDINode*  midi;        // instruments only
};

enum
{
    kField_In      = AAX_FIELD_INDEX(MpcContext, in),
    kField_Out     = AAX_FIELD_INDEX(MpcContext, out),
    kField_BufSize = AAX_FIELD_INDEX(MpcContext, bufferSize),
    kField_Priv    = AAX_FIELD_INDEX(MpcContext, priv),
    kField_Midi    = AAX_FIELD_INDEX(MpcContext, midi)
};

// ------------------------------------------------------------------------------------------------
// Data model: owns the plugin
// ------------------------------------------------------------------------------------------------
class MpcAaxParameters : public AAX_CEffectParameters
{
public:
    static AAX_CEffectParameters* AAX_CALLBACK Create() { return new MpcAaxParameters(); }

    MpcAaxParameters() : plugin_(mpcCreatePlugin())
    {
        effect_.object = plugin_.get();
        effect_.user = this;
        plugin_->effect_ = &effect_;
        plugin_->host_ = &hostCallback;
        L_.assign(kMaxSlice, 0.0f);
        R_.assign(kMaxSlice, 0.0f);
    }
    ~MpcAaxParameters() AAX_OVERRIDE { plugin_->effect_ = nullptr; plugin_->host_ = nullptr; }

    // ---- set-up ---------------------------------------------------------------------------------
    AAX_Result EffectInit() AAX_OVERRIDE
    {
        // bypass
        {
            std::unique_ptr<AAX_IParameter> bp(new AAX_CParameter<bool>(
                cDefaultMasterBypassID, AAX_CString("Master Bypass"), false,
                AAX_CBinaryTaperDelegate<bool>(), AAX_CBinaryDisplayDelegate<bool>("bypass", "on"), true));
            bp->SetNumberOfSteps(2);
            bp->SetType(AAX_eParameterType_Discrete);
            mParameterManager.AddParameter(bp.release());
        }
        // the plugin's parameters, in order
        ids_.clear();
        for (int i = 0; i < plugin_->numParams(); ++i)
        {
            const mpc::Param& pr = plugin_->param(i);
            const std::string id = paramId(pr);
            ids_.push_back(id);
            std::unique_ptr<AAX_IParameter> ap(new AAX_CParameter<float>(
                id.c_str(), AAX_CString(pr.name.c_str()), pr.toNormalised(pr.def),
                AAX_CLinearTaperDelegate<float>(0.0f, 1.0f), MpcDisplay(plugin_.get(), i), pr.automatable));
            switch (pr.kind)
            {
                case mpc::Param::Kind::Bool:
                    ap->SetNumberOfSteps(2); ap->SetType(AAX_eParameterType_Discrete); break;
                case mpc::Param::Kind::Choice:
                    ap->SetNumberOfSteps((uint32_t)std::max<size_t>(2, pr.choices.size()));
                    ap->SetType(AAX_eParameterType_Discrete); break;
                case mpc::Param::Kind::Int:
                    ap->SetNumberOfSteps((uint32_t)std::max(2, (int)std::lround(pr.max - pr.min) + 1));
                    ap->SetType(AAX_eParameterType_Discrete); break;
                default:
                    ap->SetNumberOfSteps(128); ap->SetType(AAX_eParameterType_Continuous); break;
            }
            if (pr.name.size() > 8) { std::string s = pr.name.substr(0, 8); ap->AddShortenedName(AAX_CString(s.c_str())); }
            mParameterManager.AddParameter(ap.release());
        }

        // audio format of this instance
        AAX_CSampleRate sr = 48000.0f;
        if (Controller()) Controller()->GetSampleRate(&sr);
        AAX_EStemFormat inStem = AAX_eStemFormat_Stereo, outStem = AAX_eStemFormat_Stereo;
        if (Controller()) { Controller()->GetInputStemFormat(&inStem); Controller()->GetOutputStemFormat(&outStem); }
        inCh_ = plugin_->info().isInstrument ? 0 : std::min(2, (int)AAX_STEM_FORMAT_CHANNEL_COUNT(inStem));
        outCh_ = std::max(1, std::min(2, (int)AAX_STEM_FORMAT_CHANNEL_COUNT(outStem)));

        plugin_->internalSetSampleRate((double)sr);
        plugin_->internalSetBlockSize(kMaxSlice);
        plugin_->internalResume();
        latency_ = plugin_->info().latencySamples;
        if (Controller() && latency_ > 0) Controller()->SetSignalLatency(latency_);
        return AAX_SUCCESS;
    }

    AAX_Result ResetFieldData(AAX_CFieldIndex field, void* data, uint32_t size) const AAX_OVERRIDE
    {
        if (field == kField_Priv && data != nullptr && size >= sizeof(MpcPrivate))
        {
            std::memset(data, 0, size);
            static_cast<MpcPrivate*>(data)->owner = const_cast<MpcAaxParameters*>(this);
            return AAX_SUCCESS;
        }
        return AAX_CEffectParameters::ResetFieldData(field, data, size);
    }

    // ---- host -> plugin ---------------------------------------------------------------------------
    AAX_Result UpdateParameterNormalizedValue(AAX_CParamID id, double value, AAX_EUpdateSource source) AAX_OVERRIDE
    {
        const AAX_Result r = AAX_CEffectParameters::UpdateParameterNormalizedValue(id, value, source);
        if (id == nullptr) return r;
        if (std::strcmp(id, cDefaultMasterBypassID) == 0) { bypass_.store(value >= 0.5, std::memory_order_relaxed); return r; }
        const int i = indexOf(id);
        if (i >= 0 && std::fabs(plugin_->getNormalised(i) - (float)value) > 1e-7f) plugin_->setNormalised(i, (float)value);
        return r;
    }

    // ---- plugin -> host (main thread, a few times per second) -------------------------------------
    AAX_Result TimerWakeup() AAX_OVERRIDE
    {
        syncPluginToHost();
        const int lat = plugin_->info().latencySamples;
        if (lat != latency_ && Controller()) { latency_ = lat; Controller()->SetSignalLatency(lat); }
        return AAX_CEffectParameters::TimerWakeup();
    }

    void syncPluginToHost()
    {
        for (int i = 0; i < (int)ids_.size(); ++i)
        {
            AAX_IParameter* ap = mParameterManager.GetParameterByID(ids_[(size_t)i].c_str());
            if (ap == nullptr) continue;
            const double v = plugin_->getNormalised(i);
            if (std::fabs(ap->GetNormalizedValue() - v) > 1e-6) SetParameterNormalizedValue(ids_[(size_t)i].c_str(), v);
        }
    }

    // ---- state: exactly the MPC's state chunk -----------------------------------------------------
    AAX_Result GetNumberOfChunks(int32_t* n) const AAX_OVERRIDE { if (n) *n = 1; return AAX_SUCCESS; }
    AAX_Result GetChunkIDFromIndex(int32_t index, AAX_CTypeID* id) const AAX_OVERRIDE
    {
        if (index != 0 || id == nullptr) return AAX_ERROR_INVALID_CHUNK_INDEX;
        *id = kChunkID; return AAX_SUCCESS;
    }
    AAX_Result GetChunkSize(AAX_CTypeID id, uint32_t* size) const AAX_OVERRIDE
    {
        if (id != kChunkID || size == nullptr) return AAX_ERROR_INVALID_CHUNK_ID;
        *size = (uint32_t)plugin_->internalSaveState().size();
        return AAX_SUCCESS;
    }
    AAX_Result GetChunk(AAX_CTypeID id, AAX_SPlugInChunk* chunk) const AAX_OVERRIDE
    {
        if (id != kChunkID || chunk == nullptr) return AAX_ERROR_INVALID_CHUNK_ID;
        const std::vector<uint8_t>& s = plugin_->internalSaveState();
        if (chunk->fSize < (int32_t)s.size()) return AAX_ERROR_INCORRECT_CHUNK_SIZE;
        chunk->fSize = (int32_t)s.size();
        chunk->fVersion = 1;
        std::memcpy(chunk->fData, s.data(), s.size());
        return AAX_SUCCESS;
    }
    AAX_Result SetChunk(AAX_CTypeID id, const AAX_SPlugInChunk* chunk) AAX_OVERRIDE
    {
        if (id != kChunkID || chunk == nullptr) return AAX_ERROR_INVALID_CHUNK_ID;
        if (!plugin_->internalLoadState(reinterpret_cast<const uint8_t*>(chunk->fData), (size_t)std::max(0, chunk->fSize)))
            return AAX_ERROR_INCORRECT_CHUNK_SIZE;
        syncPluginToHost();
        return AAX_SUCCESS;
    }
    AAX_Result CompareActiveChunk(const AAX_SPlugInChunk* chunk, AAX_CBoolean* equal) const AAX_OVERRIDE
    {
        if (equal == nullptr) return AAX_ERROR_NULL_ARGUMENT;
        *equal = false;
        if (chunk == nullptr || chunk->fChunkID != kChunkID) return AAX_SUCCESS;
        const std::vector<uint8_t>& s = plugin_->internalSaveState();
        *equal = (chunk->fSize == (int32_t)s.size() && std::memcmp(chunk->fData, s.data(), s.size()) == 0);
        return AAX_SUCCESS;
    }

    // ---- audio (algorithm thread) -----------------------------------------------------------------
    void render(MpcContext& c)
    {
        const int n = c.bufferSize ? *c.bufferSize : 0;
        if (n <= 0 || c.out == nullptr) return;
        const bool inst = plugin_->info().isInstrument;

        if (bypass_.load(std::memory_order_relaxed))
        {
            for (int ch = 0; ch < outCh_; ++ch)
            {
                if (inst || inCh_ == 0) std::memset(c.out[ch], 0, sizeof(float) * (size_t)n);
                else std::memcpy(c.out[ch], c.in[std::min(ch, inCh_ - 1)], sizeof(float) * (size_t)n);
            }
            if (inst && c.midi) drainMidi(c.midi, n, false);
            return;
        }

        // MIDI first (timestamps are relative to this buffer)
        if (inst && c.midi) drainMidi(c.midi, n, true);

        for (int off = 0; off < n; off += kMaxSlice)
        {
            const int m = std::min(kMaxSlice, n - off);
            float* io[2] = {L_.data(), R_.data()};
            if (inst || inCh_ == 0) { std::memset(L_.data(), 0, sizeof(float) * (size_t)m); std::memset(R_.data(), 0, sizeof(float) * (size_t)m); }
            else
            {
                std::memcpy(L_.data(), c.in[0] + off, sizeof(float) * (size_t)m);
                std::memcpy(R_.data(), c.in[inCh_ > 1 ? 1 : 0] + off, sizeof(float) * (size_t)m);
            }
            plugin_->internalProcess(io, io, m);   // in place, like the MPC
            if (outCh_ >= 2)
            {
                std::memcpy(c.out[0] + off, L_.data(), sizeof(float) * (size_t)m);
                std::memcpy(c.out[1] + off, R_.data(), sizeof(float) * (size_t)m);
            }
            else
                for (int i = 0; i < m; ++i) c.out[0][off + i] = 0.5f * (L_[(size_t)i] + R_[(size_t)i]);
        }
    }

    // ---- for the plugin window ------------------------------------------------------------------------
    mpc::Plugin* plugin() { return plugin_.get(); }
    const char* paramIdFor(int i) const { return (i >= 0 && i < (int)ids_.size()) ? ids_[(size_t)i].c_str() : nullptr; }

    // ---- the plugin's host callback (transport, latency) -------------------------------------------
    static VstIntPtr hostCallback(AEffect* e, VstInt32 opcode, VstInt32 /*index*/, VstIntPtr /*value*/, void* /*ptr*/, float /*opt*/)
    {
        if (opcode == audioMasterVersion) return 2400;
        if (e == nullptr || e->user == nullptr) return 0;
        MpcAaxParameters* self = static_cast<MpcAaxParameters*>(e->user);
        switch (opcode)
        {
            case audioMasterGetTime: return self->fillTime();
            case audioMasterAutomate:          // picked up by TimerWakeup()
            case audioMasterIOChanged:         // latency: picked up by TimerWakeup()
            default: return 0;
        }
    }

private:
    int indexOf(AAX_CParamID id) const
    {
        for (int i = 0; i < (int)ids_.size(); ++i) if (ids_[(size_t)i] == id) return i;
        return -1;
    }

    void drainMidi(AAX_IMIDINode* node, int n, bool keep)
    {
        AAX_CMidiStream* s = node->GetNodeBuffer();
        if (s == nullptr || s->mBuffer == nullptr) return;
        if (keep)
            for (uint32_t k = 0; k < s->mBufferSize; ++k)
            {
                const AAX_CMidiPacket& p = s->mBuffer[k];
                if (p.mLength == 0) continue;
                // events past kMaxSlice land in the first slice's range clamp; fine for note timing within ~20 ms
                const int ts = std::min((int)p.mTimestamp, std::min(n, kMaxSlice) - 1);
                plugin_->internalAddMidiBytes(ts, p.mData, (int)std::min<uint32_t>(p.mLength, 3));
            }
        s->mBufferSize = 0;
    }

    VstIntPtr fillTime()
    {
        AAX_ITransport* t = Transport();
        if (t == nullptr) return 0;
        std::memset(&time_, 0, sizeof(time_));
        time_.sampleRate = plugin_->sampleRate();
        double bpm = 120.0;
        if (t->GetCurrentTempo(&bpm) == AAX_SUCCESS && bpm > 0.0) { time_.tempo = bpm; time_.flags |= kVstTempoValid; }
        bool playing = false;
        if (t->IsTransportPlaying(&playing) == AAX_SUCCESS && playing) time_.flags |= kVstTransportPlaying;
        int64_t ticks = 0;
        if (t->GetCurrentTickPosition(&ticks) == AAX_SUCCESS)
        {
            time_.ppqPos = (double)ticks / 960000.0;    // Pro Tools: 960 000 ticks per quarter note
            time_.flags |= kVstPpqPosValid;
        }
        int32_t num = 4, den = 4;
        if (t->GetCurrentMeter(&num, &den) == AAX_SUCCESS && num > 0 && den > 0)
        {
            time_.timeSigNumerator = num; time_.timeSigDenominator = den; time_.flags |= kVstTimeSigValid;
            if (time_.flags & kVstPpqPosValid)
            {
                const double barLen = (double)num * 4.0 / (double)den;
                time_.barStartPos = std::floor(time_.ppqPos / barLen) * barLen;
                time_.flags |= kVstBarsValid;
            }
        }
        bool looping = false; int64_t ls = 0, le = 0;
        if (t->GetCurrentLoopPosition(&looping, &ls, &le) == AAX_SUCCESS && looping)
        {
            time_.cycleStartPos = (double)ls / 960000.0; time_.cycleEndPos = (double)le / 960000.0;
            time_.flags |= kVstTransportCycleActive | kVstCyclePosValid;
        }
        int64_t sp = 0;
        if (t->GetCurrentNativeSampleLocation(&sp) == AAX_SUCCESS) time_.samplePos = (double)sp;
        return (VstIntPtr)&time_;
    }

    std::unique_ptr<mpc::Plugin> plugin_;
    AEffect effect_ {};
    VstTimeInfo time_ {};
    std::vector<std::string> ids_;
    std::vector<float> L_, R_;
    std::atomic<bool> bypass_{false};
    int inCh_ = 2, outCh_ = 2;
    int latency_ = 0;
};

// ------------------------------------------------------------------------------------------------
// The native process callback
// ------------------------------------------------------------------------------------------------
void AAX_CALLBACK MpcProcess(MpcContext* const instancesBegin[], const void* instancesEnd)
{
    for (MpcContext* const* walk = instancesBegin; walk < instancesEnd; ++walk)
    {
        MpcContext* c = *walk;
        if (c == nullptr || c->priv == nullptr || c->priv->owner == nullptr) continue;
        c->priv->owner->render(*c);
    }
}

} // namespace

// The plugin window: the MPC skin, drawn with Cocoa (Mac builds that ship a skin)
#if defined(__APPLE__) && defined(MPC_AAX_GUI) && MPC_AAX_GUI
#include "mpc_aax_gui_mac.mm"
#define MPC_AAX_HAS_GUI 1
#endif

namespace {

// ------------------------------------------------------------------------------------------------
// Description
// ------------------------------------------------------------------------------------------------
AAX_CTypeID variantId(uint32_t base, uint32_t k) { return (AAX_CTypeID)(base + k); }

AAX_Result describeConfig(AAX_IEffectDescriptor* fx, const mpc::PluginInfo& info, AAX_EStemFormat in, AAX_EStemFormat out, uint32_t k)
{
    AAX_IComponentDescriptor* comp = fx->NewComponentDescriptor();
    if (comp == nullptr) return AAX_ERROR_NULL_OBJECT;
    AAX_Result err = AAX_SUCCESS;
    if (!info.isInstrument) err |= comp->AddAudioIn(kField_In);
    err |= comp->AddAudioOut(kField_Out);
    err |= comp->AddAudioBufferLength(kField_BufSize);
    err |= comp->AddPrivateData(kField_Priv, (int32_t)sizeof(MpcPrivate), AAX_ePrivateDataOptions_DefaultOptions);
    if (info.isInstrument) err |= comp->AddMIDINode(kField_Midi, AAX_eMIDINodeType_LocalInput, info.name, 0xffff);

    AAX_IPropertyMap* props = comp->NewPropertyMap();
    if (props == nullptr) return AAX_ERROR_NULL_OBJECT;
    props->AddProperty(AAX_eProperty_ManufacturerID, MPC_AAX_MANUFACTURER_ID);
    props->AddProperty(AAX_eProperty_ProductID, (AAX_CPropertyValue)info.uniqueId);
    props->AddProperty(AAX_eProperty_PlugInID_Native, variantId(info.uniqueId, k));
    props->AddProperty(AAX_eProperty_CanBypass, true);
    props->AddProperty(AAX_eProperty_InputStemFormat, in);
    props->AddProperty(AAX_eProperty_OutputStemFormat, out);
    if (info.latencySamples > 0) props->AddProperty(AAX_eProperty_LatencyContribution, info.latencySamples);
    err |= comp->AddProcessProc_Native(reinterpret_cast<AAX_CProcessProc>(MpcProcess), props);
    err |= fx->AddComponent(comp);
    return err;
}

} // namespace

AAX_Result GetEffectDescriptions(AAX_ICollection* collection)
{
    if (collection == nullptr) return AAX_ERROR_NULL_OBJECT;
    std::unique_ptr<mpc::Plugin> probe(mpcCreatePlugin());
    const mpc::PluginInfo& info = probe->info();

    AAX_IEffectDescriptor* fx = collection->NewDescriptor();
    if (fx == nullptr) return AAX_ERROR_NULL_OBJECT;
    AAX_Result err = AAX_SUCCESS;
    err |= fx->AddName(info.name);
    {
        std::string s = info.name; if (s.size() > 16) s.resize(16);
        err |= fx->AddName(s.c_str());
        s.resize(std::min<size_t>(s.size(), 8)); err |= fx->AddName(s.c_str());
        s.resize(std::min<size_t>(s.size(), 4)); err |= fx->AddName(s.c_str());
    }
    uint32_t cat = MPC_AAX_CATEGORY;
    if (cat == 0) cat = info.isInstrument ? AAX_ePlugInCategory_SWGenerators : AAX_EPlugInCategory_Effect;
    err |= fx->AddCategory(cat);
    err |= fx->AddProcPtr(reinterpret_cast<void*>(MpcAaxParameters::Create), kAAX_ProcPtrID_Create_EffectParameters);
#if defined(MPC_AAX_HAS_GUI)
    err |= fx->AddProcPtr(reinterpret_cast<void*>(MpcAaxGUI::Create), kAAX_ProcPtrID_Create_EffectGUI);
#endif

    if (info.isInstrument)
        err |= describeConfig(fx, info, AAX_eStemFormat_None, AAX_eStemFormat_Stereo, 1);
    else
    {
        err |= describeConfig(fx, info, AAX_eStemFormat_Mono, AAX_eStemFormat_Mono, 1);
        err |= describeConfig(fx, info, AAX_eStemFormat_Mono, AAX_eStemFormat_Stereo, 2);
        err |= describeConfig(fx, info, AAX_eStemFormat_Stereo, AAX_eStemFormat_Stereo, 3);
    }

    std::string effectId = MPC_AAX_EFFECT_ID_PREFIX;
    for (const char* q = info.name; *q; ++q)
        effectId += (char)(std::isalnum((unsigned char)*q) ? std::tolower((unsigned char)*q) : '-');
    err |= collection->AddEffect(effectId.c_str(), fx);
    err |= collection->SetManufacturerName(info.vendor);
    err |= collection->AddPackageName(info.name);
    err |= collection->SetPackageVersion((uint32_t)info.version);
    return err;
}
