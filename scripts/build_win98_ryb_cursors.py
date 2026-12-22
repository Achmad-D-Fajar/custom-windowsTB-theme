"""Build 15 native multi-resolution Throwback RYB 85 pixel cursors.

Renders every cursor natively at any requested square size S (32, 48, 64, 80,
96, 128) with:
  - Binary alpha (0 or 255) and crisp #060A18 outlines (1px at 32..80, 2px body
    tapering cleanly to a 1px apex at 96..128).
  - Razor-sharp 1px needle tips on pointer/arrow/pen cursors.
  - Smooth native curves on circles, hourglass bulbs, and the pointing hand
    (sampled from C:\\Windows\\Cursors\\aero_link.cur native 128x128 frame).
  - Strict anti-cropping safe margins on every frame and every size.

Public API for Stage 2 compiler:
  render_cursor_at_size(name: str, size: int) -> tuple[int, int, list[Image.Image]]

Outputs when run directly:
  - preview/assets/cursors/<name>_32.png          (native 32x32 RGBA)
  - preview/assets/cursors/<name>.png             (native 96x96 RGBA)
  - preview/assets/cursors/<name>.gif             (12-frame native 96x96 GIFs)
  - preview/assets/cursors/frames/<name>_0..11.png (native 32x32 frames)
  - preview/assets/cursors/manifest.json          (exact 32px hotspots)
  - preview/assets/contact_cursors.png            (native 96px split QA sheet)
  - preview/assets/qa_hourglass_frames.png        (12-frame 80px hourglass QA)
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

_AERO_LINK_128_CACHE: Image.Image | None = None


def _new_arr(size: int) -> np.ndarray:
    return np.zeros((size, size, 4), dtype=np.uint8)


def _border_px(size: int) -> int:
    return 1 if size <= 80 else 2


def _pad_px(size: int) -> int:
    return 1 if size <= 32 else max(2, int(round(size * 0.06)))


def _outline_4_mask(mask: np.ndarray, thickness: int = 1) -> np.ndarray:
    """Dilate a boolean mask with 4-neighbor steps (keeps tips razor-sharp)."""
    out = mask.copy()
    for _ in range(thickness):
        d = out.copy()
        d[1:, :] |= out[:-1, :]
        d[:-1, :] |= out[1:, :]
        d[:, 1:] |= out[:, :-1]
        d[:, :-1] |= out[:, 1:]
        out = d
    return out


def _outline_8_mask(mask: np.ndarray, thickness: int = 1) -> np.ndarray:
    """Dilate a boolean mask cleanly (8-neighbor step 1, 4-neighbor step 2)."""
    out = mask.copy()
    for step in range(thickness):
        if step == 0:
            d = out.copy()
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    ys_dst = slice(max(0, dy), out.shape[0] + min(0, dy))
                    ys_src = slice(max(0, -dy), out.shape[0] + min(0, -dy))
                    xs_dst = slice(max(0, dx), out.shape[1] + min(0, dx))
                    xs_src = slice(max(0, -dx), out.shape[1] + min(0, -dx))
                    d[ys_dst, xs_dst] |= out[ys_src, xs_src]
            out = d
        else:
            out = _outline_4_mask(out, 1)
    return out


def _seal_rim(arr: np.ndarray, thickness: int = 1) -> np.ndarray:
    """Force outer opaque rim pixels (4-adjacent to transparency) to INK."""
    out = arr.copy()
    op = out[:, :, 3] > 0
    tr = ~op
    rim = tr.copy()
    for _ in range(thickness):
        d = rim.copy()
        d[1:, :] |= rim[:-1, :]
        d[:-1, :] |= rim[1:, :]
        d[:, 1:] |= rim[:, :-1]
        d[:, :-1] |= rim[:, 1:]
        rim = d
    border = op & rim
    out[border] = INK
    return out


def _apply_outline_and_fill(
    fill_arr: np.ndarray,
    *,
    mode: str = "8",
    thickness: int = 1,
) -> Image.Image:
    fill_mask = fill_arr[:, :, 3] > 0
    outer_mask = _outline_8_mask(fill_mask, thickness) if mode == "8" else _outline_4_mask(fill_mask, thickness)
    out = np.zeros_like(fill_arr)
    out[outer_mask & ~fill_mask] = INK
    out[fill_mask] = fill_arr[fill_mask]
    return Image.fromarray(out, mode="RGBA")


def _binarize_alpha(img: Image.Image) -> Image.Image:
    arr = np.array(img.convert("RGBA"), dtype=np.uint8)
    vis = arr[:, :, 3] >= 128
    arr[:, :, 3] = np.where(vis, 255, 0).astype(np.uint8)
    arr[~vis, :3] = 0
    return Image.fromarray(arr, mode="RGBA")


def _assert_safe_margin(name: str, size: int, img: Image.Image, hx: int, hy: int) -> None:
    arr = np.array(img.convert("RGBA"), dtype=np.uint8)
    ys, xs = np.where(arr[:, :, 3] > 0)
    assert len(xs) > 0, f"{name}@{size} is empty!"
    min_pad = 1 if size == 32 else 2
    assert xs.min() >= min_pad and ys.min() >= min_pad and xs.max() <= size - 1 - min_pad and ys.max() <= size - 1 - min_pad, (
        f"{name}@{size} margin violation: bbox=({xs.min()},{ys.min()})..({xs.max()},{ys.max()}) min_pad={min_pad}"
    )
    assert 0 <= hx < size and 0 <= hy < size, f"{name}@{size} hotspot out of range: {(hx, hy)}"
    assert arr[hy, hx, 3] == 255, f"{name}@{size} hotspot {(hx, hy)} is transparent!"


def _read_32bpp_cur_largest(filename: str, target: int = 128) -> Image.Image:
    raw = (WIN_CUR / filename).read_bytes()
    cnt = struct.unpack_from("<H", raw, 4)[0]
    best = None
    for i in range(cnt):
        w, h, _cc, _res, _hx, _hy, _sz, off = struct.unpack_from("<BBBBHHII", raw, 6 + i * 16)
        w = w or 256
        h = h or 256
        bi_size, _bw, _bh, _pl, bpp = struct.unpack_from("<IIIHH", raw, off)
        if bpp != 32:
            continue
        if w == target:
            best = (w, h, off + bi_size)
            break
        if best is None or w > best[0]:
            best = (w, h, off + bi_size)
    assert best is not None, f"No 32bpp frame in {filename}"
    w, h, pix_off = best
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    for y in range(h):
        sy = h - 1 - y
        row = np.frombuffer(raw[pix_off + sy * w * 4 : pix_off + (sy + 1) * w * 4], dtype=np.uint8).reshape(w, 4)
        arr[y, :, 0] = row[:, 2]
        arr[y, :, 1] = row[:, 1]
        arr[y, :, 2] = row[:, 0]
        arr[y, :, 3] = row[:, 3]
    return Image.fromarray(arr, mode="RGBA")


def _get_aero_link_cropped() -> Image.Image:
    global _AERO_LINK_128_CACHE
    if _AERO_LINK_128_CACHE is None:
        src = _read_32bpp_cur_largest("aero_link.cur", 128)
        arr = np.array(src, dtype=np.uint8)
        ys, xs = np.where(arr[:, :, 3] >= 100)
        _AERO_LINK_128_CACHE = src.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    return _AERO_LINK_128_CACHE


# ---------------------------------------------------------------------------
# Native Pointer Helper (Razor-sharp 1px apex at every resolution)
# ---------------------------------------------------------------------------

def _build_arrow_native(
    size: int,
    *,
    x0: int | None = None,
    y0: int | None = None,
    h_frac: float = 0.76,
) -> tuple[int, int, Image.Image]:
    border = _border_px(size)
    ax = max(2, int(round(size * 0.08))) if x0 is None else x0
    ay = max(2, int(round(size * 0.10))) if y0 is None else y0
    H = max(18, int(round(size * h_frac)))
    body_h = int(round(H * 0.62))
    y_wing = ay + body_h
    y_bot = ay + H

    # Classic Windows pointer proportion
    y_left_bot = ay + int(round(H * 0.79))
    stem_w = max(4, int(round(body_h * 0.34)))
    if size >= 64:
        stem_w = max(stem_w, int(round(size * 0.13)))
    x_tail_r0 = ax + int(round(body_h * 0.56))
    slope = 0.38  # dx per dy leaning slightly right

    # Build exact pixel-accurate silhouette mask
    mask = np.zeros((size, size), dtype=bool)
    for y in range(ay, min(size, y_bot + 1)):
        dy = y - ay
        if y <= y_wing:
            # Upper triangular arrow head: exact 45-deg right edge (1px step per row!)
            xl = ax
            xr = min(size - 1, ax + dy)
            mask[y, xl : xr + 1] = True
        else:
            # Lower tail + left notch returning up-right from (ax, y_left_bot)
            d_tail = y - y_wing
            tr = int(round(x_tail_r0 + d_tail * slope))
            tl = tr - stem_w
            # Left wing notch (from left edge down to left corner y_left_bot)
            if y <= y_left_bot:
                notch_x = ax + int(round((y_left_bot - y) * 0.90))
                if notch_x < tl:
                    # Wait: classic notch rises up-right to meet tail left cleanly
                    mask[y, ax : notch_x + 1] = True
                else:
                    mask[y, ax : min(size - 1, tr) + 1] = True
                    continue
            # Tail stem
            mask[y, max(0, tl) : min(size - 1, tr) + 1] = True

    # Ensure crisp continuous connection at the notch corner
    arr = _new_arr(size)
    ys, xs = np.where(mask)
    for y, x in zip(ys, xs):
        dy = y - ay
        dx = x - ax
        # Check if pixel lies on the exterior border
        is_border = False
        if dy == 0:
            is_border = True
        elif dy == 1:
            is_border = True
        elif dy == 2 and size <= 80:
            is_border = (dx == 0 or dx == 2)
        elif dy == 2 and size >= 96:
            is_border = True
        else:
            # Scan 4-neighbors within border distance
            for step in range(1, border + 1):
                if (
                    y - step < 0 or y + step >= size or x - step < 0 or x + step >= size
                    or not mask[y - step, x] or not mask[y + step, x]
                    or not mask[y, x - step] or not mask[y, x + step]
                ):
                    is_border = True
                    break

        if is_border:
            arr[y, x] = INK
        else:
            # Subtle cobalt accent along the lower-right inner edge of the tail stem
            d_tail = y - y_wing
            tr = int(round(x_tail_r0 + d_tail * slope)) if y > y_wing else ax + dy
            bevel_w = 1 if size <= 48 else max(2, size // 36)
            if y > y_wing and x >= tr - border - bevel_w + 1:
                arr[y, x] = COBALT
            elif (y_wing - border - bevel_w + 1 <= y <= y_wing - border and x >= x_tail_r0):
                arr[y, x] = BEVEL
            elif dx >= dy - border - bevel_w + 1 and y <= y_wing:
                arr[y, x] = BEVEL
            else:
                arr[y, x] = PAPER

    # Guarantee razor-sharp 1px apex at (ax, ay) on ALL sizes
    arr[ay, ax] = INK
    if ay + 1 < size and ax + 1 < size:
        arr[ay + 1, ax] = INK
        arr[ay + 1, ax + 1] = INK
        # Clear any stray pixel right of apex row 0/1
        if ax + 1 < size:
            arr[ay, ax + 1 :] = TRANSP
        if ax + 2 < size:
            arr[ay + 1, ax + 2 :] = TRANSP
    if ay + 2 < size and ax + 2 < size and size <= 80:
        arr[ay + 2, ax] = INK
        arr[ay + 2, ax + 1] = PAPER
        arr[ay + 2, ax + 2] = INK

    return ax, ay, Image.fromarray(arr, mode="RGBA")


# ---------------------------------------------------------------------------
# Hand, I-Beam, No, Cross, Arrows, Move, Up, Pen, Help
# ---------------------------------------------------------------------------

def _build_hand_native(size: int) -> tuple[int, int, Image.Image]:
    pad = max(2, int(round(size * 0.07)))
    border = _border_px(size)
    cropped = _get_aero_link_cropped()
    box = size - 2 * pad
    scale = min(box / cropped.width, box / cropped.height)
    nw = max(1, int(round(cropped.width * scale)))
    nh = max(1, int(round(cropped.height * scale)))
    resized = cropped.resize((nw, nh), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (size, size), TRANSP)
    ox = (size - nw) // 2
    oy = (size - nh) // 2
    canvas.alpha_composite(resized, (ox, oy))

    src = np.array(canvas, dtype=np.uint8)
    mask = src[:, :, 3] >= 128
    # Compute distance-to-outside for clean outer rim
    eroded = mask.copy()
    for _ in range(border):
        e = eroded.copy()
        e[1:, :] &= eroded[:-1, :]
        e[:-1, :] &= eroded[1:, :]
        e[:, 1:] &= eroded[:, :-1]
        e[:, :-1] &= eroded[:, 1:]
        e[0, :] = False; e[-1, :] = False; e[:, 0] = False; e[:, -1] = False
        eroded = e
    outer_rim = mask & ~eroded

    ys, _xs = np.where(mask)
    min_y = int(ys.min())
    max_y = int(ys.max())
    cuff_h = max(2, int(round(nh * 0.09)))
    hem_h = max(1, int(round(nh * 0.05)))

    out = _new_arr(size)
    for y in range(min_y, max_y + 1):
        for x in range(size):
            if not mask[y, x]:
                continue
            r, g, b, _a = [int(v) for v in src[y, x]]
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            if outer_rim[y, x] or lum < 110:
                out[y, x] = INK
            elif max_y - border - hem_h < y <= max_y - border:
                out[y, x] = COBALT
            elif max_y - border - hem_h - cuff_h < y <= max_y - border - hem_h:
                out[y, x] = AMBER
            elif lum < 218:
                out[y, x] = BEVEL
            else:
                out[y, x] = PAPER

    # Exact top fingertip center hotspot
    top_xs = np.where(mask[min_y, :])[0]
    hx = int(round(float(np.median(top_xs))))
    hy = min_y
    return hx, hy, Image.fromarray(out, mode="RGBA")


def _build_ibeam_native(size: int) -> tuple[int, int, Image.Image]:
    border = _border_px(size)
    cx = size // 2
    cy = size // 2
    half_h = int(round(size * 0.35))
    top_y = cy - half_h
    bot_y = cy + half_h
    stem_w = 2 if size <= 48 else (4 if size <= 80 else (5 if size <= 96 else 7))
    sx0 = cx - stem_w // 2
    sx1 = sx0 + stem_w - 1
    serif_hw = max(3, int(round(size * 0.14)))
    cap_t = max(2, int(round(size * 0.055)))

    fill = _new_arr(size)
    # Central Warm Paper shaft
    for y in range(top_y + cap_t, bot_y - cap_t + 1):
        for x in range(sx0, sx1 + 1):
            fill[y, x] = BEVEL if x == sx1 else PAPER

    # Smooth curved Amber Gold top & bottom serif brackets
    for side in (-1, 1):
        base_y = top_y if side == -1 else bot_y
        # Outer flat wing bar
        for dy in range(cap_t):
            y = top_y + dy if side == -1 else bot_y - dy
            shrink = 0 if dy == 0 else (1 if dy < cap_t - 1 else 2)
            left_x = cx - serif_hw + shrink
            right_x = cx + serif_hw - shrink
            for x in range(left_x, right_x + 1):
                if abs(x - cx) < max(1, stem_w // 2) and dy == 0:
                    # Slight classic center notch
                    continue
                fill[y, x] = AMBER_HI if x < cx else (AMBER_DK if dy == cap_t - 1 else AMBER)
        # Neck fillet tapering into shaft
        neck_y = top_y + cap_t if side == -1 else bot_y - cap_t
        for x in range(sx0 - 1, sx1 + 2):
            fill[neck_y, x] = AMBER_DK if side == 1 else AMBER

    im = _apply_outline_and_fill(fill, mode="8", thickness=border)
    return cx, cy, im


def _build_no_native(size: int) -> tuple[int, int, Image.Image]:
    border = float(_border_px(size))
    cx = (size - 1) / 2.0
    cy = (size - 1) / 2.0
    R = size * 0.37
    r_in = size * 0.245
    slash_hw = size * 0.058

    yy, xx = np.mgrid[0:size, 0:size]
    dx = xx - cx
    dy = yy - cy
    d = np.hypot(dx, dy)
    # 45-degree slash running top-left to bottom-right
    perp = np.abs(dx - dy) / math.sqrt(2.0)

    ring = (d >= r_in) & (d <= R)
    slash = (d <= R) & (perp <= slash_hw)
    shape = ring | slash

    # Uniform outline border around outer circle, inner D-holes, and slash edges
    in_ring_fill = (d >= r_in + border) & (d <= R - border)
    in_slash_fill = (d <= R - border) & (perp <= slash_hw - border)
    fill_mask = in_ring_fill | in_slash_fill
    # Keep slash/ring junction cleanly filled inside outer rim
    junction = (d <= R - border) & (d >= r_in + border) & (perp <= slash_hw + 0.5)
    fill_mask |= junction

    arr = _new_arr(size)
    arr[shape] = INK
    hi_mask = fill_mask & ((dx + dy) < -size * 0.04)
    lo_mask = fill_mask & ~hi_mask
    arr[lo_mask] = CRIMSON
    arr[hi_mask] = CRIMSON_HI

    hx, hy = int(round(cx)), int(round(cy))
    return hx, hy, Image.fromarray(arr, mode="RGBA")


def _build_cross_native(size: int) -> tuple[int, int, Image.Image]:
    border = _border_px(size)
    cx = size // 2
    cy = size // 2
    half_span = int(round(size * 0.35))
    arm_t = 2 if size <= 48 else (4 if size <= 96 else 5)
    a0 = -(arm_t // 2)
    a1 = a0 + arm_t - 1

    fill = _new_arr(size)
    for i in range(-half_span, half_span + 1):
        for t in range(a0, a1 + 1):
            c = CYAN_HI if t <= 0 else CYAN
            fill[cy + t, cx + i] = c
            fill[cy + i, cx + t] = c
    for ty in range(a0, a1 + 1):
        for tx in range(a0, a1 + 1):
            fill[cy + ty, cx + tx] = SAND_HI

    im = _apply_outline_and_fill(fill, mode="8", thickness=border)
    return cx, cy, im


def _build_ns_native(size: int) -> tuple[int, int, Image.Image]:
    """Odd-symmetric vertical resize arrow with guaranteed 1px razor tips."""
    border = _border_px(size)
    cx = size // 2
    cy = size // 2
    tip_off = int(round(size * 0.36))
    head_h = max(4, int(round(size * 0.145)))
    shaft_hw = 1 if size <= 48 else (2 if size <= 80 else (3 if size <= 96 else 4))

    mask = np.zeros((size, size), dtype=bool)
    # Central shaft
    y_top_base = cy - tip_off + head_h
    y_bot_base = cy + tip_off - head_h
    mask[y_top_base : y_bot_base + 1, cx - shaft_hw : cx + shaft_hw + 1] = True
    # Top arrowhead (exact 45-deg triangle tapering to 1px tip)
    for dy in range(head_h + 1):
        mask[cy - tip_off + dy, cx - dy : cx + dy + 1] = True
    # Bottom arrowhead (exact mirror)
    for dy in range(head_h + 1):
        mask[cy + tip_off - dy, cx - dy : cx + dy + 1] = True

    arr = _new_arr(size)
    # Draw outline using 4-neighbor erosion so 1px tips stay razor sharp!
    ys, xs = np.where(mask)
    for y, x in zip(ys, xs):
        is_border = False
        # Top/bottom apex rows remain crisp 1px point
        if y == cy - tip_off or y == cy + tip_off:
            is_border = True
        elif border >= 2 and (y == cy - tip_off + 1 or y == cy + tip_off - 1):
            is_border = True
        else:
            for step in range(1, border + 1):
                if (
                    y - step < 0 or y + step >= size or x - step < 0 or x + step >= size
                    or not mask[y - step, x] or not mask[y + step, x]
                    or not mask[y, x - step] or not mask[y, x + step]
                ):
                    is_border = True
                    break
        if is_border:
            arr[y, x] = INK
        elif y_top_base < y < y_bot_base:
            arr[y, x] = BEVEL if x > cx else PAPER
        else:
            arr[y, x] = CYAN_HI if x <= cx else CYAN

    # Guarantee 1px outer tips
    return cx, cy, Image.fromarray(arr, mode="RGBA")


def _build_ew_native(size: int) -> tuple[int, int, Image.Image]:
    hx, hy, ns = _build_ns_native(size)
    return hy, hx, ns.transpose(Image.Transpose.TRANSPOSE)


def _build_nwse_native(size: int) -> tuple[int, int, Image.Image]:
    """Symmetric 45-degree diagonal '\\' resize arrow with sharp 1px corner tips."""
    border = _border_px(size)
    cx = size // 2
    cy = size // 2
    t = max(3, int(round(size * 0.14)))
    b = (size - 1) - t
    # Keep exact symmetry around center
    leg = max(6, int(round(size * 0.25)))
    shaft_hw = 1.6 if size <= 48 else (2.4 if size <= 64 else (3.1 if size <= 80 else (3.8 if size <= 96 else 4.8)))

    mask = np.zeros((size, size), dtype=bool)
    for y in range(size):
        for x in range(size):
            # Top-left right triangle rooted at exact corner (t, t)
            if x >= t and y >= t and (x - t) + (y - t) <= leg:
                mask[y, x] = True
            # Bottom-right right triangle rooted at exact corner (b, b)
            elif x <= b and y <= b and (b - x) + (b - y) <= leg:
                mask[y, x] = True
            # Connecting diagonal shaft
            elif (t + 2 <= x <= b - 2) and (t + 2 <= y <= b - 2) and abs(x - y) <= shaft_hw:
                mask[y, x] = True

    arr = _new_arr(size)
    ys, xs = np.where(mask)
    for y, x in zip(ys, xs):
        is_border = False
        # Exact sharp 90-deg tip corners
        if (x == t and y == t) or (x == b and y == b):
            is_border = True
        else:
            for step in range(1, border + 1):
                if (
                    y - step < 0 or y + step >= size or x - step < 0 or x + step >= size
                    or not mask[y - step, x] or not mask[y + step, x]
                    or not mask[y, x - step] or not mask[y, x + step]
                ):
                    is_border = True
                    break
        if is_border:
            arr[y, x] = INK
        else:
            in_tl = (x - t) + (y - t) < leg
            in_br = (b - x) + (b - y) < leg
            if in_tl or in_br:
                arr[y, x] = CYAN_HI if x <= y else CYAN
            else:
                arr[y, x] = BEVEL if x > y else PAPER

    return cx, cy, Image.fromarray(arr, mode="RGBA")


def _build_nesw_native(size: int) -> tuple[int, int, Image.Image]:
    _hx, hy, nwse = _build_nwse_native(size)
    # Keep center hotspot accurate on horizontal flip
    flipped = nwse.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return size // 2, size // 2, flipped


def _build_move_native(size: int) -> tuple[int, int, Image.Image]:
    border = _border_px(size)
    cx = size // 2
    cy = size // 2
    tip_off = int(round(size * 0.36))
    head_h = max(4, int(round(size * 0.13)))
    shaft_hw = 1 if size <= 48 else (2 if size <= 80 else (3 if size <= 96 else 4))

    mask = np.zeros((size, size), dtype=bool)
    # Cross arms
    arm_end = tip_off - head_h
    mask[cy - arm_end : cy + arm_end + 1, cx - shaft_hw : cx + shaft_hw + 1] = True
    mask[cy - shaft_hw : cy + shaft_hw + 1, cx - arm_end : cx + arm_end + 1] = True
    # 4 sharp 45-degree arrowheads
    for d in range(head_h + 1):
        mask[cy - tip_off + d, cx - d : cx + d + 1] = True   # N
        mask[cy + tip_off - d, cx - d : cx + d + 1] = True   # S
        mask[cy - d : cy + d + 1, cx - tip_off + d] = True   # W
        mask[cy - d : cy + d + 1, cx + tip_off - d] = True   # E

    arr = _new_arr(size)
    hub_r = max(1, shaft_hw)
    ys, xs = np.where(mask)
    for y, x in zip(ys, xs):
        is_border = False
        if (
            (x == cx and (y == cy - tip_off or y == cy + tip_off))
            or (y == cy and (x == cx - tip_off or x == cx + tip_off))
        ):
            is_border = True
        else:
            for step in range(1, border + 1):
                if (
                    y - step < 0 or y + step >= size or x - step < 0 or x + step >= size
                    or not mask[y - step, x] or not mask[y + step, x]
                    or not mask[y, x - step] or not mask[y, x + step]
                ):
                    is_border = True
                    break
        if is_border:
            arr[y, x] = INK
        elif abs(x - cx) <= hub_r and abs(y - cy) <= hub_r:
            arr[y, x] = SAND_HI if (x == cx and y == cy) else AMBER
        elif (
            y < cy - arm_end or y > cy + arm_end or x < cx - arm_end or x > cx + arm_end
        ):
            # Cyan arrowheads
            if abs(y - cy) >= abs(x - cx):
                arr[y, x] = CYAN_HI if x <= cx else CYAN
            else:
                arr[y, x] = CYAN_HI if y <= cy else CYAN
        else:
            arr[y, x] = BEVEL if (x > cx and y >= cy) or (y > cy and x >= cx) else PAPER

    return cx, cy, Image.fromarray(arr, mode="RGBA")


def _build_up_native(size: int) -> tuple[int, int, Image.Image]:
    border = _border_px(size)
    cx = size // 2
    tip_y = max(2, int(round(size * 0.13)))
    bot_y = size - 1 - tip_y
    head_h = max(5, int(round(size * 0.18)))
    shaft_hw = 2 if size <= 48 else (3 if size <= 64 else (4 if size <= 96 else 5))

    mask = np.zeros((size, size), dtype=bool)
    for dy in range(head_h + 1):
        mask[tip_y + dy, cx - dy : cx + dy + 1] = True
    mask[tip_y + head_h : bot_y + 1, cx - shaft_hw : cx + shaft_hw + 1] = True

    arr = _new_arr(size)
    ys, xs = np.where(mask)
    for y, x in zip(ys, xs):
        is_border = (y == tip_y)
        if not is_border:
            for step in range(1, border + 1):
                if (
                    y - step < 0 or y + step >= size or x - step < 0 or x + step >= size
                    or not mask[y - step, x] or not mask[y + step, x]
                    or not mask[y, x - step] or not mask[y, x + step]
                ):
                    is_border = True
                    break
        if is_border:
            arr[y, x] = INK
        elif x < cx:
            arr[y, x] = AMBER_HI
        elif x == cx:
            arr[y, x] = AMBER
        else:
            arr[y, x] = AMBER_DK

    return cx, tip_y, Image.fromarray(arr, mode="RGBA")


def _build_pen_native(size: int) -> tuple[int, int, Image.Image]:
    border = float(_border_px(size))
    x0 = max(3, int(round(size * 0.11)))
    y0 = max(3, int(round(size * 0.11)))
    L = size * 0.90
    hw = max(2.2, size * 0.088)
    u_nib = L * 0.24
    u_collar_end = u_nib + L * 0.09
    u_cap_start = L * 0.77
    u_round = L - hw

    # Compute exact SDF inside pen shape
    sqrt2 = math.sqrt(2.0)
    arr = _new_arr(size)
    for y in range(size):
        for x in range(size):
            u = ((x - x0) + (y - y0)) / sqrt2
            v = ((x - x0) - (y - y0)) / sqrt2
            if u < -0.1 or u > L + 0.5:
                continue
            if u <= u_nib:
                # Triangular nib tapering cleanly to exact point at u=0
                max_v = (u / max(u_nib, 1e-6)) * hw
                inside = abs(v) <= max_v + 0.05
                dist_edge = max_v - abs(v)
                # Diagonal cone normal factor
                slope_len = math.hypot(u_nib, hw)
                dist_edge = dist_edge * (u_nib / slope_len)
            elif u <= u_round:
                inside = abs(v) <= hw
                dist_edge = hw - abs(v)
            else:
                du = u - u_round
                rad = math.hypot(du, v)
                inside = rad <= hw
                dist_edge = hw - rad

            if not inside:
                continue
            # Ensure nib apex stays razor-sharp 1px
            if x == x0 and y == y0:
                arr[y, x] = INK
                continue
            if dist_edge < border:
                arr[y, x] = INK
            elif u < u_nib:
                arr[y, x] = BEVEL if v > 0 else PAPER
            elif u < u_collar_end:
                arr[y, x] = AMBER_DK if v > hw * 0.3 else (AMBER_HI if v < 0 else AMBER)
            elif u < u_cap_start:
                arr[y, x] = CRIMSON_HI if v < 0 else CRIMSON
            else:
                arr[y, x] = CYAN_HI if v < 0 else CYAN

    # Guarantee exact crisp nib apex pixel
    arr[y0, x0] = INK
    return x0, y0, Image.fromarray(arr, mode="RGBA")


def _build_help_native(size: int) -> tuple[int, int, Image.Image]:
    border = _border_px(size)
    hx, hy, arrow = _build_arrow_native(
        size,
        x0=max(2, int(round(size * 0.06))),
        y0=max(2, int(round(size * 0.10))),
        h_frac=0.70,
    )

    # Render smooth vector '?' on a 2x supersampled layer
    ss = 2
    S2 = size * ss
    q_layer = Image.new("RGBA", (S2, S2), TRANSP)
    qd = ImageDraw.Draw(q_layer)

    # Position '?' cleanly to the right of the arrow with generous margin
    pad2 = max(3, int(round(size * 0.06))) * ss
    q_w = int(round(size * 0.34)) * ss
    q_h = int(round(size * 0.50)) * ss
    q_r = S2 - pad2
    q_l = q_r - q_w
    q_t = int(round(size * 0.24)) * ss
    q_b = q_t + q_h
    q_cx = (q_l + q_r) // 2
    stroke = max(4, int(round(size * 0.088)) * ss)

    # Top hook arc + stem + circular dot
    arc_box = [q_l + stroke // 2, q_t, q_r - stroke // 2, q_t + int(round(q_h * 0.46))]
    # Smooth arc drawn via dense polyline for clean stroke ends
    acx = (arc_box[0] + arc_box[2]) / 2.0
    acy = (arc_box[1] + arc_box[3]) / 2.0
    arx = (arc_box[2] - arc_box[0]) / 2.0
    ary = (arc_box[3] - arc_box[1]) / 2.0
    pts: list[tuple[float, float]] = []
    for deg in range(195, -25, -5):
        rad = math.radians(deg)
        pts.append((acx + arx * math.cos(rad), acy - ary * math.sin(rad)))
    # Smooth descent into stem
    stem_top_y = q_t + int(round(q_h * 0.46))
    stem_bot_y = q_t + int(round(q_h * 0.67))
    pts.append((q_cx, stem_top_y))
    pts.append((q_cx, stem_bot_y))
    qd.line(pts, fill=CRIMSON, width=stroke, joint="curve")
    # Rounded end caps on arc start and stem bottom
    r_cap = stroke / 2.0
    for px0, py0 in (pts[0], pts[-1]):
        qd.ellipse([px0 - r_cap, py0 - r_cap, px0 + r_cap, py0 + r_cap], fill=CRIMSON)

    # Crisp circular dot below stem
    dot_y = q_b - int(round(stroke * 0.52))
    qd.ellipse([q_cx - r_cap, dot_y - r_cap, q_cx + r_cap, dot_y + r_cap], fill=CRIMSON)

    # Downsample to native size, binarize, shade, and wrap clean outline
    q_small = q_layer.resize((size, size), Image.Resampling.LANCZOS)
    qa = np.array(q_small, dtype=np.uint8)
    q_mask = qa[:, :, 3] >= 120
    q_fill = _new_arr(size)
    ys, xs = np.where(q_mask)
    split_y = (q_t + q_h * 0.45) / ss
    for y, x in zip(ys, xs):
        q_fill[y, x] = CRIMSON_HI if y < split_y else CRIMSON

    q_img = _apply_outline_and_fill(q_fill, mode="8", thickness=border)

    comp = Image.new("RGBA", (size, size), TRANSP)
    comp.alpha_composite(q_img)
    comp.alpha_composite(arrow)
    return hx, hy, comp


# ---------------------------------------------------------------------------
# Native Smooth Rotating Hourglasses (Busy & Working)
# ---------------------------------------------------------------------------

def _render_hourglass_upright(
    canvas_size: int,
    cx: float,
    cy: float,
    hg_h: float,
    sand_frac: float,
    frame_idx: int,
    border: int,
    *,
    show_stream: bool,
) -> Image.Image:
    """Render an upright analytical smooth-glass hourglass with cobalt caps & gold sand."""
    cap_h = max(2.0, hg_h * 0.13)
    bulb_w = hg_h * 0.34
    neck_w = max(1.0, hg_h * 0.055)
    cap_w = bulb_w * 1.12
    inner_top = cy - hg_h / 2.0 + cap_h
    inner_bot = cy + hg_h / 2.0 - cap_h
    half_inner = (inner_bot - inner_top) / 2.0

    # First build crisp silhouette & classify regions
    shape = np.zeros((canvas_size, canvas_size), dtype=bool)
    is_cap = np.zeros((canvas_size, canvas_size), dtype=bool)
    is_top_glass = np.zeros((canvas_size, canvas_size), dtype=bool)
    is_bot_glass = np.zeros((canvas_size, canvas_size), dtype=bool)
    is_neck = np.zeros((canvas_size, canvas_size), dtype=bool)

    for y in range(canvas_size):
        dy = y - cy
        ad = abs(dy)
        if ad > hg_h / 2.0:
            continue
        if ad >= half_inner:
            # Top/bottom Cobalt cap bars
            half_w = cap_w
            for x in range(canvas_size):
                if abs(x - cx) <= half_w:
                    shape[y, x] = True
                    is_cap[y, x] = True
        else:
            # Smooth cosine-waisted glass bulb profile
            t = ad / max(half_inner, 1e-6)  # 0 at waist, 1 at cap
            bulb_profile = math.sin(t * math.pi * 0.5) ** 0.72
            half_w = neck_w + (bulb_w - neck_w) * bulb_profile
            for x in range(canvas_size):
                if abs(x - cx) <= half_w:
                    shape[y, x] = True
                    if ad <= max(1.0, hg_h * 0.06):
                        is_neck[y, x] = True
                    elif dy < 0:
                        is_top_glass[y, x] = True
                    else:
                        is_bot_glass[y, x] = True

    # Erode shape by border to guarantee sand & glass stay strictly inside INK wall
    interior = shape.copy()
    for _ in range(border):
        e = interior.copy()
        e[1:, :] &= interior[:-1, :]
        e[:-1, :] &= interior[1:, :]
        e[:, 1:] &= interior[:, :-1]
        e[:, :-1] &= interior[:, 1:]
        e[0, :] = False; e[-1, :] = False; e[:, 0] = False; e[:, -1] = False
        interior = e

    # Base render: INK border, Cobalt caps, cobalt glass bulbs
    arr = _new_arr(canvas_size)
    arr[shape] = INK

    cap_in = interior & is_cap
    top_in = interior & is_top_glass
    bot_in = interior & is_bot_glass
    neck_in = interior & is_neck

    for y, x in zip(*np.where(cap_in)):
        arr[y, x] = COBALT_HI if (y < cy and y - (cy - hg_h / 2.0) < cap_h * 0.55) or x < cx else COBALT
    for y, x in zip(*np.where(top_in | bot_in | neck_in)):
        arr[y, x] = GLASS_LT if x <= cx - bulb_w * 0.1 else GLASS_DK

    # Drain top bulb strictly from top downward, fill bottom bulb from bottom upward
    top_ys, top_xs = np.where(top_in)
    if len(top_ys) > 0:
        order = np.lexsort((top_xs, top_ys))
        empty_n = int(round(len(order) * sand_frac))
        for idx in order[empty_n:]:
            yy, xx = int(top_ys[idx]), int(top_xs[idx])
            arr[yy, xx] = SAND_HI if xx <= cx else SAND_LO

    bot_ys, bot_xs = np.where(bot_in)
    if len(bot_ys) > 0:
        order = np.lexsort((np.abs(bot_xs - cx), -bot_ys))
        fill_n = int(round(len(order) * sand_frac))
        for idx in order[:fill_n]:
            yy, xx = int(bot_ys[idx]), int(bot_xs[idx])
            arr[yy, xx] = SAND_HI if xx <= cx else SAND_LO

    if show_stream:
        # Thin crisp falling sand stream strictly inside interior neck & center of bottom bulb
        for y in range(int(round(cy - 1)), int(round(inner_bot - border))):
            ix = int(round(cx))
            if 0 <= y < canvas_size and 0 <= ix < canvas_size and interior[y, ix]:
                arr[y, ix] = SAND_HI if (y + frame_idx) % 2 == 0 else SAND_LO

    return Image.fromarray(arr, mode="RGBA")


def _rotate_hourglass_clean(
    upright: Image.Image,
    pivot: tuple[float, float],
    angle_deg: float,
    border: int,
) -> Image.Image:
    """Rotate upright hourglass cleanly via 2x supersampled bicubic + binary threshold + INK rim."""
    s = upright.width
    s2 = s * 2
    big = upright.resize((s2, s2), Image.Resampling.NEAREST)
    pad = s2 // 2
    pw = s2 + pad * 2
    padded = Image.new("RGBA", (pw, pw), TRANSP)
    padded.alpha_composite(big, (pad, pad))
    p2 = (pivot[0] * 2.0 + pad, pivot[1] * 2.0 + pad)
    rot = padded.rotate(-angle_deg, resample=Image.Resampling.BICUBIC, center=p2)
    cropped = rot.crop((pad, pad, pad + s2, pad + s2))
    small = cropped.resize((s, s), Image.Resampling.LANCZOS)
    arr = np.array(_binarize_alpha(small), dtype=np.uint8)
    arr = _seal_rim(arr, thickness=border)
    return Image.fromarray(arr, mode="RGBA")


def _build_busy_frames_native(size: int, n_drain: int = 7) -> tuple[int, int, list[Image.Image]]:
    border = _border_px(size)
    cx = (size - 1) / 2.0
    cy = (size - 1) / 2.0
    # Sized so even at 45-deg clockwise rotation it keeps safe canvas margin
    hg_h = size * 0.66

    drain_frames: list[Image.Image] = []
    for f in range(n_drain + 1):
        frac = 1.0 if f >= n_drain else (f / n_drain)
        im = _render_hourglass_upright(
            size, cx, cy, hg_h, frac, f, border, show_stream=(1 <= f <= n_drain - 2)
        )
        drain_frames.append(im)

    settled = drain_frames[-1]
    rot_frames = [
        _rotate_hourglass_clean(settled, (cx, cy), ang, border)
        for ang in (36, 72, 108, 144)
    ]
    return int(round(cx)), int(round(cy)), drain_frames + rot_frames


def _build_working_frames_native(size: int, n_drain: int = 7) -> tuple[int, int, list[Image.Image]]:
    border = _border_px(size)
    hx, hy, arrow = _build_arrow_native(
        size,
        x0=max(2, int(round(size * 0.05))),
        y0=max(2, int(round(size * 0.10))),
        h_frac=0.68,
    )
    hg_h = size * 0.42
    hcx = size * 0.69
    hcy = size * 0.54
    hg_border = 1 if size <= 80 else 2

    hg_frames: list[Image.Image] = []
    for f in range(n_drain + 1):
        frac = 1.0 if f >= n_drain else (f / n_drain)
        hg = _render_hourglass_upright(
            size, hcx, hcy, hg_h, frac, f, hg_border, show_stream=(1 <= f <= n_drain - 2)
        )
        hg_frames.append(hg)

    settled = hg_frames[-1]
    rot_hgs = [
        _rotate_hourglass_clean(settled, (hcx, hcy), ang, hg_border)
        for ang in (36, 72, 108, 144)
    ]

    frames: list[Image.Image] = []
    for hg in hg_frames + rot_hgs:
        comp = Image.new("RGBA", (size, size), TRANSP)
        comp.alpha_composite(hg)
        # Keep arrow razor-sharp on top during flip
        comp.alpha_composite(arrow)
        frames.append(comp)
    return hx, hy, frames


# ---------------------------------------------------------------------------
# Public Multi-Resolution API
# ---------------------------------------------------------------------------

CURSOR_SPECS: list[tuple[str, str, bool, int]] = [
    ("ryb_arrow", "Normal Select", False, 0),
    ("ryb_hand", "Link Select", False, 0),
    ("ryb_ibeam", "Text Select", False, 0),
    ("ryb_working", "Working in Background", True, 110),
    ("ryb_busy", "Busy", True, 110),
    ("ryb_help", "Help Select", False, 0),
    ("ryb_no", "Unavailable", False, 0),
    ("ryb_cross", "Precision Select", False, 0),
    ("ryb_ns", "Vertical Resize", False, 0),
    ("ryb_ew", "Horizontal Resize", False, 0),
    ("ryb_nwse", "Diagonal Resize 1", False, 0),
    ("ryb_nesw", "Diagonal Resize 2", False, 0),
    ("ryb_move", "Move", False, 0),
    ("ryb_up", "Alternate Select", False, 0),
    ("ryb_pen", "Handwriting", False, 0),
]


def render_cursor_at_size(name: str, size: int) -> tuple[int, int, list[Image.Image]]:
    """Render cursor `name` natively at square resolution `size` with safe margins."""
    builders = {
        "ryb_arrow": lambda s: [(hx, hy, im) for hx, hy, im in [_build_arrow_native(s)]],
        "ryb_hand": lambda s: [_build_hand_native(s)],
        "ryb_ibeam": lambda s: [_build_ibeam_native(s)],
        "ryb_working": lambda s: [(hx, hy, f) for hx, hy, fs in [_build_working_frames_native(s)] for f in fs],
        "ryb_busy": lambda s: [(hx, hy, f) for hx, hy, fs in [_build_busy_frames_native(s)] for f in fs],
        "ryb_help": lambda s: [_build_help_native(s)],
        "ryb_no": lambda s: [_build_no_native(s)],
        "ryb_cross": lambda s: [_build_cross_native(s)],
        "ryb_ns": lambda s: [_build_ns_native(s)],
        "ryb_ew": lambda s: [_build_ew_native(s)],
        "ryb_nwse": lambda s: [_build_nwse_native(s)],
        "ryb_nesw": lambda s: [_build_nesw_native(s)],
        "ryb_move": lambda s: [_build_move_native(s)],
        "ryb_up": lambda s: [_build_up_native(s)],
        "ryb_pen": lambda s: [_build_pen_native(s)],
    }
    assert name in builders, f"Unknown cursor: {name}"
    results = builders[name](size)
    hx, hy = int(results[0][0]), int(results[0][1])
    frames = [_binarize_alpha(r[2]) for r in results]
    for fr in frames:
        _assert_safe_margin(name, size, fr, hx, hy)
    return hx, hy, frames


# ---------------------------------------------------------------------------
# Preview & QA Outputs
# ---------------------------------------------------------------------------

def save_gif(frames96: list[Image.Image], path: Path, duration_ms: int) -> None:
    pal_frames = []
    for f in frames96:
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


def build_hourglass_qa_sheet() -> None:
    """Export 12-frame native 80px QA strip for ryb_working and ryb_busy."""
    cell = 88
    pad = 8
    w = 12 * cell + pad * 2
    h = 2 * (cell + 22) + pad * 3
    sheet = Image.new("RGBA", (w, h), rgba("#061030"))
    d = ImageDraw.Draw(sheet)
    font = load_ui_font(12)

    for row_idx, name in enumerate(("ryb_working", "ryb_busy")):
        _hx, _hy, frames80 = render_cursor_at_size(name, 80)
        y0 = pad + row_idx * (cell + 22 + pad)
        for i, fr in enumerate(frames80):
            x0 = pad + i * cell
            bg = rgba("#0B1B4D") if i < 8 else rgba("#132A6B")
            d.rectangle([x0 + 2, y0, x0 + cell - 2, y0 + cell - 1], fill=bg, outline=rgba("#2A52C8"), width=1)
            sheet.alpha_composite(fr, (x0 + (cell - 80) // 2, y0 + (cell - 80) // 2))
            tag = f"f{i}" if i < 8 else f"r{i-7}"
            d.text((x0 + 6, y0 + cell + 3), f"{name[4:]} {tag}", fill=rgba("#F4F2E8"), font=font)

    sheet.convert("RGB").save(ASSETS_DIR / "qa_hourglass_frames.png", "PNG")


def main() -> None:
    CURSORS_OUT.mkdir(parents=True, exist_ok=True)
    FRAMES_OUT.mkdir(parents=True, exist_ok=True)

    manifest = []
    for name, role, animated, dur_ms in CURSOR_SPECS:
        hx32, hy32, frames32 = render_cursor_at_size(name, 32)
        _hx96, _hy96, frames96 = render_cursor_at_size(name, 96)

        display_idx = 2 if animated and len(frames32) > 2 else 0
        frames32[display_idx].save(CURSORS_OUT / f"{name}_32.png", "PNG")
        frames96[display_idx].save(CURSORS_OUT / f"{name}.png", "PNG")

        gif_file = None
        if animated:
            for old in FRAMES_OUT.glob(f"{name}_*.png"):
                old.unlink()
            gif_file = f"{name}.gif"
            save_gif(frames96, CURSORS_OUT / gif_file, dur_ms)
            for idx, fr in enumerate(frames32):
                fr.save(FRAMES_OUT / f"{name}_{idx}.png", "PNG")

        manifest.append({
            "name": name,
            "role": role,
            "hotspot": [int(hx32), int(hy32)],
            "animated": animated,
            "frames": len(frames32),
            "png": f"{name}.png",
            "png32": f"{name}_32.png",
            "gif": gif_file,
        })

    (CURSORS_OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    build_contact_sheet(manifest)
    build_hourglass_qa_sheet()
    print(f"Built {len(manifest)} native multi-resolution Throwback RYB cursors.")
    for m in manifest:
        print(f"  {m['name']:12s} hotspot32={m['hotspot']} frames={m['frames']}")


if __name__ == "__main__":
    main()
