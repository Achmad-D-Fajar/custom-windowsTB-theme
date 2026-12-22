"""Build 15 authentic classic Windows 98-style pixel cursors from C:\\Windows\\Cursors.

Reads authentic 32x32 silhouettes directly from Windows' classic monochrome
cursors (*_m.cur) plus aero_link.cur, applies crisp 1px #060A18 outlines,
cobalt-silver Win98 bevels, and subtle Throwback RYB 85 accents.

Outputs:
  - preview/assets/cursors/<name>_32.png          (native 32x32 RGBA for CSS & Stage 2 .cur)
  - preview/assets/cursors/<name>.png             (3x NEAREST -> 96x96 RGBA for specimen UI)
  - preview/assets/cursors/<name>.gif             (8-frame animated hourglass GIFs for working/busy)
  - preview/assets/cursors/frames/<name>_0..7.png (native 32x32 frames for Stage 2 .ani)
  - preview/assets/cursors/manifest.json          (exact verified hotspots & filenames)
  - preview/assets/contact_cursors.png            (split dark #061030 / light #F4F2E8 QA sheet)
"""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
WIN_CUR = Path(r"C:\Windows\Cursors")
ASSETS_DIR = ROOT / "preview" / "assets"
CURSORS_OUT = ASSETS_DIR / "cursors"
FRAMES_OUT = CURSORS_OUT / "frames"


