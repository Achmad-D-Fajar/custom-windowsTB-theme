# Safe 1-click user-level installer for Throwback RYB 85 (no Admin required)
# Usage:
#   powershell -ExecutionPolicy Bypass -File .\Install-ThrowbackRYB.ps1
#   powershell -ExecutionPolicy Bypass -File .\Install-ThrowbackRYB.ps1 -Variant Contrast
#   powershell -ExecutionPolicy Bypass -File .\Install-ThrowbackRYB.ps1 -LightApps
#   powershell -ExecutionPolicy Bypass -File .\Install-ThrowbackRYB.ps1 -SkipTerminal
#   powershell -ExecutionPolicy Bypass -File .\Install-ThrowbackRYB.ps1 -CursorsOnly -CursorSize 64
param(
    [ValidateSet("Dark", "Contrast")]
    [string]$Variant = "Dark",
    [switch]$LightApps,
    [switch]$SkipTerminal,
    [ValidateSet(0, 32, 48, 64, 80, 96, 128)]
    [int]$CursorSize = 0,
    [switch]$CursorsOnly
)

$ErrorActionPreference = "Stop"

$Root = $PSScriptRoot
$Dist = Join-Path $Root "dist"
$PkgSrc = Join-Path $Dist "ThrowbackRYB"
$BackupDir = Join-Path $Root "backup"
$SnapshotPath = Join-Path $BackupDir "pre-install-snapshot.json"
$TermBackupPath = Join-Path $BackupDir "terminal-settings.backup.json"

$ThemesDir = Join-Path $env:LOCALAPPDATA "Microsoft\Windows\Themes"
$PkgDst = Join-Path $ThemesDir "ThrowbackRYB"
$DarkThemeSrc = Join-Path $Dist "Throwback RYB Dark.theme"
$ContrastThemeSrc = Join-Path $Dist "Throwback RYB Contrast.theme"
$DarkThemeDst = Join-Path $ThemesDir "Throwback RYB Dark.theme"
$ContrastThemeDst = Join-Path $ThemesDir "Throwback RYB Contrast.theme"

if (-not (Test-Path $PkgSrc)) {
    throw "Missing dist\ThrowbackRYB. Run scripts\build_stage2_package.py first."
}

$PersKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
$DwmKey = "HKCU:\Software\Microsoft\Windows\DWM"
$AccentKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Accent"
$ThemesKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes"
$CursorsKey = "HKCU:\Control Panel\Cursors"
$SchemesKey = "HKCU:\Control Panel\Cursors\Schemes"
$AccessKey = "HKCU:\Software\Microsoft\Accessibility"

if (-not ([System.Management.Automation.PSTypeName]"ThrowbackRybWin32V2").Type) {
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class ThrowbackRybWin32V2 {
    [DllImport("user32.dll", SetLastError = true, CharSet = CharSet.Auto)]
    public static extern IntPtr SendMessageTimeout(
        IntPtr hWnd, uint Msg, UIntPtr wParam, string lParam,
        uint fuFlags, uint uTimeout, out UIntPtr lpdwResult);
    [DllImport("user32.dll", SetLastError = true, CharSet = CharSet.Auto)]
    public static extern IntPtr SendMessageTimeout(
        IntPtr hWnd, uint Msg, UIntPtr wParam, IntPtr lParam,
        uint fuFlags, uint uTimeout, out UIntPtr lpdwResult);
    [DllImport("user32.dll", SetLastError = true)]
    public static extern bool SystemParametersInfo(
        uint uiAction, uint uiParam, IntPtr pvParam, uint fWinIni);
}
"@
}

