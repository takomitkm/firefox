# Firefox 162 diagnostic-build feasibility on this Windows host

- Date: 2026-12-14
- Host: win32 10.0.26300 x64, Git Bash
- Audit mode: read-only. No Gecko source was downloaded, no build was attempted, and no file outside the report path was intentionally modified.
- Corpus under audit: `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/` (the exact-REV file corpus; complete Firefox checkout is known not to exist in project workspaces).

## Verdict

**PARTIAL (patch-only).** The planned diagnostic patch can be authored and textually validated against the archived corpus. A diagnostic `xul.dll` build is **NOT FEASIBLE** on this host as configured.

If the question is strictly "can a diagnostic `xul.dll` be built here now?", the answer is **NOT FEASIBLE**. The build is blocked by the absence of a full source checkout and the entire Windows compiler/build environment, not by disk space.

## 1. Requirement matrix

| Prerequisite | Status | Local evidence |
|---|---|---|
| Full Firefox source at pinned REV `37cde210054934bf909a7b6bb83a4c3e51441d0f` | **ABSENT** | Corpus has 53 files / 3.4 MB. No `mach`, `moz.configure`, `build/`, `python/mozbuild/`, `config/`, `browser/`, or any `moz.build` file. |
| MozillaBuild | **ABSENT** | `C:\mozilla-build`, `C:\Users\takomi\mozilla-build`, `C:\Users\takomi\.mozbuild`, `C:\Users\takomi\source`, `C:\Users\takomi\gecko` all missing. |
| MSVC / clang-cl | **ABSENT** | `where clang-cl` and `where cl` return "Could not find". VS 2022 install directory is empty; no `VC\Tools\MSVC`; `vswhere.exe` missing. |
| Windows 10/11 SDK | **ABSENT** | `C:\Program Files (x86)\Windows Kits\10` contains only `UnionMetadata\Facade`; no `Include` or `Lib` directory. |
| Rust toolchain | **PARTIAL** | `rustc 1.100.1`, `cargo 1.100.1` exist under `C:\Users\takomi\.cargo\bin`, but neither is on `PATH`. |
| cbindgen | **ABSENT** | `where cbindgen` not found; `cbindgen.exe` absent from `C:\Users\takomi\.cargo\bin`. |
| NASM | **ABSENT** | `where nasm` not found. |
| GNU make / yasm | **ABSENT** | `where make`, `where yasm` not found. MozillaBuild would normally supply make. |
| Node.js | **PRESENT** | `C:\Users\takomi\.workbuddy-ai\binaries\node\versions\22.22.2-6\node.exe`, `v22.22.2`. |
| Python | **PRESENT** | Python 3.13.17; `py -3` resolves to `C:\Users\takomi\AppData\Local\Programs\Python\Python313\python.exe`. |
| Existing Firefox objdir/build cache | **ABSENT** | `S:\apps\llm\agentwork\obj*`, `C:\Users\takomi\build*`, `C:\Users\takomi\firefox*` have no matches. |
| Installed Firefox usable as a build tree | **NO** | Installed 162.0 is a signed release binary only; no `mach`, `moz.build`, `config.status`, `mozinfo.json`, `_virtualenvs`, or `.mozbuild`. |
| Disk space | **SUFFICIENT IN PRINCIPLE** | `C:` 110.47 GB free; `S:` 76.85 GB free (96% used). Enough for an optimized build, tight for debug. Not the gating issue. |

## 2. Raw command evidence

### 2.1 MozillaBuild and source-checkout paths

Command:

```bash
for p in "C:/mozilla-build" "C:/Users/takomi/mozilla-build" "C:/Users/takomi/.mozbuild" \
         "C:/Users/takomi/source" "C:/Users/takomi/gecko"; do
  if [ -e "$p" ]; then echo "EXISTS: $p"; ls -la "$p"; else echo "MISSING: $p"; fi
done
ls -d S:/apps/llm/agentwork/gecko* 2>&1
```

Output:

```text
MISSING: C:/mozilla-build
MISSING: C:/Users/takomi/mozilla-build
MISSING: C:/Users/takomi/.mozbuild
MISSING: C:/Users/takomi/source
MISSING: C:/Users/takomi/gecko
S:/apps/llm/agentwork/gecko_Adapter.cpp
S:/apps/llm/agentwork/gecko_gpu_bindings.yml
```

The workspace `gecko*` matches are two regular files, not checkouts:

```text
-rw-r--r-- 1 takomi 197121 24750 Oct 14 21:21 S:/apps/llm/agentwork/gecko_Adapter.cpp
-rw-r--r-- 1 takomi 197121    14 Oct 14 21:38 S:/apps/llm/agentwork/gecko_gpu_bindings.yml
```

