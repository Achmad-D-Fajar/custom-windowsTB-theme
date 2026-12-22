# Throwback RYB 85 — Custom Native Windows 11 Theme

A zero-third-party-software **Windows 11 native theme suite** inspired by the 1985 Microsoft Throwback wallpapers (anchored to the 3-Floppy RYB palette). Includes dual native themes (**Aero Dark** + optional **Flat Contrast**), a portable `.deskthemepack`, matching **Windows Terminal** scheme & UI theme, an interactive local preview page, and 1-click user-level install & rollback scripts.

## What's Included

- **Dual Native `.theme` Files (`dist/`):**
  - `Throwback RYB Dark.theme` — Daily-driver Aero Dark (`AppMode=Dark`, `SystemMode=Dark`, solid Royal Cobalt taskbar, Crimson active titlebars, and Panel Cobalt `#0B1B4D` inactive window borders via `AccentColorInactive`)
  - `Throwback RYB Contrast.theme` — Optional 80s Flat Contrast variant (`AeroLite.msstyles`, `HighContrast=1`) with exact RGB colors (deep `#061030` canvas, `#C8123B` crimson titlebars, `#0031A7` cobalt selections, `#F5C368` amber frames & button text, `#00B0EC` cyan hyperlinks)
- **Portable Archive:** `dist/Throwback-RYB-Dark.deskthemepack` (`13.04 MB`, 37 bundled files — double-click to install on any Windows 10/11 PC)
- **Windows Terminal:** `dist/terminal-throwback-ryb.json` (matching `Throwback RYB 85` color scheme, window/tab theme with `useMica: false`, `Cascadia Mono`)
- **8 Multi-Size Icons (`16, 32, 48, 64, 128, 256` px):** Authentic Windows 98 icons remapped to the RYB palette with a tidied `+1px` `#060A18` exterior outline
- **15 Native Multi-Resolution Sharp Cursors (`32, 48, 64, 80, 96, 128` px static; `32, 48, 64, 80, 96` px animated):** Rendered natively at every size with razor-sharp 1px pointer/arrow/pen tips, smooth true curves, safe canvas margins, uncompressed 32-bit BGRA DIBs, exact native hotspots, and **12-frame rotating hourglass animations** (`ryb_working.ani` & `ryb_busy.ani`)
- **5 4K Wallpapers (`3840×2160`):** Slideshow starting on the 3-Floppy wallpaper
- **Calm Sound Scheme (8 bundled WAVs, `44.1 kHz, 16-bit PCM`):** 7 quiet active cues (`ChangeTheme`, `MailBeep`, `SystemNotification`, `DeviceConnect`, `DeviceDisconnect`, `CriticalBatteryAlarm`/`SystemHand`, `WindowsUAC`, `EmptyRecycleBin`) with kept FM cues attenuated to `RMS=0.012` and noisy UI/window/menu events explicitly silenced
- **Interactive Local Preview:** Open `preview/index.html` in your browser to test the live Aero Dark / Flat Contrast / Light Apps desktop simulator, wallpapers, cursor pad, icons, and soundboard

## Previews

### Icons (`This PC`, `User Files`, `Network`, `Recycle Bin`, and Bonus Folders)
![Throwback RYB 85 Icons](preview/assets/contact_icons.png)

### Cursors (All 15 States on Dark & Light Surfaces)
![Throwback RYB 85 Cursors](preview/assets/contact_cursors.png)

### Native 80×80 Cursor Sharpness Check
![Throwback RYB 85 Cursors at 80px](preview/assets/qa_cursors_80px.png)

### 12-Frame Animated Hourglasses (`ryb_working.ani` & `ryb_busy.ani`)
![Throwback RYB 85 Hourglass Frames](preview/assets/qa_hourglass_frames.png)

## Color Palette (`palette.json`)

| Role | Hex | Contrast RGB | Usage |
| --- | --- | --- | --- |
| Deep CRT Canvas | `#061030` | `6 16 48` | Window ground, Terminal BG |
| Panel Cobalt | `#0B1B4D` | `11 27 77` | Elevated panels, buttons, menus, inactive window border (`AccentColorInactive`) |
| Royal Cobalt | `#0031A7` | `0 49 167` | Solid taskbar, Start, selection highlight |
| Cobalt Rule | `#2A52C8` | `42 82 200` | Inactive borders, inner dividers |
| Titlebar Crimson | `#C8123B` | `200 18 59` | Active window titlebar & border |
| Floppy Crimson | `#D80E3E` | `216 14 62` | Help/No/Pen cursors, Red folder, ANSI Red |
| Amber Gold | `#F5C368` | `245 195 104` | UI signal, Contrast frame & button text |
| Canary Link | `#FFD447` | `255 212 71` | Aero dark hyperlinks, hourglass sand |
| Electric Cyan | `#00B0EC` | `0 176 236` | Contrast hyperlinks, resize cursors, bin arrows |
| Warm Paper | `#F4F2E8` | `244 242 232` | Primary light text, arrow pointer fill |
| Outline Ink | `#060A18` | `6 10 24` | Crisp outer borders on icons & cursors |

## Quick Start

No administrator rights are required.

```powershell
# Apply Aero Dark + Windows Terminal (automatically backs up your current setup first)
powershell -ExecutionPolicy Bypass -File .\Install-ThrowbackRYB.ps1

# Optional variants / flags:
powershell -ExecutionPolicy Bypass -File .\Install-ThrowbackRYB.ps1 -Variant Contrast
powershell -ExecutionPolicy Bypass -File .\Install-ThrowbackRYB.ps1 -LightApps
powershell -ExecutionPolicy Bypass -File .\Install-ThrowbackRYB.ps1 -SkipTerminal

# Resize cursors cleanly without Windows resetting them to default (*_eoa.cur):
powershell -ExecutionPolicy Bypass -File .\Install-ThrowbackRYB.ps1 -CursorsOnly -CursorSize 64

# Roll back completely to your backed-up setup anytime:
powershell -ExecutionPolicy Bypass -File .\Restore-WindowsT.ps1
```

> **Note on Windows 11 cursor size:** Using the Settings → Accessibility → Mouse pointer size slider overwrites custom schemes with default `*_eoa.cur` pointers. Use `-CursorsOnly -CursorSize <32|48|64|80|96|128>` (or re-run `Install-ThrowbackRYB.ps1`) to resize while keeping Throwback RYB cursors. The scheme is also saved as **Throwback RYB 85** under Control Panel → Mouse → Pointers.

You can also install the core Aero Dark theme without modifying Windows Terminal or registry accent toggles by double-clicking `dist/Throwback-RYB-Dark.deskthemepack`.

## Rebuilding Assets

```powershell
# Revert bold +1px outline experiment back to thin 1px outlines (optional)
python .\scripts\apply_bold_outline_experiment.py --restore

# Recompile binary .cur/.ani/.ico, .theme files, and Terminal JSON
python .\scripts\build_stage2_package.py

# Rebuild portable .deskthemepack via native makecab.exe
powershell -ExecutionPolicy Bypass -File .\scripts\build_themepack.ps1
```
