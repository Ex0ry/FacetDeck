# Compile only files already approved for the distribution ZIP.
param([Parameter(Mandatory)][string]$Archive)
$ErrorActionPreference = 'Stop'
$zip = Get-Item -LiteralPath $Archive
if ($zip.Name -notmatch '^FacetDeck-(\d+\.\d+\.\d+)-windows-x64\.zip$') { throw 'Unexpected release filename' }
$version = $Matches[1]
$stage = Join-Path $zip.DirectoryName ([guid]::NewGuid().ToString())
$compiler = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    (Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Inno Setup 6\ISCC.exe')
) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (!$compiler) {throw 'Install Inno Setup 6 first.'}
try {
    Expand-Archive -LiteralPath $zip.FullName -DestinationPath $stage
    $payload = Join-Path $stage 'FacetDeck'
    $icon = Join-Path $payload 'facetdeck\assets\FacetDeck.ico'
    & "$env:windir\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe "/win32icon:$icon" "/out:$payload\FacetDeck.exe" "$payload\windows\Launcher.cs" "$payload\windows\OpenRequest.cs" | Out-Host
    if ($LASTEXITCODE) {throw 'Launcher compilation failed.'}
    & $compiler /Q "/DVersion=$version" "/DPayload=$payload" "/O$($zip.DirectoryName)" "$PSScriptRoot\..\windows\FacetDeck.iss" | Out-Host
    if ($LASTEXITCODE) {throw 'Windows installer compilation failed.'}
    Get-FileHash -LiteralPath "$($zip.DirectoryName)\FacetDeck-Setup-x64.exe" -Algorithm SHA256
} finally {
    if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
}
