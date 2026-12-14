#!/usr/bin/env bash
# prepare_build.sh — diagnostic branch build prep for CI runner (Bug 2104915).
# The checked-out diagnostic branch is the single source of truth: it already
# contains the patched C++ sources (base commit 935724ec422 + fontinit patch),
# tools/fontinit-diag/*, and DIAGNOSTIC-PATCH-METADATA.json. Nothing is applied
# here; we only write .mozconfig and (optionally) bootstrap.
#
# Subcommands:
#   write-mozconfig <SRC_DIR> : write <SRC_DIR>/.mozconfig (native win64, full
#                               build, profiling on; NOT artifact mode).
#   bootstrap <SRC_DIR>       : ./mach bootstrap (browser, non-interactive).
#
# This is a native Tier-1 Windows build. Firefox uses the autoconf host/target
# triplet x86_64-pc-mingw32 EVEN for MSVC/clang-cl builds; it does NOT mean a
# MinGW toolchain build, and we do not install or use one.
set -euo pipefail

cmd="${1:-}"
case "$cmd" in
  write-mozconfig)
    SRC="${2:?usage: write-mozconfig <SRC_DIR>}"
    cat > "${SRC}/.mozconfig" <<'MOZCFG'
# Diagnostic build for Bug 2104915 (LoadCmapsRunnable instrumentation).
# FULL native build: the diagnostic markers are C++ and must be compiled into
# xul.dll. Artifact builds are explicitly avoided (they would ship prebuilt
# binaries and silently omit our instrumentation).
mk_add_options AUTOCLOBBER=1
ac_add_options --enable-project=browser
# Windows x64 autoconf triplet (valid for MSVC/clang-cl; not a MinGW build).
ac_add_options --target=x86_64-pc-mingw32
ac_add_options --enable-profiling
ac_add_options --enable-optimize
ac_add_options --disable-debug
# Keep MOZBUILD_STATE_PATH on the large volume if provided by env.
MOZCFG
    echo "wrote ${SRC}/.mozconfig:"
    sed 's/^/    /' "${SRC}/.mozconfig"
    ;;
  bootstrap)
    SRC="${2:?usage: bootstrap <SRC_DIR>}"
    (cd "$SRC" && ./mach bootstrap --application-choice browser --no-interactive)
    ;;
  *)
    echo "usage: prepare_build.sh {write-mozconfig <dir>|bootstrap <dir>}" >&2
    exit 2
    ;;
esac
