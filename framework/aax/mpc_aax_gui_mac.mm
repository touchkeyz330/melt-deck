// mpc_aax_gui_mac.mm - the plugin's MPC skin as the Pro Tools window (macOS, Cocoa, manual retain/release).
// Included at the end of mpc_aax.cpp when building for the Mac with a skin (MPC_AAX_GUI=1), so it can see
// MpcAaxParameters. All decisions (what frame, what text, what a click does) come from skin_layout.h.
//
// SPDX-License-Identifier: MIT

#import <Cocoa/Cocoa.h>
#include <dlfcn.h>
#include "AAX_CEffectGUI.h"
#include "AAX_IViewContainer.h"
#include "skin_layout.h"

namespace {

const CGFloat kTabBarH = 40.0;

std::string skinFolder()
{
    Dl_info info;
    if (dladdr(reinterpret_cast<const void*>(&MpcProcess), &info) == 0 || info.dli_fname == nullptr) return std::string();
    std::string p = info.dli_fname;                 // .../X.aaxplugin/Contents/MacOS/X
    for (int k = 0; k < 2; ++k) { const size_t s = p.rfind('/'); if (s == std::string::npos) return std::string(); p.resize(s); }
    return p + "/Resources/Skin";                   // .../X.aaxplugin/Contents/Resources/Skin
}

class MpcAaxGUI;

} // namespace

@interface MpcSkinView : NSView
{
@public
    MpcAaxGUI* owner_;
    mpcskin::Skin* skin_;
    std::string* folder_;
    NSMutableDictionary* images_;
    NSTimer* timer_;
    int tab_;
    int active_;          // element being dragged, -1 none
    float dragStartNorm_;
    CGFloat dragStartY_;
    std::vector<std::string>* sig_;
}
- (id)initWithOwner:(MpcAaxGUI*)owner skin:(mpcskin::Skin*)skin folder:(const std::string&)folder;
- (void)stop;
@end

namespace {

class MpcAaxGUI : public AAX_CEffectGUI
{
public:
    static AAX_IEffectGUI* AAX_CALLBACK Create() { return new MpcAaxGUI(); }

    MpcAaxGUI()
    {
        folder_ = skinFolder();
        loaded_ = !folder_.empty() && skin_.load(folder_ + "/layout.txt");
    }
    ~MpcAaxGUI() AAX_OVERRIDE { DeleteViewContainer(); }

    void CreateViewContents() AAX_OVERRIDE {}
    void CreateViewContainer() AAX_OVERRIDE
    {
        if (GetViewContainerType() != AAX_eViewContainer_Type_NSView) return;
        NSView* parent = (NSView*)GetViewContainerPtr();
        params_ = dynamic_cast<MpcAaxParameters*>(GetEffectParameters());
        if (parent == nil || params_ == nullptr) return;
        view_ = [[MpcSkinView alloc] initWithOwner:this skin:&skin_ folder:folder_];
        [parent addSubview:view_];
    }
    void DeleteViewContainer() AAX_OVERRIDE
    {
        if (view_ != nil) { [view_ stop]; [view_ removeFromSuperview]; [view_ release]; view_ = nil; }
    }
    AAX_Result GetViewSize(AAX_Point* size) const AAX_OVERRIDE
    {
        if (size == nullptr) return AAX_ERROR_NULL_ARGUMENT;
        size->horz = (float)skin_.width;
        size->vert = (float)skin_.height + (skin_.tabs.size() > 1 ? (float)kTabBarH : 0.0f);
        return AAX_SUCCESS;
    }
    AAX_Result ParameterUpdated(AAX_CParamID) AAX_OVERRIDE { return AAX_SUCCESS; }   // the view polls

    // ---- used by the view ----
    mpc::Plugin* plugin() { return params_ ? params_->plugin() : nullptr; }
    bool loaded() const { return loaded_; }
    void begin(int i) { if (const char* id = idOf(i)) GetEffectParameters()->TouchParameter(id); }
    void set(int i, float norm) { if (const char* id = idOf(i)) GetEffectParameters()->SetParameterNormalizedValue(id, (double)norm); }
    void end(int i) { if (const char* id = idOf(i)) GetEffectParameters()->ReleaseParameter(id); }
    void setOnce(int i, float norm) { begin(i); set(i, norm); end(i); }
    bool hostMouseDown(int i, uint32_t mods)
    {
        const char* id = idOf(i);
        return id != nullptr && mods != 0 && GetViewContainer() != nullptr &&
               GetViewContainer()->HandleParameterMouseDown(id, mods) == AAX_SUCCESS;
    }

private:
    const char* idOf(int i) const { return params_ ? params_->paramIdFor(i) : nullptr; }

