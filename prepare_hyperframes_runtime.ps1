$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
$NodeVersion = '24.22.3'
$HyperFramesVersion = '0.9.92'
$RuntimeRoot = Join-Path $Root 'runtime'
$NodeRoot = Join-Path $RuntimeRoot 'node'
$HyperFramesRoot = Join-Path $RuntimeRoot 'hyperframes'
$BrowserCache = Join-Path $RuntimeRoot 'hyperframes-browser'
$LicenseRoot = Join-Path $RuntimeRoot 'hyperframes-licenses'
$FfmpegRoot = Join-Path $RuntimeRoot 'ffmpeg'
$FfmpegLicenses = Join-Path $LicenseRoot 'ffmpeg'
$TempBase = if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } elseif ($env:TEMP) { $env:TEMP } else { [System.IO.Path]::GetTempPath() }
$DownloadRoot = Join-Path $TempBase 'YouTubeAIStudio-HyperFrames'
New-Item -ItemType Directory -Force $RuntimeRoot, $NodeRoot, $HyperFramesRoot, $BrowserCache, $LicenseRoot, $FfmpegRoot, $FfmpegLicenses, $DownloadRoot | Out-Null

Write-Host "Preparing private Node.js $NodeVersion runtime (no system-wide installation)..." -ForegroundColor Cyan
$ArchiveName = "node-v$NodeVersion-win-x64.zip"
$ArchivePath = Join-Path $DownloadRoot $ArchiveName
$BaseUrl = "https://nodejs.org/dist/v$NodeVersion"
Invoke-WebRequest -Uri "$BaseUrl/$ArchiveName" -OutFile $ArchivePath
$Checksums = (Invoke-WebRequest -Uri "$BaseUrl/SHASUMS256.txt").Content
$ChecksumLine = ($Checksums -split "`n" | Where-Object { $_ -match "^([0-9a-fA-F]{64})\s+$([regex]::Escape($ArchiveName))\s*$" } | Select-Object -First 1)
if (-not $ChecksumLine) { throw 'Official Node.js SHA256 entry was not found.' }
$ExpectedHash = ([regex]::Match($ChecksumLine, '^([0-9a-fA-F]{64})')).Groups[1].Value.ToLower()
$ActualHash = (Get-FileHash -Algorithm SHA256 $ArchivePath).Hash.ToLower()
if ($ActualHash -ne $ExpectedHash) { throw 'Node.js archive SHA256 mismatch.' }
$ExtractRoot = Join-Path $DownloadRoot 'node-extracted'
if (Test-Path $ExtractRoot) { Remove-Item -Recurse -Force $ExtractRoot }
Expand-Archive -Path $ArchivePath -DestinationPath $ExtractRoot -Force
$ExtractedNode = Join-Path $ExtractRoot "node-v$NodeVersion-win-x64"
if (!(Test-Path (Join-Path $ExtractedNode 'node.exe')) -or !(Test-Path (Join-Path $ExtractedNode 'npm.cmd'))) { throw 'Node.js portable distribution is incomplete.' }
$ExtractedNodeExe = Join-Path $ExtractedNode 'node.exe'
$NpmCmd = Join-Path $ExtractedNode 'npm.cmd'
$NodeActual = (& $ExtractedNodeExe --version).Trim()
if ($LASTEXITCODE -ne 0 -or $NodeActual -ne "v$NodeVersion") { throw "Unexpected private Node version: $NodeActual" }

Write-Host "Installing HyperFrames $HyperFramesVersion locally (Apache-2.0)..." -ForegroundColor Cyan
$env:PATH = "$ExtractedNode;$env:PATH"
$env:PUPPETEER_CACHE_DIR = $BrowserCache
$env:HYPERFRAMES_CACHE_DIR = $BrowserCache
$env:HYPERFRAMES_NO_UPDATE_CHECK = '1'
$env:HYPERFRAMES_NO_TELEMETRY = '1'
$env:HYPERFRAMES_SKIP_SKILLS = '1'
Copy-Item (Join-Path $Root 'hyperframes-runtime\package.json') (Join-Path $HyperFramesRoot 'package.json') -Force
Push-Location $HyperFramesRoot
try {
  $NpmArgs = @('install','--omit=dev','--no-audit','--no-fund','--save-exact',
    '--fetch-retries=6','--fetch-retry-mintimeout=15000','--fetch-retry-maxtimeout=120000','--fetch-timeout=900000',
    "hyperframes@$HyperFramesVersion")
  & $NpmCmd @NpmArgs
  if ($LASTEXITCODE -ne 0) {
    throw 'npm could not install HyperFrames from the official registry after retries. Check internet/DNS access to registry.npmjs.org; no global install or third-party mirror was used.'
  }
} finally { Pop-Location }
$Cli = Join-Path $HyperFramesRoot 'node_modules\hyperframes\bin\hyperframes.mjs'
$PackageJson = Join-Path $HyperFramesRoot 'node_modules\hyperframes\package.json'
if (!(Test-Path $Cli) -or !(Test-Path $PackageJson)) { throw 'HyperFrames package files are missing after npm install.' }
$PackageInfo = Get-Content $PackageJson -Raw | ConvertFrom-Json
if ($PackageInfo.version -ne $HyperFramesVersion -or $PackageInfo.license -ne 'Apache-2.0') { throw 'HyperFrames version/license differs from the approved pinned package.' }

