$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
$Python = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path $Python)) { throw 'Build venv missing. Prepare the developer build environment with Python 3.12 x64 first.' }
$Version = (Get-Content (Join-Path $Root 'VERSION.txt') -Raw).Trim()
if (-not $Version -match '^\d+\.\d+\.\d+$') { throw "Invalid VERSION.txt: $Version" }
$PythonInfo = & $Python -c 'import struct,sys; print(f"{sys.version_info.major}.{sys.version_info.minor};{struct.calcsize(chr(80))*8}")'
if ($LASTEXITCODE -ne 0 -or $PythonInfo -notmatch '^3\.12;64$') {
  throw "Build environment must be Python 3.12 x64; detected: $PythonInfo"
}
Write-Host "Building YouTube AI Studio $Version for Windows x64" -ForegroundColor Cyan

Write-Host '[1/8] Downloading and validating Natural Earth country boundaries...' -ForegroundColor Cyan
& $Python (Join-Path $Root 'prepare_natural_earth_data.py')
if ($LASTEXITCODE -ne 0) { throw 'Natural Earth GIS map data could not be downloaded/validated.' }
$MapData = Join-Path $Root 'assets\naturalearth_countries_110m.geojson'
$MapManifest = Join-Path $Root 'assets\NATURAL_EARTH_MANIFEST.json'
if (!(Test-Path $MapData) -or !(Test-Path $MapManifest)) { throw 'GIS country polygon dataset is missing.' }
$MapInfo = Get-Content $MapManifest -Raw | ConvertFrom-Json
if ($MapInfo.feature_count -lt 150 -or $MapInfo.license -ne 'Public domain' -or $MapInfo.version -ne '5.1.1') { throw 'Natural Earth dataset metadata is not the approved release.' }
if ((Get-FileHash -Algorithm SHA256 $MapData).Hash.ToLower() -ne $MapInfo.geojson_sha256) { throw 'Natural Earth GeoJSON SHA256 mismatch.' }

Write-Host '[2/8] Downloading and validating bundled Whisper tiny.en for offline word captions...' -ForegroundColor Cyan
& $Python (Join-Path $Root 'prepare_whisper_model.py')
if ($LASTEXITCODE -ne 0) { throw 'Whisper tiny.en model could not be downloaded/validated.' }
$WhisperModel = Join-Path $Root 'assets\whisper_tiny_en\model.bin'
$WhisperManifest = Join-Path $Root 'assets\whisper_tiny_en\BUNDLE_MANIFEST.json'
if (!(Test-Path $WhisperModel) -or !(Test-Path $WhisperManifest)) { throw 'Whisper model bundle is missing.' }
$WhisperInfo = Get-Content $WhisperManifest -Raw | ConvertFrom-Json
$ExpectedWhisperRevision = '0d3d19a32d3338f10357c0889762bd8d64bbdeba'
if ($WhisperInfo.revision -ne $ExpectedWhisperRevision) { throw "Unexpected Whisper model revision: $($WhisperInfo.revision)" }
$WhisperCard = Join-Path (Split-Path -Parent $WhisperModel) 'README.md'
if (!(Test-Path $WhisperCard) -or !$WhisperInfo.model_card_sha256) { throw 'Whisper model card/hash is missing.' }
if ((Get-FileHash -Algorithm SHA256 $WhisperCard).Hash.ToLower() -ne $WhisperInfo.model_card_sha256) { throw 'Whisper model card SHA256 mismatch.' }
foreach ($FileName in @('config.json','model.bin','tokenizer.json','vocabulary.txt')) {
  $ExpectedHash = $WhisperInfo.files.$FileName
  $WhisperFile = Join-Path (Split-Path -Parent $WhisperModel) $FileName
  if (!(Test-Path $WhisperFile) -or !$ExpectedHash) { throw "Whisper package file or SHA256 is missing: $FileName" }
  if ((Get-FileHash -Algorithm SHA256 $WhisperFile).Hash.ToLower() -ne $ExpectedHash) { throw "Whisper model SHA256 mismatch: $FileName" }
}

