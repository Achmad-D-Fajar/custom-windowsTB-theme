# Builds portable dist\Throwback-RYB-Dark.deskthemepack using native makecab.exe
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Dist = Join-Path $Root "dist"
$Pkg = Join-Path $Dist "ThrowbackRYB"
$CabStage = Join-Path $Dist "_cab_stage"
$ThemeRel = Join-Path $CabStage "Throwback RYB Dark.theme"
$DdfPath = Join-Path $Dist "_themepack.ddf"
$CabName = "Throwback-RYB-Dark.deskthemepack"
$TempOut = Join-Path $Dist "_cab_out"

if (-not (Test-Path $ThemeRel)) {
    throw "Missing CAB-relative theme file: $ThemeRel. Run build_stage2_package.py first."
}
if (-not (Test-Path $Pkg)) {
    throw "Missing package folder: $Pkg"
}

New-Item -ItemType Directory -Force -Path $TempOut | Out-Null

$lines = @(
    ".OPTION EXPLICIT",
    ".Set CabinetNameTemplate=$CabName",
    ".Set DiskDirectoryTemplate=$TempOut",
    ".Set CompressionType=MSZIP",
    ".Set Cabinet=on",
    ".Set Compress=on",
    ".Set MaxDiskSize=0",
    ".Set DestinationDir=",
    "`"$ThemeRel`""
)

foreach ($sub in @("DesktopBackground", "Cursors", "Icons", "Sounds")) {
    $subDir = Join-Path $Pkg $sub
    $lines += ".Set DestinationDir=$sub"
    Get-ChildItem -Path $subDir -File | Sort-Object Name | ForEach-Object {
        $lines += "`"$($_.FullName)`""
    }
}

Set-Content -Path $DdfPath -Value ($lines -join "`r`n") -Encoding ASCII

Push-Location $Dist
try {
    & makecab.exe /F $DdfPath
    if ($LASTEXITCODE -ne 0) {
        throw "makecab.exe failed with exit code $LASTEXITCODE"
    }
} finally {
    Pop-Location
}

$BuiltCab = Join-Path $TempOut $CabName
$FinalCab = Join-Path $Dist $CabName
if (-not (Test-Path $BuiltCab)) {
    throw "Expected archive not found: $BuiltCab"
}
Move-Item -Path $BuiltCab -Destination $FinalCab -Force

# Clean up temporary build artifacts
Remove-Item -Path $TempOut, $CabStage, $DdfPath, (Join-Path $Dist "setup.inf"), (Join-Path $Dist "setup.rpt") -Recurse -Force -ErrorAction SilentlyContinue

$sizeMB = [Math]::Round((Get-Item $FinalCab).Length / 1MB, 2)
Write-Output "Built $FinalCab ($sizeMB MB)"
