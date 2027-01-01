<#
build_portable.ps1 - build a self-contained RipFinder portable package.

Downloads the Python embeddable distribution, installs the pinned
dependencies into it, bundles the RipFinder scripts, and zips everything
into RipFinder-<version>-win64.zip. On the target machine: unzip anywhere,
double-click find_djtags.bat. No Python install, no admin rights, no
internet needed to run - the whisper model downloads once on first use
and is cached inside the package's hf-cache folder.

Usage:
    .\build_portable.ps1                      # build 1.0 into .\dist
    .\build_portable.ps1 -Version 1.1 -PythonVersion 3.11.9
#>
[CmdletBinding()]
param(
    [string]$Version = "1.0",
    [string]$PythonVersion = "3.12.10",
    [string]$OutDir = (Join-Path $PSScriptRoot "dist")
)

$ErrorActionPreference = "Stop"
$repo  = $PSScriptRoot
$build = Join-Path $repo "build"
$pyDir = Join-Path $build "python"
$pkg   = Join-Path $build ("RipFinder-" + $Version + "-win64")
$mm    = (($PythonVersion -split '\.')[0..1]) -join ''          # "3.12.10" -> "312"

Write-Host "=== RipFinder portable build v$Version (Python $PythonVersion embeddable) ==="

if (Test-Path $build) { Remove-Item $build -Recurse -Force }
New-Item -ItemType Directory -Path $build -Force | Out-Null

Write-Host "[1/6] downloading Python embeddable..."
Invoke-WebRequest -Uri ("https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip") `
    -OutFile (Join-Path $build "python-embed.zip") -UseBasicParsing

Write-Host "[2/6] extracting + enabling pip support..."
Expand-Archive -Path (Join-Path $build "python-embed.zip") -DestinationPath $pyDir -Force
$pth = Join-Path $pyDir "python$mm._pth"
(Get-Content $pth) -replace '^#import site$', 'import site' | Set-Content $pth

Write-Host "[3/6] bootstrapping pip..."
Invoke-WebRequest -Uri "https://bootstrap.pypa.io/get-pip.py" -OutFile (Join-Path $build "get-pip.py") -UseBasicParsing
& (Join-Path $pyDir "python.exe") (Join-Path $build "get-pip.py") --no-warn-script-location | Out-Null
if ($LASTEXITCODE -ne 0) { throw "get-pip failed" }

Write-Host "[4/6] installing dependencies (a few minutes)..."
& (Join-Path $pyDir "python.exe") -m pip install --no-warn-script-location -r (Join-Path $repo "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

Write-Host "[5/6] assembling package..."
New-Item -ItemType Directory -Path $pkg -Force | Out-Null
Copy-Item -Path $pyDir -Destination (Join-Path $pkg "python") -Recurse
foreach ($f in "find_tags.py","find_mixes.py","make_report.py","find_djtags.bat","requirements.txt") {
    Copy-Item -Path (Join-Path $repo $f) -Destination $pkg
}
@"
RipFinder $Version (portable, Windows x64)
==========================================
1. Unzip anywhere on the target machine.
2. Double-click find_djtags.bat in this folder.
3. Enter the folder to scan and the whisper model (Enter = small).

The first scan downloads the whisper model (~460 MB for 'small') and caches
it in the hf-cache folder inside this package, so everything stays together
and the package can be deleted at any time. On machines with an NVIDIA GPU
the scan uses it automatically and falls back to CPU when there is none.
"@ | Set-Content (Join-Path $pkg "README.txt")

Write-Host "[6/6] smoke test + zip..."
$out = & (Join-Path $pkg "python\python.exe") -c "import librosa, faster_whisper, ctranslate2; print('deps OK', ctranslate2.__version__)"
if ($LASTEXITCODE -ne 0 -or $out -notmatch 'deps OK') { throw "smoke test failed: $out" }
$gpu = & (Join-Path $pkg "python\python.exe") -c "import ctranslate2; print(ctranslate2.get_cuda_device_count())"
Write-Host "    CUDA devices visible to this build: $gpu  (0 = CPU-only wheel or no GPU here; the app still auto-detects at runtime)"

New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
$zip = Join-Path $OutDir ("RipFinder-" + $Version + "-win64.zip")
Compress-Archive -Path (Join-Path $pkg "*") -DestinationPath $zip -Force
Write-Host ("Built: " + $zip + " (" + [math]::Round((Get-Item $zip).Length / 1MB) + " MB)")