# Windows x64 online installation in the extracted folder.
param([switch]$SkipRegistration, [string]$Destination)
$ErrorActionPreference = 'Stop'
# Native Windows PowerShell may inherit PowerShell 7 module paths.
$env:PSModulePath = "$PSHOME\Modules;$env:ProgramFiles\WindowsPowerShell\Modules"
if (![Environment]::Is64BitProcess -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64') {
    throw 'Use 64-bit PowerShell on x64 Windows.'
}
if ($Destination) {
    Start-Transcript -Path (Join-Path $env:LOCALAPPDATA 'FacetDeck-setup.log') -Force | Out-Null
}
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
if ($Destination) {
    Set-Location -LiteralPath $PSScriptRoot
    $root = [IO.Directory]::CreateDirectory($Destination).FullName
}
$runtime = Join-Path $root '.runtime'
$python = Join-Path $root '.venv\Scripts\python.exe'
$env:UV_PYTHON_INSTALL_DIR = Join-Path $runtime 'python'

$env:UV_NO_CONFIG = '1'
$env:UV_NO_PROGRESS = '1'
$env:UV_LINK_MODE = 'copy'
$version = '0.11.7'
$url = "https://pypi.org/pypi/uv/$version/json"
$expected = '5674dfb5944513f4b3735b05c2deba6b1b01151f46729d533d413a9a905f8c5d'

# Fetch the platform wheel and extract only its hash-verified executable.
$stage = Join-Path $root ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $stage | Out-Null
$env:UV_CACHE_DIR = Join-Path $stage 'cache'
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Write-Host "Downloading uv $version from PyPI..."
    $metadata = Invoke-RestMethod -Uri $url
    $wheel = $metadata.urls | Where-Object filename -eq "uv-$version-py3-none-win_amd64.whl"
    if ($wheel.digests.sha256 -ne $expected -or $wheel.url -notlike 'https://files.pythonhosted.org/*') {
        throw 'Unexpected uv wheel metadata.'
    }
    $archive = Join-Path $stage 'uv.zip'
    $uv = Join-Path $stage 'uv.exe'
    $ProgressPreference = 'SilentlyContinue'
    Invoke-WebRequest -UseBasicParsing -Uri $wheel.url -OutFile $archive
    if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $expected) {
        throw 'uv checksum mismatch.'
    }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = [IO.Compression.ZipFile]::OpenRead($archive)
    try {
        $entry = $zip.GetEntry("uv-$version.data/scripts/uv.exe")
        [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $uv)
    } finally {
        $zip.Dispose()
    }

    Write-Host 'Preparing local Python and model importers...'
    $env:UV_PROJECT_ENVIRONMENT = Join-Path $root '.venv'
    & $uv sync --locked --no-dev --no-build --python 3.12.13 --managed-python
    if ($LASTEXITCODE) {throw 'Dependency installation failed.'}
    & $python -E -s -c 'import OCP, PySide6.QtWidgets, OpenGL, numpy, trimesh, scipy, mapbox_earcut'
    if ($LASTEXITCODE) {throw 'Runtime check failed.'}
    if ($Destination) {
        Stop-Transcript | Out-Null
    } elseif ($SkipRegistration) {
        & .\windows\install.ps1 -SkipRegistration
    } else {
        & .\windows\install.ps1 -Defaults
    }
} finally {
    # uv can remove long wheel paths that exceed Windows PowerShell's MAX_PATH.
    if (Test-Path -LiteralPath $env:UV_CACHE_DIR) {
        & $uv cache clean
    }
    Remove-Item -LiteralPath $stage -Recurse -Force
}
