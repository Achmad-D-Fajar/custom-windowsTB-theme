"""Stage 2 Compiler & Packager for Throwback RYB 85 (Native Windows 11 Theme Suite).

Uses the user-approved Stage 1 assets:
  - preview/assets/icons/native48/*.png    (tidied bold-outlined 50x50 Win98 icons)
  - preview/assets/cursors/*_32.png        (sharp 1px-outlined 32x32 Win98 cursors)
  - preview/assets/cursors/frames/*.png    (12-frame rotating hourglasses)
  - preview/assets/cursors/manifest.json   (verified hotspots)
  - preview/assets/sounds/*.wav            (8 calm stereo 16-bit 44.1 kHz WAVs bundled)
  - C:\\Users\\user\\AppData\\Local\\Microsoft\\Windows\\Themes\\Windows T\\DesktopBackground\\* (4K originals)
  - palette.json                           (single-source token definitions)

Produces in dist/:
  - dist/ThrowbackRYB/Cursors/*.cur, *.ani (15 multi-size 32/48/64/80/96[/128] uncompressed 32-bit DIB cursors)
  - dist/ThrowbackRYB/Icons/*.ico          (8 multi-size 16/32/48/64/128/256 icons)
  - dist/ThrowbackRYB/DesktopBackground/*  (5 full 3840x2160 wallpapers in order)
  - dist/ThrowbackRYB/Sounds/*.wav         (8 calm stereo 44.1 kHz WAVs)
  - dist/Throwback RYB Dark.theme          (Aero Dark theme referencing %LOCALAPPDATA%)
  - dist/Throwback RYB Contrast.theme      (Flat Contrast theme referencing %LOCALAPPDATA%)
  - dist/_cab_stage/Throwback RYB Dark.theme (relative paths for .deskthemepack)
  - dist/terminal-throwback-ryb.json       (Windows Terminal scheme, UI theme, and defaults)
  - preview/assets/qa_cursors_80px.png     (all 15 compiled cursors rendered at native 80x80)

Does NOT modify any live Windows files, registry keys, or Terminal settings.
"""

from __future__ import annotations

import io
import json
import shutil
import struct
import sys
import uuid
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
from build_win98_ryb_cursors import render_cursor_at_size

ROOT = Path(__file__).resolve().parent.parent
PREVIEW_ASSETS = ROOT / "preview" / "assets"
ICONS_SRC = PREVIEW_ASSETS / "icons" / "native48"
CURSORS_SRC = PREVIEW_ASSETS / "cursors"
FRAMES_SRC = CURSORS_SRC / "frames"
SOUNDS_SRC = PREVIEW_ASSETS / "sounds"

WIN_T_BG = Path(r"C:\Users\user\AppData\Local\Microsoft\Windows\Themes\Windows T\DesktopBackground")
DIST = ROOT / "dist"
PKG_ROOT = DIST / "ThrowbackRYB"
CAB_STAGE = DIST / "_cab_stage"

WALLPAPER_MAP = [
    ("01_floppydisks.jpg", "02 micros_1985_wallpapers_final_floppydisks.jpg"),
    ("02_computer.jpg", "01 micros_1985_wallpapers_final_computer.jpg"),
    ("03_pattern.jpg", "08 micros_1985_wallpapers_final_pattern.jpg"),
    ("04_interface.jpg", "04 micros_1985_wallpapers_interface.jpg"),
    ("05_logopattern.jpg", "06 micros_1985_wallpapers_final_logopattern.jpg"),
]

INK = (6, 10, 24, 255)
CUR_SIZES = (32, 48, 64, 80, 96, 128)
ANI_SIZES = (32, 48, 64, 80, 96)

KEPT_SOUNDS = (
    "s_31_startup_version.wav",
    "s_ding2.wav",
    "s_windows_default2.wav",
    "s_windows_pop-up_blocked2.wav",
    "s_windows_restore2.wav",
    "ryb_usb_in.wav",
    "ryb_usb_out.wav",
    "ryb_recycle.wav",
)

# Stable deterministic GUIDs so re-installing updates cleanly without duplicating theme entries
THEME_GUID_DARK = "{" + str(uuid.uuid5(uuid.NAMESPACE_DNS, "throwback-ryb-85-dark.local")).upper() + "}"
THEME_GUID_CONTRAST = "{" + str(uuid.uuid5(uuid.NAMESPACE_DNS, "throwback-ryb-85-contrast.local")).upper() + "}"


