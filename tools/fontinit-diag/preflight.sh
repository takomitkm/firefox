#!/usr/bin/env bash
# preflight.sh — runner sanity gates for the diagnostic build. Subcommands:
#   sysinfo            : assert Windows x64 + RAM >= 8 GB
#   disk <min_gb>      : assert workspace volume has >= min_gb free, else FAIL
#   image              : record Windows build + runner version to the log
#   toolchain          : assert MozillaBuild + VS2022 C++ tools + git + python
# All failures are loud (exit 1) with a clear ::error:: message. Never installs
# anything and never falls back to a hosted standard runner.
set -euo pipefail

cmd="${1:-}"
case "$cmd" in
  sysinfo)
    echo "uname: $(uname -a)"
    echo "PROCESSOR_ARCHITECTURE=${PROCESSOR_ARCHITECTURE:-unset}"
    if [ "${PROCESSOR_ARCHITECTURE:-}" != "AMD64" ]; then
      echo "::error::Not a Windows x64 runner (PROCESSOR_ARCHITECTURE=${PROCESSOR_ARCHITECTURE:-unset})."
      exit 1
    fi
    RAM_GB=$(powershell.exe -NoProfile -Command \
      "[math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB,0)" | tr -d ' \r')
    echo "RAM_GB=$RAM_GB"
    if [ "${RAM_GB:-0}" -lt 8 ]; then
      echo "::error::Runner has ${RAM_GB} GB RAM; minimum 8 GB (16 GB recommended)."
      exit 1
    fi
    echo "OK: Windows x64, ${RAM_GB} GB RAM"
    ;;
  disk)
    MIN="${2:-60}"
    echo "Drive layout:"
    powershell.exe -NoProfile -Command \
      "Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | Select-Object DeviceID,Size,FreeSpace | Format-Table -AutoSize"
    # Workspace volume is where the build + objdir land.
    WS_FREE_KB=$(df -Pk . 2>/dev/null | awk 'NR==2 {print $4}')
    WS_FREE_GB=$(( ${WS_FREE_KB:-0} / 1024 / 1024 ))
    echo "Workspace volume free: ~${WS_FREE_GB} GB (need >= ${MIN} GB)"
    if [ "$WS_FREE_GB" -lt "$MIN" ]; then
      echo "::error::Workspace volume has only ${WS_FREE_GB} GB free; a full Firefox build needs >= ${MIN} GB (official docs: >= 40 GB minimum). Standard GitHub runners (~14 GB SSD) are NOT acceptable. Use a Larger Runner or a self-hosted runner with an adequate volume."
      exit 1
    fi
    echo "OK: ${WS_FREE_GB} GB free >= ${MIN} GB"
    ;;
  image)
    powershell.exe -NoProfile -Command \
      "Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,BuildNumber,OSArchitecture | Format-List"
    if [ -f "${RUNNER_TOOL_CACHE:-/nonexistent}/../.version" ]; then
      echo "runner version: $(cat "${RUNNER_TOOL_CACHE}/../.version" 2>/dev/null || true)"
    fi
    echo "RUNNER_OS=${RUNNER_OS:-unset} RUNNER_ARCH=${RUNNER_ARCH:-unset}"
    true
    ;;
  toolchain)
    fail=0
    MB=""
    if [ -n "${MOZILLABUILD:-}" ] && [ -d "${MOZILLABUILD}" ]; then MB="${MOZILLABUILD}";
    elif [ -d /c/mozilla-build ]; then MB="/c/mozilla-build"; fi
    if [ -z "$MB" ]; then
      echo "::error::MozillaBuild not found (\$MOZILLABUILD and C:/mozilla-build both missing). This workflow does not install toolchains; the self-hosted runner must provide MozillaBuild. Aborting."
      fail=1
    else
      echo "MozillaBuild: $MB"
    fi
    VSWHERE="/c/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe"
    if [ ! -x "$VSWHERE" ]; then
      echo "::error::vswhere.exe not found. A native Tier-1 Windows build needs VS2022 with 'Desktop development with C++'. Aborting (NOT substituting a MinGW build)."
      fail=1
    elif ! "$VSWHERE" -latest -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath | grep -q .; then
      echo "::error::No Visual Studio install with the VC++ x64 tools component."
      fail=1
    else
      echo "VS: $("$VSWHERE" -latest -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath | head -1)"
    fi
    git --version || fail=1
    if ! command -v python >/dev/null 2>&1 && ! command -v python3 >/dev/null 2>&1; then
      echo "::error::python not on PATH"; fail=1
    fi
    if [ "$fail" -ne 0 ]; then exit 1; fi
    echo "mozilla_build=$MB" >> "${GITHUB_OUTPUT:-/dev/null}"
    echo "OK: toolchain prerequisites present (MozillaBuild=$MB)"
    ;;
  *)
    echo "usage: preflight.sh {sysinfo|disk <min_gb>|image|toolchain}" >&2
    exit 2
    ;;
esac