def rgba(h: str, a: int = 255) -> tuple[int, int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


INK = rgba("#060A18")
PAPER = rgba("#F4F2E8")
BEVEL = rgba("#CBD1E4")
SLATE = rgba("#7381AA")
COBALT = rgba("#0031A7")
COBALT_HI = rgba("#2A52C8")
CRIMSON = rgba("#D80E3E")
CRIMSON_HI = rgba("#F04A6E")
AMBER = rgba("#F5C368")
AMBER_HI = rgba("#F9D686")
AMBER_DK = rgba("#C98A22")
CYAN = rgba("#00B0EC")
CYAN_HI = rgba("#78DCFF")
GLASS_DK = rgba("#4E6AA8")
GLASS_LT = rgba("#8EB2E6")
SAND_HI = rgba("#FFD447")
SAND_LO = rgba("#F5B841")
TRANSP = (0, 0, 0, 0)


def read_1bpp_cur32(filename: str) -> tuple[int, int, list[list[str]]]:
    raw = (WIN_CUR / filename).read_bytes()
    cnt = struct.unpack_from("<H", raw, 4)[0]
    for i in range(cnt):
        w, h, _cc, _res, hx, hy, _sz, off = struct.unpack_from("<BBBBHHII", raw, 6 + i * 16)
        w = w or 256
        h = h or 256
        if w == 32 and h == 32:
            bi_size = struct.unpack_from("<I", raw, off)[0]
            xor_off = off + bi_size + 8
            and_off = xor_off + 128
            grid: list[list[str]] = []
            for y in range(32):
                src_y = 31 - y
                row: list[str] = []
                for bx in range(4):
                    xv = raw[xor_off + src_y * 4 + bx]
                    av = raw[and_off + src_y * 4 + bx]
                    for bit in range(7, -1, -1):
                        xbit = (xv >> bit) & 1
                        abit = (av >> bit) & 1
                        if abit == 1 and xbit == 0:
                            row.append(".")
                        elif abit == 0 and xbit == 0:
                            row.append("#")
                        elif abit == 0 and xbit == 1:
                            row.append("o")
                        else:
                            row.append("x")
                grid.append(row)
            return hx, hy, grid
    raise ValueError(f"No 32x32 frame in {filename}")


def read_32bpp_cur32(filename: str) -> tuple[int, int, Image.Image]:
    raw = (WIN_CUR / filename).read_bytes()
    cnt = struct.unpack_from("<H", raw, 4)[0]
    for i in range(cnt):
        w, h, _cc, _res, hx, hy, _sz, off = struct.unpack_from("<BBBBHHII", raw, 6 + i * 16)
        w = w or 256
        h = h or 256
        if w == 32 and h == 32:
            bi_size = struct.unpack_from("<I", raw, off)[0]
            pix_off = off + bi_size
            arr = np.zeros((32, 32, 4), dtype=np.uint8)
            for y in range(32):
                src_y = 31 - y
                for x in range(32):
                    idx = pix_off + (src_y * 32 + x) * 4
                    b, g, r, a = raw[idx], raw[idx + 1], raw[idx + 2], raw[idx + 3]
                    arr[y, x] = (r, g, b, a)
            return hx, hy, Image.fromarray(arr, mode="RGBA")
    raise ValueError(f"No 32x32 32bpp frame in {filename}")


def new_img() -> Image.Image:
    return Image.new("RGBA", (32, 32), TRANSP)


def has_arrow_bevel(grid: list[list[str]], x: int, y: int, max_x: int = 16) -> bool:
    """Return True if a white arrow pixel sits adjacent to the lower-right dark outline."""
    if x >= max_x or grid[y][x] != "o":
        return False
    # Right or bottom neighbor is outline '#'
    if x + 1 < 32 and grid[y][x + 1] == "#":
        return True
    if y + 1 < 32 and grid[y + 1][x] == "#":
        return True
    return False


def style_arrow_pixels(px, grid: list[list[str]], max_x: int = 16) -> None:
    for y in range(32):
        for x in range(max_x):
            ch = grid[y][x]
            if ch == "#":
                px[x, y] = INK
            elif ch == "o":
                if has_arrow_bevel(grid, x, y, max_x):
                    # Subtle cobalt pixel accent on arrow stem edge
                    px[x, y] = COBALT if y >= 21 and x >= 9 else BEVEL
                else:
                    px[x, y] = PAPER


def build_arrow() -> tuple[int, int, Image.Image]:
    hx, hy, g = read_1bpp_cur32("arrow_m.cur")
    im = new_img()
    px = im.load()
    style_arrow_pixels(px, g, max_x=32)
    return hx, hy, im


def build_hand() -> tuple[int, int, Image.Image]:
    hx, hy, src = read_32bpp_cur32("aero_link.cur")
    arr = np.array(src)
    mask = arr[:, :, 3] >= 120
    im = new_img()
    px = im.load()

    # Keep interior white pixels, convert soft dark grey border to crisp 1px #060A18 outline,
    # and add subtle Win98 Amber cuff + Cobalt hem at wrist bottom.
    ys, xs = np.where(mask)
    max_y = int(ys.max()) if len(ys) else 31

    for y in range(32):
        for x in range(32):
            if not mask[y, x]:
                continue
            r, g, b, _a = [int(v) for v in arr[y, x]]
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            is_edge = any(
                0 <= y + dy < 32 and 0 <= x + dx < 32 and not mask[y + dy, x + dx]
                or y + dy < 0 or y + dy >= 32 or x + dx < 0 or x + dx >= 32
                for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]
            )
            if is_edge or lum < 105:
                px[x, y] = INK
            elif y >= max_y - 3 and y <= max_y - 2:
                px[x, y] = AMBER
            elif y == max_y - 1:
                px[x, y] = COBALT
            elif lum < 215:
                px[x, y] = BEVEL
            else:
                px[x, y] = PAPER
    return hx, hy, im


def build_ibeam() -> tuple[int, int, Image.Image]:
    hx, hy, g = read_1bpp_cur32("beam_m.cur")
    im = new_img()
    px = im.load()
    active = {(x, y) for y in range(32) for x in range(32) if g[y][x] != "."}

    # 1px crisp dark outline around every active I-beam pixel
    for x, y in active:
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, -1), (-1, 1), (1, 1)]:
            nx, ny = x + dx, y + dy
            if 0 <= nx < 32 and 0 <= ny < 32 and (nx, ny) not in active:
                px[nx, ny] = INK

    # Crisp Paper shaft + Amber Gold serif end-caps
    for x, y in active:
        if y <= 7 or y >= 24:
            px[x, y] = AMBER
        else:
            px[x, y] = PAPER
    return hx, hy, im


