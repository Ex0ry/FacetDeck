# Run on a disposable Windows runner. The wizard registers the app for this user.
param([Parameter(Mandatory)][string]$Installer, [Parameter(Mandatory)][string]$Portable)
$ErrorActionPreference = 'Stop'
$setup = (Get-Item -LiteralPath $Installer).FullName
$zip = (Get-Item -LiteralPath $Portable).FullName
$stage = Join-Path ([IO.Path]::GetTempPath()) "FacetDeck check $([guid]::NewGuid())"
$installed = Join-Path $stage 'Installed app'
$portableRoot = Join-Path $stage 'Portable copy'
New-Item $stage -ItemType Directory | Out-Null
if (Test-Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\FacetDeck_is1') {
    throw 'Use an isolated Windows account for this test.'
}
$filename = "test part $([guid]::NewGuid()).stl"
$fixture = Join-Path $stage $filename
@'
solid sample
facet normal 0 0 1
outer loop
vertex 0 0 0
vertex 12 0 0
vertex 0 8 0
endloop
endfacet
endsolid sample
'@ | Set-Content -LiteralPath $fixture -Encoding ascii

function Check-Viewer($root, $runtime) {
    Push-Location -LiteralPath $root
    try {
        $env:FACETDECK_FIXTURE = $fixture
        @'
import os
import time
from pathlib import Path
from facetdeck import viewer
import facetdeck.inspector, facetdeck.printing, facetdeck.viewport

fmt = viewer.QSurfaceFormat()
fmt.setVersion(3, 3)
fmt.setProfile(viewer.QSurfaceFormat.CoreProfile)
fmt.setDepthBufferSize(24)
viewer.QSurfaceFormat.setDefaultFormat(fmt)
app = viewer.QApplication([])
path = Path(os.environ["FACETDECK_FIXTURE"])
viewer.SETTINGS = viewer.QSettings(str(path.with_suffix(".ini")), viewer.QSettings.IniFormat)
window = viewer.Window()
window.show()
window.open(str(path))
deadline = time.monotonic() + 30
while window.reader is not None and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.01)
app.processEvents()
item = window.items[str(path)]
assert "model" in item, (window.info.text(), item.get("error"))
frame = window.view.grabFramebuffer()
assert not frame.isNull(), "Missing OpenGL framebuffer"
import numpy as np
assert np.ptp(np.frombuffer(frame.bits(), dtype="u1")[1::4]) > 50, "Blank model"
window.close()
'@ | & $runtime -E -s -B -
        if ($LASTEXITCODE) {throw 'Failed to load the STL in the packaged viewer'}
        $process = Start-Process -FilePath "$root\FacetDeck.exe" -ArgumentList """$fixture""" -PassThru
        $timer = [Diagnostics.Stopwatch]::StartNew()
        $window = $null
        while ($timer.Elapsed.TotalSeconds -lt 30) {
            $window = Get-Process -Name python,pythonw,FacetDeck -ErrorAction SilentlyContinue |
                Where-Object { $_.MainWindowTitle -like "$filename*FacetDeck*" } |
                Select-Object -First 1
            if ($window) {break}
            Start-Sleep -Milliseconds 100
        }
        if (!$window) {throw "Launcher failed to show a model in $root"}
        $handle = $window.MainWindowHandle
        # This is a separate open, outside the Explorer multi-select burst.
        Start-Sleep -Milliseconds 500
        $other = Join-Path $stage 'second part.stl'
        Copy-Item -LiteralPath $fixture -Destination $other -Force
        $second = Start-Process -FilePath "$root\FacetDeck.exe" -ArgumentList """$other""" -PassThru
        if (!$second.WaitForExit(15000) -or $second.ExitCode) { throw 'Second launch failed' }
        Start-Sleep -Milliseconds 1800
        $window.Refresh()
        if ($window.MainWindowTitle -notlike 'second part.stl*FacetDeck*' -or !$window.Responding -or !$handle -or $window.MainWindowHandle -ne $handle) { throw 'Viewer window changed' }
        if (!$window.CloseMainWindow() -or !$window.WaitForExit(15000)) {throw 'Viewer did not close'}
        if (!$process.WaitForExit(6000) -or $process.ExitCode) {throw 'Launcher failed'}
        Write-Host "Model import, launch and second open passed in $root"
    } finally {
        Pop-Location
    }
}

$proc = Start-Process $setup -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=""$installed""" -Wait -PassThru
if ($proc.ExitCode) {throw "Setup failed: $($proc.ExitCode)"}
try {
    Check-Viewer "$installed\viewer" "$installed\viewer\.venv\Scripts\python.exe"
} finally {
    $remove = Start-Process "$installed\unins000.exe" -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -PassThru -Wait
    if ($remove.ExitCode -or (Test-Path "$installed\viewer\FacetDeck.exe")) {throw 'Uninstall failed'}
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::ExtractToDirectory($zip, $portableRoot)
Rename-Item -LiteralPath "$portableRoot\FacetDeck" -NewName 'Moved viewer'
Check-Viewer "$portableRoot\Moved viewer" "$portableRoot\Moved viewer\runtime\python.exe"
