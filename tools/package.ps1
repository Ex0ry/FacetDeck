# Package the release checkout using a strict allowlist. No local models or runtimes.
param([string]$OutputDirectory = "$PSScriptRoot\..\dist")
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$files = @(
    'facetdeck/__init__.py', 'facetdeck/viewer.py', 'facetdeck/measure.py', 'facetdeck/models.py', 'facetdeck/viewport.py',
    'facetdeck/printing.py', 'facetdeck/tabs.py', 'facetdeck/shortcuts.py', 'facetdeck/inspector.py', 'facetdeck/i18n.py', 'facetdeck/browse.py',
    'facetdeck/assembly.py', 'facetdeck/packing.py', 'facetdeck/slicers.py', 'facetdeck/materials.py',
    'facetdeck/fit_samples.py', 'facetdeck/fit_dialog.py', 'facetdeck/updates.py',
    'facetdeck/budgets.py', 'facetdeck/rendercache.py', 'facetdeck/section.py', 'facetdeck/place.py',
    'facetdeck/tabactions.py', 'facetdeck/live.py', 'facetdeck/revisions.py', 'facetdeck/difference.py', 'facetdeck/compare.py',
    'facetdeck/assets/translations.json', 'facetdeck/assets/FacetDeck.ico', 'facetdeck/assets/theme.qss',
    'facetdeck/assets/formats.txt', 'pyproject.toml', 'uv.lock', 'README.md', 'CHANGELOG.md', 'LICENSE',
    'THIRD_PARTY.md', 'windows/install.ps1', 'windows/associations.ps1', 'windows/Launcher.cs', 'windows/OpenRequest.cs',
    'Setup.cmd', 'windows/setup.ps1', 'docs/images/preview.png', 'docs/DEVELOPMENT.md'
)
$dest = [IO.Directory]::CreateDirectory($OutputDirectory).FullName
$stage = Join-Path $dest ([guid]::NewGuid().ToString())
$folder = Join-Path $stage 'FacetDeck'
$version = (Select-String -Path "$root\pyproject.toml" -Pattern '^version = "([0-9]+\.[0-9]+\.[0-9]+)"$').Matches.Groups[1].Value
if (!$version) {throw 'Missing project version'}
$zip = Join-Path $dest "FacetDeck-$version-windows-x64.zip"
if (Test-Path -LiteralPath $zip) { throw "Output already exists: $zip" }
try {
    New-Item -ItemType Directory -Path $folder | Out-Null
    foreach ($name in $files) {
        $file = Get-Item -LiteralPath (Join-Path $root $name)
        if ($file.Attributes -band [IO.FileAttributes]::ReparsePoint -or $file.PSIsContainer) {
            throw "Expected a regular file: $name"
        }
        $target = Join-Path $folder $name
        [IO.Directory]::CreateDirectory((Split-Path -Parent $target)) | Out-Null
        Copy-Item -LiteralPath $file.FullName -Destination $target
    }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $tempZip = Join-Path $stage 'package.zip'
    [IO.Compression.ZipFile]::CreateFromDirectory($folder, $tempZip, 'Optimal', $true)
    Move-Item -LiteralPath $tempZip -Destination $zip
    Get-FileHash -LiteralPath $zip -Algorithm SHA256
} finally {
    Remove-Item -LiteralPath $stage -Recurse -Force
}
