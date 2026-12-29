# Offline Windows packages

Use PowerShell 7 on Windows x64, uv, .NET Framework 4.x with its C# compiler, and the Windows 10/11 SDK x64 MakeAppx tool. Run these commands from a trusted checkout. Use a fresh output directory for each build. The scripts reject existing output files.

## Portable build

```powershell
./tools/package.ps1 -OutputDirectory ./dist
./tools/portable.ps1 -Archive ./dist/FacetDeck-0.2.0-windows-x64.zip -OutputDirectory ./dist
```

The first command defines the source allowlist. Use only a reviewed ZIP from that command. The portable builder downloads a clean CPython 3.12.13 through uv and installs the release lockfile's hash-checked binary wheels into a private runtime. It copies the viewer package, license and third-party notices, then builds the launcher from `windows/StoreLauncher.cs`. The output is `FacetDeck-0.2.0-portable-x64.zip`. Extract the whole directory and start `FacetDeck/FacetDeck.exe`. No Python installation or network connection is required at launch.

## Local MSIX validation

```powershell
./tools/msix.ps1 -Archive ./dist/FacetDeck-0.2.0-portable-x64.zip -IdentityName FacetDeck.LocalTest -Publisher 'CN=LocalTest' -PublisherDisplayName 'Local Test' -OutputDirectory ./dist
```

This example produces an unsigned local test package, `FacetDeck-0.2.0-x64.msix`. MakeAppx checks the manifest and package references during packing. The manifest declares a full-trust desktop application with a Start menu entry and Open With handlers from the archived `facetdeck/assets/formats.txt`. Logos come from the packaged FacetDeck icon. Windows controls each user's default app choices.

## Store handoff

For a submission build supply the reserved Partner Center identity name, publisher distinguished name and publisher display name exactly as assigned. Use the approved display name in the manifest and a higher release version for each upgrade. The package version comes from the portable archive filename with a zero revision. Verify its SHA-256 against the reviewed build before packaging.

Before submission review the bundled license notices, redistribution obligations, privacy disclosures, Store listing assets and the justification for `runFullTrust` (local Python/Qt desktop viewer, native CAD libraries and external slicer launch). Test an authorized signed build on clean Windows x64 with OpenGL 3.3, including offline launch, Explorer file activation, second-instance forwarding, writable settings and error logs, export, upgrade and removal. Run the Windows App Certification Kit and review its report. Signing, registration and Partner Center submission are separate release steps.
