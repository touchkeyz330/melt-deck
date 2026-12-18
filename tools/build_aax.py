#!/usr/bin/env python3
"""Build a Pro Tools (AAX) version of an MPC plugin project.

    python tools/build_aax.py "plugins/Melt Vocal"            # on a Mac: universal (Intel + Apple) .aaxplugin
    python tools/build_aax.py "plugins/Melt Vocal" --check    # anywhere: compile + link a test library only

The plugin's own code is compiled unchanged with -DMPC_TARGET_AAX; framework/aax/mpc_aax.cpp turns it into an AAX
plug-in. The AAX SDK subset in external/aax-sdk is used under its GPLv3 option (see external/aax-sdk/README-MELTDOWN.md).

Output: plugins/<Name>/build/aax/<Name>.aaxplugin  (unsigned; loads in Pro Tools Developer. Retail Pro Tools needs
the bundle signed with PACE's tools, see docs/pro-tools.md.)

Optional plugin.json key "aax_category": one or more of EQ, Dynamics, PitchShift, Reverb, Delay, Modulation,
Harmonic, NoiseReduction, Dither, SoundField, SWGenerators, Effect (joined with "|").
"""
import argparse
import json
import os
import platform
import plistlib
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATS = {"EQ": 0x1, "Dynamics": 0x2, "PitchShift": 0x4, "Reverb": 0x8, "Delay": 0x10, "Modulation": 0x20,
        "Harmonic": 0x40, "NoiseReduction": 0x80, "Dither": 0x100, "SoundField": 0x200, "SWGenerators": 0x800,
        "Effect": 0x2000}


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write(" ".join('"%s"' % c if " " in c else c for c in cmd) + "\n" + r.stdout + r.stderr)
        raise SystemExit("build_aax: command failed")
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--sdk", default=os.environ.get("AAX_SDK", os.path.join(ROOT, "external", "aax-sdk")))
    ap.add_argument("--check", action="store_true", help="compile and link a test library (any OS)")
    ap.add_argument("--arch", default="x86_64,arm64", help="macOS architectures (default: universal)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    a = ap.parse_args()

    proj = os.path.abspath(a.project)
    meta = json.load(open(os.path.join(proj, "plugin.json"), encoding="utf-8"))
    name = meta["name"]
    sdk = os.path.abspath(a.sdk)
    if not os.path.isfile(os.path.join(sdk, "Interfaces", "AAX.h")):
        raise SystemExit("build_aax: AAX SDK not found at %s" % sdk)
    mac = platform.system() == "Darwin" and not a.check

    cat = 0
    for c in str(meta.get("aax_category", "")).split("|"):
        c = c.strip()
        if c:
            if c not in CATS:
                raise SystemExit("build_aax: unknown aax_category %r (use %s)" % (c, ", ".join(CATS)))
            cat |= CATS[c]

    src = [os.path.join(proj, "src", f) for f in sorted(os.listdir(os.path.join(proj, "src"))) if f.endswith(".cpp")]
    src.append(os.path.join(ROOT, "framework", "aax", "mpc_aax.cpp"))
    lib = os.path.join(sdk, "Libs", "AAXLibrary", "source")
    for f in sorted(os.listdir(lib)):
        if f.endswith(".cpp") and ".Win." not in f:
            src.append(os.path.join(lib, f))
        elif f.endswith(".mm") and mac:
            src.append(os.path.join(lib, f))
    src += [os.path.join(sdk, "Interfaces", "AAX_Exports.cpp"), os.path.join(sdk, "Interfaces", "ACF", "CACFClassFactory.cpp")]

    skin = os.path.join(proj, "skins")
    has_gui = os.path.isfile(os.path.join(skin, "TUI.json"))

    out = os.path.join(proj, "build", "aax")
    obj = os.path.join(out, "obj")
    os.makedirs(obj, exist_ok=True)

    cxx = os.environ.get("CXX", "clang++")
    flags = ["-std=c++17", "-O2", "-fvisibility=hidden", "-fvisibility-inlines-hidden", "-fPIC", "-w",
             "-DMPC_TARGET_AAX", "-DMPC_AAX_CATEGORY=%d" % cat,
             "-I" + os.path.join(ROOT, "framework"), "-I" + os.path.join(proj, "src"),
             "-I" + os.path.join(sdk, "Interfaces"), "-I" + os.path.join(sdk, "Interfaces", "ACF"),
             "-I" + os.path.join(sdk, "Libs", "AAXLibrary", "include")]
    if has_gui:
        flags += ["-DMPC_AAX_GUI=1"]
    if mac:
        for arch in a.arch.split(","):
            flags += ["-arch", arch]
        flags += ["-mmacosx-version-min=10.13"]

    def compile_one(s):
        o = os.path.join(obj, os.path.basename(s) + ".o")
        objc = s.endswith(".mm") or (mac and has_gui and s.endswith("mpc_aax.cpp"))
        extra = ["-x", "objective-c++", "-fno-objc-arc"] if objc else []
        run([cxx] + flags + extra + ["-c", s, "-o", o])
        return o

    with ThreadPoolExecutor(max_workers=a.jobs) as ex:
        objs = list(ex.map(compile_one, src))
    print("compiled %d files" % len(objs))

    if has_gui:   # always check that the skin flattens
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import skin_to_layout
        rows = skin_to_layout.convert(skin)
        print("skin: %d elements, %d tab(s)" % (len(rows), sum(1 for r in rows if r[0] == "tab")))

    if not mac:
        so = os.path.join(out, "check.so")
        run([cxx] + flags + ["-shared", "-o", so] + objs)
        r = run(["nm", "-D", "--defined-only", so])
        exported = [l.split()[-1] for l in r.stdout.splitlines() if " T " in l]
        need = ["ACFRegisterPlugin", "ACFGetClassFactory", "ACFCanUnloadNow", "ACFStartup", "ACFShutdown"]
        missing = [n for n in need if n not in exported]
        if missing:
            raise SystemExit("build_aax: missing exports %s" % missing)
        print("check OK: %s links, AAX entry points exported" % name)
        return

    bundle = os.path.join(out, name + ".aaxplugin")
    if os.path.exists(bundle):
        shutil.rmtree(bundle)
    macos = os.path.join(bundle, "Contents", "MacOS")
    os.makedirs(macos)
    exe = os.path.join(macos, name)
    frameworks = ["-framework", "CoreFoundation", "-framework", "Foundation"]
    if has_gui:
        frameworks += ["-framework", "Cocoa"]
    run([cxx] + flags + ["-bundle", "-o", exe] + objs + frameworks + ["-Wl,-headerpad,1500"])
    if has_gui:   # the MPC skin, flattened, plus its pictures
        res = os.path.join(bundle, "Contents", "Resources", "Skin")
        os.makedirs(res)
        for f in os.listdir(skin):
            if f.lower().endswith((".png", ".jpg", ".jpeg")):
                shutil.copy2(os.path.join(skin, f), res)
        subprocess.run([sys.executable, os.path.join(ROOT, "tools", "skin_to_layout.py"), skin,
                        os.path.join(res, "layout.txt")], check=True)
    ver = str(meta.get("version", "1.0.0"))
    slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in name)
    info = {
        "CFBundleDevelopmentRegion": "English",
        "CFBundleExecutable": name,
        "CFBundleIdentifier": "com.meltdownempire.aax." + slug,
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": name,
        "CFBundlePackageType": "TDMw",
        "CFBundleShortVersionString": ver,
        "CFBundleSignature": "PTul",
        "CFBundleVersion": ver,
        "CFBundleGetInfoString": "%s %s, %s" % (name, ver, meta.get("manufacturer", "")),
        "LSMultipleInstancesProhibited": "true",
        "NSAppleScriptEnabled": "No",
    }
    with open(os.path.join(bundle, "Contents", "Info.plist"), "wb") as f:
        plistlib.dump(info, f)
    with open(os.path.join(bundle, "Contents", "PkgInfo"), "w") as f:
        f.write("TDMwPTul")
    # ad-hoc signature (Apple chips refuse unsigned code; Pro Tools Developer accepts this, retail needs PACE)
    subprocess.run(["codesign", "--force", "--sign", "-", bundle], check=False)
    r = run(["lipo", "-info", exe])
    print(r.stdout.strip())
    print("built", bundle)


if __name__ == "__main__":
    main()
