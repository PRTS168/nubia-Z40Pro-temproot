param(
    [int]$MaxTries = 1,
    [string]$Serial = '',
    [string]$Adb = 'adb',
    [string]$PayloadDir = ''
)
# PC-side one-click temporary root for nubia NX701J (kernel 5.10.226).
# Uses the shell flow (uid 2000, no seccomp), so only W1 + W2 routes are needed.
# Default is ONE exploit attempt per invocation: a missed route can panic the
# kernel asynchronously; automatically re-running the exploit after a reboot was
# observed to leave the device black/hung. Rerun manually after it settles.
$ErrorActionPreference = 'Continue'
$script:Adb = $Adb
$script:Serial = $Serial
if (-not (Test-Path -LiteralPath $script:Adb)) {
    $cmd = Get-Command adb -ErrorAction SilentlyContinue
    if ($cmd) { $script:Adb = $cmd.Source }
    else { Write-Host "[x] adb not found: $Adb" -ForegroundColor Red; exit 1 }
}

$root = Split-Path -Parent $PSScriptRoot
if ($PayloadDir) { $payloadDir = $PayloadDir } else { $payloadDir = Join-Path $root 'prebuilt\payload_5.10.226' }
$logDir = Join-Path $root 'logs'
if (-not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Path $logDir | Out-Null }
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$logFile = Join-Path $logDir ("pc_root_{0}.log" -f $stamp)
$globalStart = Get-Date

$expected = @{
    'lspriv_test'      = 'bcef5ced145698cbd660f7e4b13bb36a'
    'libhookfd.so'     = '5fa8fcbc4d8551cd3d5ce4d5b9ed0fa9'
    'profile.bin'      = 'c87f6e1581a59eab74a771679657e6f7'
    'ksud'             = 'c0f17874c22721d9c317fc0f256a5ac0'
    'rootd4'           = '846a5375533e8396982063ba07522c12'
    'su2'              = 'e987b4bb5c5920515285b72166618dbe'
    'suinject.sh'      = '6809c00073eb7f1d605c26aa4cfbc5df'
    'watchdog.sh'      = '2686fd7caa8c292a69d460dd037a14e6'
    'restart_rootd.sh' = '3cd908c7f848a72dab6ee8d9d326977b'
    'modules.sh'       = '0370891dc4b43b612d7056f9e51c4f8f'
}
$payloadNames = @('lspriv_test','libhookfd.so','profile.bin','ksud','rootd4','su2','suinject.sh','watchdog.sh','restart_rootd.sh','modules.sh')
$expectedRelease = '5.10.226-android12-9-00047-g4968e29b7f92-ab12786767'

