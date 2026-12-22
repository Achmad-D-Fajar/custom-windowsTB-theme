# 1-click rollback script to restore pre-install Windows T state (no Admin required)
$ErrorActionPreference = "Stop"

$Root = $PSScriptRoot
$BackupDir = Join-Path $Root "backup"
$SnapshotPath = Join-Path $BackupDir "pre-install-snapshot.json"
$TermBackupPath = Join-Path $BackupDir "terminal-settings.backup.json"
$FallbackTheme = Join-Path $env:LOCALAPPDATA "Microsoft\Windows\Themes\Windows T\Windows T.theme"

$PersKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
$DwmKey = "HKCU:\Software\Microsoft\Windows\DWM"
$AccentKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Accent"

if (Test-Path $SnapshotPath) {
    $snap = Get-Content -Path $SnapshotPath -Raw -Encoding UTF8 | ConvertFrom-Json

    if ($snap.Personalize) {
        foreach ($prop in @("AppsUseLightTheme", "SystemUsesLightTheme", "EnableTransparency", "ColorPrevalence")) {
            $val = $snap.Personalize.$prop
            if ($null -ne $val) {
                Set-ItemProperty -Path $PersKey -Name $prop -Value ([int]$val) -Type DWord
            }
        }
    }

    if ($snap.DWM) {
        foreach ($prop in @("AccentColor", "ColorPrevalence", "EnableWindowColorization")) {
            $val = $snap.DWM.$prop
            if ($null -ne $val) {
                Set-ItemProperty -Path $DwmKey -Name $prop -Value ([int64]$val) -Type DWord
            }
        }
        if ($snap.DWM.PSObject.Properties["AccentColorInactive"] -and $null -ne $snap.DWM.AccentColorInactive) {
            Set-ItemProperty -Path $DwmKey -Name "AccentColorInactive" -Value ([int64]$snap.DWM.AccentColorInactive) -Type DWord
        } else {
            Remove-ItemProperty -Path $DwmKey -Name "AccentColorInactive" -ErrorAction SilentlyContinue
        }
    }

    if ($snap.Accent) {
        foreach ($prop in @("AccentColorMenu", "StartColorMenu")) {
            $val = $snap.Accent.$prop
            if ($null -ne $val) {
                Set-ItemProperty -Path $AccentKey -Name $prop -Value ([int64]$val) -Type DWord
            }
        }
        if ($snap.Accent.AccentPaletteHex) {
            $hex = [string]$snap.Accent.AccentPaletteHex
            $bytes = New-Object byte[] ($hex.Length / 2)
            for ($i = 0; $i -lt $bytes.Length; $i++) {
                $bytes[$i] = [Convert]::ToByte($hex.Substring($i * 2, 2), 16)
            }
            Set-ItemProperty -Path $AccentKey -Name "AccentPalette" -Value $bytes -Type Binary
        }
    }

    $restoreTheme = if ($snap.CurrentTheme -and (Test-Path $snap.CurrentTheme)) { $snap.CurrentTheme } else { $FallbackTheme }
    Write-Output "Restored registry personalization from snapshot."
} else {
    # Exact pre-Stage-1 fallback values recorded for this PC
    Set-ItemProperty -Path $PersKey -Name "AppsUseLightTheme" -Value 1 -Type DWord
    Set-ItemProperty -Path $PersKey -Name "SystemUsesLightTheme" -Value 0 -Type DWord
    Set-ItemProperty -Path $PersKey -Name "EnableTransparency" -Value 1 -Type DWord
    Set-ItemProperty -Path $PersKey -Name "ColorPrevalence" -Value 0 -Type DWord
    Set-ItemProperty -Path $DwmKey -Name "ColorPrevalence" -Value 1 -Type DWord
    $restoreTheme = $FallbackTheme
    Write-Output "No snapshot found; applied recorded pre-Stage-1 Windows T defaults."
}

# Restore Windows Terminal settings.json if backed up
$TermSettings = Get-ChildItem "$env:LOCALAPPDATA\Packages\Microsoft.WindowsTerminal*\LocalState\settings.json" -ErrorAction SilentlyContinue | Select-Object -First 1
if ((Test-Path $TermBackupPath) -and $TermSettings) {
    Copy-Item -Path $TermBackupPath -Destination $TermSettings.FullName -Force
    Write-Output "Restored Windows Terminal settings.json from backup."
}

# Clean up registered Throwback RYB 85 cursor scheme
Remove-ItemProperty -Path "HKCU:\Control Panel\Cursors\Schemes" -Name "Throwback RYB 85" -ErrorAction SilentlyContinue

if (Test-Path $restoreTheme) {
    Start-Process -FilePath $restoreTheme
    Start-Sleep -Seconds 2
    if (-not ([System.Management.Automation.PSTypeName]"ThrowbackRybWin32RestoreV2").Type) {
        Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class ThrowbackRybWin32RestoreV2 {
    [DllImport("user32.dll", SetLastError = true, CharSet = CharSet.Auto)]
    public static extern IntPtr SendMessageTimeout(
        IntPtr hWnd, uint Msg, UIntPtr wParam, string lParam,
        uint fuFlags, uint uTimeout, out UIntPtr lpdwResult);
    [DllImport("user32.dll", SetLastError = true)]
    public static extern bool SystemParametersInfo(
        uint uiAction, uint uiParam, IntPtr pvParam, uint fWinIni);
}
"@
    }
    $res = [UIntPtr]::Zero
    [ThrowbackRybWin32RestoreV2]::SendMessageTimeout([IntPtr]0xffff, 0x001A, [UIntPtr]::Zero, "ImmersiveColorSet", 0x0002, 2000, [ref]$res) | Out-Null
    [ThrowbackRybWin32RestoreV2]::SystemParametersInfo(0x0057, 0, [IntPtr]::Zero, 0x03) | Out-Null
    RUNDLL32.EXE user32.dll,UpdatePerUserSystemParameters 1, True | Out-Null
    Write-Output "Restored theme: $restoreTheme"
} else {
    Write-Warning "Could not locate theme file to re-apply: $restoreTheme"
}
