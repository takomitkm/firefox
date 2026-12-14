# Extract Firefox IPCMarker events + kernel events for target PIDs from ETL via Get-WinEvent.
param(
    [Parameter(Mandatory=$true)][string]$Etl,
    [Parameter(Mandatory=$true)][string]$OutDir,
    [Parameter(Mandatory=$true)][int[]]$Pids,
    [string]$StartUtc,
    [string]$EndUtc
)
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$pidSet = @{}
foreach ($p in $Pids) { $pidSet[$p] = $true }

# 1) Firefox provider events for our PIDs
$ff = @()
$e = [System.Diagnostics.Eventing.Reader.EventLogReader]::new($Etl)
$null = $e.Seek(0)
$ffOut = Join-Path $OutDir 'firefox_events.csv'
$w = [System.IO.StreamWriter]::new($ffOut, $false)
$w.WriteLine("SystemTime,ProcessId,ThreadId,Task,StartTime,EndTime,Phase,CategoryPair,MarkerName,flow")
$ffCount = 0
while (($rec = $e.ReadEvent()) -ne $null) {
    if ($rec.ProviderName -ne 'Mozilla.FirefoxTraceLogger') { continue }
    if (-not $pidSet.ContainsKey([int]$rec.ProcessId)) { continue }
    $props = @{}
    $task = ''
    try {
        foreach ($prop in $rec.Properties) {
            $n = $prop.Name; $v = $prop.Value
            if ($n) { $props[$n] = $v }
        }
    } catch {}
    $task = if ($props.ContainsKey('Task')) { $props['Task'] } else { '' }
    $mn  = if ($props.ContainsKey('MarkerName')) { $props['MarkerName'] } else { '' }
    $st  = if ($props.ContainsKey('StartTime')) { $props['StartTime'] } else { '' }
    $en  = if ($props.ContainsKey('EndTime')) { $props['EndTime'] } else { '' }
    $ph  = if ($props.ContainsKey('Phase')) { $props['Phase'] } else { '' }
    $cp  = if ($props.ContainsKey('CategoryPair')) { ($props['CategoryPair'] -as [string]).Trim() } else { '' }
    $fl  = if ($props.ContainsKey('flow')) { $props['flow'] } else { '' }
    if ($mn) { $task = $mn }
    $w.WriteLine("{0},{1},{2},{3},{4},{5},{6},{7},{8},{9}" -f `
        $rec.TimeCreated.ToUniversalTime().ToString('o'), $rec.ProcessId, $rec.ThreadId, `
        $task, $st, $en, $ph, $cp, $mn, $fl)
    $ffCount++
}
$w.Close(); $e.Dispose()
Write-Output "firefox_events=$ffCount -> $ffOut"
