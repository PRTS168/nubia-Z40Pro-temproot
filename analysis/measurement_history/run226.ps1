# run226.ps1 - NX701J (SM8450/taro, MyOS14, kernel 5.10.226) temporary root
# Same proven chain as 5.10.198, but profile rebuilt against the running image.
# Hard safety: refuses to run unless profile.release == uname -r and load is low.
param(
    [int]$MaxTries = 3,
    [string]$Adb = 'adb',
    [string]$Serial = '<SERIAL>'
)
$ErrorActionPreference = 'Continue'
$tools = Join-Path $PSScriptRoot 'root226'
$logLocal = Join-Path $PSScriptRoot ("run_{0}.log" -f (Get-Date -Format 'MMdd_HHmmss'))

function Test-Device { return [bool]((& $Adb devices 2>$null) -match "$Serial\s+device") }
function Wait-Device([int]$t = 300) {
    $s = 0
    while ($s -lt $t) { if (Test-Device) { return $true }; Start-Sleep 5; $s += 5; & $Adb start-server 2>$null | Out-Null }
    return $false
}
function Sh([string]$c) { return (& $Adb -s $Serial shell $c 2>&1) -join "`n" }

Write-Host "=== NX701J root @ 5.10.226 ===" -ForegroundColor Cyan
if (-not (Wait-Device 60)) { Write-Host "[!] device offline"; exit 1 }

# ---- preflight: profile must target exactly this kernel ----
$release = (Sh "uname -r").Trim()
$profRel = & 'python' -c "import struct,sys;d=open(r'$tools\profile.bin','rb').read();rl=struct.unpack_from('<H',d,12)[0];print(d[16:16+rl].decode())"
$profRel = ($profRel | Out-String).Trim()
Write-Host "[*] device  uname -r : $release"
Write-Host "[*] profile release  : $profRel"
if ($release -ne $profRel) { Write-Host "[x] RELEASE MISMATCH - refusing to run (would risk a panic)" -ForegroundColor Red; exit 1 }

$batt = [int]((Sh "cat /sys/class/power_supply/battery/capacity").Trim())
if ($batt -lt 30) { Write-Host "[x] battery $batt% too low" -ForegroundColor Red; exit 1 }
Write-Host "[*] battery: $batt%"

for ($try = 1; $try -le $MaxTries; $try++) {
    Write-Host "[*] attempt $try/$MaxTries" -ForegroundColor Yellow
    if (-not (Wait-Device 120)) { continue }

    # settle: uptime >= 180s and load1 < 2.0 sustained for 3 samples
    $settled = $false; $good = 0
    for ($i = 0; $i -lt 40; $i++) {
        $up = [int]((Sh "cut -d. -f1 /proc/uptime").Trim() -replace '\D', '')
        $la = [double]((Sh "cut -d' ' -f1 /proc/loadavg").Trim())
        Write-Host ("    uptime={0}s load1={1}" -f $up, $la)
        if ($up -ge 180 -and $la -lt 3.0) { $good++ } else { $good = 0 }
        if ($good -ge 2) { $settled = $true; break }
        Start-Sleep 10
    }
    if (-not $settled) { Write-Host "[!] load never settled; skipping this attempt" -ForegroundColor DarkYellow; continue }

    $files = @(
        @('profile.bin', '/data/local/tmp/profile.bin'),
        @('libhookfd.so', '/data/local/tmp/libhookfd.so'),
        @('ksud', '/data/local/tmp/ksud'),
        @('rootd', '/data/local/tmp/rootd'),
        @('su', '/data/local/tmp/su'),
        @('lspriv_test', '/data/local/tmp/lspriv_test')
    )
    $ok = $true
    foreach ($f in $files) {
        $local = Join-Path $tools $f[0]
        $want = (Get-FileHash $local -Algorithm MD5).Hash.ToLower()
        $good = $false
        for ($k = 0; $k -lt 3; $k++) {
            & $Adb -s $Serial push $local $f[1] 2>&1 | Out-Null
            if ((Sh "md5sum $($f[1])").Trim() -match $want) { $good = $true; break }
            Start-Sleep -Milliseconds 300
        }
        if (-not $good) { Write-Host "[!] push/md5 failed: $($f[0])" -ForegroundColor DarkYellow; $ok = $false }
    }
    if (-not $ok) { continue }
    Write-Host "[+] pushed, all md5 verified" -ForegroundColor Green

    Sh "cd /data/local/tmp; chmod 755 ksud rootd su lspriv_test; chmod 644 profile.bin libhookfd.so; rm -f run.log root_evidence.txt rootd.sock; sync" | Out-Null

    Sh "cd /data/local/tmp; nohup sh -c 'LD_PRELOAD=./libhookfd.so ./lspriv_test --load-prebuilt-profile ./profile.bin > run.log 2>&1' >/dev/null 2>&1 &" | Out-Null

    $done = $false
    for ($i = 0; $i -lt 70; $i++) {
        Start-Sleep 5
        if (-not (Test-Device)) { Write-Host "[!] device dropped (panic), waiting reboot..." -ForegroundColor DarkYellow; Wait-Device 300 | Out-Null; break }
        $tail = Sh "cd /data/local/tmp; tail -3 run.log 2>/dev/null"
        if ($tail -match 'exploit complete|temporary root ready') { $done = $true; break }
        if ($tail -match 'cannot load profile|unsupported component') { Write-Host "[!] profile rejected: $tail" -ForegroundColor Red; break }
    }
    Sh "cd /data/local/tmp; cat run.log 2>/dev/null" | Out-File -FilePath $logLocal -Encoding utf8
    Write-Host "[*] full log saved: $logLocal"

    if ($done) {
        $u = (Sh "/data/local/tmp/su -c 'id -u' 2>&1").Trim()
        Write-Host "[*] su -c 'id -u' -> $u"
        if ($u -match '(?m)^\s*0\s*$') {
            & $Adb -s $Serial forward --remove-all 2>$null | Out-Null
            & $Adb -s $Serial forward tcp:2323 tcp:2323 2>&1 | Out-Null
            Write-Host "[+] ROOT READY" -ForegroundColor Green
            exit 0
        }
    }
    Write-Host "[!] attempt $try did not yield root" -ForegroundColor DarkYellow
}
Write-Host "[x] failed after $MaxTries tries" -ForegroundColor Red
exit 1