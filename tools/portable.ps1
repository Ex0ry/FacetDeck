# Build an offline viewer from a trusted release ZIP and a fresh managed Python.
param(
    [Parameter(Mandatory)][string]$Archive,
    [string]$OutputDirectory = "$PSScriptRoot\..\dist"
)
$ErrorActionPreference = 'Stop'
$zip = Get-Item -LiteralPath $Archive
if ($zip.Name -notmatch '^FacetDeck-(\d+\.\d+\.\d+)-windows-x64\.zip$') { throw 'Unexpected release filename' }
$version = $Matches[1]
$dest = [IO.Directory]::CreateDirectory($OutputDirectory).FullName
$output = Join-Path $dest "FacetDeck-$version-portable-x64.zip"
if (Test-Path -LiteralPath $output) { throw "Output already exists: $output" }
$stage = Join-Path $dest ([guid]::NewGuid().ToString())
$source = "$stage\source\FacetDeck"
$app = "$stage\FacetDeck"
$runtime = "$app\runtime"
$site = "$runtime\Lib\site-packages"
try {
    Expand-Archive -LiteralPath $zip.FullName -DestinationPath "$stage\source"
    [IO.Directory]::CreateDirectory($app) | Out-Null
    uv python install 3.12.13 --no-registry --no-bin --install-dir "$stage\managed" | Out-Host
    if ($LASTEXITCODE) { throw 'Python download failed' }
    Move-Item -LiteralPath "$stage\managed\cpython-3.12.13-windows-x86_64-none" -Destination $runtime
    # Drop pip and its machine-specific console entry points.
    Remove-Item -LiteralPath "$runtime\Scripts", $site -Recurse -Force
    uv export --project $source --locked --no-dev --no-emit-project --no-header -o "$stage\requirements.txt" | Out-Null
    if ($LASTEXITCODE) { throw 'Lockfile export failed' }
    uv pip install --python "$runtime\python.exe" --target $site --link-mode copy --only-binary :all: --require-hashes --no-deps -r "$stage\requirements.txt" | Out-Null
    if ($LASTEXITCODE) { throw 'Dependency installation failed' }
    foreach ($directory in @('bin','Scripts')) {
        if (Test-Path "$site\$directory") { Remove-Item -LiteralPath "$site\$directory" -Recurse -Force }
    }
    Copy-Item -LiteralPath "$source\facetdeck" -Destination $site -Recurse
    Copy-Item -LiteralPath "$source\LICENSE", "$source\THIRD_PARTY.md" -Destination $app
    $icon = "$site\facetdeck\assets\FacetDeck.ico"
    & "$env:windir\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe "/win32icon:$icon" "/out:$app\FacetDeck.exe" "$PSScriptRoot\..\windows\StoreLauncher.cs" "$source\windows\OpenRequest.cs" | Out-Host
    if ($LASTEXITCODE) { throw 'Launcher compilation failed' }
    & "$runtime\python.exe" -I -B -c 'import facetdeck.viewer, facetdeck.models, facetdeck.fit_samples, facetdeck.fit_dialog, facetdeck.updates, scipy, OCP, OpenGL, PIL'
    if ($LASTEXITCODE) { throw 'Portable import check failed' }
    Get-ChildItem -LiteralPath $runtime -Force -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
    Get-ChildItem -LiteralPath $runtime -Force -Recurse -File | Where-Object { $_.Extension -in @('.pyc', '.pdb') } | Remove-Item -Force
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::CreateFromDirectory($app, "$stage\portable.zip", 'Optimal', $true)
    Move-Item -LiteralPath "$stage\portable.zip" -Destination $output
    Get-FileHash -LiteralPath $output -Algorithm SHA256
} finally {
    if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
}