Write-Host '[3/8] Preparing post-install Piper voice setup...' -ForegroundColor Cyan
$VoiceGuide = Join-Path $Root 'VOICE_INSTALL_GUIDE_FA.txt'
if (!(Test-Path $VoiceGuide)) { throw 'Post-install Piper voice guide is missing.' }
# Voice weights are intentionally NOT downloaded or included in Setup. The app
# downloads them from its GUI, or the user can copy the ONNX + JSON pair into
# %LOCALAPPDATA%\YouTube AI Studio\voices after installation.

Write-Host '[4/8] Preparing the private HyperFrames 2D renderer and Chromium...' -ForegroundColor Cyan
& (Join-Path $Root 'prepare_hyperframes_runtime.ps1')
if ($LASTEXITCODE -ne 0) { throw 'The private HyperFrames runtime could not be installed and validated.' }
$HfNode = Join-Path $Root 'runtime\node\node.exe'
$HfCli = Join-Path $Root 'runtime\hyperframes\node_modules\hyperframes\bin\hyperframes.mjs'
$HfBrowser = Join-Path $Root 'runtime\hyperframes-browser'
$HfPackage = Join-Path $Root 'runtime\hyperframes\node_modules\hyperframes\package.json'
$HfGsap = Join-Path $Root 'runtime\hyperframes\node_modules\gsap\dist\gsap.min.js'
foreach ($Required in @($HfNode, $HfCli, $HfPackage, $HfGsap, (Join-Path $Root 'runtime\node\LICENSE'))) {
  if (!(Test-Path $Required)) { throw "Private HyperFrames runtime asset is missing: $Required" }
}
$HfInfo = Get-Content $HfPackage -Raw | ConvertFrom-Json
if ($HfInfo.version -ne '0.9.92' -or $HfInfo.license -ne 'Apache-2.0') { throw 'HyperFrames package version/license mismatch.' }
$GsapInfo = Get-Content (Join-Path $Root 'runtime\hyperframes\node_modules\gsap\package.json') -Raw | ConvertFrom-Json
if ($GsapInfo.version -ne '3.15.1' -or [string]$GsapInfo.license -notmatch 'no charge') { throw 'GSAP version/license mismatch; expected the pinned 3.15.1 Standard no-charge commercial-use license.' }
$HfBrowserExe = Get-ChildItem $HfBrowser -Recurse -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -in @('chrome.exe','chrome-headless-shell.exe') } | Select-Object -First 1
if (-not $HfBrowserExe) { throw 'The private HyperFrames Chromium browser is missing.' }
$HfNodeVersion = (& $HfNode --version).Trim()
if ($LASTEXITCODE -ne 0 -or $HfNodeVersion -ne 'v24.22.3') { throw "Unexpected private Node runtime: $HfNodeVersion" }
$env:PUPPETEER_CACHE_DIR = $HfBrowser
$env:HYPERFRAMES_CACHE_DIR = $HfBrowser
$env:HYPERFRAMES_NO_UPDATE_CHECK = '1'
$env:HYPERFRAMES_NO_TELEMETRY = '1'
$env:HYPERFRAMES_SKIP_SKILLS = '1'
$FfmpegBin = Join-Path $Root 'runtime\ffmpeg'
$BundledFfmpeg = Join-Path $FfmpegBin 'ffmpeg.exe'
if (!(Test-Path $BundledFfmpeg) -or (Get-Item $BundledFfmpeg).Length -lt 5MB) { throw 'The private FFmpeg runtime is missing or incomplete.' }
$BundledFfprobe = Join-Path $FfmpegBin 'ffprobe.exe'
if (!(Test-Path $BundledFfprobe) -or (Get-Item $BundledFfprobe).Length -lt 5MB) { throw 'The private FFprobe runtime is missing or incomplete.' }
$RuntimeManifestPath = Join-Path $Root 'runtime\HYPERFRAMES_RUNTIME_MANIFEST.json'
if (!(Test-Path $RuntimeManifestPath)) { throw 'The private runtime provenance manifest is missing.' }
$RuntimeManifest = Get-Content $RuntimeManifestPath -Raw | ConvertFrom-Json
$ExpectedFfmpegArchiveHash = 'b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd'
if ($RuntimeManifest.ffmpeg_archive_sha256 -ne $ExpectedFfmpegArchiveHash) { throw 'The runtime manifest FFmpeg archive hash does not match the reviewed release.' }
foreach ($LicenseAsset in @((Join-Path $Root 'runtime\hyperframes-licenses\ffmpeg\FFMPEG_LICENSE_OUTPUT.txt'), (Join-Path $Root 'runtime\hyperframes-licenses\ffmpeg\FFMPEG_BUILD_CONFIGURATION.txt'))) {
  if (!(Test-Path $LicenseAsset)) { throw "Required FFmpeg licensing/provenance file is missing: $LicenseAsset" }
}
$env:PATH = "$(Split-Path -Parent $HfNode);$FfmpegBin;$env:PATH"
$env:HYPERFRAMES_FFMPEG_PATH = $BundledFfmpeg
$env:HYPERFRAMES_FFPROBE_PATH = $BundledFfprobe
$SmokeRoot = Join-Path $Root 'tests\fixtures\hyperframes_smoke'
$SmokeOutput = Join-Path $Root 'installer_output\hyperframes_smoke.mp4'
New-Item -ItemType Directory -Force (Split-Path -Parent $SmokeOutput) | Out-Null
Push-Location $SmokeRoot
try {
  & $HfNode $HfCli lint
  if ($LASTEXITCODE -ne 0) { throw 'HyperFrames composition lint failed.' }
  $DoctorJson = (& $HfNode $HfCli doctor --json | Out-String).Trim()
  $DoctorExitCode = $LASTEXITCODE
  if ($DoctorExitCode -ne 0) { throw "HyperFrames doctor command failed (exit $DoctorExitCode)." }
  try { $Doctor = $DoctorJson | ConvertFrom-Json -ErrorAction Stop }
  catch { throw "HyperFrames doctor did not return valid JSON: $DoctorJson" }
  $Checks = @($Doctor.checks)
  if ($Checks.Count -eq 0) { throw "HyperFrames doctor JSON has no checks array: $DoctorJson" }
  foreach ($Pattern in @('node', 'ffmpeg', 'ffprobe', 'chrome|browser')) {
    $Check = $Checks | Where-Object { [string]$_.name -match $Pattern } | Select-Object -First 1
    if (-not $Check) { throw "HyperFrames doctor did not report required check '$Pattern'." }
    if (-not [bool]$Check.ok) { throw "HyperFrames doctor check failed: $($Check.name) — $($Check.message)" }
  }
  & $HfNode $HfCli render --output $SmokeOutput --fps 24 --quality standard
  if ($LASTEXITCODE -ne 0) { throw 'The HyperFrames 2D renderer smoke-test command failed.' }
} finally { Pop-Location }
if (!(Test-Path $SmokeOutput) -or (Get-Item $SmokeOutput).Length -lt 10000) { throw 'HyperFrames smoke test did not produce a valid MP4.' }
$HfSmokeBytes = (Get-Item $SmokeOutput).Length
Remove-Item $SmokeOutput -Force
Write-Host "HyperFrames runtime smoke test passed ($HfSmokeBytes bytes; Node $HfNodeVersion; HyperFrames $($HfInfo.version))." -ForegroundColor Green