Write-Host 'Downloading the pinned local Chromium headless browser for offline 2D rendering...' -ForegroundColor Cyan
& $ExtractedNodeExe $Cli browser ensure
if ($LASTEXITCODE -ne 0) { throw 'HyperFrames could not download/prepare its Chromium browser.' }
$BrowserPath = (& $ExtractedNodeExe $Cli browser path | Out-String).Trim()
if ($LASTEXITCODE -ne 0) { throw 'HyperFrames browser path could not be resolved after installation.' }
$BrowserExe = $null
if ($BrowserPath -and (Test-Path -LiteralPath $BrowserPath -PathType Leaf)) {
  $BrowserExe = Get-Item -LiteralPath $BrowserPath
}
if (-not $BrowserExe) {
  $BrowserExe = Get-ChildItem $BrowserCache -Recurse -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -in @('chrome.exe','chrome-headless-shell.exe') } |
    Select-Object -First 1
}
if (-not $BrowserExe) {
  throw "HyperFrames browser was not found inside the private cache '$BrowserCache'. Reported path: '$BrowserPath'"
}
$BrowserExePath = $BrowserExe.FullName
if (-not $BrowserExePath.StartsWith($BrowserCache, [System.StringComparison]::OrdinalIgnoreCase)) {
  throw "HyperFrames selected a browser outside the private application cache: $BrowserExePath"
}
$RuntimeSmokeRoot = Join-Path $Root 'tests\fixtures\hyperframes_smoke'
if (!(Test-Path (Join-Path $RuntimeSmokeRoot 'index.html'))) {
  throw "HyperFrames runtime smoke composition is missing: $RuntimeSmokeRoot"
}
Push-Location $RuntimeSmokeRoot
try {
  & $ExtractedNodeExe $Cli info
  if ($LASTEXITCODE -ne 0) { throw 'HyperFrames runtime info check failed in the smoke composition.' }
} finally { Pop-Location }