Also checked: `C:\mozilla*` and `C:\moz*` have no matches. `MOZBUILD_STATE_PATH` is unset; no Mozilla-related environment variables are present.

### 2.2 Toolchain on PATH

Command:

```bash
for t in clang-cl cl rustc cargo cbindgen nasm node python3 mach make yasm; do
  echo "=== where $t ==="; where.exe "$t" 2>&1 || echo "NOT FOUND: $t"
done
```

Consolidated output:

```text
where clang-cl  -> NOT FOUND
where cl        -> NOT FOUND
where rustc     -> NOT FOUND
where cargo     -> NOT FOUND
where cbindgen  -> NOT FOUND
where nasm      -> NOT FOUND
where node      -> C:\Users\takomi\.workbuddy-ai\binaries\node\versions\22.22.2-6\node.exe
where python3   -> C:\Users\takomi\AppData\Local\Programs\Python\Python313\python3.exe
                   C:\Users\takomi\AppData\Local\Microsoft\WindowsApps\python3.exe
where mach      -> NOT FOUND
where make      -> NOT FOUND
where yasm      -> NOT FOUND
```

Raw `where` failure text:

```text
INFO: Could not find files for the given pattern(s).
```

Rust exists but is not on PATH:

```text
$ C:/Users/takomi/.cargo/bin/rustc.exe --version
rustc 1.100.1 (20ddd0171 2026-11-25)

$ C:/Users/takomi/.cargo/bin/cargo.exe --version
cargo 1.100.1 (3acc79c0c 2026-11-05)

$ C:/Users/takomi/.cargo/bin/rustup.exe toolchain list
stable-x86_64-pc-windows-gnu (active)
stable-x86_64-pc-windows-msvc (default)
1.100.1-x86_64-pc-windows-gnu
```

`C:\Users\takomi\.cargo\bin` contains `cargo.exe`, `rustc.exe`, `rustup.exe`, clippy/rustfmt/rust-analyzer, but **no `cbindgen.exe`**.

Other tool checks:

```text
where make -> NOT FOUND
where yasm -> NOT FOUND
where m4   -> NOT FOUND
where awk  -> C:\Users\takomi\AppData\Local\Programs\Git\usr\bin\awk.exe
where gcc  -> NOT FOUND
where g++  -> NOT FOUND
```

Common LLVM/NASM install locations checked and absent:

```text
MISSING: C:/Program Files/LLVM/bin/clang-cl.exe
MISSING: C:/Program Files/LLVM/bin/clang.exe
MISSING: C:/Users/takomi/AppData/Local/Programs/LLVM/bin/clang-cl.exe
MISSING: C:/Program Files/NASM/nasm.exe
MISSING: C:/Users/takomi/scoop/apps/nasm/current/nasm.exe
```

### 2.3 Visual Studio and Windows SDK

`vswhere.exe` is absent at the standard location:

```text
MISSING: C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe
```

Visual Studio directories:

```text
$ ls -la "C:/Program Files/Microsoft Visual Studio/2022"
total 0
drwxr-xr-x 1 takomi 197121 0 Feb 21  2026 .
drwxr-xr-x 1 takomi 197121 0 Jan 31  2026 ..

$ ls -la "C:/Program Files (x86)/Microsoft Visual Studio/Shared"
total 8
drwxr-xr-x 1 takomi 197121 0 Feb 21  2026 .
drwxr-xr-x 1 takomi 197121 0 Feb 25  2026 ..
```

No `BuildTools`, `Community`, `Professional`, `Enterprise`, `VC\Tools\MSVC`, or `VC\Tools\Llvm` directory exists under `C:\Program Files\Microsoft Visual Studio\2022`.

Windows SDK tree:

```text
$ find "C:/Program Files (x86)/Windows Kits/10" -maxdepth 3 -type d
C:/Program Files (x86)/Windows Kits/10
C:/Program Files (x86)/Windows Kits/10/UnionMetadata
C:/Program Files (x86)/Windows Kits/10/UnionMetadata/Facade
```

`C:/Program Files (x86)/Windows Kits/10/Include` does not exist. There is no SDK header or library set.

### 2.4 Disk free space

`Get-PSDrive`:

```text
Name UsedGB FreeGB
---- ------ ------
C     353.48 110.47
S    1786.04  76.85
```

`df -k`:

```text
Filesystem      1K-blocks       Used Available Use% Mounted on
C:              486480892  370656140 115824752  77% /c
S:             1953382396 1872771680  80610716  96% /s
```

