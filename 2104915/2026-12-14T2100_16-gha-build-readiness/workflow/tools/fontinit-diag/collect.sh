#!/usr/bin/env bash
# collect.sh — stage build outputs into ./collected for artifact upload.
# Robust to missing optional files (symbols) and to objdir layout differences.
set -uo pipefail
SRC="$PWD"
OUT="${SRC}/collected"
mkdir -p "$OUT/symbols"

# 1) locate objdir + xul.dll
XUL=""
OBJDIR=""
if command -v ./mach >/dev/null 2>&1; then
  OBJDIR=$(./mach environment --format=json 2>/dev/null \
    | python3 -c 'import sys,json;print(json.load(sys.stdin).get("build",{}).get("topobjdir",""))' 2>/dev/null || true)
fi
[ -z "$OBJDIR" ] && for b in obj-x86_64-pc-mingw32 _build; do
  [ -d "$SRC/$b" ] && OBJDIR="$b" && break
done
if [ -n "$OBJDIR" ]; then
  for c in "$SRC/$OBJDIR/toolkit/library/xul.dll" "$SRC/$OBJDIR/xul.dll"; do
    [ -f "$c" ] && XUL="$c" && break
  done
fi
echo "OBJDIR=$OBJDIR  XUL=$XUL"
[ -n "$XUL" ] && cp "$XUL" "$OUT/xul.dll" || echo "WARN: xul.dll not found"

# 2) build log
[ -n "${RUNNER_TEMP:-}" ] && [ -f "$RUNNER_TEMP/mach-build.log" ] \
  && cp "$RUNNER_TEMP/mach-build.log" "$OUT/mach-build.log" || echo "no mach-build.log in RUNNER_TEMP"

# 3) mozconfig
[ -f "$SRC/.mozconfig" ] && cp "$SRC/.mozconfig" "$OUT/mozconfig" || echo "no .mozconfig"

# 4) smoke log
if [ -n "${RUNNER_TEMP:-}" ] && [ -f "$RUNNER_TEMP/smoke-test.log" ]; then
  cp "$RUNNER_TEMP/smoke-test.log" "$OUT/smoke-test.log"
fi
[ -f "$OUT/marker-presence.txt" ] || cp "$SRC/artifacts-ci/marker-presence.txt" "$OUT/marker-presence.txt" 2>/dev/null || true
[ -f "$OUT/pe-info.txt" ] || cp "$SRC/artifacts-ci/pe-info.txt" "$OUT/pe-info.txt" 2>/dev/null || true

# 5) debug symbols (pdb) if any were produced
find "$SRC/$OBJDIR" -maxdepth 4 -name 'xul.pdb' -exec cp {} "$OUT/symbols/" \; 2>/dev/null || true
# Breakpad/Tecken id can be extracted from xul.pdb's RSDS stream by the symbol
# tooling; recorded here as a pointer, not fabricated by this script.
[ -f "$OUT/symbols/xul.pdb" ] && echo "xul.pdb captured; breakpad id extractable from its RSDS stream" > "$OUT/symbols/README-symbols.txt" || true

# 6) full diagnostic package (best-effort: zip dist/bin if present)
if [ -n "$OBJDIR" ] && [ -d "$SRC/$OBJDIR/dist/bin" ]; then
  if command -v zip >/dev/null 2>&1; then
    (cd "$SRC/$OBJDIR" && zip -r -q "$OUT/firefox-diagnostic-package.zip" dist/bin) || \
      (cd "$SRC/$OBJDIR/dist" && powershell.exe -NoProfile -Command \
        "Compress-Archive -Path bin -DestinationPath '$OUT/firefox-diagnostic-package.zip' -Force")
  else
    powershell.exe -NoProfile -Command \
      "Compress-Archive -Path '$SRC/$OBJDIR/dist/bin' -DestinationPath '$OUT/firefox-diagnostic-package.zip' -Force" || true
  fi
fi

# 7) build manifest: revision + patch sha256 + blob ids
cp "$SRC/DIAGNOSTIC-PATCH-METADATA.json" "$OUT/build-manifest.json" 2>/dev/null || true
{
  echo "git HEAD: $(git -C "$SRC" rev-parse HEAD 2>/dev/null)"
  echo "DIAG_BASE_COMMIT=${DIAG_BASE_COMMIT:-unset}"
  echo "DIAG_HG_CHANGESET=${DIAG_HG_CHANGESET:-unset}"
} >> "$OUT/build-manifest.json" 2>/dev/null || true

# 8) environment info
{
  echo "date: $(date -u +%FT%TZ)"
  echo "os: $RUNNER_OS / arch $RUNNER_ARCH"
  powershell.exe -NoProfile -Command "Get-CimInstance Win32_OperatingSystem | Select Caption,Version,BuildNumber | Format-List"
} > "$OUT/build-env.txt" 2>/dev/null || true

echo "collected:"; ls -la "$OUT"
