# Package the offline portable build without signing or registering it.
param(
    [Parameter(Mandatory)][string]$Archive,
    [Parameter(Mandatory)][ValidateNotNullOrEmpty()][string]$IdentityName,
    [Parameter(Mandatory)][ValidateNotNullOrEmpty()][string]$Publisher,
    [Parameter(Mandatory)][ValidateNotNullOrEmpty()][string]$PublisherDisplayName,
    [string]$OutputDirectory = "$PSScriptRoot\..\dist"
)
$ErrorActionPreference = 'Stop'
$zip = Get-Item -LiteralPath $Archive
if ($zip.Name -notmatch '^FacetDeck-(\d+\.\d+\.\d+)-portable-x64\.zip$') { throw 'Expected a portable release ZIP' }
$version = $Matches[1]
$dest = [IO.Directory]::CreateDirectory($OutputDirectory).FullName
$output = Join-Path $dest "FacetDeck-$version-x64.msix"
if (Test-Path -LiteralPath $output) { throw "Output already exists: $output" }
$sdk = Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Windows Kits\10\bin'
$packer = Get-ChildItem "$sdk\10.*\x64\makeappx.exe" | Sort-Object { [version]$_.Directory.Parent.Name } -Descending | Select-Object -First 1
if (!$packer) { throw 'Install Windows SDK x64 packaging tools.' }
$stage = Join-Path $dest ([guid]::NewGuid().ToString())
$app = "$stage\FacetDeck"
$assets = "$app\runtime\Lib\site-packages\facetdeck\assets"
try {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::ExtractToDirectory($zip.FullName, $stage)
    [xml]$manifest = Get-Content -LiteralPath "$PSScriptRoot\..\windows\AppxManifest.xml" -Raw
    $manifest.Package.Identity.Name = $IdentityName
    $manifest.Package.Identity.Publisher = $Publisher
    $manifest.Package.Identity.Version = "$version.0"
    $manifest.Package.Properties.PublisherDisplayName = $PublisherDisplayName
    $types = $manifest.SelectSingleNode('//*[local-name()="SupportedFileTypes"]')
    foreach ($ext in ((Get-Content "$assets\formats.txt" -Raw).Trim() -split '\s+')) {
        $element = $manifest.CreateElement('uap', 'FileType', $types.NamespaceURI)
        $element.InnerText = ".$ext"
        $types.AppendChild($element) | Out-Null
    }
    $manifest.Save("$app\AppxManifest.xml")
    $logos = @"
from pathlib import Path
from PIL import Image
import sys
assets = Path(sys.argv[1]) / "Assets"
assets.mkdir()
with Image.open(sys.argv[2]) as icon:
    for size, name in [(44, "Square44x44Logo"), (150, "Square150x150Logo"), (50, "StoreLogo")]:
        icon.resize((size, size), Image.Resampling.LANCZOS).save(assets / (name + ".png"))
"@
    & "$app\runtime\python.exe" -I -B -c $logos "$app" "$assets\FacetDeck.ico"
    if ($LASTEXITCODE) { throw 'Logo generation failed' }
    & $packer.FullName pack /d $app /p "$stage\output.msix" /o | Select-Object -Last 8 | Out-Host
    if ($LASTEXITCODE) { throw 'MakeAppx validation or packaging failed' }
    Move-Item -LiteralPath "$stage\output.msix" -Destination $output
    Get-FileHash -LiteralPath $output -Algorithm SHA256
} finally {
    if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
}