def _hourglass_interior(
    grid: list[list[str]],
    rows: range,
    min_x: int,
    max_x: int,
) -> tuple[list[tuple[int, int]], dict[int, tuple[int, int]]]:
    """Return strictly interior bulb pixels (wall_l < x < wall_r) and per-row wall bounds.

    Ignores exterior 'o' outline pixels and any pixel 4-adjacent to transparent '.'.
    """
    interior: list[tuple[int, int]] = []
    bounds: dict[int, tuple[int, int]] = {}
    for y in rows:
        wall_xs = [x for x in range(min_x, max_x) if grid[y][x] == "#"]
        if len(wall_xs) < 2:
            continue
        wl, wr = wall_xs[0], wall_xs[-1]
        # Exclude double-thick side glass walls (e.g. '##' on slanted neck rows)
        while wl + 1 < wr and grid[y][wl + 1] == "#":
            # Only step past contiguous wall pixels adjacent to outer edge
            if wl + 2 < wr and grid[y][wl + 2] == "o":
                wl += 1
            else:
                break
        while wr - 1 > wl and grid[y][wr - 1] == "#":
            if wr - 2 > wl and grid[y][wr - 2] == "o":
                wr -= 1
            else:
                break
        bounds[y] = (wl, wr)
        for x in range(wl + 1, wr):
            if grid[y][x] == ".":
                continue
            adj_transp = any(
                not (0 <= y + dy < 32 and 0 <= x + dx < 32) or grid[y + dy][x + dx] == "."
                for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]
            )
            if not adj_transp:
                interior.append((x, y))
    return interior, bounds


def _seal_outline_ink(im: Image.Image) -> Image.Image:
    """Ensure every opaque pixel 4-adjacent to transparent has a crisp 1px INK border."""
    arr = np.array(im, dtype=np.uint8)
    out = arr.copy()
    h, w, _ = arr.shape
    for y in range(h):
        for x in range(w):
            if arr[y, x, 3] == 0:
                continue
            adj_t = any(
                not (0 <= y + dy < h and 0 <= x + dx < w) or arr[y + dy, x + dx, 3] == 0
                for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]
            )
            if adj_t:
                out[y, x] = INK
    return Image.fromarray(out, mode="RGBA")


def _rotate_hourglass_sprite(
    sprite: Image.Image,
    pivot: tuple[int, int],
    angle_deg: float,
    keep_bounds: tuple[int, int, int, int] = (0, 0, 32, 32),
) -> Image.Image:
    """Rotate a 32x32 hourglass sprite cleanly clockwise around pivot via padded NEAREST."""
    px0, py0 = pivot
    pad = 16
    pw, ph = 32 + pad * 2, 32 + pad * 2
    padded = Image.new("RGBA", (pw, ph), TRANSP)
    padded.alpha_composite(sprite, (pad, pad))
    # PIL rotates counter-clockwise for positive angles; use -angle_deg for clockwise flip
    rot = padded.rotate(-angle_deg, resample=Image.Resampling.NEAREST, center=(px0 + pad, py0 + pad))
    cropped = rot.crop((pad, pad, pad + 32, pad + 32))
    # Clamp strictly within keep_bounds so rotation never leaks out of intended frame edges
    arr = np.array(cropped, dtype=np.uint8)
    kx0, ky0, kx1, ky1 = keep_bounds
    if ky0 > 0:
        arr[:ky0, :, :] = 0
    if ky1 < 32:
        arr[ky1:, :, :] = 0
    if kx0 > 0:
        arr[:, :kx0, :] = 0
    if kx1 < 32:
        arr[:, kx1:, :] = 0
    return _seal_outline_ink(Image.fromarray(arr, mode="RGBA"))