Interpretation: `C:` has about 110.5 GiB free; `S:` has about 76.9 GiB free and is 96% full. A normal optimized Firefox build fits in 30-50 GB, so disk is not the primary blocker, but `S:` headroom is limited for a debug build or multiple objdirs.

### 2.5 Existing build / objdir paths

Command/output:

```text
$ ls -d S:/apps/llm/agentwork/obj*
ls: cannot access 'S:/apps/llm/agentwork/obj*': No such file or directory
NO MATCH

$ ls -d C:/Users/takomi/build*
ls: cannot access 'C:/Users/takomi/build*': No such file or directory
NO MATCH

$ ls -d C:/Users/takomi/firefox*
ls: cannot access 'C:/Users/takomi/firefox*': No such file or directory
NO MATCH

$ ls -d S:/apps/llm/agentwork/*/config.status
ls: cannot access 'S:/apps/llm/agentwork/*/config.status': No such file or directory
NO MATCH
```

One false-positive directory exists: `S:\apps\llm\agentwork\build`. It is an unrelated machine-learning/vision project directory (README, `build-zg*.log`, yolov5 scripts, `icompile_*` folders), not a Firefox objdir:

```text
$ for f in config.status mozinfo.json mach moz.build; do
    [ -e "S:/apps/llm/agentwork/build/$f" ] && echo "EXISTS: $f" || echo "MISSING: $f"
  done
MISSING: config.status
MISSING: mozinfo.json
MISSING: mach
MISSING: moz.build
```

### 2.6 Installed Firefox 162.0

`application.ini`:

```ini
[App]
Vendor=Mozilla
Name=Firefox
RemotingName=firefox
Version=162.0
BuildID=20261202184225
SourceRepository=https://hg.mozilla.org/releases/mozilla-release
SourceStamp=5edea51bc9616b29e820e8c724a5b003c1db90c1
```

Binary version information:

```text
firefox.exe: FileVersion = 162.0, ProductVersion = 162.0, ProductName = Firefox
xul.dll:     FileVersion = 162.0, ProductVersion = 162.0
```

Authenticode signature:

```text
Status: Valid
Signer: CN=Mozilla Corporation, OU=Firefox Engineering Operations, O=Mozilla Corporation, ...
```

Install footprint:

```text
C:/Program Files/Mozilla Firefox: 363 MB
xul.dll: 182,611,584 bytes
```

Build-tree indicators in the install directory:

```text
MISSING: mach
MISSING: moz.build
MISSING: config.status
MISSING: mozinfo.json
MISSING: _virtualenvs
MISSING: .mozbuild
```

Top-level contents are a normal signed release layout (`firefox.exe`, `xul.dll`, `omni.ja`, `browser/`, `defaults/`, `fonts/`, `uninstall/`, etc.), not a build tree. It cannot be patched or relinked as a source build.

Revision mismatch worth recording: the corpus is pinned at `37cde210054934bf909a7b6bb83a4c3e51441d0f`, while the installed 162.0 binary reports `SourceStamp=5edea51bc9616b29e820e8c724a5b003c1db90c1`. A diagnostic build from the corpus REV would not be code-identical to this installed release binary. A release-source REV file under `artifacts/firefox-wall-diagnostic/bug-2104915/source/release/REV.txt` records yet another value, `8468e200827df6a0b6a7a92a4de75171106321ca`; exact symbol/binary alignment with the installed release would require separate provenance reconciliation.

### 2.7 Corpus size

```text
$ cd S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source
$ find . -type f | wc -l
53
$ du -sh .
3.4M
```

Top-level corpus directories: `dom/`, `gfx/`, `ipc/`, `mfbt/`, `modules/`, `tools/`, `xpcom/`. No `build/`, `python/`, `config/`, `browser/`, or `js/` directories.

## 3. Build feasibility assessment

### 3.1 Blocker list