Write-Host '[5/8] Building the separate PiperWorker...' -ForegroundColor Cyan
& $Python -m PyInstaller --noconfirm --clean (Join-Path $Root 'PiperWorker.spec')
if ($LASTEXITCODE -ne 0) { throw 'PiperWorker PyInstaller build failed.' }
if (-not (Test-Path (Join-Path $Root 'dist\PiperWorker\PiperWorker.exe'))) { throw 'PiperWorker.exe was not generated.' }

Write-Host '[6/8] Building the GUI with private Python and HyperFrames runtimes...' -ForegroundColor Cyan
& $Python -m PyInstaller --noconfirm --clean (Join-Path $Root 'YouTubeAIStudio.spec')
if ($LASTEXITCODE -ne 0) { throw 'Main application PyInstaller build failed.' }
$AppDist = Join-Path $Root 'dist\YouTubeAIStudio'
if (-not (Test-Path (Join-Path $AppDist 'YouTubeAIStudio.exe'))) { throw 'Main application executable was not generated.' }
# PyInstaller 6+ stores collected data/binaries under _internal; RESOURCE_DIR in app.py points there.
$ResourceDist = Join-Path $AppDist '_internal'
if (-not (Test-Path $ResourceDist)) { $ResourceDist = $AppDist }
$VoiceModel = Join-Path $ResourceDist 'voices\en_US-ljspeech-medium.onnx'
$VoiceConfig = "$VoiceModel.json"
$VoiceCard = Join-Path $ResourceDist 'voices\en_US-ljspeech-medium.MODEL_CARD'
$VoiceManifest = Join-Path $ResourceDist 'voices\VOICE_BUNDLE_MANIFEST.json'
$WorkerExe = Join-Path $ResourceDist 'piper_worker\PiperWorker.exe'
$PrivatePython = Get-ChildItem $AppDist -Recurse -File -Filter 'python3*.dll' | Select-Object -First 1
if (-not (Test-Path $WorkerExe)) { throw "Required Piper runtime asset is missing: $WorkerExe" }
if (-not $PrivatePython) { throw 'Private Python runtime DLL is missing from the PyInstaller application folder.' }
if ((Test-Path $VoiceModel) -or (Test-Path $VoiceConfig) -or (Test-Path $VoiceManifest)) {
  throw 'Piper voice weights/config/manifest were unexpectedly bundled. This release installs the voice after Setup; remove the local voice files from the build tree and rebuild.'
}