# Preserve Node, HyperFrames and all installed npm dependency license metadata/files.
Copy-Item (Join-Path $ExtractedNode 'LICENSE') (Join-Path $NodeRoot 'LICENSE') -Force
$LicenseRows = [System.Collections.Generic.List[object]]::new()
$PackageFiles = Get-ChildItem (Join-Path $HyperFramesRoot 'node_modules') -Recurse -File -Filter 'package.json'
foreach ($PackageFile in $PackageFiles) {
  try {
    $Meta = Get-Content $PackageFile.FullName -Raw | ConvertFrom-Json
    $PkgDir = $PackageFile.Directory.FullName
    $DeclaredLicense = if ($Meta.license -is [string]) { $Meta.license } elseif ($Meta.license.type) { [string]$Meta.license.type } else { 'SEE PACKAGE METADATA' }
    $LicenseFile = Get-ChildItem $PkgDir -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^(LICENSE|LICENCE|COPYING)(\.|$)' } | Select-Object -First 1
    $SavedLicense = ''
    if ($LicenseFile) {
      $RelativePackage = $PkgDir.Substring((Join-Path $HyperFramesRoot 'node_modules').Length).TrimStart('\','/')
      $SafeName = ($RelativePackage -replace '[^A-Za-z0-9._@-]','_')
      $Destination = Join-Path $LicenseRoot ($SafeName + '-' + $LicenseFile.Name)
      Copy-Item $LicenseFile.FullName $Destination -Force
      $SavedLicense = [System.IO.Path]::GetFileName($Destination)
    }
    $LicenseRows.Add([pscustomobject]@{ name=$Meta.name; version=$Meta.version; license=$DeclaredLicense; license_file=$SavedLicense })
  } catch { throw "Unable to read npm dependency license metadata: $($PackageFile.FullName) — $_" }
}
$HyperFramesLicense = Join-Path $HyperFramesRoot 'node_modules\hyperframes\LICENSE'
if (!(Test-Path $HyperFramesLicense)) {
  # The npm 0.9.92 tarball declares Apache-2.0 but omits the text file.
  # Preserve the exact LICENSE from the matching upstream source tag.
  $HyperFramesLicense = Join-Path $Root 'third_party_licenses\HyperFrames-0.9.92-LICENSE.txt'
}
if (!(Test-Path $HyperFramesLicense)) { throw "HyperFrames Apache-2.0 license text is missing: $HyperFramesLicense" }
Copy-Item $HyperFramesLicense (Join-Path $LicenseRoot 'hyperframes-LICENSE') -Force
$ChromiumLicenses = Get-ChildItem $BrowserCache -Recurse -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^(LICENSE|LICENSES\.chromium\.html|chrome_licenses\.html)' }
foreach ($License in $ChromiumLicenses) {
  $Dest = Join-Path $LicenseRoot ('chromium-' + $License.Name)
  Copy-Item $License.FullName $Dest -Force
}
$LicenseRows | Sort-Object name,version | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 (Join-Path $LicenseRoot 'NPM_DEPENDENCY_LICENSES.json')
Copy-Item $ExtractedNodeExe (Join-Path $NodeRoot 'node.exe') -Force
# Some Windows Node builds require adjacent MSVC/OpenSSL runtime DLLs. Preserve
# every official top-level DLL rather than relying on a globally installed VC runtime.
Get-ChildItem $ExtractedNode -File -Filter '*.dll' | ForEach-Object { Copy-Item $_.FullName $NodeRoot -Force }
Write-Host 'Downloading the matching FFmpeg + FFprobe essentials pair and verifying the official SHA-256...' -ForegroundColor Cyan
$FfmpegArchiveName = 'ffmpeg-9.1-essentials_build.zip'
$FfmpegArchive = Join-Path $DownloadRoot $FfmpegArchiveName
$FfmpegBase = 'https://www.gyan.dev/ffmpeg/builds/packages'
# Pin the reviewed official checksum in source. Do not trust a checksum file
# fetched beside the archive as the sole integrity root.
$FfmpegExpectedHash = 'b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd'
Invoke-WebRequest -Uri "$FfmpegBase/$FfmpegArchiveName" -OutFile $FfmpegArchive
$FfmpegActualHash = (Get-FileHash -Algorithm SHA256 $FfmpegArchive).Hash.ToLower()
if ($FfmpegActualHash -ne $FfmpegExpectedHash) { throw 'FFmpeg archive SHA256 does not match the official checksum.' }
$FfmpegExtractRoot = Join-Path $DownloadRoot 'ffmpeg-extracted'
if (Test-Path $FfmpegExtractRoot) { Remove-Item -Recurse -Force $FfmpegExtractRoot }
Expand-Archive -Path $FfmpegArchive -DestinationPath $FfmpegExtractRoot -Force
$FfmpegSource = Get-ChildItem $FfmpegExtractRoot -Recurse -File -Filter 'ffmpeg.exe' | Select-Object -First 1
$FfprobeSource = Get-ChildItem $FfmpegExtractRoot -Recurse -File -Filter 'ffprobe.exe' | Select-Object -First 1
if (!$FfmpegSource -or !$FfprobeSource) { throw 'Verified FFmpeg archive does not contain both ffmpeg.exe and ffprobe.exe.' }
Copy-Item $FfmpegSource.FullName (Join-Path $FfmpegRoot 'ffmpeg.exe') -Force
Copy-Item $FfprobeSource.FullName (Join-Path $FfmpegRoot 'ffprobe.exe') -Force
foreach ($Tool in @((Join-Path $FfmpegRoot 'ffmpeg.exe'), (Join-Path $FfmpegRoot 'ffprobe.exe'))) {
  if ((Get-Item $Tool).Length -lt 5MB) { throw "Bundled FFmpeg tool is unexpectedly small: $Tool" }
  & $Tool -version | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "Bundled FFmpeg tool failed its version smoke test: $Tool" }
}
$FfmpegReadmes = Get-ChildItem $FfmpegExtractRoot -Recurse -File | Where-Object { $_.Name -match '^(README|LICENSE|COPYING)(\.|$)' }
foreach ($Notice in $FfmpegReadmes) { Copy-Item $Notice.FullName (Join-Path $FfmpegLicenses $Notice.Name) -Force }
# Save the exact licence and feature/build configuration emitted by the binaries.
$FfmpegExe = Join-Path $FfmpegRoot 'ffmpeg.exe'
$FfmpegLicenseText = & $FfmpegExe -L 2>&1 | Out-String
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($FfmpegLicenseText)) { throw 'FFmpeg licence output could not be captured.' }
$FfmpegLicenseText | Set-Content -Encoding UTF8 (Join-Path $FfmpegLicenses 'FFMPEG_LICENSE_OUTPUT.txt')
$FfmpegBuildConfig = & $FfmpegExe -buildconf 2>&1 | Out-String
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($FfmpegBuildConfig)) { throw 'FFmpeg build configuration output could not be captured.' }
$FfmpegBuildConfig | Set-Content -Encoding UTF8 (Join-Path $FfmpegLicenses 'FFMPEG_BUILD_CONFIGURATION.txt')
Set-Content -Path (Join-Path $FfmpegLicenses 'SOURCE_AND_HASH.txt') -Encoding UTF8 -Value @(
  'Source: https://www.gyan.dev/ffmpeg/builds/'
  'Archive: https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip'
  'Archive SHA256: ' + $FfmpegActualHash
  'Build family: Gyan Windows essentials; FFmpeg/FFprobe static GPL build. See upstream notices and FFmpeg license output.'
)
$GsapPackageJson = Join-Path $HyperFramesRoot 'node_modules\gsap\package.json'
if (!(Test-Path $GsapPackageJson)) { throw 'GSAP package metadata is missing.' }
$GsapInfo = Get-Content $GsapPackageJson -Raw | ConvertFrom-Json
if ($GsapInfo.version -ne '3.15.1' -or [string]$GsapInfo.license -notmatch 'no charge') {
  throw "GSAP version/license is not the pinned commercial-use Standard license: version=$($GsapInfo.version); license=$($GsapInfo.license)"
}
$Gsap = Join-Path $HyperFramesRoot 'node_modules\gsap\dist\gsap.min.js'
if (!(Test-Path $Gsap) -or (Get-Item $Gsap).Length -lt 50KB) { throw 'The pinned local GSAP runtime is missing or incomplete.' }
$SmokeVendor = Join-Path $Root 'tests\fixtures\hyperframes_smoke\vendor'
New-Item -ItemType Directory -Force $SmokeVendor | Out-Null
Copy-Item $Gsap (Join-Path $SmokeVendor 'gsap.min.js') -Force
Copy-Item (Join-Path $Root 'THIRD_PARTY_NOTICES.txt') (Join-Path $LicenseRoot 'YOUTUBE_AI_STUDIO_THIRD_PARTY_NOTICES.txt') -Force
[pscustomobject]@{
  node_version = $NodeActual
  node_archive_sha256 = $ActualHash
  hyperframes_version = $PackageInfo.version
  hyperframes_license = $PackageInfo.license
  gsap_version = $GsapInfo.version
  gsap_license = $GsapInfo.license
  browser_executable = $BrowserExe.FullName
  browser_cache = $BrowserCache
  npm_dependency_count = $LicenseRows.Count
  npm_licenses = 'hyperframes-licenses/NPM_DEPENDENCY_LICENSES.json'
  no_telemetry = $true
  ffmpeg_executable = 'runtime/ffmpeg/ffmpeg.exe'
  ffmpeg_sha256 = (Get-FileHash -Algorithm SHA256 (Join-Path $FfmpegRoot 'ffmpeg.exe')).Hash.ToLower()
  ffprobe_executable = 'runtime/ffmpeg/ffprobe.exe'
  ffprobe_sha256 = (Get-FileHash -Algorithm SHA256 (Join-Path $FfmpegRoot 'ffprobe.exe')).Hash.ToLower()
  ffmpeg_archive_sha256 = $FfmpegActualHash
  gsap_sha256 = (Get-FileHash -Algorithm SHA256 $Gsap).Hash.ToLower()
} | ConvertTo-Json -Depth 6 | Set-Content -Encoding UTF8 (Join-Path $RuntimeRoot 'HYPERFRAMES_RUNTIME_MANIFEST.json')
Write-Host "HyperFrames runtime ready: Node $NodeActual; HyperFrames $($PackageInfo.version); browser $($BrowserExe.FullName)" -ForegroundColor Green