function Set-ThrowbackRybCursors {
    param(
        [string]$CursorDir,
        [int]$Size
    )
    New-Item -Path $CursorsKey -Force | Out-Null
    New-Item -Path $SchemesKey -Force | Out-Null

    $map = [ordered]@{
        Arrow       = Join-Path $CursorDir "ryb_arrow.cur"
        Help        = Join-Path $CursorDir "ryb_help.cur"
        AppStarting = Join-Path $CursorDir "ryb_working.ani"
        Wait        = Join-Path $CursorDir "ryb_busy.ani"
        Crosshair   = Join-Path $CursorDir "ryb_cross.cur"
        IBeam       = Join-Path $CursorDir "ryb_ibeam.cur"
        NWPen       = Join-Path $CursorDir "ryb_pen.cur"
        No          = Join-Path $CursorDir "ryb_no.cur"
        SizeNS      = Join-Path $CursorDir "ryb_ns.cur"
        SizeWE      = Join-Path $CursorDir "ryb_ew.cur"
        SizeNWSE    = Join-Path $CursorDir "ryb_nwse.cur"
        SizeNESW    = Join-Path $CursorDir "ryb_nesw.cur"
        SizeAll     = Join-Path $CursorDir "ryb_move.cur"
        UpArrow     = Join-Path $CursorDir "ryb_up.cur"
        Hand        = Join-Path $CursorDir "ryb_hand.cur"
    }

    Set-ItemProperty -Path $CursorsKey -Name "(default)" -Value "Throwback RYB 85"
    Set-ItemProperty -Path $CursorsKey -Name "Scheme Source" -Value 1 -Type DWord
    foreach ($entry in $map.GetEnumerator()) {
        Set-ItemProperty -Path $CursorsKey -Name $entry.Key -Value $entry.Value -Type String
    }

    if ($Size -gt 0) {
        Set-ItemProperty -Path $CursorsKey -Name "CursorBaseSize" -Value $Size -Type DWord
        New-Item -Path $AccessKey -Force | Out-Null
        $accSize = [int]($Size / 16) - 1
        Set-ItemProperty -Path $AccessKey -Name "CursorSize" -Value $accSize -Type DWord
    }

    $schemeList = ($map.Values) -join ","
    Set-ItemProperty -Path $SchemesKey -Name "Throwback RYB 85" -Value $schemeList -Type String

    # SPI_SETCURSORS (0x0057) with SPIF_UPDATEINIFILE | SPIF_SENDCHANGE (0x03)
    $ok = [ThrowbackRybWin32V2]::SystemParametersInfo(0x0057, 0, [IntPtr]::Zero, 0x03)
    if (-not $ok) {
        Write-Warning "SystemParametersInfo(SPI_SETCURSORS) returned false; cursors may update after sign-out."
    }

    $activeBase = (Get-ItemProperty -Path $CursorsKey -Name "CursorBaseSize" -ErrorAction SilentlyContinue).CursorBaseSize
    Write-Output "Applied Throwback RYB 85 cursors directly (CursorBaseSize=$activeBase)."
    Write-Output "Tip: Resize without resetting via: .\Install-ThrowbackRYB.ps1 -CursorsOnly -CursorSize <32|48|64|80|96|128>"
}

if ($CursorsOnly) {
    $curSrc = Join-Path $PkgSrc "Cursors"
    $curDst = Join-Path $PkgDst "Cursors"
    if (-not (Test-Path $curSrc)) {
        throw "Missing dist\ThrowbackRYB\Cursors. Run scripts\build_stage2_package.py first."
    }
    New-Item -ItemType Directory -Force -Path $curDst | Out-Null
    Copy-Item -Path (Join-Path $curSrc "*") -Destination $curDst -Force
    Set-ThrowbackRybCursors -CursorDir $curDst -Size $CursorSize
    exit 0
}

# Find Windows Terminal settings.json if installed
$TermSettings = Get-ChildItem "$env:LOCALAPPDATA\Packages\Microsoft.WindowsTerminal*\LocalState\settings.json" -ErrorAction SilentlyContinue | Select-Object -First 1