Write-Host '[7/8] Finding Inno Setup compiler...' -ForegroundColor Cyan
# Prefer the real compiler under Program Files. Do not select Chocolatey shim files.
$ProgramFilesX86 = [Environment]::GetFolderPath([Environment+SpecialFolder]::ProgramFilesX86)
$Candidates = @(
  "$env:ProgramFiles\Inno Setup 7\ISCC.exe",
  "$ProgramFilesX86\Inno Setup 7\ISCC.exe",
  "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
  "$ProgramFilesX86\Inno Setup 6\ISCC.exe"
)
$Compiler = $Candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $Compiler) {
  $Command = Get-Command ISCC.exe -ErrorAction SilentlyContinue
  if ($Command -and $Command.Source -notmatch '[\\/]Chocolatey[\\/]bin[\\/]') { $Compiler = $Command.Source }
}
if (-not $Compiler) { throw 'Inno Setup 6.7+ or 7.x compiler was not found in Program Files or PATH.' }

# ISCC.exe can have ProductVersion 0.0.0.0; use the installed product version instead.
$InnoVersionText = $null
$RegistryPaths = @(
  'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*',
  'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'
)
$InstalledInno = foreach ($RegistryPath in $RegistryPaths) {
  Get-ItemProperty -Path $RegistryPath -ErrorAction SilentlyContinue |
    Where-Object { ($_.DisplayName -eq 'Inno Setup 6' -or $_.DisplayName -eq 'Inno Setup 7') -and $_.DisplayVersion }
}
if ($InstalledInno) {
  $MatchingInstall = $InstalledInno |
    Where-Object { $_.InstallLocation -and $Compiler.StartsWith($_.InstallLocation, [System.StringComparison]::OrdinalIgnoreCase) } |
    Select-Object -First 1
  if (-not $MatchingInstall) { $MatchingInstall = $InstalledInno | Select-Object -First 1 }
  $InnoVersionText = [string]$MatchingInstall.DisplayVersion
}
if (-not $InnoVersionText) {
  $ChocolateyPackages = & choco list --exact --limit-output innosetup 2>$null
  $ChocolateyMatch = $ChocolateyPackages | Select-String -Pattern '^innosetup\|([0-9]+\.[0-9]+(\.[0-9]+)?)' | Select-Object -First 1
  if ($ChocolateyMatch -and $ChocolateyMatch.Matches.Groups.Count -gt 1) { $InnoVersionText = $ChocolateyMatch.Matches.Groups[1].Value }
}
if (-not $InnoVersionText) {
  $FileVersion = (Get-Item -LiteralPath $Compiler).VersionInfo.ProductVersion
  if ($FileVersion -and $FileVersion -ne '0.0.0.0') { $InnoVersionText = [string]$FileVersion }
}
if (-not $InnoVersionText -or $InnoVersionText -notmatch '^(7\.|6\.([7-9]|[1-9][0-9])\.)') {
  throw "Inno Setup 6.7+ or 7.x is required; installed version detected: $InnoVersionText"
}
Write-Host '[8/8] Compiling and validating the single-file Setup...' -ForegroundColor Cyan
New-Item -ItemType Directory -Force (Join-Path $Root 'installer_output') | Out-Null
& $Compiler "/DMyAppVersion=$Version" (Join-Path $Root 'INSTALLER_SETUP.iss')
if ($LASTEXITCODE -ne 0) { throw 'Inno Setup compilation failed.' }
$Setup = Join-Path $Root "installer_output\YouTubeAIStudio_Setup_v$Version.exe"
if (-not (Test-Path $Setup)) { throw "Setup output missing: $Setup" }
if ((Get-Item $Setup).Length -lt 5MB) { throw 'Setup executable is unexpectedly small; refusing to publish an incomplete package.' }
$ManifestLines = @(
  "Version: $Version",
  "File: $(Split-Path -Leaf $Setup)",
  "Size bytes: $((Get-Item $Setup).Length)",
  "Setup SHA256: $((Get-FileHash -Algorithm SHA256 $Setup).Hash)",
  "Main EXE SHA256: $((Get-FileHash -Algorithm SHA256 (Join-Path $AppDist 'YouTubeAIStudio.exe')).Hash)",
  "PiperWorker SHA256: $((Get-FileHash -Algorithm SHA256 $WorkerExe).Hash)",
  "Piper voice: installed after Setup from the in-app downloader or official links in VOICE_INSTALL_GUIDE_FA.txt",
  "Natural Earth GeoJSON SHA256: $((Get-FileHash -Algorithm SHA256 $MapData).Hash)",
  "Whisper tiny.en model revision: $($WhisperInfo.revision)",
  "Whisper tiny.en model SHA256: $((Get-FileHash -Algorithm SHA256 $WhisperModel).Hash)",
  "Whisper model card SHA256: $((Get-FileHash -Algorithm SHA256 $WhisperCard).Hash)",
  "Private Python DLL: $($PrivatePython.Name)",
  "Private Node version: $HfNodeVersion",
  "HyperFrames version: $($HfInfo.version)",
  "HyperFrames license: $($HfInfo.license)",
  "GSAP version: $($GsapInfo.version)",
  "GSAP license: $($GsapInfo.license)",
  "GSAP SHA256: $((Get-FileHash -Algorithm SHA256 $HfGsap).Hash.ToLower())",
  "HyperFrames Chromium: $($HfBrowserExe.FullName)",
  "HyperFrames smoke output bytes: $HfSmokeBytes",
  "Private FFmpeg SHA256: $((Get-FileHash -Algorithm SHA256 $BundledFfmpeg).Hash)",
  "Private FFprobe SHA256: $((Get-FileHash -Algorithm SHA256 $BundledFfprobe).Hash)",
  "FFmpeg source archive SHA256: $($RuntimeManifest.ffmpeg_archive_sha256)",
  "FFmpeg license output: runtime/hyperframes-licenses/ffmpeg/FFMPEG_LICENSE_OUTPUT.txt",
  "FFmpeg build configuration: runtime/hyperframes-licenses/ffmpeg/FFMPEG_BUILD_CONFIGURATION.txt",
  "Private Python DLL SHA256: $((Get-FileHash -Algorithm SHA256 $PrivatePython.FullName).Hash)",
  "Inno Setup: $InnoVersionText",
  "Built UTC: $([DateTime]::UtcNow.ToString('o'))"
)
$ManifestLines | Set-Content -Encoding UTF8 (Join-Path $Root 'installer_output\BUILD_MANIFEST.txt')
Write-Host "SUCCESS: $Setup" -ForegroundColor Green
Write-Host "SHA256: $((Get-FileHash -Algorithm SHA256 $Setup).Hash)" -ForegroundColor Green
 -and $_.DisplayVersion }
}
if ($InstalledInno) {
  $MatchingInstall = $InstalledInno |
    Where-Object { $_.InstallLocation -and $Compiler.StartsWith($_.InstallLocation, [System.StringComparison]::OrdinalIgnoreCase) } |
    Select-Object -First 1
  if (-not $MatchingInstall) { $MatchingInstall = $InstalledInno | Select-Object -First 1 }
  $InnoVersionText = [string]$MatchingInstall.DisplayVersion
}
if (-not $InnoVersionText) {
  # Chocolatey reports the package version independently of the ISCC file version resource.
  $ChocolateyPackages = & choco list --exact --limit-output innosetup 2>$null
  $ChocolateyMatch = $ChocolateyPackages | Where-Object { $_ -match '(?i)^innosetup\|([0-9]+\.[0-9]+(?:\.[0-9]+)?)
Write-Host '[8/8] Compiling and validating the single-file Setup...' -ForegroundColor Cyan
New-Item -ItemType Directory -Force (Join-Path $Root 'installer_output') | Out-Null
& $Compiler "/DMyAppVersion=$Version" (Join-Path $Root 'INSTALLER_SETUP.iss')
if ($LASTEXITCODE -ne 0) { throw 'Inno Setup compilation failed.' }
$Setup = Join-Path $Root "installer_output\YouTubeAIStudio_Setup_v$Version.exe"
if (-not (Test-Path $Setup)) { throw "Setup output missing: $Setup" }
if ((Get-Item $Setup).Length -lt 5MB) { throw 'Setup executable is unexpectedly small; refusing to publish an incomplete package.' }
$ManifestLines = @(
  "Version: $Version",
  "File: $(Split-Path -Leaf $Setup)",
  "Size bytes: $((Get-Item $Setup).Length)",
  "Setup SHA256: $((Get-FileHash -Algorithm SHA256 $Setup).Hash)",
  "Main EXE SHA256: $((Get-FileHash -Algorithm SHA256 (Join-Path $AppDist 'YouTubeAIStudio.exe')).Hash)",
  "PiperWorker SHA256: $((Get-FileHash -Algorithm SHA256 $WorkerExe).Hash)",
  "Piper voice: installed after Setup from the in-app downloader or official links in VOICE_INSTALL_GUIDE_FA.txt",
  "Natural Earth GeoJSON SHA256: $((Get-FileHash -Algorithm SHA256 $MapData).Hash)",
  "Whisper tiny.en model revision: $($WhisperInfo.revision)",
  "Whisper tiny.en model SHA256: $((Get-FileHash -Algorithm SHA256 $WhisperModel).Hash)",
  "Whisper model card SHA256: $((Get-FileHash -Algorithm SHA256 $WhisperCard).Hash)",
  "Private Python DLL: $($PrivatePython.Name)",
  "Private Node version: $HfNodeVersion",
  "HyperFrames version: $($HfInfo.version)",
  "HyperFrames license: $($HfInfo.license)",
  "GSAP version: $($GsapInfo.version)",
  "GSAP license: $($GsapInfo.license)",
  "GSAP SHA256: $((Get-FileHash -Algorithm SHA256 $HfGsap).Hash.ToLower())",
  "HyperFrames Chromium: $($HfBrowserExe.FullName)",
  "HyperFrames smoke output bytes: $HfSmokeBytes",
  "Private FFmpeg SHA256: $((Get-FileHash -Algorithm SHA256 $BundledFfmpeg).Hash)",
  "Private FFprobe SHA256: $((Get-FileHash -Algorithm SHA256 $BundledFfprobe).Hash)",
  "FFmpeg source archive SHA256: $($RuntimeManifest.ffmpeg_archive_sha256)",
  "FFmpeg license output: runtime/hyperframes-licenses/ffmpeg/FFMPEG_LICENSE_OUTPUT.txt",
  "FFmpeg build configuration: runtime/hyperframes-licenses/ffmpeg/FFMPEG_BUILD_CONFIGURATION.txt",
  "Private Python DLL SHA256: $((Get-FileHash -Algorithm SHA256 $PrivatePython.FullName).Hash)",
  "Inno Setup: $InnoVersionText",
  "Built UTC: $([DateTime]::UtcNow.ToString('o'))"
)
$ManifestLines | Set-Content -Encoding UTF8 (Join-Path $Root 'installer_output\BUILD_MANIFEST.txt')
Write-Host "SUCCESS: $Setup" -ForegroundColor Green
Write-Host "SHA256: $((Get-FileHash -Algorithm SHA256 $Setup).Hash)" -ForegroundColor Green
 } | Select-Object -First 1
  if ($ChocolateyMatch -and $ChocolateyMatch -match '\|([0-9]+\.[0-9]+(?:\.[0-9]+)?)
Write-Host '[8/8] Compiling and validating the single-file Setup...' -ForegroundColor Cyan
New-Item -ItemType Directory -Force (Join-Path $Root 'installer_output') | Out-Null
& $Compiler "/DMyAppVersion=$Version" (Join-Path $Root 'INSTALLER_SETUP.iss')
if ($LASTEXITCODE -ne 0) { throw 'Inno Setup compilation failed.' }
$Setup = Join-Path $Root "installer_output\YouTubeAIStudio_Setup_v$Version.exe"
if (-not (Test-Path $Setup)) { throw "Setup output missing: $Setup" }
if ((Get-Item $Setup).Length -lt 5MB) { throw 'Setup executable is unexpectedly small; refusing to publish an incomplete package.' }
$ManifestLines = @(
  "Version: $Version",
  "File: $(Split-Path -Leaf $Setup)",
  "Size bytes: $((Get-Item $Setup).Length)",
  "Setup SHA256: $((Get-FileHash -Algorithm SHA256 $Setup).Hash)",
  "Main EXE SHA256: $((Get-FileHash -Algorithm SHA256 (Join-Path $AppDist 'YouTubeAIStudio.exe')).Hash)",
  "PiperWorker SHA256: $((Get-FileHash -Algorithm SHA256 $WorkerExe).Hash)",
  "Piper voice: installed after Setup from the in-app downloader or official links in VOICE_INSTALL_GUIDE_FA.txt",
  "Natural Earth GeoJSON SHA256: $((Get-FileHash -Algorithm SHA256 $MapData).Hash)",
  "Whisper tiny.en model revision: $($WhisperInfo.revision)",
  "Whisper tiny.en model SHA256: $((Get-FileHash -Algorithm SHA256 $WhisperModel).Hash)",
  "Whisper model card SHA256: $((Get-FileHash -Algorithm SHA256 $WhisperCard).Hash)",
  "Private Python DLL: $($PrivatePython.Name)",
  "Private Node version: $HfNodeVersion",
  "HyperFrames version: $($HfInfo.version)",
  "HyperFrames license: $($HfInfo.license)",
  "GSAP version: $($GsapInfo.version)",
  "GSAP license: $($GsapInfo.license)",
  "GSAP SHA256: $((Get-FileHash -Algorithm SHA256 $HfGsap).Hash.ToLower())",
  "HyperFrames Chromium: $($HfBrowserExe.FullName)",
  "HyperFrames smoke output bytes: $HfSmokeBytes",
  "Private FFmpeg SHA256: $((Get-FileHash -Algorithm SHA256 $BundledFfmpeg).Hash)",
  "Private FFprobe SHA256: $((Get-FileHash -Algorithm SHA256 $BundledFfprobe).Hash)",
  "FFmpeg source archive SHA256: $($RuntimeManifest.ffmpeg_archive_sha256)",
  "FFmpeg license output: runtime/hyperframes-licenses/ffmpeg/FFMPEG_LICENSE_OUTPUT.txt",
  "FFmpeg build configuration: runtime/hyperframes-licenses/ffmpeg/FFMPEG_BUILD_CONFIGURATION.txt",
  "Private Python DLL SHA256: $((Get-FileHash -Algorithm SHA256 $PrivatePython.FullName).Hash)",
  "Inno Setup: $InnoVersionText",
  "Built UTC: $([DateTime]::UtcNow.ToString('o'))"
)
$ManifestLines | Set-Content -Encoding UTF8 (Join-Path $Root 'installer_output\BUILD_MANIFEST.txt')
Write-Host "SUCCESS: $Setup" -ForegroundColor Green
Write-Host "SHA256: $((Get-FileHash -Algorithm SHA256 $Setup).Hash)" -ForegroundColor Green
) {
    $InnoVersionText = $Matches[1]
  }
}
if (-not $InnoVersionText) {
  $FileVersion = (Get-Item -LiteralPath $Compiler).VersionInfo.ProductVersion
  if ($FileVersion -and $FileVersion -ne '0.0.0.0') { $InnoVersionText = [string]$FileVersion }
}
if (-not $InnoVersionText -or $InnoVersionText -notmatch '^(7\.|6\.([7-9]|[1-9][0-9])\.)') {
  throw "Inno Setup 6.7+ or 7.x is required; registry/chocolatey/compiler reported: $InnoVersionText"
}

