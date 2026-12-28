param([switch]$Uninstall, [switch]$Defaults)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$exe = Join-Path $PSScriptRoot 'FacetDeck.exe'
$menu = Join-Path ([Environment]::GetFolderPath('Programs')) 'FacetDeck.lnk'
$desktop = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'FacetDeck.lnk'
$types = (Get-Content .\formats.txt).Trim().Split(' ')
$classes = 'HKCU:\Software\Classes'
$apps = 'HKCU:\Software\RegisteredApplications'
$cap = 'Software\FacetDeck\Capabilities'
function Register($path, $value) {
    New-Item -Path $path -Force | Out-Null
    Set-Item -Path $path -Value $value
}
if ($Uninstall) {
    Remove-ItemProperty $apps FacetDeck -ErrorAction SilentlyContinue
    foreach ($ext in $types) {
        $entry = "$classes\.$ext"
        if ((Test-Path $entry) -and (Get-Item $entry).GetValue('') -eq "FacetDeck.$ext") {
            Remove-ItemProperty -LiteralPath $entry -Name '(default)' -ErrorAction SilentlyContinue
        }
        Remove-ItemProperty "$classes\.$ext\OpenWithProgids" "FacetDeck.$ext" -ErrorAction SilentlyContinue
        Remove-Item "$classes\FacetDeck.$ext" -Recurse -Force -ErrorAction SilentlyContinue
    }
    Remove-Item "HKCU:\$cap","$classes\Applications\FacetDeck.exe" -Recurse -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $menu,$desktop -ErrorAction SilentlyContinue
    return
}
if (!(Test-Path .\.venv\Scripts\pythonw.exe)) {
    uv venv --python 3.12 .venv
    if ($LASTEXITCODE) {throw 'uv venv'}
    uv pip install --python .venv\Scripts\python.exe -r requirements.txt
    if ($LASTEXITCODE) {throw 'uv pip'}
}
& "$env:windir\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /win32icon:FacetDeck.ico /out:FacetDeck.exe Launcher.cs
if ($LASTEXITCODE) {throw 'Launcher'}
$command = '"' + $exe + '" "%1"'
Register "$classes\Applications\FacetDeck.exe\shell\open\command" $command
New-Item "HKCU:\$cap\FileAssociations" -Force | Out-Null
Set-ItemProperty "HKCU:\$cap" ApplicationName 'FacetDeck'
Set-ItemProperty "HKCU:\$cap" ApplicationIcon "$exe,0"
Set-ItemProperty "HKCU:\$cap" ApplicationDescription 'Lokaler 3D-Viewer für CAD- und Mesh-Dateien'
foreach ($ext in $types) {
    $id = "FacetDeck.$ext"
    Register "$classes\$id" ("3D-Modell (" + $ext.ToUpper() + ")")
    Register "$classes\$id\DefaultIcon" "$exe,0"
    Register "$classes\$id\shell\open\command" $command
    if (!(Test-Path "$classes\.$ext\OpenWithProgids")) { New-Item "$classes\.$ext\OpenWithProgids" -Force | Out-Null }
    New-ItemProperty "$classes\.$ext\OpenWithProgids" -Name $id -PropertyType None -Value ([byte[]]@()) -Force | Out-Null
    Set-ItemProperty "HKCU:\$cap\FileAssociations" ".$ext" $id
}
if (!(Test-Path $apps)) { New-Item $apps | Out-Null }
Set-ItemProperty $apps FacetDeck $cap
$shell = New-Object -ComObject WScript.Shell
foreach ($link in @($menu,$desktop)) {
    $shortcut = $shell.CreateShortcut($link)
    $shortcut.TargetPath = $exe
    $shortcut.WorkingDirectory = $PSScriptRoot
    $shortcut.Save()
}
if ($Defaults) { Start-Process 'ms-settings:defaultapps?registeredAppUser=FacetDeck' }