# 1. Idempotent pre-install snapshot (never overwrites original Windows T backup)
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
if (-not (Test-Path $SnapshotPath)) {
    $persProps = Get-ItemProperty -Path $PersKey -ErrorAction SilentlyContinue
    $dwmProps = Get-ItemProperty -Path $DwmKey -ErrorAction SilentlyContinue
    $accProps = Get-ItemProperty -Path $AccentKey -ErrorAction SilentlyContinue
    $curTheme = (Get-ItemProperty -Path $ThemesKey -ErrorAction SilentlyContinue).CurrentTheme

    $accPaletteHex = $null
    if ($accProps -and $accProps.AccentPalette) {
        $accPaletteHex = ([BitConverter]::ToString($accProps.AccentPalette) -replace "-", "")
    }

    $snap = [ordered]@{
        CapturedAt = (Get-Date -Format "o")
        CurrentTheme = $curTheme
        Personalize = [ordered]@{
            AppsUseLightTheme = $persProps.AppsUseLightTheme
            SystemUsesLightTheme = $persProps.SystemUsesLightTheme
            EnableTransparency = $persProps.EnableTransparency
            ColorPrevalence = $persProps.ColorPrevalence
        }
        DWM = [ordered]@{
            AccentColor = $dwmProps.AccentColor
            AccentColorInactive = $dwmProps.AccentColorInactive
            ColorPrevalence = $dwmProps.ColorPrevalence
            EnableWindowColorization = $dwmProps.EnableWindowColorization
        }
        Accent = [ordered]@{
            AccentColorMenu = $accProps.AccentColorMenu
            StartColorMenu = $accProps.StartColorMenu
            AccentPaletteHex = $accPaletteHex
        }
    }
    $snap | ConvertTo-Json -Depth 4 | Set-Content -Path $SnapshotPath -Encoding UTF8
    Write-Output "Saved pre-install snapshot to $SnapshotPath"

    if ($TermSettings -and -not (Test-Path $TermBackupPath)) {
        Copy-Item -Path $TermSettings.FullName -Destination $TermBackupPath -Force
        Write-Output "Backed up Windows Terminal settings.json"
    }
} else {
    Write-Output "Existing backup snapshot kept untouched: $SnapshotPath"
}

# 2. Install assets & both .theme files to %LOCALAPPDATA%\Microsoft\Windows\Themes\
New-Item -ItemType Directory -Force -Path $ThemesDir | Out-Null
if (Test-Path $PkgDst) {
    Remove-Item -Path $PkgDst -Recurse -Force
}
Copy-Item -Path $PkgSrc -Destination $PkgDst -Recurse -Force
Copy-Item -Path $DarkThemeSrc -Destination $DarkThemeDst -Force
Copy-Item -Path $ContrastThemeSrc -Destination $ContrastThemeDst -Force
Write-Output "Installed assets and both .theme files to $ThemesDir"

# 3. Merge Windows Terminal config safely without wiping user profiles or keybindings
if (-not $SkipTerminal -and $TermSettings) {
    $snippetPath = Join-Path $Dist "terminal-throwback-ryb.json"
    if (Test-Path $snippetPath) {
        $snippet = Get-Content -Path $snippetPath -Raw -Encoding UTF8 | ConvertFrom-Json
        $cfg = Get-Content -Path $TermSettings.FullName -Raw -Encoding UTF8 | ConvertFrom-Json

        if (-not $cfg.schemes) {
            $cfg | Add-Member -NotePropertyName "schemes" -NotePropertyValue @() -Force
        }
        $schemes = @($cfg.schemes | Where-Object { $_.name -ne $snippet.scheme.name })
        $schemes += $snippet.scheme
        $cfg.schemes = $schemes

        if (-not $cfg.themes) {
            $cfg | Add-Member -NotePropertyName "themes" -NotePropertyValue @() -Force
        }
        $themes = @($cfg.themes | Where-Object { $_.name -ne $snippet.theme.name })
        $themes += $snippet.theme
        $cfg.themes = $themes

        $cfg | Add-Member -NotePropertyName "theme" -NotePropertyValue $snippet.theme.name -Force

        if (-not $cfg.profiles) {
            $cfg | Add-Member -NotePropertyName "profiles" -NotePropertyValue ([pscustomobject]@{ defaults = [pscustomobject]@{} }) -Force
        }
        if (-not $cfg.profiles.defaults) {
            $cfg.profiles | Add-Member -NotePropertyName "defaults" -NotePropertyValue ([pscustomobject]@{}) -Force
        }
        $cfg.profiles.defaults | Add-Member -NotePropertyName "colorScheme" -NotePropertyValue $snippet.defaults.colorScheme -Force
        $cfg.profiles.defaults | Add-Member -NotePropertyName "font" -NotePropertyValue $snippet.defaults.font -Force

        $cfg | ConvertTo-Json -Depth 12 | Set-Content -Path $TermSettings.FullName -Encoding UTF8
        Write-Output "Merged Throwback RYB 85 scheme & theme into Windows Terminal settings.json"
    }
} elseif ($SkipTerminal) {
    Write-Output "Skipped Windows Terminal merge (-SkipTerminal)"
}