1. **No full Gecko checkout.** Only a 53-file, 3.4 MB exact-REV corpus exists. A Firefox build needs the complete source tree, build system, third-party code, and generated files at the matching revision.
2. **No MozillaBuild.** All known install locations are absent. There is no `mach`, no MozillaBuild bash environment, and no `.mozbuild` state.
3. **No MSVC or clang-cl.** `where cl` and `where clang-cl` fail; the VS 2022 directory is empty; `vswhere.exe` is missing. There is no C/C++ compiler with the MSVC-compatible ABI that Gecko requires on Windows.
4. **No Windows SDK.** `Windows Kits\10` has only `UnionMetadata\Facade`; `Include` and `Lib` are absent, so Windows headers and import libraries required by Gecko are missing.
5. **Missing auxiliary tools.** No cbindgen, no NASM, no GNU make/yasm. Rust 1.100.1 exists but is not on PATH and cannot substitute for the missing C++ toolchain.
6. **No build cache or objdir.** There is no existing configure/build state to do an incremental xul.dll rebuild. Even a one-file patch would require a full initial build.
7. **Installed Firefox is not a build tree.** The 162.0 install is a signed release binary; there is no source, object files, link inputs, or build configuration in it.
8. **Revision mismatch.** The corpus is `37cde2...`; the installed release reports `5edea51...`. A corpus-REV build would be a separate diagnostic binary, not the installed release, and must be treated as such for profiling/symbol interpretation.
9. **Time.** A clobber Firefox build is hours of work even with the toolchain present; the first build also downloads/creates many generated artifacts.

### 3.2 What would make it feasible

To build a diagnostic `xul.dll` on this host, all of the following would be required:

- Install Visual Studio 2022 (or Build Tools 2022) with the "Desktop development with C++" workload, MSVC v143, and a Windows 10/11 SDK (10.0.22621 or newer), or equivalent clang-cl + SDK setup.
- Install MozillaBuild (normally `C:\mozilla-build`) and use its `mach`/bash environment.
- Install/activate Rust stable, `cbindgen`, and NASM (normally `mach bootstrap` handles these).
- Obtain the **complete** Firefox source at the exact desired revision (for the corpus plan: `37cde210054934bf909a7b6bb83a4c3e51441d0f`).
- Configure with `mach configure` and run a full `mach build` (and `mach package` if a runnable build is needed). Building only `xul.dll` is not a standalone operation: the tree and its dependencies must compile first.
- Budget 30-50+ GB free and hours of initial build time; incremental relink after a small patch is much shorter but still requires the full initial objdir.

Given disk (`C:` 110.47 GB free, `S:` 76.85 GB free), space is adequate in principle. The blockers are the missing source tree, compiler/SDK, and MozillaBuild toolchain.

## 4. Minimum source/files for the planned patch

### 4.1 Files the patch set touches

The prior plan's patch surface was checked against the archived corpus. `PRESENT` means the exact file exists in `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/`.

| File | Status | Bytes | SHA-256 of corpus copy |
|---|---|---:|---|
| `gfx/thebes/gfxPlatformFontList.cpp` | PRESENT | 121,128 | `3c719c866fbe08637aee4a8f2a057b2cc84e01dabcc953ffbbc5964e5c7b6697` |
| `gfx/thebes/gfxPlatformFontList.h` | PRESENT | 45,622 | `86dc0a8e4dc52b3739136bc588e23a66d8df3d830507eb076bc8550aed5108b9` |
| `gfx/thebes/gfxDWriteFontList.cpp` | PRESENT | 96,457 | `0997d445635d2f22a38eea86e29dd28abafdf739b942cd738f4ea04bc769e78c` |
| `gfx/thebes/SharedFontList.cpp` | PRESENT | 51,051 | `58a13fc4f4a2472c295ccff8843f9b230fec2db92fea664f9b1c9cdfdc51158f` |
| `gfx/thebes/SharedFontList.h` | PRESENT | 14,889 | `d84c998bb52240571b4051b1a671dbf143b04e9ea35114bec5106c9160b3989b` |
| `dom/ipc/ContentParent.cpp` | PRESENT | 292,196 | `6198a5b0f3604559e27c0c258edad5cb286480ee9081cc137efe5a517ceb9813` |
| `dom/ipc/ContentParent.h` | PRESENT | 71,372 | `baf462687e12cf5e160c0aa8dcd3ac3895407f997dfb6432b9ec43d523a92f23` |
| `dom/ipc/PContent.ipdl` | PRESENT | 87,055 | `b4e634646f21a62f4d31fff47fc815b2ee82acdfd69544a1fac2fd881e37359f` |
| `ipc/glue/MessageChannel.cpp` | PRESENT | 85,020 | `ba6ab0ff1eac8128942bf47507a0c40985aa211c8481fd7542b908a95bc5464a` |
| `ipc/glue/MessageChannel.h` | PRESENT | 31,538 | `3b8bb1e4a0d057e17654fc4b71caca50be69175bd8bcaf888a42aba225cba5f4` |
| `gfx/thebes/FontInitDiagnostics.h` (new) | **ABSENT** | - | must be created by the patch |

`FontInitDiagnostics.h` does not exist anywhere in the corpus. It must be added as a new header.

### 4.2 Supporting corpus files used for line references / compile context

These are not necessarily edited, but are relevant to the planned instrumentation and are present:

