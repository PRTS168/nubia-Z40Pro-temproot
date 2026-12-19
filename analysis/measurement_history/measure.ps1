# measure.ps1 - measure one-shot success rate: reboot -> single attempt -> record
param(
    [int]$Trials = 8,
    [string]$OutDir = '<WORKSPACE>\measure',
    [string]$Adb = 'adb',
    [string]$Serial = '<SERIAL>'
)
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

for ($t = 1; $t -le $Trials; $t++) {
    $ts = Get-Date -Format 'HH:mm:ss'
    & $Adb -s $Serial reboot 2>$null | Out-Null
    Start-Sleep 20
    $out = & '<WORKSPACE>\loop_run.ps1' -MaxTries 1 2>&1 | Out-String
    $ok = $out -match 'ROOT ACHIEVED'
    $out | Out-File (Join-Path $OutDir ("trial_{0}.log" -f $t)) -Encoding utf8
    Add-Content (Join-Path $OutDir 'summary.txt') ("{0}`t{1}`tOK={2}" -f $t, $ts, $ok)
    Write-Output ("trial {0}: ok={1} at {2}" -f $t, $ok, $ts)
}
Write-Output "MEASURE DONE"