function Log([string]$msg, [string]$color = 'Gray') {
    Write-Host $msg -ForegroundColor $color
    try {
        Add-Content -LiteralPath $logFile -Value ("[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss.fff'), $msg) -Encoding UTF8
    } catch { }
}

function Get-OnlineSerials {
    $lines = & $script:Adb devices 2>$null
    $res = @()
    foreach ($l in $lines) {
        if ($l -match '^(\S+)\s+device(\s|$)') { $res += $Matches[1] }
    }
    return $res
}

function Select-Device([int]$waitSec = 0) {
    $deadline = (Get-Date).AddSeconds($waitSec)
    while ($true) {
        $ser = @(Get-OnlineSerials)
        if ($script:Serial) {
            if ($ser -contains $script:Serial) { return $true }
        } else {
            if ($ser.Count -eq 1) { $script:Serial = $ser[0]; return $true }
            if ($ser.Count -gt 1) {
                Log ("[x] multiple devices online: " + ($ser -join ', ') + " ; pass -Serial <id>") 'Red'
                return $false
            }
        }
        if ((Get-Date) -ge $deadline) { return $false }
        Start-Sleep -Milliseconds 500
        & $script:Adb start-server 2>$null | Out-Null
    }
}

function Sh([string]$cmd) {
    $out = & $script:Adb -s $script:Serial shell $cmd 2>&1
    return (($out | Out-String).Trim())
}

function Test-Root {
    $u = Sh "su -c 'id -u' 2>/dev/null"
    $u = ($u -replace '\s+', ' ').Trim()
    return ($u -eq '0')
}

function Save-DeviceLogs([string]$tag) {
    $files = @('pc_run.log','root_evidence.txt','.lsprivilege_ksu.log','suinject.log','watchdog.log','modules.log')
    $okAny = $false
    foreach ($f in $files) {
        $c = Sh ("cat /data/local/tmp/$f 2>/dev/null")
        if (-not $c) { continue }
        if ($c -match '^(adb\.exe:|error:|/system/bin/sh:)') { continue }
        $safe = $f.TrimStart('.')
        $out = Join-Path $logDir ("{0}_{1}_{2}" -f $tag, $stamp, $safe)
        Set-Content -LiteralPath $out -Value $c -Encoding UTF8
        if ($f -eq 'pc_run.log') { $okAny = $true }
    }
    return $okAny
}

function Push-Payloads {
    foreach ($n in $payloadNames) {
        $p = Join-Path $payloadDir $n
        if (-not (Test-Path -LiteralPath $p)) { Log "[x] missing local payload: $n" 'Red'; return $false }
        $h = (Get-FileHash -LiteralPath $p -Algorithm MD5).Hash.ToLower()
        if ($h -ne $expected[$n]) { Log "[x] local payload hash mismatch: $n ($h)" 'Red'; return $false }
    }
    $remote = Sh ("cd /data/local/tmp; md5sum " + ($payloadNames -join ' ') + " 2>/dev/null")
    $remoteMap = @{}
    foreach ($line in ($remote -split "`n")) {
        if ($line -match '^([0-9a-fA-F]{32})\s+\*?(\S+)') { $remoteMap[$Matches[2]] = $Matches[1].ToLower() }
    }
    $need = @()
    foreach ($n in $payloadNames) {
        if ($remoteMap[$n] -ne $expected[$n]) { $need += $n }
    }
    if ($need.Count -eq 0) {
        Log "[+] payload already up to date (md5 verified)" 'DarkGray'
    } else {
        Log ("[*] pushing {0} payload(s): {1}" -f $need.Count, ($need -join ', ')) 'Cyan'
        foreach ($n in $need) {
            $local = Join-Path $payloadDir $n
            $ok = $false
            for ($k = 0; $k -lt 2; $k++) {
                & $script:Adb -s $script:Serial push $local "/data/local/tmp/$n" 2>&1 | Out-Null
                $rm = (Sh "md5sum /data/local/tmp/$n 2>/dev/null")
                if ($rm -match $expected[$n]) { $ok = $true; break }
                Start-Sleep -Milliseconds 200
            }
            if (-not $ok) { Log "[x] push/md5 failed: $n" 'Red'; return $false }
        }
        Log "[+] all payloads pushed and md5 verified" 'Green'
    }
    $chmod = Sh "cd /data/local/tmp; chmod 755 lspriv_test ksud rootd4 su2 suinject.sh watchdog.sh restart_rootd.sh modules.sh 2>/dev/null; chmod 644 profile.bin libhookfd.so; sync"
    return $true
}

function Get-UptimeSec {
    $txt = Sh 'cut -d. -f1 /proc/uptime 2>/dev/null'
    $u = 0
    [void][int]::TryParse(($txt -replace '\D', ''), [ref]$u)
    return $u
}

function Wait-ForWarm([int]$minUptime = 60, [int]$maxWaitSec = 100) {
    $deadline = (Get-Date).AddSeconds($maxWaitSec)
    while ((Get-Date) -lt $deadline) {
        if (Select-Device 0) {
            $u = Get-UptimeSec
            if ($u -ge $minUptime) { return $true }
        }
        Start-Sleep -Milliseconds 1000
    }
    return $false
}

function Wait-Attempt {
    $t0 = Get-Date
    $sawProcess = $false
    $poll = 'echo U=$(cut -d. -f1 /proc/uptime 2>/dev/null); echo P=$(pgrep -x rootd4 2>/dev/null | head -1); echo L=$(pgrep -x lspriv_test 2>/dev/null | head -1); echo S=$(getenforce 2>/dev/null); echo R=$(tail -n 1 /data/local/tmp/root_evidence.txt 2>/dev/null)'
    while (((Get-Date) - $t0).TotalSeconds -lt 55) {
        if (-not (Select-Device 0)) { return 'dropped' }
        $st = Sh $poll
        $vals = @{ U = ''; P = ''; L = ''; S = ''; R = '' }
        foreach ($line in ($st -split "`n")) {
            $line = $line.Trim()
            if ($line -match '^([A-Z])=(.*)$') { $vals[$Matches[1]] = $Matches[2].Trim() }
        }
        if ($vals['L']) { $sawProcess = $true }
        if (($vals['R'] -match 'RESULT=OK') -or ($vals['P'] -and ($vals['S'] -match 'Permissive'))) {
            if (Test-Root) { return 'ok' }
        }
        if ($sawProcess -and (-not $vals['L']) -and (-not $vals['P'])) {
            Start-Sleep -Milliseconds 600
            if (Test-Root) { return 'ok' }
            return 'failed'
        }
        Start-Sleep -Milliseconds 500
    }
    return 'timeout'
}

function Wait-BootComplete([int]$maxWaitSec = 90) {
    $deadline = (Get-Date).AddSeconds($maxWaitSec)
    while ((Get-Date) -lt $deadline) {
        if (Select-Device 0) {
            $b = (Sh 'getprop sys.boot_completed' 3).Trim()
            if ($b -eq '1') { return $true }
        }
        Start-Sleep -Milliseconds 1500
    }
    return $false
}

Log "=== PC one-click temporary root (NX701J / 5.10.226) ===" 'Cyan'
if (-not (Select-Device 45)) { Log "[x] no authorized device online after 45s. Check USB debugging/adb authorization; if the phone is black, hold Power 10-15s to force reboot." 'Red'; exit 1 }
if (-not (Wait-BootComplete 90)) { Log "[x] device is visible to adb but sys.boot_completed!=1 within 90s; wait for Android to finish booting or force reboot if stuck." 'Red'; exit 1 }
Log ("[*] device: {0}" -f $script:Serial) 'Cyan'

# Fast path: root already active, no payload work and no exploit.
if (Test-Root) {
    $enf = Sh 'getenforce'
    $rootd = Sh 'pgrep -x rootd4 | head -1'
    $sec = [int]((Get-Date) - $globalStart).TotalSeconds
    Log ("[+] root already active (su -c 'id -u' = 0), getenforce={0}, rootd4_pid={1}, elapsed={2}s" -f $enf, $rootd, $sec) 'Green'
    exit 0
}

$release = Sh 'uname -r'
if ($release -ne $expectedRelease) { Log ("[x] kernel release mismatch: device={0} expected={1}" -f $release, $expectedRelease) 'Red'; exit 1 }
$battTxt = Sh 'cat /sys/class/power_supply/battery/capacity 2>/dev/null'
$batt = 0
[void][int]::TryParse(($battTxt -replace '\D', ''), [ref]$batt)
$memTxt = Sh "cat /proc/meminfo 2>/dev/null | grep MemAvailable"
if ($batt -gt 0 -and $batt -lt 25) { Log ("[x] battery too low: {0}%" -f $batt) 'Red'; exit 1 }
Log ("[*] kernel ok, battery={0}%, {1}" -f $batt, $memTxt) 'DarkGray'
$upTxt = Sh 'cut -d. -f1 /proc/uptime'
Log ("[*] uptime={0}s; only a short uptime>=60s safety gate (avoids early-boot heap/scheduler noise)" -f $upTxt) 'DarkGray'

if (-not (Push-Payloads)) { Log "[x] payload preparation failed" 'Red'; exit 1 }

$launchCmd = 'cd /data/local/tmp; ( HOME=/data/local/tmp LD_PRELOAD=/data/local/tmp/libhookfd.so exec ./lspriv_test --load-prebuilt-profile ./profile.bin > /data/local/tmp/pc_run.log 2>&1 < /dev/null ) >/dev/null 2>&1 < /dev/null & echo launched=$!'
$final = $false
$try = 0
while ($try -lt $MaxTries) {
    if (-not (Select-Device 90)) { Log "[x] device offline before attempt; giving up" 'Red'; break }
    $uNow = Get-UptimeSec
    if ($uNow -lt 60) {
        Log ("[*] boot window: uptime={0}s, waiting until 60s before launching exploit" -f $uNow) 'DarkGray'
    }
    if (-not (Wait-ForWarm 60 100)) { Log "[x] device did not become ready (uptime>=60s) within 100s" 'Red'; break }
    if (-not (Select-Device 5)) { continue }
    $try++
    Log ("[*] attempt {0}/{1}" -f $try, $MaxTries) 'Yellow'
    $clean = Sh 'pkill -9 -x lspriv_test 2>/dev/null; rm -f /data/local/tmp/pc_run.log /data/local/tmp/root_evidence.txt; sleep 0.2; echo cleaned'
    Log ("    {0}" -f $clean) 'DarkGray'
    $launchOut = Sh $launchCmd
    Log ("    launch: {0}" -f ($launchOut -replace '\s+', ' ')) 'DarkGray'
    if ($launchOut -notmatch 'launched=') { Log "[!] launch command did not report a pid" 'Yellow' }
    $res = Wait-Attempt
    if ($res -eq 'ok') {
        if (Save-DeviceLogs ("try{0}_ok" -f $try)) { Log ("[+] attempt {0} logs saved" -f $try) 'DarkGray' }
        $cl = Sh 'pkill -9 -x lspriv_test 2>/dev/null; echo stale_lspriv_cleaned'
        Log ("    cleanup: {0}" -f $cl) 'DarkGray'
        $final = $true
        break
    }
    if ($res -eq 'dropped') {
        Log "[!] adb dropped during exploit (kernel panic/reboot likely). Waiting for device..." 'Yellow'
        if (-not (Select-Device 100)) { Log "[x] device did not come back within 100s" 'Red'; break }
        Log "[+] device is back online after reboot" 'Green'
        Start-Sleep -Milliseconds 500
        if (Save-DeviceLogs ("try{0}_dropped" -f $try)) { Log ("[+] attempt {0} logs saved" -f $try) 'DarkGray' }
        if ($MaxTries -le 1) { Log "[!] single-attempt policy: stopping after reboot; rerun manually once boot settles" 'Yellow'; break }
    } else {
        if ($res -eq 'timeout') { Log "[!] attempt timed out after 55s" 'Yellow' }
        else { Log "[!] attempt exited without root (single write missed; fresh-process retry next)" 'Yellow' }
        # A missed route can panic the kernel a few seconds after the process exits.
        # Watch briefly so the next attempt is not launched on a dying kernel.
        $wentDown = $false
        for ($w = 0; $w -lt 8; $w++) {
            Start-Sleep -Milliseconds 500
            if (-not (Select-Device 0)) { $wentDown = $true; break }
        }
        if ($wentDown) {
            Log "[!] device rebooted after missed route; waiting for it to come back..." 'Yellow'
            if (-not (Select-Device 100)) { Log "[x] device did not come back within 100s" 'Red'; break }
            Log "[+] device is back online after reboot" 'Green'
            Start-Sleep -Milliseconds 500
            # Default is one attempt per invocation. Do NOT re-exploit same run after a
            # panic/reboot: repeated failed routes were what left the device black/hung.
            if ($MaxTries -le 1) { Log "[!] single-attempt policy: stopping after reboot; rerun manually once boot settles" 'Yellow' }
        }
        if (Save-DeviceLogs ("try{0}_{1}" -f $try, $res)) {
            Log ("[+] attempt {0} logs saved" -f $try) 'DarkGray'
        } elseif (-not $wentDown) {
            Log "[!] local log capture failed (device may have dropped while reading)" 'DarkGray'
        }
        if (-not $wentDown) { Start-Sleep -Milliseconds 300 }
    }
}

if (-not $final) {
    Log ("[x] root not obtained after {0} attempt(s). Local logs: {1}" -f $try, $logDir) 'Red'
    Log "[!] If the device is offline/black now: hold Power 10-15s to force reboot, wait ~1 min after boot, then run this tool once." 'Yellow'
    exit 1
}

$uid = Sh "su -c 'id -u' 2>/dev/null"
$enf = Sh 'getenforce'
$rootd = Sh 'pgrep -x rootd4 | head -1'
$wd = Sh 'pgrep -f watchdog.sh | head -1'
$suSum = Sh 'md5sum /system/bin/su 2>/dev/null'
$elapsed = ((Get-Date) - $globalStart).TotalSeconds
if ($uid.Trim() -ne '0') {
    Log ("[x] post-check failed: su id -u = [{0}]" -f $uid) 'Red'
    exit 1
}
Log ("[+] ROOT READY: su id -u=0, getenforce={0}, rootd4_pid={1}, watchdog_pid={2}, elapsed={3:0.0}s" -f $enf, $rootd, $wd, $elapsed) 'Green'
Log ("    /system/bin/su md5: {0}" -f $suSum) 'DarkGray'
exit 0