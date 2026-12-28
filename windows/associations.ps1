param([switch]$Apply)
$ErrorActionPreference='Stop'
if (-not ("FileTypes" -as [type])) {
Add-Type -TypeDefinition @"
using System.Runtime.InteropServices;
using System.Text;
public static class FileTypes {
    [DllImport("Shlwapi.dll", CharSet=CharSet.Unicode)]
    static extern int AssocQueryString(uint flags, uint str, string ext, string verb, StringBuilder value, ref uint length);
    [DllImport("Shell32.dll")]
    public static extern void SHChangeNotify(int id, uint flags, System.IntPtr item1, System.IntPtr item2);
    public static string Executable(string ext) {
        uint length=2048;
        var name=new StringBuilder((int)length);
        return AssocQueryString(0,2,ext,"open",name,ref length)==0 ? name.ToString() : "";
    }
}
"@
}
$root = Split-Path -Parent $PSScriptRoot
$exts=(Get-Content "$PSScriptRoot\..\facetdeck\assets\formats.txt").Trim().Split(' ')
if ($Apply) {
    foreach ($ext in $exts) {
        $key="HKCU:\Software\Classes\.$ext"
        if (!(Test-Path "HKCU:\Software\Classes\FacetDeck.$ext\shell\open\command")) { throw "Missing registration: $ext" }
        if (!(Test-Path $key)) { New-Item $key | Out-Null }
        Set-Item $key -Value "FacetDeck.$ext"
    }
}
[FileTypes]::SHChangeNotify(0x8000000,0,[IntPtr]::Zero,[IntPtr]::Zero)
foreach($ext in $exts) {
    $target=[FileTypes]::Executable(".$ext")
    [pscustomobject]@{Extension=$ext;Active=($target -eq "$root\FacetDeck.exe");Handler=$target}
}