# 4. Activate selected .theme file FIRST so ThemeUI cannot overwrite DWM/Accent colors below
$targetTheme = if ($Variant -eq "Contrast") { $ContrastThemeDst } else { $DarkThemeDst }
Start-Process -FilePath $targetTheme
Start-Sleep -Seconds 3

# 5. Apply Windows 11 personalization AFTER theme activation
#    (Solid Cobalt taskbar + Crimson active titlebar + Panel Cobalt inactive window border)
New-Item -Path $PersKey -Force | Out-Null
New-Item -Path $DwmKey -Force | Out-Null
New-Item -Path $AccentKey -Force | Out-Null

$appsLight = if ($LightApps) { 1 } else { 0 }
Set-ItemProperty -Path $PersKey -Name "SystemUsesLightTheme" -Value 0 -Type DWord
Set-ItemProperty -Path $PersKey -Name "AppsUseLightTheme" -Value $appsLight -Type DWord
Set-ItemProperty -Path $PersKey -Name "EnableTransparency" -Value 0 -Type DWord
Set-ItemProperty -Path $PersKey -Name "ColorPrevalence" -Value 1 -Type DWord

# Titlebar Crimson (#C8123B -> ABGR 0xFF3B12C8) for active titlebars/borders
Set-ItemProperty -Path $DwmKey -Name "ColorPrevalence" -Value 1 -Type DWord
Set-ItemProperty -Path $DwmKey -Name "AccentColor" -Value 0xFF3B12C8 -Type DWord
# Panel Cobalt (#0B1B4D -> 0x00BBGGRR = 0x004D1B0B) for inactive/unselected window borders & titlebars
Set-ItemProperty -Path $DwmKey -Name "AccentColorInactive" -Value 0x004D1B0B -Type DWord

# Royal Cobalt (#0031A7 -> ABGR 0xFFA73100) for Start/taskbar accent menu & palette
Set-ItemProperty -Path $AccentKey -Name "AccentColorMenu" -Value 0xFFA73100 -Type DWord
Set-ItemProperty -Path $AccentKey -Name "StartColorMenu" -Value 0xFFA73100 -Type DWord
[byte[]]$cobaltPalette = @(
    0x78, 0x9C, 0xF0, 0x00,  # brightest
    0x4B, 0x78, 0xE8, 0x00,
    0x2A, 0x52, 0xC8, 0x00,
    0x00, 0x31, 0xA7, 0x00,  # primary Royal Cobalt
    0x0B, 0x24, 0x80, 0x00,
    0x0B, 0x1B, 0x4D, 0x00,
    0x06, 0x10, 0x30, 0x00,
    0x06, 0x0A, 0x18, 0x00   # darkest
)
Set-ItemProperty -Path $AccentKey -Name "AccentPalette" -Value $cobaltPalette -Type Binary

# 6. Force-apply all 15 Throwback RYB cursors directly (overrides Accessibility *_eoa.cur)
Set-ThrowbackRybCursors -CursorDir (Join-Path $PkgDst "Cursors") -Size $CursorSize

# 7. Broadcast DWM & ImmersiveColorSet updates so active/inactive window borders refresh immediately
$res = [UIntPtr]::Zero
[ThrowbackRybWin32V2]::SendMessageTimeout([IntPtr]0xffff, 0x001A, [UIntPtr]::Zero, "ImmersiveColorSet", 0x0002, 2000, [ref]$res) | Out-Null
[ThrowbackRybWin32V2]::SendMessageTimeout([IntPtr]0xffff, 0x0320, [UIntPtr]::Zero, [IntPtr]::Zero, 0x0002, 2000, [ref]$res) | Out-Null
RUNDLL32.EXE user32.dll,UpdatePerUserSystemParameters 1, True | Out-Null

Write-Output "Activated: $targetTheme"
Write-Output "Tip: Run .\Restore-WindowsT.ps1 anytime to roll back completely."