    std::string folder_;
    mpcskin::Skin skin_;
    bool loaded_ = false;
    MpcAaxParameters* params_ = nullptr;
    MpcSkinView* view_ = nil;
};

uint32_t aaxMods(NSEvent* ev)
{
    const NSEventModifierFlags f = [ev modifierFlags];
    uint32_t m = 0;
    if (f & NSEventModifierFlagShift) m |= AAX_eModifiers_Shift;
    if (f & NSEventModifierFlagControl) m |= AAX_eModifiers_Control;
    if (f & NSEventModifierFlagOption) m |= AAX_eModifiers_Option;
    if (f & NSEventModifierFlagCommand) m |= AAX_eModifiers_Command;
    return m;
}

NSColor* argb(uint32_t c)
{
    return [NSColor colorWithSRGBRed:((c >> 16) & 255) / 255.0 green:((c >> 8) & 255) / 255.0 blue:(c & 255) / 255.0
                               alpha:((c >> 24) & 255) / 255.0];
}

} // namespace

@implementation MpcSkinView

- (id)initWithOwner:(MpcAaxGUI*)owner skin:(mpcskin::Skin*)skin folder:(const std::string&)folder
{
    const CGFloat h = skin->height + (skin->tabs.size() > 1 ? kTabBarH : 0.0);
    if ((self = [super initWithFrame:NSMakeRect(0, 0, skin->width, h)]))
    {
        owner_ = owner; skin_ = skin; folder_ = new std::string(folder);
        images_ = [[NSMutableDictionary alloc] init];
        sig_ = new std::vector<std::string>();
        tab_ = 0; active_ = -1;
        timer_ = [NSTimer scheduledTimerWithTimeInterval:1.0 / 30.0 target:self selector:@selector(tick:) userInfo:nil repeats:YES];
    }
    return self;
}

- (void)stop { [timer_ invalidate]; timer_ = nil; owner_ = nullptr; }

- (void)dealloc
{
    [timer_ invalidate];
    [images_ release];
    delete folder_; delete sig_;
    [super dealloc];
}

- (BOOL)isFlipped { return YES; }
- (BOOL)acceptsFirstMouse:(NSEvent*)e { return YES; }

- (NSImage*)image:(const std::string&)name
{
    if (name.empty()) return nil;
    NSString* key = [NSString stringWithUTF8String:name.c_str()];
    NSImage* img = [images_ objectForKey:key];
    if (img == nil)
    {
        img = [[[NSImage alloc] initWithContentsOfFile:[NSString stringWithUTF8String:(*folder_ + "/" + name).c_str()]] autorelease];
        if (img != nil) [images_ setObject:img forKey:key];
    }
    return img;
}

- (void)drawImage:(NSImage*)img frame:(int)f of:(int)frames in:(NSRect)dst
{
    if (img == nil) return;
    const NSSize s = [img size];
    const CGFloat fh = s.height / (CGFloat)(frames > 0 ? frames : 1);
    const NSRect src = NSMakeRect(0, s.height - (f + 1) * fh, s.width, fh);    // image space: origin bottom-left
    [img drawInRect:dst fromRect:src operation:NSCompositingOperationSourceOver fraction:1.0 respectFlipped:YES hints:nil];
}

- (std::string)signature:(const mpcskin::Elem&)e plugin:(mpc::Plugin&)p
{
    switch (e.kind)
    {
        case mpcskin::Kind::Film: case mpcskin::Kind::Knob: return std::to_string(mpcskin::filmFrame(p, e));
        case mpcskin::Kind::Button: return mpcskin::buttonOn(p, e) ? "1" : "0";
        case mpcskin::Kind::Label: return mpcskin::labelText(p, e);
        default: return std::string();
    }
}

- (void)tick:(NSTimer*)t
{
    if (owner_ == nullptr || owner_->plugin() == nullptr || skin_->tabs.empty()) return;
    mpc::Plugin& p = *owner_->plugin();
    const mpcskin::Tab& tab = skin_->tabs[(size_t)tab_];
    if (sig_->size() != tab.elems.size()) { sig_->assign(tab.elems.size(), "\x01"); [self setNeedsDisplay:YES]; }
    for (size_t k = 0; k < tab.elems.size(); ++k)
    {
        const mpcskin::Elem& e = tab.elems[k];
        if (e.param < 0) continue;
        std::string s = [self signature:e plugin:p];
        if (s != (*sig_)[k]) { (*sig_)[k] = s; [self setNeedsDisplayInRect:NSInsetRect(NSMakeRect(e.x, e.y, e.w, e.h), -2, -2)]; }
    }
}

