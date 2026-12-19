# verify_run.ps1 - one shot: launch, wait for completion, then verify thoroughly.
param([string]$Adb = 'adb', [string]$Serial = '<SERIAL>')
$ErrorActionPreference = 'Continue'
$tools = '<ROOT226_WORK>'
$out = '<WORKSPACE>\verify.txt'
function Sh([string]$c) { return (& $Adb -s $Serial shell $c 2>&1) -join "`n" }
function Log([string]$s) { $s | Tee-Object -FilePath $out -Append }

"=== verify run $(Get-Date -Format 'HH:mm:ss') ===" | Out-File $out -Encoding utf8

foreach ($f in @('profile.bin', 'libhookfd.so', 'ksud', 'rootd', 'su', 'lspriv_test')) {
    & $Adb -s $Serial push "$tools\$f" "/data/local/tmp/$f" 2>&1 | Out-Null
    $want = (Get-FileHash "$tools\$f" -Algorithm MD5).Hash.ToLower()
    $got = (Sh "md5sum /data/local/tmp/$f").Trim()
    Log ("push {0,-14} {1}" -f $f, $(if ($got -match $want) { 'OK' } else { "BAD $got" }))
}
Sh "cd /data/local/tmp; chmod 755 ksud rootd su lspriv_test; chmod 644 profile.bin libhookfd.so; rm -f run.log root_evidence.txt rootd.sock; sync" | Out-Null
Log ("uptime=" + (Sh "cut -d. -f1 /proc/uptime").Trim() + " load=" + (Sh "cut -d' ' -f1 /proc/loadavg").Trim())

Sh "cd /data/local/tmp; nohup sh -c 'LD_PRELOAD=./libhookfd.so ./lspriv_test --load-prebuilt-profile ./profile.bin > run.log 2>&1' >/dev/null 2>&1 &" | Out-Null
Log "launched"

$done = $false
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep 3
    if (-not ((& $Adb devices 2>$null) -match "$Serial\s+device")) { Log "DEVICE DROPPED (panic) after $($i*3)s"; exit 2 }
    $t = Sh "cd /data/local/tmp; tail -1 run.log 2>/dev/null"
    if ($t -match 'exploit complete|temporary root ready') { $done = $true; Log "completed after $($i*3)s"; break }
}
Sh "cd /data/local/tmp; cat run.log" | Out-File '<WORKSPACE>\last_run.log' -Encoding utf8
if (-not $done) { Log "did not complete"; exit 3 }

Start-Sleep 8   # let ksud/rootd settle
Log "--- getenforce: " + (Sh "getenforce").Trim()
Log "--- root_evidence.txt:"
Log (Sh "cat /data/local/tmp/root_evidence.txt 2>&1")
Log "--- socket: " + (Sh "ls -l /data/local/tmp/rootd.sock 2>&1").Trim()
Log "--- rootd procs: " + (Sh "ps -A -o PID,USER,ARGS 2>/dev/null | grep -c rootd").Trim()
Log "--- su -c 'id -u':"
Log (Sh "/data/local/tmp/su -c 'id -u' 2>&1")
Log "--- su -c 'id':"
Log (Sh "/data/local/tmp/su -c 'id' 2>&1")
Log "--- su -c 'getenforce':"
Log (Sh "/data/local/tmp/su -c 'getenforce' 2>&1")
Log "--- done"