| File | Status | Bytes | SHA-256 |
|---|---|---:|---|
| `gfx/thebes/gfxDWriteFontList.h` | PRESENT | 17,226 | `4a0fc9218b58f4b65d7e461536441948acc1da5355d41901e7df895d46538eb7` |
| `gfx/thebes/SharedFontList-impl.h` | PRESENT | 15,409 | `c4359e82b6e15550c3c4d72b51e0311a5e77bcd46ecbf14398921c74dab085d1` |
| `xpcom/threads/nsThread.h` | PRESENT | 13,612 | `10c43d1f0d46736a51a02b231dab09ad08c458c5c5567195d6f72cd0bd0d74b1` |
| `xpcom/threads/nsThreadUtils.h` | PRESENT | 65,241 | `7de675304b3675ce70ec18dc83825a3220d02269e25ea392e1cb7660ac97bff2` |
| `mfbt/Atomics.h` | PRESENT | 21,450 | `1098f2e8de3b5a0cebace7e7882973e2334281366e955c0b3e2b16b47df87bce` |
| `gfx/thebes/gfxPlatform.cpp` | PRESENT | 151,592 | `5a3b8261e2ee1d084d84902e866d3e94cb67ed2ba38efe40e667ba497370ffdd` |
| `gfx/thebes/gfxPlatform.h` | PRESENT | 35,130 | `d9ddf35daf7123adfef9415e8472b94ff9d036d6d460773f267e4c74490dc542` |
| `tools/profiler/public/ProfilerLabels.h` | PRESENT | 15,361 | `e893692e1a979bb4b44e4fd0f10a124c19136725519653f58e8a6b250ee24aa9` |
| `tools/profiler/public/ProfilerMarkerTypes.h` | PRESENT | 1,758 | `da6e170c2312812791f4e50bdc42b4a45b1f7219265ac24c11ad6b6885b26fb2` |

Cross-directory include evidence: `dom/ipc/ContentParent.cpp` line 32 already does `#include "gfxPlatformFontList.h"`. A new `gfx/thebes/FontInitDiagnostics.h` included from `dom/ipc` will likewise need to be reachable through the gfx/thebes export/include path, which normally means a build-file entry (see below).

### 4.3 Files that do NOT exist in the corpus but are required to build

The following were explicitly checked and are absent:

| Missing file | Why it matters |
|---|---|
| `gfx/thebes/moz.build` | Build-file edits for the new header/source; exports and unified sources. |
| `dom/ipc/moz.build` | Build-file edits if any new dom/ipc source is added. |
| `ipc/glue/moz.build` | Build-file context for IPC changes. |
| `ipc/ipdl/moz.build` | Build-file context for IPDL generation. |
| `mach` | Mozilla build entry point. |
| `moz.configure` | Top-level configure system. |
| `build/moz.configure/init.configure` | Configure initialization. |
| `config/milestone.txt` | Version/milestone data. |
| `browser/config/version.txt` | Firefox version data. |
| `js/src/configure.py` | SpiderMonkey configure entry. |
| `python/mozbuild/mozbuild/mach_commands.py` | `mach build` implementation. |

Generated IPDL outputs are also absent (they are produced during a real build from `PContent.ipdl`):

```text
ABSENT  dom/ipc/PContentParent.h
ABSENT  dom/ipc/PContentParent.cpp
ABSENT  dom/ipc/PContentChild.h
ABSENT  dom/ipc/PContentChild.cpp
ABSENT  ipc/glue/MessageLink.cpp
```

`ipc/glue/MessageLink.h` is present; `MessageLink.cpp` is not. The required patch list only names `MessageChannel.cpp/.h`, so this is a supporting-file gap rather than a direct patch-file gap.

### 4.4 Minimum source requirement

- **To author/apply the patch text:** the 10 present files above plus the new `FontInitDiagnostics.h` are sufficient for a textual patch. All 10 existing files are present in the corpus with the SHA-256 values recorded above.
- **To compile/link a diagnostic `xul.dll`:** a complete Firefox source checkout at the exact intended REV is required, because the patched files include many other Gecko headers and because `mach`/moz.build/IPDL generation are part of the build. The archived 53-file corpus is not a buildable tree.

## 5. Final verdict

**PARTIAL (patch-only).** Patch work against the archived exact-REV corpus is feasible. Building a diagnostic Firefox 162 `xul.dll` on this host is **NOT FEASIBLE as configured**: no full source checkout, no MozillaBuild, no MSVC/clang-cl, no Windows SDK, no cbindgen, no NASM, and no existing objdir. Disk capacity is the only major prerequisite that is already adequate.