- (void)drawRect:(NSRect)dirty
{
    if (skin_->tabs.empty() || owner_ == nullptr || owner_->plugin() == nullptr)
    {
        [[NSColor blackColor] setFill]; NSRectFill(dirty);
        return;
    }
    mpc::Plugin& p = *owner_->plugin();
    const mpcskin::Tab& tab = skin_->tabs[(size_t)tab_];
    [argb(tab.bg) setFill];
    NSRectFill(dirty);
    for (const mpcskin::Elem& e : tab.elems)
    {
        const NSRect r = NSMakeRect(e.x, e.y, e.w, e.h);
        if (!NSIntersectsRect(r, dirty)) continue;
        switch (e.kind)
        {
            case mpcskin::Kind::Image: [self drawImage:[self image:e.file] frame:0 of:1 in:r]; break;
            case mpcskin::Kind::Film:
            case mpcskin::Kind::Knob: [self drawImage:[self image:e.file] frame:mpcskin::filmFrame(p, e) of:e.frames in:r]; break;
            case mpcskin::Kind::Button:
                [self drawImage:[self image:(mpcskin::buttonOn(p, e) ? e.file : e.fileOff)] frame:0 of:1 in:r]; break;
            case mpcskin::Kind::Label:
            {
                NSString* s = [NSString stringWithUTF8String:mpcskin::labelText(p, e).c_str()];
                if (s == nil || [s length] == 0) break;
                NSMutableParagraphStyle* ps = [[[NSMutableParagraphStyle alloc] init] autorelease];
                [ps setAlignment:e.justH == 0 ? NSTextAlignmentLeft : (e.justH == 2 ? NSTextAlignmentRight : NSTextAlignmentCenter)];
                [ps setLineBreakMode:NSLineBreakByTruncatingTail];
                NSDictionary* at = @{ NSFontAttributeName: [NSFont systemFontOfSize:e.fontHeight * 0.82 weight:NSFontWeightMedium],
                                      NSForegroundColorAttributeName: argb(e.colour), NSParagraphStyleAttributeName: ps };
                const NSSize ts = [s sizeWithAttributes:at];
                [s drawInRect:NSMakeRect(e.x, e.y + (e.h - ts.height) * 0.5, e.w, ts.height) withAttributes:at];
                break;
            }
            case mpcskin::Kind::Menu: break;
        }
    }
    // tab bar (Pro Tools has no MPC Fn keys)
    if (skin_->tabs.size() > 1)
    {
        const CGFloat y = skin_->height;
        [[NSColor colorWithSRGBRed:0.07 green:0.065 blue:0.08 alpha:1] setFill];
        NSRectFill(NSMakeRect(0, y, skin_->width, kTabBarH));
        const CGFloat w = 180;
        for (size_t k = 0; k < skin_->tabs.size(); ++k)
        {
            const NSRect r = NSMakeRect(12 + k * (w + 10), y + 6, w, kTabBarH - 12);
            NSBezierPath* b = [NSBezierPath bezierPathWithRoundedRect:r xRadius:7 yRadius:7];
            [((int)k == tab_ ? [NSColor colorWithSRGBRed:0.32 green:0.29 blue:0.35 alpha:1] : [NSColor colorWithSRGBRed:0.16 green:0.15 blue:0.18 alpha:1]) setFill];
            [b fill];
            NSDictionary* at = @{ NSFontAttributeName: [NSFont systemFontOfSize:15 weight:NSFontWeightSemibold],
                                  NSForegroundColorAttributeName: [NSColor whiteColor] };
            NSString* s = [NSString stringWithUTF8String:skin_->tabs[k].name.c_str()];
            const NSSize ts = [s sizeWithAttributes:at];
            [s drawAtPoint:NSMakePoint(r.origin.x + (r.size.width - ts.width) * 0.5, r.origin.y + (r.size.height - ts.height) * 0.5) withAttributes:at];
        }
    }
}