def build_busy_frames(n_drain: int = 7) -> tuple[int, int, list[Image.Image]]:
    """Build 12-frame classic hourglass: 7 drain frames + 1 settled + 4 flip rotation frames."""
    hx, hy, g = read_1bpp_cur32("busy_m.cur")
    top_glass, _ = _hourglass_interior(g, range(8, 15), 8, 25)
    bot_glass, _ = _hourglass_interior(g, range(19, 26), 8, 25)
    neck_glass, _ = _hourglass_interior(g, range(15, 19), 8, 25)

    top_sorted = sorted(top_glass, key=lambda p: (p[1], p[0]))
    bot_sorted = sorted(bot_glass, key=lambda p: (-p[1], abs(p[0] - 16)))
    interior_set = set(top_glass) | set(bot_glass) | set(neck_glass)

    drain_frames: list[Image.Image] = []
    # Frames 0..6 drain smoothly; Frame 7 holds settled full bottom bulb
    for f in range(n_drain + 1):
        im = new_img()
        px = im.load()

        for y in range(32):
            for x in range(32):
                ch = g[y][x]
                if ch == ".":
                    continue
                if (x, y) in interior_set:
                    px[x, y] = GLASS_LT if x <= 14 else GLASS_DK
                elif y in (4, 5, 7, 26, 28, 29) and ch == "#":
                    px[x, y] = COBALT if y in (5, 28) else COBALT_HI
                elif y in (6, 27) and ch == "o" and 10 <= x <= 22:
                    px[x, y] = COBALT_HI
                else:
                    px[x, y] = INK

        frac = 1.0 if f >= n_drain else (f / n_drain)
        top_empty_count = int(round(len(top_sorted) * frac))
        bot_fill_count = int(round(len(bot_sorted) * frac))

        for x, y in top_sorted[top_empty_count:]:
            px[x, y] = SAND_HI if x <= 15 else SAND_LO
        for x, y in bot_sorted[:bot_fill_count]:
            px[x, y] = SAND_HI if (y <= 21 or x <= 15) else SAND_LO

        # Lively falling gold sand stream through the neck on active drain frames
        if 1 <= f <= n_drain - 2:
            for nx, ny in neck_glass:
                px[nx, ny] = SAND_HI if (ny + f) % 2 == 0 else SAND_LO
            for sy in range(19, 25):
                if (16, sy) in bot_glass:
                    px[16, sy] = SAND_HI if (sy + f) % 2 == 0 else SAND_LO

        im = _seal_outline_ink(im)
        drain_frames.append(im)

    # Frames 8..11: crisp clockwise 180-degree flip rotation (36, 72, 108, 144)
    settled = drain_frames[-1]
    rot_frames = [
        _rotate_hourglass_sprite(settled, pivot=(16, 16), angle_deg=ang, keep_bounds=(0, 0, 32, 32))
        for ang in (36, 72, 108, 144)
    ]
    return hx, hy, drain_frames + rot_frames


