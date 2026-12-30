param([switch]$Uninstall, [switch]$Defaults, [switch]$SkipRegistration, [switch]$Wizard)
$ErrorActionPreference = 'Stop'
# Native Windows PowerShell may inherit PowerShell 7 module paths.
$env:PSModulePath = "$PSHOME\Modules;$env:ProgramFiles\WindowsPowerShell\Modules"
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$exe = Join-Path $root 'FacetDeck.exe'
$menu = Join-Path ([Environment]::GetFolderPath('Programs')) 'FacetDeck.lnk'
$desktop = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'FacetDeck.lnk'
$types = (Get-Content .\facetdeck\assets\formats.txt).Trim().Split(' ')
$classes = 'HKCU:\Software\Classes'
$apps = 'HKCU:\Software\RegisteredApplications'
$cap = 'Software\FacetDeck\Capabilities'
function Register($path, $value) {
    New-Item -Path $path -Force | Out-Null
    Set-Item -Path $path -Value $value
}
if ($SkipRegistration -and ($Defaults -or $Uninstall)) {throw 'Incompatible registration options'}
if ($Uninstall) {
    $handler = "$classes\Applications\FacetDeck.exe\shell\open\command"
    if ($Wizard -and (!(Test-Path $handler) -or (Get-Item $handler).GetValue('') -ne ('"' + $exe + '" "%1"'))) { return }
    Remove-ItemProperty $apps FacetDeck -ErrorAction SilentlyContinue
    foreach ($ext in $types) {
        $entry = "$classes\.$ext"
        if ((Test-Path $entry) -and (Get-Item $entry).GetValue('') -eq "FacetDeck.$ext") {
            $entryKey = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("Software\Classes\.$ext", $true)
            try { $entryKey.DeleteValue("", $false) } finally { $entryKey.Dispose() }
        }
        Remove-ItemProperty "$classes\.$ext\OpenWithProgids" "FacetDeck.$ext" -ErrorAction SilentlyContinue
        Remove-Item "$classes\FacetDeck.$ext" -Recurse -Force -ErrorAction SilentlyContinue
    }
    Remove-Item "HKCU:\$cap","$classes\Applications\FacetDeck.exe" -Recurse -Force -ErrorAction SilentlyContinue
    if (!$Wizard) { Remove-Item -LiteralPath $menu,$desktop -ErrorAction SilentlyContinue }
    & "$PSScriptRoot\associations.ps1" | Out-Null
    return
}
if (!(Test-Path .\.venv\Scripts\pythonw.exe)) {
    throw 'Missing runtime. Run Setup.cmd or uv sync --locked first.'
}
if (!$Wizard) {
    & "$env:windir\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /win32icon:facetdeck\assets\FacetDeck.ico /out:FacetDeck.exe windows\Launcher.cs windows\OpenRequest.cs
    if ($LASTEXITCODE) {throw 'Launcher'}
} elseif (!(Test-Path $exe)) { throw 'Missing launcher' }
if ($SkipRegistration) {return}
# A new artwork version must have a distinct Shell cache key.
$digest = (Get-FileHash -LiteralPath .\facetdeck\assets\FacetDeck.ico -Algorithm SHA256).Hash.Substring(0,16)
$icon = Join-Path $root "FacetDeck-$digest.ico"
Copy-Item -LiteralPath .\facetdeck\assets\FacetDeck.ico -Destination $icon -Force
$resource = '"' + $icon + '",0'
Register "$classes\Applications\FacetDeck.exe\DefaultIcon" $resource
$command = '"' + $exe + '" "%1"'
Register "$classes\Applications\FacetDeck.exe\shell\open\command" $command
New-Item "HKCU:\$cap\FileAssociations" -Force | Out-Null
Set-ItemProperty "HKCU:\$cap" ApplicationName 'FacetDeck'
Set-ItemProperty "HKCU:\$cap" ApplicationIcon $resource
Set-ItemProperty "HKCU:\$cap" ApplicationDescription 'Lokaler 3D-Viewer für CAD- und Mesh-Dateien'
foreach ($ext in $types) {
    $id = "FacetDeck.$ext"
    Register "$classes\$id" ("3D-Modell (" + $ext.ToUpper() + ")")
    Register "$classes\$id\DefaultIcon" $resource
    Register "$classes\$id\shell\open\command" $command
    if (!(Test-Path "$classes\.$ext\OpenWithProgids")) { New-Item "$classes\.$ext\OpenWithProgids" -Force | Out-Null }
    New-ItemProperty "$classes\.$ext\OpenWithProgids" -Name $id -PropertyType None -Value ([byte[]]@()) -Force | Out-Null
    Set-ItemProperty "HKCU:\$cap\FileAssociations" ".$ext" $id
}
if (!(Test-Path $apps)) { New-Item $apps | Out-Null }
Set-ItemProperty $apps FacetDeck $cap
if ($Wizard) {
    & "$PSScriptRoot\associations.ps1" | Out-Null
    return
}
$shell = New-Object -ComObject WScript.Shell
foreach ($link in @($menu,$desktop)) {
    $shortcut = $shell.CreateShortcut($link)
    $shortcut.TargetPath = $exe
    $shortcut.WorkingDirectory = $root
    $shortcut.IconLocation = "$icon,0"
    $shortcut.Save()
}
& "$PSScriptRoot\associations.ps1" | Out-Null
if ($Defaults) { Start-Process 'ms-settings:defaultapps?registeredAppUser=FacetDeck' }
