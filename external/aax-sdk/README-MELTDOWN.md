# AAX SDK 2.8.0 (subset), used under the GPLv3

This folder holds the parts of Avid's AAX SDK 2.8.0 that are needed to build Pro Tools (AAX) versions of the
Meltdown Empire plugins: `Interfaces/` and the AAX Library sources in `Libs/AAXLibrary/`. They are unmodified.

Avid licenses the AAX SDK under either its proprietary AAX SDK License Agreement or the GNU GPL v3
(see `LICENSE.txt`, and the full GPL text in `COPYING-GPLv3.txt`). This repository uses the **GPLv3** option:

* the AAX builds of these plugins (the `.aaxplugin` files) are free software under the GPLv3, with full source here;
* the plugins' own source code (framework/, plugins/) remains MIT, which is GPL-compatible;
* the MPC (VST2) builds do not use this folder at all.

Avid's documentation, example plug-ins and developer tools (Pro Tools Developer, DigiShell, PACE signing tools)
are NOT included and must not be added here.

"Avid", "Pro Tools" and "AAX" are trademarks of Avid Technology, Inc. They are used only to state compatibility.