def build_working_frames(n_drain: int = 7) -> tuple[int, int, list[Image.Image]]:
    """Build 12-frame arrow + rotating mini hourglass: arrow stays steady while hourglass flips."""
    hx, hy, g = read_1bpp_cur32("wait_m.cur")
    top_bulb, _ = _hourglass_interior(g, range(11, 16), 17, 30)
    bot_bulb, _ = _hourglass_interior(g, range(17, 22), 17, 30)
    neck_bulb, _ = _hourglass_interior(g, range(16, 17), 17, 30)

    top_sorted = sorted(top_bulb, key=lambda p: (p[1], p[0]))
    bot_sorted = sorted(bot_bulb, key=lambda p: (-p[1], abs(p[0] - 23)))
    interior_set = set(top_bulb) | set(bot_bulb) | set(neck_bulb)

    # Pre-render the crisp steady arrow layer once
    arrow_layer = new_img()
    style_arrow_pixels(arrow_layer.load(), g, max_x=17)

    hg_drain_frames: list[Image.Image] = []
    for f in range(n_drain + 1):
        hg = new_img()
        px = hg.load()

        for y in range(32):
            for x in range(17, 32):
                ch = g[y][x]
                if ch == ".":
                    continue
                if (x, y) in interior_set:
                    px[x, y] = GLASS_LT if x <= 22 else GLASS_DK
                elif y in (8, 9, 10, 22, 23, 24) and ch == "#":
                    px[x, y] = COBALT_HI if y in (9, 23) else COBALT
                elif y in (9, 23) and ch == "o" and 19 <= x <= 26:
                    px[x, y] = COBALT_HI
                else:
                    px[x, y] = INK

        frac = 1.0 if f >= n_drain else (f / n_drain)
        top_empty = int(round(len(top_sorted) * frac))
        bot_fill = int(round(len(bot_sorted) * frac))
        for x, y in top_sorted[top_empty:]:
            px[x, y] = SAND_HI if x <= 22 else SAND_LO
        for x, y in bot_sorted[:bot_fill]:
            px[x, y] = SAND_HI if (y <= 19 or x <= 22) else SAND_LO

        if 1 <= f <= n_drain - 2:
            for nx, ny in neck_bulb:
                px[nx, ny] = SAND_HI
            for sy in range(17, 21):
                if (23, sy) in bot_bulb:
                    px[23, sy] = SAND_HI if (sy + f) % 2 == 0 else SAND_LO

        hg = _seal_outline_ink(hg)
        hg_drain_frames.append(hg)

    # Rotate only the mini hourglass around its visual center (23, 16)
    settled_hg = hg_drain_frames[-1]
    hg_rot_frames = [
        _rotate_hourglass_sprite(settled_hg, pivot=(23, 16), angle_deg=ang, keep_bounds=(14, 0, 32, 32))
        for ang in (36, 72, 108, 144)
    ]

    frames: list[Image.Image] = []
    for hg in hg_drain_frames + hg_rot_frames:
        comp = new_img()
        comp.alpha_composite(hg)
        # Keep the arrow crisp and steady on top during rotation
        comp.alpha_composite(arrow_layer)
        frames.append(comp)
    return hx, hy, frames


def build_help() -> tuple[int, int, Image.Image]:
    hx, hy, g = read_1bpp_cur32("help_m.cur")
    im = new_img()
    px = im.load()
    style_arrow_pixels(px, g, max_x=16)

    for y in range(32):
        for x in range(16, 32):
            if x == 16 and y == 18:
                px[x, y] = INK
                continue
            ch = g[y][x]
            if ch == "#":
                px[x, y] = CRIMSON_HI if (y <= 12 or x <= 19) else CRIMSON
            elif ch == "o":
                px[x, y] = INK
    return hx, hy, im


def build_color_silhouette(
    filename: str,
    fill_main: tuple[int, int, int, int],
    fill_hi: tuple[int, int, int, int],
    accent_fn=None,
) -> tuple[int, int, Image.Image]:
    """Use classic Windows *_m.cur silhouette: '#' = crisp fill, 'o' = 1px #060A18 outline."""
    hx, hy, g = read_1bpp_cur32(filename)
    im = new_img()
    px = im.load()
    for y in range(32):
        for x in range(32):
            ch = g[y][x]
            if ch == "o":
                px[x, y] = INK
            elif ch == "#":
                if accent_fn is not None:
                    c = accent_fn(x, y, hx, hy)
                    if c is not None:
                        px[x, y] = c
                        continue
                # Subtle classic top-left bevel highlight
                top_or_left = (y > 0 and g[y - 1][x] == "o") or (x > 0 and g[y][x - 1] == "o")
                px[x, y] = fill_hi if top_or_left else fill_main
    return hx, hy, im


def _outline_1px(im: Image.Image) -> Image.Image:
    """Wrap a crisp 1px #060A18 border around every opaque pixel (4-neighbor + clean corners)."""
    arr = np.array(im, dtype=np.uint8)
    out = arr.copy()
    h, w, _ = arr.shape
    for y in range(h):
        for x in range(w):
            if arr[y, x, 3] > 0:
                continue
            has_n = any(
                0 <= y + dy < h and 0 <= x + dx < w and arr[y + dy, x + dx, 3] > 0
                for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]
            )
            if has_n:
                out[y, x] = INK
    return Image.fromarray(out, mode="RGBA")