Write-Host '[8/8] Compiling and validating the single-file Setup...' -ForegroundColor Cyan
New-Item -ItemType Directory -Force (Join-Path $Root 'installer_output') | Out-Null
& $Compiler "/DMyAppVersion=$Version" (Join-Path $Root 'INSTALLER_SETUP.iss')
if ($LASTEXITCODE -ne 0) { throw 'Inno Setup compilation failed.' }
$Setup = Join-Path $Root "installer_output\YouTubeAIStudio_Setup_v$Version.exe"
if (-not (Test-Path $Setup)) { throw "Setup output missing: $Setup" }
if ((Get-Item $Setup).Length -lt 5MB) { throw 'Setup executable is unexpectedly small; refusing to publish an incomplete package.' }
$ManifestLines = @(
  "Version: $Version",
  "File: $(Split-Path -Leaf $Setup)",
  "Size bytes: $((Get-Item $Setup).Length)",
  "Setup SHA256: $((Get-FileHash -Algorithm SHA256 $Setup).Hash)",
  "Main EXE SHA256: $((Get-FileHash -Algorithm SHA256 (Join-Path $AppDist 'YouTubeAIStudio.exe')).Hash)",
  "PiperWorker SHA256: $((Get-FileHash -Algorithm SHA256 $WorkerExe).Hash)",
  "Piper voice: installed after Setup from the in-app downloader or official links in VOICE_INSTALL_GUIDE_FA.txt",
  "Natural Earth GeoJSON SHA256: $((Get-FileHash -Algorithm SHA256 $MapData).Hash)",
  "Whisper tiny.en model revision: $($WhisperInfo.revision)",
  "Whisper tiny.en model SHA256: $((Get-FileHash -Algorithm SHA256 $WhisperModel).Hash)",
  "Whisper model card SHA256: $((Get-FileHash -Algorithm SHA256 $WhisperCard).Hash)",
  "Private Python DLL: $($PrivatePython.Name)",
  "Private Node version: $HfNodeVersion",
  "HyperFrames version: $($HfInfo.version)",
  "HyperFrames license: $($HfInfo.license)",
  "GSAP version: $($GsapInfo.version)",
  "GSAP license: $($GsapInfo.license)",
  "GSAP SHA256: $((Get-FileHash -Algorithm SHA256 $HfGsap).Hash.ToLower())",
  "HyperFrames Chromium: $($HfBrowserExe.FullName)",
  "HyperFrames smoke output bytes: $HfSmokeBytes",
  "Private FFmpeg SHA256: $((Get-FileHash -Algorithm SHA256 $BundledFfmpeg).Hash)",
  "Private FFprobe SHA256: $((Get-FileHash -Algorithm SHA256 $BundledFfprobe).Hash)",
  "FFmpeg source archive SHA256: $($RuntimeManifest.ffmpeg_archive_sha256)",
  "FFmpeg license output: runtime/hyperframes-licenses/ffmpeg/FFMPEG_LICENSE_OUTPUT.txt",
  "FFmpeg build configuration: runtime/hyperframes-licenses/ffmpeg/FFMPEG_BUILD_CONFIGURATION.txt",
  "Private Python DLL SHA256: $((Get-FileHash -Algorithm SHA256 $PrivatePython.FullName).Hash)",
  "Inno Setup: $InnoVersionText",
  "Built UTC: $([DateTime]::UtcNow.ToString('o'))"
)
$ManifestLines | Set-Content -Encoding UTF8 (Join-Path $Root 'installer_output\BUILD_MANIFEST.txt')
Write-Host "SUCCESS: $Setup" -ForegroundColor Green
Write-Host "SHA256: $((Get-FileHash -Algorithm SHA256 $Setup).Hash)" -ForegroundColor Green