# ---------------------------------------------------------------------------
# Binary DIB / CUR / ANI / ICO Encoders
# ---------------------------------------------------------------------------

def encode_dib_32bpp(img: Image.Image) -> bytes:
    """Encode an RGBA square image as uncompressed bottom-up 32-bit BGRA DIB + 1bpp AND mask."""
    rgba = np.array(img.convert("RGBA"), dtype=np.uint8)
    h, w, _ = rgba.shape
    assert w == h, f"Expected square image, got {w}x{h}"

    # Bottom-up BGRA XOR bitmap (zero RGB for fully transparent pixels for clean legacy rendering)
    xor_arr = np.zeros((h, w, 4), dtype=np.uint8)
    src_bu = rgba[::-1, :, :]  # bottom-up
    vis = src_bu[:, :, 3] > 0
    xor_arr[:, :, 0] = np.where(vis, src_bu[:, :, 2], 0)  # B
    xor_arr[:, :, 1] = np.where(vis, src_bu[:, :, 1], 0)  # G
    xor_arr[:, :, 2] = np.where(vis, src_bu[:, :, 0], 0)  # R
    xor_arr[:, :, 3] = src_bu[:, :, 3]                    # A
    xor_bytes = xor_arr.tobytes()

    # Bottom-up 1bpp AND mask, rows padded to 4-byte DWORD boundary (AND=1 where A==0)
    and_row_bytes = ((w + 31) // 32) * 4
    and_buf = bytearray(and_row_bytes * h)
    for y in range(h):
        row_off = y * and_row_bytes
        for x in range(w):
            if src_bu[y, x, 3] == 0:
                byte_idx = row_off + (x >> 3)
                bit_mask = 0x80 >> (x & 7)
                and_buf[byte_idx] |= bit_mask
    and_bytes = bytes(and_buf)

    # BITMAPINFOHEADER (40 bytes): biHeight is 2 * h (XOR + AND)
    header = struct.pack(
        "<IIIHHIIIIII",
        40,                         # biSize
        w,                          # biWidth
        h * 2,                      # biHeight (XOR + AND)
        1,                          # biPlanes
        32,                         # biBitCount
        0,                          # biCompression (BI_RGB)
        len(xor_bytes) + len(and_bytes),  # biSizeImage
        0, 0, 0, 0,                 # ppm X/Y, clrUsed, clrImportant
    )
    return header + xor_bytes + and_bytes


def encode_png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.convert("RGBA").save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def ensure_sharp_ink_rim(img: Image.Image) -> Image.Image:
    """Force every opaque pixel 4-adjacent to transparency to crisp #060A18 INK."""
    rgba = np.array(img.convert("RGBA"), dtype=np.uint8)
    op = rgba[:, :, 3] > 0
    tr = ~op
    adj = np.zeros_like(op)
    adj[1:] |= tr[:-1]
    adj[:-1] |= tr[1:]
    adj[:, 1:] |= tr[:, :-1]
    adj[:, :-1] |= tr[:, 1:]
    rim = op & adj
    rgba[rim, 0] = INK[0]
    rgba[rim, 1] = INK[1]
    rgba[rim, 2] = INK[2]
    rgba[rim, 3] = 255
    return Image.fromarray(rgba, mode="RGBA")


def scale_cursor_sharp(img32: Image.Image, target_size: int) -> Image.Image:
    """Scale a 32x32 cursor sharply using NEAREST + binary alpha + crisp INK rim on fractional scales."""
    src = img32.convert("RGBA")
    arr = np.array(src, dtype=np.uint8)
    alpha = np.where(arr[:, :, 3] >= 128, 255, 0).astype(np.uint8)
    arr[:, :, 3] = alpha
    clean32 = Image.fromarray(arr, mode="RGBA")
    if target_size == 32:
        return clean32
    scaled = clean32.resize((target_size, target_size), Image.Resampling.NEAREST)
    s_arr = np.array(scaled, dtype=np.uint8)
    s_arr[:, :, 3] = np.where(s_arr[:, :, 3] >= 128, 255, 0).astype(np.uint8)
    out = Image.fromarray(s_arr, mode="RGBA")
    if target_size % 32 != 0:
        out = ensure_sharp_ink_rim(out)
    return out


def encode_cur_bytes(img32: Image.Image, hx: int, hy: int, sizes: tuple[int, ...] = CUR_SIZES) -> bytes:
    """Encode multi-size Windows .cur (idType=2) with sharp uncompressed 32bpp DIBs & scaled hotspots."""
    payloads: list[tuple[int, int, int, int, bytes]] = []
    for sz in sizes:
        scale = sz / 32.0
        im = scale_cursor_sharp(img32, sz)
        shx = max(0, min(sz - 1, int(round(hx * scale))))
        shy = max(0, min(sz - 1, int(round(hy * scale))))
        dib = encode_dib_32bpp(im)
        payloads.append((sz, sz, shx, shy, dib))

    out = bytearray()
    out += struct.pack("<HHH", 0, 2, len(payloads))  # ICONDIR (idType=2 for CUR)
    offset = 6 + 16 * len(payloads)
    for w, h, shx, shy, data in payloads:
        bw = 0 if w >= 256 else w
        bh = 0 if h >= 256 else h
        out += struct.pack("<BBBBHHII", bw, bh, 0, 0, shx, shy, len(data), offset)
        offset += len(data)
    for _w, _h, _hx, _hy, data in payloads:
        out += data
    return bytes(out)


def encode_ani_bytes(frames32: list[Image.Image], hx: int, hy: int, jiffies: int = 7) -> bytes:
    """Encode RIFF ACON .ani containing multi-size (32/48/64/80/96) sharp .cur frame chunks."""
    n = len(frames32)
    anih_data = struct.pack(
        "<IIIIIIIII",
        36,   # cbSize
        n,    # nFrames
        n,    # nSteps
        0,    # cx (unused with bfAttributes=1)
        0,    # cy
        0,    # cBitCount
        0,    # cPlanes
        jiffies,  # iDispRate (1 jiffy = 1/60s -> 7 = ~117ms)
        1,    # bfAttributes (AF_ICON)
    )
    anih_chunk = b"anih" + struct.pack("<I", len(anih_data)) + anih_data

    fram_body = bytearray(b"fram")
    for fr in frames32:
        cur_data = encode_cur_bytes(fr, hx, hy, sizes=ANI_SIZES)
        fram_body += b"icon" + struct.pack("<I", len(cur_data)) + cur_data
        if len(cur_data) & 1:
            fram_body += b"\x00"  # RIFF word-alignment pad
    fram_list = b"LIST" + struct.pack("<I", len(fram_body)) + bytes(fram_body)

    acon_body = b"ACON" + anih_chunk + fram_list
    return b"RIFF" + struct.pack("<I", len(acon_body)) + acon_body


def fit_square_rgba(src: Image.Image, target: int, resample: Image.Resampling) -> Image.Image:
    im = src.convert("RGBA")
    if im.width == target and im.height == target:
        return im
    # Keep proportional margin cleanly
    inner = int(round(target * (250 / 256))) if target >= 128 else target
    resized = im.resize((inner, inner), resample)
    canvas = Image.new("RGBA", (target, target), (0, 0, 0, 0))
    off = (target - inner) // 2
    canvas.alpha_composite(resized, (off, off))
    return canvas


def encode_ico_bytes(src50: Image.Image) -> bytes:
    """Encode multi-size Windows .ico (idType=1) with 16/32/48/64 DIB + 128/256 PNG."""
    entries: list[tuple[int, int, bytes]] = []
    # Small/classic sizes as uncompressed 32-bit DIBs for max Windows compatibility
    for sz in (16, 32, 48, 64):
        im = fit_square_rgba(src50, sz, Image.Resampling.LANCZOS)
        entries.append((sz, sz, encode_dib_32bpp(im)))
    # 128px crisp NEAREST/LANCZOS PNG
    im128 = fit_square_rgba(src50, 128, Image.Resampling.LANCZOS)
    entries.append((128, 128, encode_png_bytes(im128)))
    # 256px exact 5x integer NEAREST (50*5 = 250 centered on 256x256)
    up250 = src50.convert("RGBA").resize((250, 250), Image.Resampling.NEAREST)
    im256 = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    im256.alpha_composite(up250, (3, 3))
    entries.append((256, 256, encode_png_bytes(im256)))

    out = bytearray()
    out += struct.pack("<HHH", 0, 1, len(entries))  # ICONDIR (idType=1 for ICO)
    offset = 6 + 16 * len(entries)
    for w, h, data in entries:
        bw = 0 if w >= 256 else w
        bh = 0 if h >= 256 else h
        out += struct.pack("<BBBBHHII", bw, bh, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    for _w, _h, data in entries:
        out += data
    return bytes(out)


# ---------------------------------------------------------------------------
# Builders
# ---------------------------------------------------------------------------

def encode_cur_native(name: str, sizes: tuple[int, ...] = CUR_SIZES) -> bytes:
    """Encode multi-size Windows .cur (idType=2) using natively rendered sharp frames."""
    payloads: list[tuple[int, int, int, int, bytes]] = []
    for sz in sizes:
        hx, hy, frames = render_cursor_at_size(name, sz)
        im = frames[0]
        dib = encode_dib_32bpp(im)
        payloads.append((sz, sz, hx, hy, dib))

    out = bytearray()
    out += struct.pack("<HHH", 0, 2, len(payloads))  # ICONDIR (idType=2 for CUR)
    offset = 6 + 16 * len(payloads)
    for w, h, shx, shy, data in payloads:
        bw = 0 if w >= 256 else w
        bh = 0 if h >= 256 else h
        out += struct.pack("<BBBBHHII", bw, bh, 0, 0, shx, shy, len(data), offset)
        offset += len(data)
    for _w, _h, _hx, _hy, data in payloads:
        out += data
    return bytes(out)


def encode_ani_native(name: str, sizes: tuple[int, ...] = ANI_SIZES, jiffies: int = 7) -> bytes:
    """Encode RIFF ACON .ani containing multi-size natively rendered sharp .cur frame chunks."""
    by_size: dict[int, tuple[int, int, list[Image.Image]]] = {}
    n = 0
    for sz in sizes:
        hx, hy, frames = render_cursor_at_size(name, sz)
        by_size[sz] = (hx, hy, frames)
        if n == 0:
            n = len(frames)
        else:
            assert len(frames) == n, f"Frame count mismatch for {name}@{sz}"

    anih_data = struct.pack(
        "<IIIIIIIII",
        36,   # cbSize
        n,    # nFrames
        n,    # nSteps
        0,    # cx (unused with bfAttributes=1)
        0,    # cy
        0,    # cBitCount
        0,    # cPlanes
        jiffies,  # iDispRate (1 jiffy = 1/60s -> 7 = ~117ms)
        1,    # bfAttributes (AF_ICON)
    )
    anih_chunk = b"anih" + struct.pack("<I", len(anih_data)) + anih_data

    fram_body = bytearray(b"fram")
    for frame_idx in range(n):
        payloads: list[tuple[int, int, int, int, bytes]] = []
        for sz in sizes:
            hx, hy, frames = by_size[sz]
            dib = encode_dib_32bpp(frames[frame_idx])
            payloads.append((sz, sz, hx, hy, dib))
        cur_out = bytearray()
        cur_out += struct.pack("<HHH", 0, 2, len(payloads))
        offset = 6 + 16 * len(payloads)
        for w, h, shx, shy, data in payloads:
            bw = 0 if w >= 256 else w
            bh = 0 if h >= 256 else h
            cur_out += struct.pack("<BBBBHHII", bw, bh, 0, 0, shx, shy, len(data), offset)
            offset += len(data)
        for _w, _h, _hx, _hy, data in payloads:
            cur_out += data
        cur_data = bytes(cur_out)
        fram_body += b"icon" + struct.pack("<I", len(cur_data)) + cur_data
        if len(cur_data) & 1:
            fram_body += b"\x00"  # RIFF word-alignment pad
    fram_list = b"LIST" + struct.pack("<I", len(fram_body)) + bytes(fram_body)

    acon_body = b"ACON" + anih_chunk + fram_list
    return b"RIFF" + struct.pack("<I", len(acon_body)) + acon_body


def build_cursors() -> list[str]:
    out_dir = PKG_ROOT / "Cursors"
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((CURSORS_SRC / "manifest.json").read_text(encoding="utf-8"))
    built = []
    for c in manifest:
        name = c["name"]
        if c["animated"]:
            ani_bytes = encode_ani_native(name, sizes=ANI_SIZES, jiffies=7)
            assert len(ani_bytes) <= 2 * 1024 * 1024, f"{name}.ani exceeded 2 MB: {len(ani_bytes)}"
            dst = out_dir / f"{name}.ani"
            dst.write_bytes(ani_bytes)
            built.append(dst.name)
        else:
            cur_bytes = encode_cur_native(name, sizes=CUR_SIZES)
            dst = out_dir / f"{name}.cur"
            dst.write_bytes(cur_bytes)
            built.append(dst.name)
    export_qa_cursors_80px(manifest)
    return built


def export_qa_cursors_80px(manifest: list[dict]) -> Path:
    """Render all 15 native 80x80 cursors on split dark/light halves + 4x zoomed closeups."""
    cols, rows = 5, 3
    cell_w, cell_h = 200, 128
    zoom_h = 152
    pad = 16
    sheet_w = cols * cell_w + (cols + 1) * pad
    sheet_h = rows * cell_h + (rows + 1) * pad + zoom_h + pad
    dark_bg = (6, 16, 48, 255)       # #061030
    light_bg = (244, 242, 232, 255)  # #F4F2E8
    rule = (42, 82, 200, 255)        # #2A52C8
    sheet = Image.new("RGBA", (sheet_w, sheet_h), (11, 27, 77, 255))
    draw = ImageDraw.Draw(sheet)

    rendered80: dict[str, tuple[int, int, Image.Image]] = {}
    for idx, c in enumerate(manifest):
        name = c["name"]
        col = idx % cols
        row = idx // cols
        x0 = pad + col * (cell_w + pad)
        y0 = pad + row * (cell_h + pad)
        half_w = cell_w // 2
        draw.rectangle([x0, y0, x0 + half_w - 1, y0 + cell_h - 1], fill=dark_bg)
        draw.rectangle([x0 + half_w, y0, x0 + cell_w - 1, y0 + cell_h - 1], fill=light_bg)
        draw.rectangle([x0, y0, x0 + cell_w - 1, y0 + cell_h - 1], outline=rule, width=1)

        hx80, hy80, frames80 = render_cursor_at_size(name, 80)
        disp_idx = 2 if c["animated"] and len(frames80) > 2 else 0
        cur80 = frames80[disp_idx]
        rendered80[name] = (hx80, hy80, cur80)

        cy = y0 + 14
        sheet.alpha_composite(cur80, (x0 + (half_w - 80) // 2, cy))
        sheet.alpha_composite(cur80, (x0 + half_w + (half_w - 80) // 2, cy))
        draw.text((x0 + 8, y0 + cell_h - 20), f"{name} (80px)", fill=(244, 242, 232, 255))
        draw.text((x0 + half_w + 8, y0 + cell_h - 20), f"{hx80},{hy80}", fill=(6, 16, 48, 255))

    # Bottom row: 4x zoomed detail closeups of critical tips/curves/corners
    zoom_specs = [
        ("ryb_arrow", (0, 2, 30, 32), "arrow tip 4x"),
        ("ryb_hand", (10, 0, 40, 30), "hand top 4x"),
        ("ryb_no", (4, 4, 34, 34), "no curve 4x"),
        ("ryb_nwse", (4, 4, 34, 34), "nwse tip 4x"),
        ("ryb_pen", (0, 0, 30, 30), "pen nib 4x"),
    ]
    zy0 = pad + rows * (cell_h + pad)
    for col, (zname, crop_box, zlabel) in enumerate(zoom_specs):
        x0 = pad + col * (cell_w + pad)
        draw.rectangle([x0, zy0, x0 + cell_w - 1, zy0 + zoom_h - 1], fill=light_bg, outline=rule, width=1)
        _hx, _hy, im80 = rendered80[zname]
        patch = im80.crop(crop_box).resize((120, 120), Image.Resampling.NEAREST)
        sheet.alpha_composite(patch, (x0 + (cell_w - 120) // 2, zy0 + 6))
        draw.rectangle([x0, zy0 + zoom_h - 24, x0 + cell_w - 1, zy0 + zoom_h - 1], fill=dark_bg)
        draw.text((x0 + 8, zy0 + zoom_h - 18), zlabel, fill=(244, 242, 232, 255))

    out_path = PREVIEW_ASSETS / "qa_cursors_80px.png"
    sheet.save(out_path, format="PNG")
    return out_path


def build_icons() -> list[str]:
    out_dir = PKG_ROOT / "Icons"
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((PREVIEW_ASSETS / "icons" / "manifest.json").read_text(encoding="utf-8"))
    built = []
    for ic in manifest:
        src = ICONS_SRC / ic["file"]
        stem = Path(ic["file"]).stem
        with Image.open(src) as im:
            ico_bytes = encode_ico_bytes(im.convert("RGBA"))
        dst = out_dir / f"{stem}.ico"
        dst.write_bytes(ico_bytes)
        built.append(dst.name)
    return built


def copy_wallpapers() -> list[str]:
    out_dir = PKG_ROOT / "DesktopBackground"
    out_dir.mkdir(parents=True, exist_ok=True)
    copied = []
    for dst_name, src_name in WALLPAPER_MAP:
        src = WIN_T_BG / src_name
        if not src.exists():
            raise FileNotFoundError(f"Missing 4K wallpaper: {src}")
        shutil.copy2(src, out_dir / dst_name)
        copied.append(dst_name)
    return copied


def copy_sounds() -> list[str]:
    out_dir = PKG_ROOT / "Sounds"
    out_dir.mkdir(parents=True, exist_ok=True)
    copied = []
    for fname in KEPT_SOUNDS:
        src = SOUNDS_SRC / fname
        if not src.exists():
            raise FileNotFoundError(f"Missing WAV: {src}")
        shutil.copy2(src, out_dir / fname)
        copied.append(fname)
    return copied


def render_theme_ini(
    *,
    display_name: str,
    theme_id: str,
    base_prefix: str,
    variant: str,
    include_slideshow: bool = True,
) -> str:
    """Render a clean Windows 11 .theme INI file using CRLF line endings."""
    p = f"{base_prefix}\\" if base_prefix else ""

    if variant == "dark":
        visual_styles = [
            "[VisualStyles]",
            r"Path=%SystemRoot%\resources\themes\Aero\Aero.msstyles",
            "ColorStyle=NormalColor",
            "Size=NormalSize",
            "AutoColorization=0",
            "ColorizationColor=0XC40031A7",
            "VisualStyleVersion=10",
            "AppMode=Dark",
            "SystemMode=Dark",
        ]
        colors_section: list[str] = []
    else:
        visual_styles = [
            "[VisualStyles]",
            r"Path=%SystemRoot%\resources\themes\Aero\AeroLite.msstyles",
            "ColorStyle=NormalColor",
            "Size=NormalSize",
            "HighContrast=1",
        ]
        colors_section = [
            "",
            "[Control Panel\\Colors]",
            "ActiveTitle=200 18 59",
            "Background=6 16 48",
            "ButtonFace=11 27 77",
            "ButtonText=245 195 104",
            "GrayText=130 154 212",
            "Hilight=0 49 167",
            "HilightText=244 242 232",
            "HotTrackingColor=0 176 236",
            "InactiveTitle=11 27 77",
            "InactiveTitleText=158 180 232",
            "TitleText=244 242 232",
            "Window=6 16 48",
            "WindowText=244 242 232",
            "Scrollbar=11 27 77",
            "Menu=11 27 77",
            "WindowFrame=245 195 104",
            "MenuText=244 242 232",
            "ActiveBorder=245 195 104",
            "InactiveBorder=42 82 200",
            "AppWorkspace=6 16 48",
            "ButtonShadow=42 82 200",
            "ButtonHilight=245 195 104",
            "ButtonDkShadow=6 10 24",
            "ButtonLight=42 82 200",
            "InfoText=244 242 232",
            "InfoWindow=11 27 77",
            "ButtonAlternateFace=11 27 77",
            "GradientActiveTitle=200 18 59",
            "GradientInactiveTitle=11 27 77",
            "MenuHilight=0 49 167",
            "MenuBar=11 27 77",
        ]

    lines = [
        "; Throwback RYB 85 — Native Windows 11 Theme",
        "",
        "[Theme]",
        f"DisplayName={display_name}",
        f"ThemeId={theme_id}",
        "",
        "; Computer",
        r"[CLSID\{20D04FE0-3AEA-1069-A2D8-08002B30309D}\DefaultIcon]",
        f"DefaultValue={p}Icons\\this_pc.ico,0",
        "",
        "; UsersFiles",
        r"[CLSID\{59031A47-3F72-44A7-89C5-5595FE6B30EE}\DefaultIcon]",
        f"DefaultValue={p}Icons\\user_files.ico,0",
        "",
        "; Network",
        r"[CLSID\{F02C1A0D-BE21-4350-88B0-7367FC96EF3C}\DefaultIcon]",
        f"DefaultValue={p}Icons\\network.ico,0",
        "",
        "; Recycle Bin",
        r"[CLSID\{645FF040-5081-101B-9F08-00AA002F954E}\DefaultIcon]",
        f"Full={p}Icons\\recycle_full.ico,0",
        f"Empty={p}Icons\\recycle_empty.ico,0",
        *colors_section,
        "",
        "[Control Panel\\Cursors]",
        f"Arrow={p}Cursors\\ryb_arrow.cur",
        f"Help={p}Cursors\\ryb_help.cur",
        f"AppStarting={p}Cursors\\ryb_working.ani",
        f"Wait={p}Cursors\\ryb_busy.ani",
        f"NWPen={p}Cursors\\ryb_pen.cur",
        f"No={p}Cursors\\ryb_no.cur",
        f"SizeNS={p}Cursors\\ryb_ns.cur",
        f"SizeWE={p}Cursors\\ryb_ew.cur",
        f"Crosshair={p}Cursors\\ryb_cross.cur",
        f"IBeam={p}Cursors\\ryb_ibeam.cur",
        f"SizeNWSE={p}Cursors\\ryb_nwse.cur",
        f"SizeNESW={p}Cursors\\ryb_nesw.cur",
        f"SizeAll={p}Cursors\\ryb_move.cur",
        f"UpArrow={p}Cursors\\ryb_up.cur",
        f"Hand={p}Cursors\\ryb_hand.cur",
        "DefaultValue=Throwback RYB 85",
        "",
        "[Control Panel\\Desktop]",
        f"Wallpaper={p}DesktopBackground\\01_floppydisks.jpg",
        "Pattern=",
        "MultimonBackgrounds=0",
        "PicturePosition=4",
        "",
        *visual_styles,
        "",
        "[boot]",
        "SCRNSAVE.EXE=",
        "",
        "[MasterThemeSelector]",
        "MTSM=RJSPBS",
        "",
        "[Sounds]",
        "SchemeName=Throwback RYB 85",
        "",
        r"[AppEvents\Schemes\Apps\.Default\.Default]",
        "DefaultValue=",
        r"[AppEvents\Schemes\Apps\.Default\ChangeTheme]",
        f"DefaultValue={p}Sounds\\s_31_startup_version.wav",
        r"[AppEvents\Schemes\Apps\.Default\CriticalBatteryAlarm]",
        f"DefaultValue={p}Sounds\\s_windows_pop-up_blocked2.wav",
        r"[AppEvents\Schemes\Apps\.Default\LowBatteryAlarm]",
        "DefaultValue=",
        r"[AppEvents\Schemes\Apps\.Default\DeviceConnect]",
        f"DefaultValue={p}Sounds\\ryb_usb_in.wav",
        r"[AppEvents\Schemes\Apps\.Default\DeviceDisconnect]",
        f"DefaultValue={p}Sounds\\ryb_usb_out.wav",
        r"[AppEvents\Schemes\Apps\.Default\MailBeep]",
        f"DefaultValue={p}Sounds\\s_ding2.wav",
        r"[AppEvents\Schemes\Apps\.Default\SystemAsterisk]",
        "DefaultValue=",
        r"[AppEvents\Schemes\Apps\.Default\SystemExclamation]",
        "DefaultValue=",
        r"[AppEvents\Schemes\Apps\.Default\SystemHand]",
        f"DefaultValue={p}Sounds\\s_windows_pop-up_blocked2.wav",
        r"[AppEvents\Schemes\Apps\.Default\SystemNotification]",
        f"DefaultValue={p}Sounds\\s_ding2.wav",
        r"[AppEvents\Schemes\Apps\.Default\WindowsUAC]",
        f"DefaultValue={p}Sounds\\s_windows_restore2.wav",
        r"[AppEvents\Schemes\Apps\.Default\Minimize]",
        "DefaultValue=",
        r"[AppEvents\Schemes\Apps\.Default\Maximize]",
        "DefaultValue=",
        r"[AppEvents\Schemes\Apps\.Default\Open]",
        "DefaultValue=",
        r"[AppEvents\Schemes\Apps\.Default\Close]",
        "DefaultValue=",
        r"[AppEvents\Schemes\Apps\.Default\MenuCommand]",
        "DefaultValue=",
        r"[AppEvents\Schemes\Apps\Explorer\EmptyRecycleBin]",
        f"DefaultValue={p}Sounds\\ryb_recycle.wav",
    ]

    if include_slideshow:
        lines += [
            "",
            "[Slideshow]",
            f"ImagesRootPath={p}DesktopBackground",
            "Interval=600000",
            "Shuffle=0",
        ]

    return "\r\n".join(lines) + "\r\n"


def write_themes() -> None:
    prefix = r"%LOCALAPPDATA%\Microsoft\Windows\Themes\ThrowbackRYB"
    dark_text = render_theme_ini(
        display_name="Throwback RYB 85 Dark",
        theme_id=THEME_GUID_DARK,
        base_prefix=prefix,
        variant="dark",
    )
    contrast_text = render_theme_ini(
        display_name="Throwback RYB 85 Contrast",
        theme_id=THEME_GUID_CONTRAST,
        base_prefix=prefix,
        variant="contrast",
    )
    (DIST / "Throwback RYB Dark.theme").write_text(dark_text, encoding="utf-8", newline="")
    (DIST / "Throwback RYB Contrast.theme").write_text(contrast_text, encoding="utf-8", newline="")

    # Relative-path theme inside _cab_stage for portable .deskthemepack
    CAB_STAGE.mkdir(parents=True, exist_ok=True)
    cab_text = render_theme_ini(
        display_name="Throwback RYB 85 Dark",
        theme_id=THEME_GUID_DARK,
        base_prefix="",
        variant="dark",
    )
    (CAB_STAGE / "Throwback RYB Dark.theme").write_text(cab_text, encoding="utf-8", newline="")


def write_terminal_json() -> None:
    cfg = {
        "scheme": {
            "name": "Throwback RYB 85",
            "background": "#061030",
            "foreground": "#F4F2E8",
            "cursorColor": "#F5C368",
            "selectionBackground": "#0031A7",
            "black": "#060A18",
            "red": "#C8123B",
            "green": "#43EC4C",
            "yellow": "#F5C368",
            "blue": "#2A52C8",
            "purple": "#6F5BFF",
            "cyan": "#00B0EC",
            "white": "#CBD1E4",
            "brightBlack": "#4E6AA8",
            "brightRed": "#F04A6E",
            "brightGreen": "#78F57F",
            "brightYellow": "#FFD447",
            "brightBlue": "#6989F8",
            "brightPurple": "#9C8CFF",
            "brightCyan": "#78DCFF",
            "brightWhite": "#F4F2E8",
        },
        "theme": {
            "name": "Throwback RYB 85",
            "window": {
                "applicationTheme": "dark",
                "useMica": False,
                "frame": "#C8123B",
                "unfocusedFrame": "#0B1B4D",
            },
            "tabRow": {
                "background": "#0031A7",
                "unfocusedBackground": "#0B1B4D",
            },
            "tab": {
                "background": "#061030",
                "unfocusedBackground": "#0B1B4D",
                "showCloseButton": "always",
            },
        },
        "defaults": {
            "colorScheme": "Throwback RYB 85",
            "font": {
                "face": "Cascadia Mono",
            },
        },
    }
    (DIST / "terminal-throwback-ryb.json").write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True, exist_ok=True)
    PKG_ROOT.mkdir(parents=True, exist_ok=True)

    cursors = build_cursors()
    icons = build_icons()
    wallpapers = copy_wallpapers()
    sounds = copy_sounds()
    write_themes()
    write_terminal_json()

    print(f"Compiled {len(cursors)} cursors (.cur/.ani), {len(icons)} icons (.ico), {len(wallpapers)} 4K wallpapers, {len(sounds)} WAVs.")
    print("Generated Throwback RYB Dark.theme, Throwback RYB Contrast.theme, and terminal-throwback-ryb.json in dist/.")


if __name__ == "__main__":
    main()