def build_cross() -> tuple[int, int, Image.Image]:
    """Thick 2px Electric Cyan crosshair with 2x2 Canary Gold center and 1px #060A18 outline."""
    im = new_img()
    px = im.load()
    # 2px-thick vertical and horizontal arms spanning 6..25
    for i in range(6, 26):
        # Horizontal arm (y=15..16)
        px[i, 15] = CYAN_HI
        px[i, 16] = CYAN
        # Vertical arm (x=15..16)
        px[15, i] = CYAN_HI
        px[16, i] = CYAN
    # Crisp 2x2 Amber/Canary center precision target
    for y in (15, 16):
        for x in (15, 16):
            px[x, y] = SAND_HI
    return 15, 15, _outline_1px(im)


def build_ns() -> tuple[int, int, Image.Image]:
    """Bold odd-symmetric vertical resize arrow around x=16."""
    im = new_img()
    px = im.load()
    # 3px-wide Paper shaft (x=15..17, y=11..21)
    for y in range(11, 22):
        px[15, y] = PAPER
        px[16, y] = PAPER
        px[17, y] = BEVEL
    # Top arrowhead: 9px wide base (x=12..20 at y=10) tapering to tip (16, 6)
    for dy in range(5):
        y = 10 - dy
        half = 4 - dy
        for x in range(16 - half, 17 + half):
            px[x, y] = CYAN_HI if x <= 15 else CYAN
    # Bottom arrowhead: 9px wide base (x=12..20 at y=22) tapering to tip (16, 26)
    for dy in range(5):
        y = 22 + dy
        half = 4 - dy
        for x in range(16 - half, 17 + half):
            px[x, y] = CYAN_HI if x <= 15 else CYAN
    return 16, 16, _outline_1px(im)


def build_ew() -> tuple[int, int, Image.Image]:
    """Exact 90-degree transpose of ryb_ns."""
    _, _, ns = build_ns()
    return 16, 16, ns.transpose(Image.Transpose.TRANSPOSE)


def build_nwse() -> tuple[int, int, Image.Image]:
    """Bold symmetric diagonal '\\' resize arrow around (16, 16)."""
    im = new_img()
    px = im.load()
    # 3px diagonal Paper shaft (|x - y| <= 1 for 11..21)
    for y in range(11, 22):
        for x in range(11, 22):
            d = x - y
            if abs(d) <= 1:
                px[x, y] = BEVEL if d == 1 else PAPER
    # Top-left triangle arrowhead rooted at corner (8, 8) (leg length 6)
    for y in range(8, 15):
        for x in range(8, 15):
            if (x - 8) + (y - 8) <= 6:
                px[x, y] = CYAN_HI if x <= y else CYAN
    # Bottom-right triangle arrowhead rooted at corner (24, 24) (leg length 6)
    for y in range(18, 25):
        for x in range(18, 25):
            if (24 - x) + (24 - y) <= 6:
                px[x, y] = CYAN_HI if x <= y else CYAN
    return 16, 16, _outline_1px(im)


def build_nesw() -> tuple[int, int, Image.Image]:
    """Exact horizontal mirror of ryb_nwse."""
    _, _, nwse = build_nwse()
    return 16, 16, nwse.transpose(Image.Transpose.FLIP_LEFT_RIGHT)


def build_move() -> tuple[int, int, Image.Image]:
    """Bold odd-symmetric 4-way Move cursor around (16, 16)."""
    im = new_img()
    px = im.load()
    # 3px-wide Paper cross arms spanning 10..22
    for i in range(10, 23):
        px[15, i] = PAPER
        px[16, i] = PAPER
        px[17, i] = BEVEL
        px[i, 15] = PAPER
        px[i, 16] = PAPER
        px[i, 17] = BEVEL
    # 4 fuller Electric Cyan arrowheads (7px base tapering to tips at 6 and 26)
    for dy in range(4):
        half = 3 - dy
        for k in range(-half, half + 1):
            px[16 + k, 9 - dy] = CYAN_HI if k <= 0 else CYAN     # North
            px[16 + k, 23 + dy] = CYAN_HI if k <= 0 else CYAN    # South
            px[9 - dy, 16 + k] = CYAN_HI if k <= 0 else CYAN     # West
            px[23 + dy, 16 + k] = CYAN_HI if k <= 0 else CYAN    # East
    # Clean 3x3 Amber hub with bright Canary center pip
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            px[16 + dx, 16 + dy] = SAND_HI if (dx == 0 and dy == 0) else AMBER
    return 16, 16, _outline_1px(im)


