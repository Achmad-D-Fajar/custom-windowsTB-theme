"""Pixel-exact Throwback RYB 85 palette remap of authentic Windows 98 icons.

Sources (48x48 classic flat pixel-dithered PNGs):
  C:\\Users\\user\\Pictures\\icon\\windows98-icons\\png\\

Outputs:
  - preview/assets/icons/native48/<name>.png  (native 48x48 RGBA for Stage 2 .ico)
  - preview/assets/icons/<name>.png           (5x integer NEAREST -> 240x240 centered on 256x256 RGBA)
  - preview/assets/contact_icons.png          (split dark #061030 / light #F4F2E8 QA sheet)
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = Path(r"C:\Users\user\Pictures\icon\windows98-icons\png")
ASSETS_DIR = ROOT / "preview" / "assets"
ICONS_OUT = ASSETS_DIR / "icons"
NATIVE48_OUT = ICONS_OUT / "native48"


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def lerp_rgb(c0: tuple[int, int, int], c1: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(round(c0[0] + (c1[0] - c0[0]) * t)),
        int(round(c0[1] + (c1[1] - c0[1]) * t)),
        int(round(c0[2] + (c1[2] - c0[2]) * t)),
    )


def lum(r: int, g: int, b: int) -> float:
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255.0


def map_neutral_cobalt(r: int, g: int, b: int) -> tuple[int, int, int]:
    """Subtle cobalt-tinted classic Windows 98 neutral ramp."""
    l = lum(r, g, b)
    if l < 0.08:
        return hex_rgb("#060A18")
    if l < 0.20:
        return lerp_rgb(hex_rgb("#0E152E"), hex_rgb("#26335A"), (l - 0.08) / 0.12)
    if l < 0.55:
        return lerp_rgb(hex_rgb("#2C3961"), hex_rgb("#7381AA"), (l - 0.20) / 0.35)
    if l < 0.85:
        return lerp_rgb(hex_rgb("#8896BC"), hex_rgb("#D2D7E8"), (l - 0.55) / 0.30)
    return lerp_rgb(hex_rgb("#DFE3EE"), hex_rgb("#F4F2E8"), (l - 0.85) / 0.15)


def apply_pixel_fn(img: Image.Image, fn: Callable[[int, int, int, int, int], tuple[int, int, int]]) -> Image.Image:
    rgba = np.array(img.convert("RGBA"), dtype=np.uint8)
    out = rgba.copy()
    h, w, _ = rgba.shape
    for y in range(h):
        for x in range(w):
            r, g, b, a = (int(rgba[y, x, 0]), int(rgba[y, x, 1]), int(rgba[y, x, 2]), int(rgba[y, x, 3]))
            if a == 0:
                continue
            nr, ng, nb = fn(x, y, r, g, b)
            out[y, x, 0] = nr
            out[y, x, 1] = ng
            out[y, x, 2] = nb
    return Image.fromarray(out, mode="RGBA")


def apply_exact_map(img: Image.Image, table: dict[str, str]) -> Image.Image:
    lut = {hex_rgb(k): hex_rgb(v) for k, v in table.items()}

    def fn(_x: int, _y: int, r: int, g: int, b: int) -> tuple[int, int, int]:
        if (r, g, b) in lut:
            return lut[(r, g, b)]
        return map_neutral_cobalt(r, g, b)

    return apply_pixel_fn(img, fn)


def build_this_pc() -> Image.Image:
    im = Image.open(SRC_DIR / "computer_explorer-4.png")
    return apply_exact_map(im, {
        "#FFFFFF": "#F4F2E8",
        "#C0C0C0": "#CBD1E4",
        "#808080": "#6B78A1",
        "#000000": "#060A18",
        "#008080": "#0031A7",  # CRT screen -> Royal Cobalt
        "#0000FF": "#D80E3E",  # CRT window titlebar -> Floppy Crimson
        "#000080": "#061030",  # Deep CRT shadow
        "#00FFFF": "#00B0EC",  # CRT cyan accent -> Electric Cyan
        "#00FF00": "#F5C368",  # Power LED bright -> Amber Gold
        "#008000": "#C98A22",  # Power LED shadow -> Deep Amber
    })


def build_folder(table: dict[str, str]) -> Image.Image:
    im = Image.open(SRC_DIR / "directory_closed-4.png")
    return apply_exact_map(im, table)


def build_user_files() -> Image.Image:
    im = Image.open(SRC_DIR / "directory_open_file_mydocs_2k-4.png")

    def fn(_x: int, _y: int, r: int, g: int, b: int) -> tuple[int, int, int]:
        l = lum(r, g, b)
        # Black/near-black outline
        if l < 0.08:
            return hex_rgb("#060A18")
        # Crisp white paper highlights
        if r > 240 and g > 240 and b > 240:
            return hex_rgb("#F4F2E8")
        # Olive dark yellow outlines (#333300, #999900, #666600)
        if abs(r - g) < 20 and (r - b) > 35 and r < 180:
            if l < 0.30:
                return hex_rgb("#2A1A06")
            return hex_rgb("#7D4E0B")
        # Warm yellow/peach folder flap & dither
        if r > 180 and g > 170 and b < 200 and (r - b) > 25:
            if r > 240 and g > 240:
                return hex_rgb("#F9D686")
            if g < 220:
                return hex_rgb("#D99B34")
            return hex_rgb("#F5C368")
        # Cyan/aqua diamond emblem on document
        if g > 180 and b > 210 and (b - r) > 25:
            if r < 120:
                return hex_rgb("#00B0EC")
            return hex_rgb("#8CE4FF")
        # Blue/periwinkle document lines & shading
        if b > r + 15:
            if l < 0.45:
                return hex_rgb("#0031A7")
            if l < 0.65:
                return hex_rgb("#2A52C8")
            return hex_rgb("#C9D6F2")
        # Olive/tan dither dots on back tab
        if (r - b) > 15 and g >= b:
            return hex_rgb("#C99636")
        return map_neutral_cobalt(r, g, b)

    return apply_pixel_fn(im, fn)


def build_network() -> Image.Image:
    im = Image.open(SRC_DIR / "network_normal_two_pcs-4.png")

    def fn(_x: int, _y: int, r: int, g: int, b: int) -> tuple[int, int, int]:
        l = lum(r, g, b)
        # Green power LEDs -> Floppy Crimson
        if g > r + 30 and g > b + 20:
            if g > 180:
                return hex_rgb("#FF4B72")
            return hex_rgb("#D80E3E")
        # Bottom-left hub amber/yellow glow -> Warm Canary / Amber Gold
        if r > 150 and g > 90 and b < 110 and (r - b) > 65:
            if g > 200:
                return hex_rgb("#FFD447")
            if r > 210:
                return hex_rgb("#F5C368")
            return hex_rgb("#C47B14")
        # Rear monitor deep blue screen -> Royal Cobalt + Cyan highlight
        if b > r + 25 and b > g + 15:
            if r > 80 or g > 120:
                return hex_rgb("#00B0EC")
            if l > 0.25:
                return hex_rgb("#0031A7")
            return hex_rgb("#061030")
        # Front monitor teal screen -> Royal Cobalt + Electric Cyan dither
        if g > r + 20 and b > r + 15:
            if g > 160 or b > 180:
                return hex_rgb("#00B0EC")
            if l > 0.22:
                return hex_rgb("#0031A7")
            return hex_rgb("#061030")
        return map_neutral_cobalt(r, g, b)

    return apply_pixel_fn(im, fn)


def remap_recycle_common(img: Image.Image) -> Image.Image:
    def fn(_x: int, _y: int, r: int, g: int, b: int) -> tuple[int, int, int]:
        l = lum(r, g, b)
        # Classic green recycle arrows -> Electric Cyan + Royal Cobalt shadow
        if g > r + 20 and g > b + 20:
            if g > 165:
                return hex_rgb("#00B0EC")
            if g > 105:
                return hex_rgb("#0082BA")
            return hex_rgb("#0031A7")
        # Warm neutral front face vs cool neutral shaded side
        if r > 215 and g > 215 and b > 195:
            if r >= 244:
                return hex_rgb("#F4F2E8")
            return hex_rgb("#E2E5F0")
        if r > 155 and g > 155 and (r - b) > 15:
            return hex_rgb("#AEB7D1")
        return map_neutral_cobalt(r, g, b)

    return apply_pixel_fn(img, fn)


def build_recycle_pair() -> tuple[Image.Image, Image.Image]:
    empty_src = Image.open(SRC_DIR / "recycle_bin_empty-4.png").convert("RGBA")
    full_src = Image.open(SRC_DIR / "recycle_bin_full-4.png").convert("RGBA")

    empty_out = remap_recycle_common(empty_src)
    full_out = remap_recycle_common(full_src)

    # Subtle RYB paper-corner tints strictly inside the full bin's differing top paper area
    ea = np.array(empty_src)
    fa = np.array(full_src)
    fo = np.array(full_out)
    for y in range(min(17, fo.shape[0])):
        for x in range(fo.shape[1]):
            if fa[y, x, 3] == 0:
                continue
            diff = not np.array_equal(ea[y, x], fa[y, x])
            if not diff:
                continue
            r, g, b = int(fo[y, x, 0]), int(fo[y, x, 1]), int(fo[y, x, 2])
            if lum(r, g, b) > 0.72:
                # Tint just the right & left paper corners subtly so it stays authentic and clean
                if 13 <= x <= 20 and 2 <= y <= 10:
                    fo[y, x, :3] = hex_rgb("#F5C368")
                elif 28 <= x <= 35 and 4 <= y <= 12:
                    fo[y, x, :3] = hex_rgb("#F04A6E")
    return empty_out, Image.fromarray(fo, mode="RGBA")


def save_icon(native48: Image.Image, filename: str) -> None:
    NATIVE48_OUT.mkdir(parents=True, exist_ok=True)
    ICONS_OUT.mkdir(parents=True, exist_ok=True)
    native48.save(NATIVE48_OUT / filename, "PNG")
    # Crisp 5x integer NEAREST upscale (48*5 = 240) centered in 256x256
    up = native48.resize((240, 240), Image.Resampling.NEAREST)
    canvas = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    canvas.alpha_composite(up, (8, 8))
    canvas.save(ICONS_OUT / filename, "PNG")


def load_ui_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in (r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"):
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def build_contact_sheet(manifest: list[dict]) -> None:
    cols = 4
    rows = math.ceil(len(manifest) / cols)
    cell_w, cell_h = 260, 230
    dark = hex_rgb("#061030") + (255,)
    light = hex_rgb("#F4F2E8") + (255,)
    surf = hex_rgb("#0B1B4D") + (255,)
    rule = hex_rgb("#2A52C8") + (255,)
    muted = hex_rgb("#9EB4E8") + (255,)

    sheet = Image.new("RGBA", (cols * cell_w, rows * cell_h), dark)
    d = ImageDraw.Draw(sheet)
    font = load_ui_font(16)
    sub = load_ui_font(13)

    for idx, ic in enumerate(manifest):
        r, col = divmod(idx, cols)
        x0, y0 = col * cell_w, r * cell_h
        d.rectangle([x0, y0, x0 + cell_w // 2, y0 + cell_h - 46], fill=dark)
        d.rectangle([x0 + cell_w // 2, y0, x0 + cell_w, y0 + cell_h - 46], fill=light)
        d.rectangle([x0, y0 + cell_h - 46, x0 + cell_w, y0 + cell_h], fill=surf)
        d.rectangle([x0, y0, x0 + cell_w - 1, y0 + cell_h - 1], outline=rule, width=1)
        with Image.open(NATIVE48_OUT / ic["file"]) as im48:
            # 3x exact integer scale (144x144) so every pixel & dither dot is razor-sharp on the QA sheet
            im_s = im48.convert("RGBA").resize((144, 144), Image.Resampling.NEAREST)
            sheet.alpha_composite(im_s, (x0 + (cell_w - 144) // 2, y0 + 20))
        d.text((x0 + 12, y0 + cell_h - 40), ic["label"], fill=light, font=font)
        d.text((x0 + 12, y0 + cell_h - 20), ic["category"], fill=muted, font=sub)

    sheet.convert("RGB").save(ASSETS_DIR / "contact_icons.png", "PNG")


def main() -> None:
    this_pc = build_this_pc()
    user_files = build_user_files()
    network = build_network()
    recycle_empty, recycle_full = build_recycle_pair()

    folder_amber = build_folder({
        "#FFFF99": "#F9D686",
        "#FFCC99": "#F5C368",
        "#CCCC66": "#D99B34",
        "#999900": "#7D4E0B",
        "#F8F8F8": "#FFF7E0",
        "#000000": "#060A18",
    })
    folder_red = build_folder({
        "#FFFF99": "#F04A6E",
        "#FFCC99": "#D80E3E",
        "#CCCC66": "#A8092E",
        "#999900": "#5E051A",
        "#F8F8F8": "#FFCCD6",
        "#000000": "#060A18",
    })
    folder_cyan = build_folder({
        "#FFFF99": "#4FD2FF",
        "#FFCC99": "#00B0EC",
        "#CCCC66": "#0082BA",
        "#999900": "#0031A7",
        "#F8F8F8": "#D6F5FF",
        "#000000": "#060A18",
    })

    items = [
        ("this_pc.png", "This PC", "Desktop CLSID", this_pc, "computer_explorer-4.png"),
        ("user_files.png", "User Files", "Desktop CLSID", user_files, "directory_open_file_mydocs_2k-4.png"),
        ("network.png", "Network", "Desktop CLSID", network, "network_normal_two_pcs-4.png"),
        ("recycle_empty.png", "Recycle Bin (Empty)", "Desktop CLSID", recycle_empty, "recycle_bin_empty-4.png"),
        ("recycle_full.png", "Recycle Bin (Full)", "Desktop CLSID", recycle_full, "recycle_bin_full-4.png"),
        ("folder_red.png", "Crimson Folder", "Optional Folder", folder_red, "directory_closed-4.png"),
        ("folder_amber.png", "Amber Folder", "Optional Folder", folder_amber, "directory_closed-4.png"),
        ("folder_cyan.png", "Cyan Folder", "Optional Folder", folder_cyan, "directory_closed-4.png"),
    ]

    manifest = []
    for fname, label, category, img48, src_name in items:
        save_icon(img48, fname)
        manifest.append({
            "file": fname,
            "label": label,
            "category": category,
            "source": src_name,
            "native_size": [48, 48],
        })

    (ICONS_OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    build_contact_sheet(manifest)
    print(f"Remapped {len(manifest)} authentic Windows 98 icons to Throwback RYB palette.")


if __name__ == "__main__":
    main()