- (void)mouseDown:(NSEvent*)ev
{
    if (owner_ == nullptr || owner_->plugin() == nullptr) return;
    mpc::Plugin& p = *owner_->plugin();
    const NSPoint pt = [self convertPoint:[ev locationInWindow] fromView:nil];
    // tabs
    if (skin_->tabs.size() > 1 && pt.y >= skin_->height)
    {
        const int k = (int)((pt.x - 12) / 190.0);
        if (k >= 0 && k < (int)skin_->tabs.size() && k != tab_) { tab_ = k; sig_->clear(); [self setNeedsDisplay:YES]; }
        return;
    }
    const mpcskin::Tab& tab = skin_->tabs[(size_t)tab_];
    const int hit = mpcskin::hitTest(tab, (float)pt.x, (float)pt.y);
    if (hit < 0) return;
    const mpcskin::Elem& e = tab.elems[(size_t)hit];
    const uint32_t mods = aaxMods(ev);
    if (mods & (AAX_eModifiers_Control | AAX_eModifiers_Command))
        if (owner_->hostMouseDown(e.param, mods)) return;          // Pro Tools automation shortcuts
    switch (e.kind)
    {
        case mpcskin::Kind::Knob:
            if ([ev clickCount] >= 2 || (mods & AAX_eModifiers_Option))
                owner_->setOnce(e.param, p.param(e.param).toNormalised(p.param(e.param).def));
            else { active_ = hit; dragStartNorm_ = p.getNormalised(e.param); dragStartY_ = pt.y; owner_->begin(e.param); }
            break;
        case mpcskin::Kind::Button:
            owner_->setOnce(e.param, mpcskin::buttonClickValue(p, e));
            break;
        case mpcskin::Kind::Menu:
        {
            std::vector<std::string> items = mpcskin::menuItems(p, e.param);
            if (items.empty()) break;
            NSMenu* m = [[[NSMenu alloc] initWithTitle:@""] autorelease];
            const int cur = mpcskin::menuCurrent(p, e.param);
            for (size_t k = 0; k < items.size(); ++k)
            {
                NSMenuItem* it = [m addItemWithTitle:[NSString stringWithUTF8String:items[k].c_str()] action:@selector(menuPicked:) keyEquivalent:@""];
                [it setTarget:self]; [it setTag:(NSInteger)(e.param * 1000 + (int)k)];
                if ((int)k == cur) [it setState:NSControlStateValueOn];
            }
            [m popUpMenuPositioningItem:nil atLocation:NSMakePoint(e.x, e.y + e.h) inView:self];
            break;
        }
        default: break;
    }
}

- (void)menuPicked:(id)sender
{
    if (owner_ == nullptr || owner_->plugin() == nullptr) return;
    const NSInteger tag = [sender tag];
    const int param = (int)(tag / 1000), k = (int)(tag % 1000);
    owner_->setOnce(param, mpcskin::menuPickValue(*owner_->plugin(), param, k));
}

- (void)mouseDragged:(NSEvent*)ev
{
    if (active_ < 0 || owner_ == nullptr || owner_->plugin() == nullptr) return;
    const mpcskin::Elem& e = skin_->tabs[(size_t)tab_].elems[(size_t)active_];
    const NSPoint pt = [self convertPoint:[ev locationInWindow] fromView:nil];
    const bool fine = ([ev modifierFlags] & NSEventModifierFlagShift) != 0;
    owner_->set(e.param, mpcskin::dragValue(dragStartNorm_, (float)(dragStartY_ - pt.y), fine));
}

- (void)mouseUp:(NSEvent*)ev
{
    if (active_ >= 0 && owner_ != nullptr) owner_->end(skin_->tabs[(size_t)tab_].elems[(size_t)active_].param);
    active_ = -1;
}

- (void)scrollWheel:(NSEvent*)ev
{
    if (owner_ == nullptr || owner_->plugin() == nullptr) return;
    const NSPoint pt = [self convertPoint:[ev locationInWindow] fromView:nil];
    if (pt.y >= skin_->height) return;
    const mpcskin::Tab& tab = skin_->tabs[(size_t)tab_];
    const int hit = mpcskin::hitTest(tab, (float)pt.x, (float)pt.y);
    if (hit < 0 || tab.elems[(size_t)hit].kind != mpcskin::Kind::Knob) return;
    const int i = tab.elems[(size_t)hit].param;
    const float v = mpcskin::dragValue(owner_->plugin()->getNormalised(i), (float)[ev scrollingDeltaY] * ([ev hasPreciseScrollingDeltas] ? 1.0f : 8.0f), false);
    owner_->setOnce(i, v);
}

@end