def build_up() -> tuple[int, int, Image.Image]:
    """Bold odd-symmetric Amber Gold upward arrow around x=16."""
    im = new_img()
    px = im.load()
    # 3px-wide shaft (x=15..17, y=12..26)
    for y in range(12, 27):
        px[15, y] = AMBER_HI
        px[16, y] = AMBER
        px[17, y] = AMBER_DK
    # 9px wide arrowhead base (x=12..20 at y=11) tapering cleanly to tip (16, 6)
    for dy in range(5):
        y = 11 - dy
        half = 4 - dy
        for x in range(16 - half, 17 + half):
            if x < 16:
                px[x, y] = AMBER_HI
            elif x == 16:
                px[x, y] = AMBER
            else:
                px[x, y] = AMBER_DK
    # Single tip pixel at (16, 6); crisp outline sits right at (16, 5)
    return 16, 5, _outline_1px(im)


def build_pen() -> tuple[int, int, Image.Image]:
    def accent(x: int, y: int, _hx: int, _hy: int):
        d = (x - 3) + (y - 4)
        if d <= 7:
            return PAPER  # Crisp nib tip
        if 14 <= d <= 18:
            return AMBER  # Amber collar ring
        if d >= 34:
            return CYAN   # End cap
        return None

    return build_color_silhouette("pen_m.cur", CRIMSON, CRIMSON_HI, accent_fn=accent)


