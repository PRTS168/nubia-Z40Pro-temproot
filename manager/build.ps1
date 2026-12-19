param(
    [string]$Jdk = $env:JAVA_HOME,
    [string]$BuildTools = $env:ANDROID_BUILD_TOOLS,
    [string]$AndroidJar = $env:ANDROID_JAR,
    [string]$Python = 'python',
    [string]$PayloadDir = '',
    [string]$Keystore = '',
    [string]$KsPass = 'android',
    [string]$Ver = '1.0'
)
# Build temproot-manager APK.
# Requires JDK 17, Android build-tools 34.0.0, android-34 android.jar, Python 3,
# and a payload dir containing lspriv_test / libhookfd.so / profile.bin.
$ErrorActionPreference = 'Stop'
$m = $PSScriptRoot
if (-not $Jdk) { throw 'JDK not found: set JAVA_HOME or pass -Jdk <jdk dir>' }
$jdkBin = if (Test-Path -LiteralPath (Join-Path $Jdk 'javac.exe')) { $Jdk } else { Join-Path $Jdk 'bin' }
if (-not $BuildTools) {
    if ($env:ANDROID_HOME) { $BuildTools = Join-Path $env:ANDROID_HOME 'build-tools\34.0.0' }
    else { throw 'build-tools not found: set ANDROID_HOME or pass -BuildTools <build-tools\34.0.0>' }
}
if (-not $AndroidJar) {
    if ($env:ANDROID_HOME) { $AndroidJar = Join-Path $env:ANDROID_HOME 'platforms\android-34\android.jar' }
    else { throw 'android.jar not found: set ANDROID_HOME or pass -AndroidJar <platforms\android-34\android.jar>' }
}
if (-not $PayloadDir) { $PayloadDir = Join-Path $m '..\prebuilt\payload_5.10.226' }
$PayloadDir = (Resolve-Path -LiteralPath $PayloadDir).Path
if (-not $Keystore) {
    if ($env:TEMPROOT_KEYSTORE) { $Keystore = $env:TEMPROOT_KEYSTORE }
    else { throw 'No keystore: pass -Keystore <file> (or set TEMPROOT_KEYSTORE). Generate one with: keytool -genkeypair -keystore my.keystore -alias key -keyalg RSA -keysize 2048 -validity 10000 -storepass android -keypass android' }
}
$env:JAVA_HOME = Split-Path -Parent $jdkBin
$bt = $BuildTools
$aj = $AndroidJar
$py = $Python
Remove-Item -Recurse -Force "$m\classes" -ErrorAction SilentlyContinue
Remove-Item -Force "$m\classes.jar", "$m\dexout\classes.dex", "$m\base.apk", "$m\withdex.apk", "$m\aligned.apk", "$m\temproot-manager-v$Ver.apk" -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force "$m\classes", "$m\dexout" | Out-Null
$sources = (Get-ChildItem "$m\src" -Recurse -Filter '*.java' | ForEach-Object { $_.FullName })
& "$jdkBin\javac.exe" -source 8 -target 8 -encoding UTF-8 -Xlint:-options -cp $aj -d "$m\classes" @sources
if ($LASTEXITCODE -ne 0) { Write-Host 'javac failed'; exit 1 }
& "$jdkBin\jar.exe" cf "$m\classes.jar" -C "$m\classes" .
& "$bt\d8.bat" --min-api 31 --lib $aj --output "$m\dexout" "$m\classes.jar"
if ($LASTEXITCODE -ne 0) { Write-Host 'd8 failed'; exit 1 }
& "$bt\aapt2.exe" link -o "$m\base.apk" --manifest "$m\AndroidManifest.xml" -I $aj
if ($LASTEXITCODE -ne 0) { Write-Host 'aapt2 failed'; exit 1 }
& $py "$m\mkapk.py" "$m\base.apk" "$m\dexout\classes.dex" "$m\withdex.apk" "$PayloadDir"
if ($LASTEXITCODE -ne 0) { Write-Host 'mkapk failed'; exit 1 }
& "$bt\zipalign.exe" -f 4 "$m\withdex.apk" "$m\aligned.apk"
if ($LASTEXITCODE -ne 0) { Write-Host 'zipalign failed'; exit 1 }
& "$bt\apksigner.bat" sign --ks "$Keystore" --ks-pass "pass:$KsPass" --out "$m\temproot-manager-v$Ver.apk" "$m\aligned.apk"
if ($LASTEXITCODE -ne 0) { Write-Host 'sign failed'; exit 1 }
& "$bt\apksigner.bat" verify --print-certs "$m\temproot-manager-v$Ver.apk" | Select-Object -First 2
Get-Item "$m\temproot-manager-v$Ver.apk" | ForEach-Object { "APK OK size=$($_.Length)" }