def save_gif(frames32: list[Image.Image], path: Path, duration_ms: int) -> None:
    pal_frames = []
    for f32 in frames32:
        f = f32.resize((96, 96), Image.Resampling.NEAREST)
        arr = np.array(f)
        alpha = arr[:, :, 3]
        rgb = f.convert("RGB")
        q = rgb.quantize(colors=255, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
        q_arr = np.array(q, dtype=np.uint8)
        old_pal = q.getpalette() or []
        new_pal = [6, 16, 48] + old_pal[: 255 * 3]
        new_pal += [0] * (768 - len(new_pal))
        q_arr = np.where(alpha < 128, 0, q_arr + 1).astype(np.uint8)
        out = Image.fromarray(q_arr, mode="P")
        out.putpalette(new_pal)
        out.info["transparency"] = 0
        pal_frames.append(out)
    pal_frames[0].save(
        path,
        save_all=True,
        append_images=pal_frames[1:],
        duration=duration_ms,
        loop=0,
        disposal=2,
        transparency=0,
        optimize=False,
    )


def load_ui_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in (r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"):
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def build_contact_sheet(manifest: list[dict]) -> None:
    cols = 5
    rows = math.ceil(len(manifest) / cols)
    cell_w, cell_h = 220, 170
    dark = rgba("#061030")
    light = rgba("#F4F2E8")
    surf = rgba("#0B1B4D")
    rule = rgba("#2A52C8")
    muted = rgba("#9EB4E8")

    sheet = Image.new("RGBA", (cols * cell_w, rows * cell_h), dark)
    d = ImageDraw.Draw(sheet)
    font = load_ui_font(15)
    sub = load_ui_font(12)

    for idx, c in enumerate(manifest):
        r, col = divmod(idx, cols)
        x0, y0 = col * cell_w, r * cell_h
        d.rectangle([x0, y0, x0 + cell_w // 2, y0 + cell_h - 36], fill=dark)
        d.rectangle([x0 + cell_w // 2, y0, x0 + cell_w, y0 + cell_h - 36], fill=light)
        d.rectangle([x0, y0 + cell_h - 36, x0 + cell_w, y0 + cell_h], fill=surf)
        d.rectangle([x0, y0, x0 + cell_w - 1, y0 + cell_h - 1], outline=rule, width=1)
        with Image.open(CURSORS_OUT / c["png"]) as cur_img:
            sheet.alpha_composite(cur_img.convert("RGBA"), (x0 + (cell_w - 96) // 2, y0 + 18))
        label = f"{c['name']}" + (" [GIF]" if c["animated"] else "")
        d.text((x0 + 10, y0 + cell_h - 32), label, fill=light, font=font)
        d.text((x0 + 10, y0 + cell_h - 15), f"{c['role']} ({c['hotspot'][0]},{c['hotspot'][1]})", fill=muted, font=sub)

    sheet.convert("RGB").save(ASSETS_DIR / "contact_cursors.png", "PNG")


def main() -> None:
    CURSORS_OUT.mkdir(parents=True, exist_ok=True)
    FRAMES_OUT.mkdir(parents=True, exist_ok=True)

    specs = [
        ("ryb_arrow", "Normal Select", False, 0, lambda: [build_arrow()]),
        ("ryb_hand", "Link Select", False, 0, lambda: [build_hand()]),
        ("ryb_ibeam", "Text Select", False, 0, lambda: [build_ibeam()]),
        ("ryb_working", "Working in Background", True, 110, lambda: [(hx, hy, f) for hx, hy, fs in [build_working_frames(7)] for f in fs]),
        ("ryb_busy", "Busy", True, 110, lambda: [(hx, hy, f) for hx, hy, fs in [build_busy_frames(7)] for f in fs]),
        ("ryb_help", "Help Select", False, 0, lambda: [build_help()]),
        ("ryb_no", "Unavailable", False, 0, lambda: [build_color_silhouette("no_m.cur", CRIMSON, CRIMSON_HI)]),
        ("ryb_cross", "Precision Select", False, 0, lambda: [build_cross()]),
        ("ryb_ns", "Vertical Resize", False, 0, lambda: [build_ns()]),
        ("ryb_ew", "Horizontal Resize", False, 0, lambda: [build_ew()]),
        ("ryb_nwse", "Diagonal Resize 1", False, 0, lambda: [build_nwse()]),
        ("ryb_nesw", "Diagonal Resize 2", False, 0, lambda: [build_nesw()]),
        ("ryb_move", "Move", False, 0, lambda: [build_move()]),
        ("ryb_up", "Alternate Select", False, 0, lambda: [build_up()]),
        ("ryb_pen", "Handwriting", False, 0, lambda: [build_pen()]),
    ]

    manifest = []
    for name, role, animated, dur_ms, fn in specs:
        results = fn()
        hx, hy = results[0][0], results[0][1]
        frames32 = [r[2] for r in results]

        # Display frame: for hourglasses show frame 2 (mid-drain) on static PNG so it looks lively
        display_idx = 2 if animated and len(frames32) > 2 else 0
        f_disp = frames32[display_idx]
        f_disp.save(CURSORS_OUT / f"{name}_32.png", "PNG")
        f_disp.resize((96, 96), Image.Resampling.NEAREST).save(CURSORS_OUT / f"{name}.png", "PNG")

        gif_file = None
        if animated:
            for old in FRAMES_OUT.glob(f"{name}_*.png"):
                old.unlink()
            gif_file = f"{name}.gif"
            save_gif(frames32, CURSORS_OUT / gif_file, dur_ms)
            for idx, fr in enumerate(frames32):
                fr.save(FRAMES_OUT / f"{name}_{idx}.png", "PNG")

        manifest.append({
            "name": name,
            "role": role,
            "hotspot": [int(hx), int(hy)],
            "animated": animated,
            "frames": len(frames32),
            "png": f"{name}.png",
            "png32": f"{name}_32.png",
            "gif": gif_file,
        })

    (CURSORS_OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    build_contact_sheet(manifest)
    print(f"Built {len(manifest)} authentic Windows 98-style Throwback RYB pixel cursors.")
    for m in manifest:
        print(f"  {m['name']:12s} hotspot={m['hotspot']} frames={m['frames']}")


if __name__ == "__main__":
    main()
