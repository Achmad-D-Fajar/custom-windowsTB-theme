"""Stage 1 Asset Generator for Throwback RYB 85 (Preview Assets).

Reads palette tokens from ../palette.json and produces:
  - preview/assets/wallpapers/ (5 selected wallpapers resized to 1280x720 JPG)
  - preview/assets/cursors/    (15 pop-art cursors: 96px PNG, 32px PNG, 2 GIFs, manifest.json)
  - preview/assets/icons/      (8 pop-art desktop & folder icons: 256px PNG, manifest.json)
  - preview/assets/sounds/     (5 original Windows T WAVs + 9 synthesized FM WAVs, manifest.json)
  - preview/assets/contact_cursors.png & contact_icons.png (dark/light QA contact sheets)

Does NOT modify any live Windows files or registry keys.
"""

from __future__ import annotations

import json
import math
import shutil
import wave
from pathlib import Path
from typing import Iterable

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
PALETTE_PATH = ROOT / "palette.json"
ASSETS_DIR = ROOT / "preview" / "assets"
WALLPAPERS_OUT = ASSETS_DIR / "wallpapers"
CURSORS_OUT = ASSETS_DIR / "cursors"
ICONS_OUT = ASSETS_DIR / "icons"
SOUNDS_OUT = ASSETS_DIR / "sounds"

WINDOWS_T_DIR = Path(r"C:\Users\user\AppData\Local\Microsoft\Windows\Themes\Windows T")
WINDOWS_T_BG = WINDOWS_T_DIR / "DesktopBackground"

WALLPAPER_MAP = [
    ("01_floppydisks.jpg", "02 micros_1985_wallpapers_final_floppydisks.jpg", "Three Floppies (Lead)"),
    ("02_computer.jpg", "01 micros_1985_wallpapers_final_computer.jpg", "1985 Computer"),
    ("03_pattern.jpg", "08 micros_1985_wallpapers_final_pattern.jpg", "Geometric Floppy Grid"),
    ("04_interface.jpg", "04 micros_1985_wallpapers_interface.jpg", "Interface Blocks"),
    ("05_logopattern.jpg", "06 micros_1985_wallpapers_final_logopattern.jpg", "Striped-O Repeat"),
]

ORIGINAL_SOUNDS = [
    ("s_31_startup_version.wav", "Startup / Theme Change", "Windows T"),
    ("s_ding2.wav", "Device Connect / Disconnect (Original)", "Windows T"),
    ("s_windows_default2.wav", "Mail Notification", "Windows T"),
    ("s_windows_pop-up_blocked2.wav", "Critical Error / Blocked", "Windows T"),
    ("s_windows_restore2.wav", "Windows UAC Prompt", "Windows T"),
]


def hex_to_rgba(h: str, a: int = 255) -> tuple[int, int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def load_palette() -> dict[str, str]:
    data = json.loads(PALETTE_PATH.read_text(encoding="utf-8"))
    return {k: v["hex"] for k, v in data["tokens"].items()}


def load_ui_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\calibrib.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# 1. Wallpapers
# ---------------------------------------------------------------------------

def build_wallpapers() -> list[dict]:
    WALLPAPERS_OUT.mkdir(parents=True, exist_ok=True)
    manifest = []
    for out_name, src_name, title in WALLPAPER_MAP:
        src = WINDOWS_T_BG / src_name
        if not src.exists():
            raise FileNotFoundError(f"Missing source wallpaper: {src}")
        dst = WALLPAPERS_OUT / out_name
        with Image.open(src) as img:
            rgb = img.convert("RGB")
            resized = rgb.resize((1280, 720), Image.Resampling.LANCZOS)
            resized.save(dst, "JPEG", quality=90, optimize=True)
        manifest.append({
            "file": out_name,
            "source": src_name,
            "title": title,
            "width": 1280,
            "height": 720,
            "order": int(out_name[:2]),
        })
    (WALLPAPERS_OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


# ---------------------------------------------------------------------------
# 2. Cursors (256x256 supersampled -> 96x96 + 32x32 PNGs + 2 animated GIFs)
# ---------------------------------------------------------------------------

def new_canvas(size: int = 256) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def draw_outlined_poly(
    draw: ImageDraw.ImageDraw,
    pts: Iterable[tuple[float, float]],
    fill: tuple[int, int, int, int],
    outline: tuple[int, int, int, int],
    stroke: int = 12,
) -> None:
    pts_list = list(pts)
    draw.polygon(pts_list, fill=fill)
    # Thick joined outline using polygon border + round caps at vertices
    n = len(pts_list)
    for i in range(n):
        p1 = pts_list[i]
        p2 = pts_list[(i + 1) % n]
        draw.line([p1, p2], fill=outline, width=stroke)
    r = stroke / 2
    for x, y in pts_list:
        draw.ellipse([x - r, y - r, x + r, y + r], fill=outline)


def draw_base_arrow(
    draw: ImageDraw.ImageDraw,
    P: dict[str, tuple[int, int, int, int]],
    scale: float = 1.0,
    offset: tuple[float, float] = (0, 0),
    show_stripes: bool = True,
) -> None:
    ox, oy = offset
    raw_pts = [
        (36, 26),
        (36, 200),
        (78, 160),
        (106, 224),
        (134, 212),
        (106, 148),
        (162, 148),
    ]
    pts = [(ox + x * scale, oy + y * scale) for x, y in raw_pts]
    stroke = max(8, int(13 * scale))
    draw_outlined_poly(draw, pts, P["paper"], P["ink"], stroke=stroke)

    if show_stripes:
        # Crisp 3-bar RYB accent notch tucked neatly inside the arrow body
        bars = [
            (P["crimson"], 0),
            (P["amber"], 1),
            (P["cyan"], 2),
        ]
        for col, idx in bars:
            y0 = oy + (108 + idx * 14) * scale
            y1 = y0 + 9 * scale
            x0 = ox + (50 + idx * 2) * scale
            x1 = ox + (88 - idx * 3) * scale
            draw.rectangle([x0, y0, x1, y1], fill=col)
        # Re-stroke left vertical edge cleanly
        draw.line(
            [(ox + 36 * scale, oy + 26 * scale), (ox + 36 * scale, oy + 200 * scale)],
            fill=P["ink"],
            width=stroke,
        )
        draw.line(
            [(ox + 36 * scale, oy + 200 * scale), (ox + 78 * scale, oy + 160 * scale)],
            fill=P["ink"],
            width=stroke,
        )


def draw_striped_o_spinner(
    img: Image.Image,
    cx: int,
    cy: int,
    outer_r: int,
    angle_deg: float,
    P: dict[str, tuple[int, int, int, int]],
) -> None:
    """Draws a crisp 80s striped-O segmented ring rotated by angle_deg."""
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    # Dark outer badge backing for crisp outline on any background
    ring_pad = max(8, int(outer_r * 0.19))
    d.ellipse(
        [cx - outer_r - ring_pad, cy - outer_r - ring_pad, cx + outer_r + ring_pad, cy + outer_r + ring_pad],
        fill=P["ink"],
    )
    inner_r = int(outer_r * 0.44)
    # Three bold RYB arcs sweeping around the ring
    colors = [P["crimson"], P["amber"], P["cyan"]]
    for i, col in enumerate(colors):
        a0 = angle_deg + i * 120 + 8
        a1 = angle_deg + (i + 1) * 120 - 8
        d.pieslice([cx - outer_r, cy - outer_r, cx + outer_r, cy + outer_r], start=a0, end=a1, fill=col)
    # Center cutout with crisp cobalt/ink core
    d.ellipse([cx - inner_r, cy - inner_r, cx + inner_r, cy + inner_r], fill=P["cobalt"], outline=P["ink"], width=max(5, int(outer_r * 0.14)))
    # Horizontal 80s CRT stripe accents across center dot
    for dy in (-int(inner_r * 0.38), int(inner_r * 0.2)):
        d.rectangle([cx - inner_r + 3, cy + dy, cx + inner_r - 3, cy + dy + max(3, int(inner_r * 0.18))], fill=P["ink"])
    img.alpha_composite(layer)


def draw_mini_floppy_frame(
    cx: int,
    cy: int,
    size: int,
    body_col: tuple[int, int, int, int],
    angle_deg: float,
    P: dict[str, tuple[int, int, int, int]],
    canvas_size: int = 256,
) -> Image.Image:
    """Draws a chunky 5.25-inch floppy icon rotated on its center."""
    tile = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    half = size // 2
    x0, y0, x1, y1 = cx - half, cy - half, cx + half, cy + half
    stroke = max(10, int(size * 0.085))
    d.rectangle([x0, y0, x1, y1], fill=body_col, outline=P["ink"], width=stroke)
    # Label cutout
    lx0 = x0 + int(size * 0.16)
    ly0 = y0 + int(size * 0.14)
    lx1 = x0 + int(size * 0.62)
    ly1 = y0 + int(size * 0.32)
    d.rectangle([lx0, ly0, lx1, ly1], fill=P["cobalt"], outline=P["ink"], width=max(6, stroke // 2))
    # Write-protect notch
    nx0 = x1 - int(size * 0.18)
    ny0 = y0 + int(size * 0.26)
    ny1 = y0 + int(size * 0.42)
    d.rectangle([nx0, ny0, x1 - stroke // 2, ny1], fill=P["ink"])
    # Center spindle hole
    hr = int(size * 0.16)
    d.ellipse([cx - hr, cy - hr + int(size * 0.08), cx + hr, cy + hr + int(size * 0.08)], fill=P["cobalt"], outline=P["ink"], width=max(6, stroke // 2))
    # Bottom read slot
    sx0 = cx - int(size * 0.05)
    sx1 = cx + int(size * 0.05)
    sy0 = cy + int(size * 0.25)
    d.rectangle([sx0, sy0, sx1, y1 - stroke // 2], fill=P["ink"])
    return tile.rotate(angle_deg, resample=Image.Resampling.BICUBIC, center=(cx, cy))


def make_cursor_arrow(P: dict[str, tuple[int, int, int, int]]) -> Image.Image:
    img, d = new_canvas()
    draw_base_arrow(d, P, scale=1.0, offset=(0, 0), show_stripes=True)
    return img


def make_cursor_hand(P: dict[str, tuple[int, int, int, int]]) -> Image.Image:
    img, d = new_canvas()
    ink = P["ink"]
    paper = P["paper"]
    stroke = 12
    # Palm + curled fingers + pointing index silhouette
    # Pointing index finger
    d.rounded_rectangle([72, 22, 114, 146], radius=21, fill=paper, outline=ink, width=stroke)
    # Thumb poking left
    thumb_pts = [(40, 126), (72, 108), (94, 152), (62, 180)]
    draw_outlined_poly(d, thumb_pts, paper, ink, stroke=stroke)
    # Curled middle, ring, pinky
    d.rounded_rectangle([108, 78, 148, 152], radius=19, fill=paper, outline=ink, width=stroke)
    d.rounded_rectangle([140, 90, 178, 156], radius=18, fill=paper, outline=ink, width=stroke)
    d.rounded_rectangle([170, 106, 204, 162], radius=17, fill=paper, outline=ink, width=stroke)
    # Palm block
    d.rounded_rectangle([70, 120, 200, 194], radius=26, fill=paper, outline=ink, width=stroke)
    # Clean inner white overlap so knuckles & thumb read as one continuous glove
    d.rectangle([84, 114, 102, 148], fill=paper)
    d.rectangle([86, 134, 184, 178], fill=paper)
    d.polygon([(58, 128), (88, 118), (94, 166), (70, 170)], fill=paper)
    # Subtle knuckle lines
    d.line([(114, 118), (114, 146)], fill=ink, width=8)
    d.line([(144, 122), (144, 150)], fill=ink, width=8)
    d.line([(172, 130), (172, 154)], fill=ink, width=8)
    # Bold amber wristband + crimson cuff stripe
    d.rounded_rectangle([68, 182, 198, 220], radius=10, fill=P["amber"], outline=ink, width=stroke)
    d.rectangle([74, 212, 192, 232], fill=P["crimson"], outline=ink, width=stroke)
    return img


def make_cursor_ibeam(P: dict[str, tuple[int, int, int, int]]) -> Image.Image:
    img, d = new_canvas()
    ink = P["ink"]
    stroke = 11
    # Dark outer casing for instant legibility on both light and dark surfaces
    d.rounded_rectangle([84, 22, 172, 62], radius=14, fill=P["amber"], outline=ink, width=stroke)
    d.rounded_rectangle([84, 194, 172, 234], radius=14, fill=P["amber"], outline=ink, width=stroke)
    d.rounded_rectangle([108, 44, 148, 212], radius=10, fill=P["paper"], outline=ink, width=stroke)
    # Re-draw inner serifs cleanly so T-junction merges smoothly
    d.rectangle([96, 34, 160, 50], fill=P["amber"])
    d.rectangle([96, 206, 160, 222], fill=P["amber"])
    # Subtle cyan crossbar tick at vertical midpoint
    d.rounded_rectangle([100, 118, 156, 138], radius=6, fill=P["cyan"], outline=ink, width=8)
    return img


def make_cursor_working_frames(P: dict[str, tuple[int, int, int, int]], n_frames: int = 8) -> list[Image.Image]:
    frames = []
    for i in range(n_frames):
        img, d = new_canvas()
        draw_base_arrow(d, P, scale=0.80, offset=(-8, -4), show_stripes=True)
        draw_striped_o_spinner(img, cx=178, cy=178, outer_r=48, angle_deg=i * (360 / n_frames), P=P)
        frames.append(img)
    return frames


def make_cursor_busy_frames(P: dict[str, tuple[int, int, int, int]], n_frames: int = 8) -> list[Image.Image]:
    cycle = [P["crimson"], P["amber"], P["cyan"], P["amber"]]
    frames = []
    for i in range(n_frames):
        col = cycle[i % len(cycle)]
        angle = i * (360 / n_frames)
        # Keep bold pop-art floppy turning smoothly at center
        frame = draw_mini_floppy_frame(128, 128, 148, col, angle_deg=-angle, P=P)
        frames.append(frame)
    return frames


def make_cursor_help(P: dict[str, tuple[int, int, int, int]]) -> Image.Image:
    img, d = new_canvas()
    draw_base_arrow(d, P, scale=0.78, offset=(-8, -4), show_stripes=True)
    # Bold crimson square badge with white question mark
    d.rounded_rectangle([126, 126, 232, 232], radius=22, fill=P["crimson"], outline=P["ink"], width=12)
    font = load_ui_font(92)
    bbox = d.textbbox((0, 0), "?", font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = 179 - tw / 2 - bbox[0]
    ty = 179 - th / 2 - bbox[1] - 2
    d.text((tx, ty), "?", font=font, fill=P["paper"])
    return img


def make_cursor_no(P: dict[str, tuple[int, int, int, int]]) -> Image.Image:
    img, d = new_canvas()
    ink = P["ink"]
    # Outer crimson ring with clean ink border
    d.ellipse([26, 26, 230, 230], fill=P["crimson"], outline=ink, width=14)
    # Inner cutout hole
    d.ellipse([72, 72, 184, 184], fill=(0, 0, 0, 0), outline=ink, width=14)
    # Crisp diagonal bar laid cleanly across ring
    d.line([(62, 194), (194, 62)], fill=ink, width=48)
    d.line([(62, 194), (194, 62)], fill=P["crimson"], width=24)
    # Re-stroke outer ring cleanly
    d.ellipse([26, 26, 230, 230], outline=ink, width=14)
    return img


def make_cursor_cross(P: dict[str, tuple[int, int, int, int]]) -> Image.Image:
    img, d = new_canvas()
    ink = P["ink"]
    stroke = 11
    # Horizontal & vertical arms leaving crisp center opening
    d.rounded_rectangle([20, 110, 102, 146], radius=10, fill=P["cyan"], outline=ink, width=stroke)
    d.rounded_rectangle([154, 110, 236, 146], radius=10, fill=P["cyan"], outline=ink, width=stroke)
    d.rounded_rectangle([110, 20, 146, 102], radius=10, fill=P["cyan"], outline=ink, width=stroke)
    d.rounded_rectangle([110, 154, 146, 236], radius=10, fill=P["cyan"], outline=ink, width=stroke)
    # Center amber precision pip
    d.ellipse([108, 108, 148, 148], fill=P["amber"], outline=ink, width=10)
    return img


def make_cursor_ns(P: dict[str, tuple[int, int, int, int]]) -> Image.Image:
    img, d = new_canvas()
    pts = [
        (128, 18), (184, 78), (148, 78),
        (148, 178), (184, 178), (128, 238),
        (72, 178), (108, 178), (108, 78), (72, 78),
    ]
    draw_outlined_poly(d, pts, P["cyan"], P["ink"], stroke=12)
    d.rounded_rectangle([108, 112, 148, 144], radius=6, fill=P["amber"], outline=P["ink"], width=8)
    return img


def make_cursor_ew(P: dict[str, tuple[int, int, int, int]]) -> Image.Image:
    return make_cursor_ns(P).rotate(90, resample=Image.Resampling.BICUBIC)


def make_cursor_nwse(P: dict[str, tuple[int, int, int, int]]) -> Image.Image:
    return make_cursor_ns(P).rotate(45, resample=Image.Resampling.BICUBIC)


def make_cursor_nesw(P: dict[str, tuple[int, int, int, int]]) -> Image.Image:
    return make_cursor_ns(P).rotate(-45, resample=Image.Resampling.BICUBIC)


def make_cursor_move(P: dict[str, tuple[int, int, int, int]]) -> Image.Image:
    img, d = new_canvas()
    # Chunky 4-way arrow polygon
    pts = [
        (128, 16), (170, 62), (146, 62), (146, 110),
        (194, 110), (194, 86), (240, 128), (194, 170), (194, 146),
        (146, 146), (146, 194), (170, 194), (128, 240), (86, 194), (110, 194),
        (110, 146), (62, 146), (62, 170), (16, 128), (62, 86), (62, 110),
        (110, 110), (110, 62), (86, 62),
    ]
    draw_outlined_poly(d, pts, P["cyan"], P["ink"], stroke=11)
    d.ellipse([104, 104, 152, 152], fill=P["amber"], outline=P["ink"], width=10)
    return img


def make_cursor_up(P: dict[str, tuple[int, int, int, int]]) -> Image.Image:
    img, d = new_canvas()
    pts = [
        (128, 20), (196, 106), (154, 106),
        (154, 224), (102, 224), (102, 106), (60, 106),
    ]
    draw_outlined_poly(d, pts, P["amber"], P["ink"], stroke=13)
    d.rectangle([108, 184, 148, 206], fill=P["crimson"])
    d.rectangle([108, 156, 148, 178], fill=P["cyan"])
    return img


def make_cursor_pen(P: dict[str, tuple[int, int, int, int]]) -> Image.Image:
    img, d = new_canvas()
    # Tilted 80s drafting stylus pointing bottom-left (hotspot ~5,27)
    # Build upright then rotate cleanly? Easier with explicit diagonal polygons for sharp pixel alignment
    body = [(74, 142), (186, 30), (226, 70), (114, 182)]
    draw_outlined_poly(d, body, P["crimson"], P["ink"], stroke=12)
    # Amber grip band
    band = [(104, 112), (138, 78), (178, 118), (144, 152)]
    draw_outlined_poly(d, band, P["amber"], P["ink"], stroke=10)
    # Nib cone
    nib = [(38, 218), (74, 142), (114, 182)]
    draw_outlined_poly(d, nib, P["paper"], P["ink"], stroke=12)
    # Crisp dark nib tip
    tip = [(38, 218), (54, 184), (72, 202)]
    draw_outlined_poly(d, tip, P["cyan"], P["ink"], stroke=8)
    # Eraser cap highlight
    cap = [(172, 44), (192, 24), (232, 64), (212, 84)]
    draw_outlined_poly(d, cap, P["cyan"], P["ink"], stroke=10)
    return img


def save_gif(frames: list[Image.Image], path: Path, duration_ms: int, size: int = 96) -> None:
    small_frames = [f.resize((size, size), Image.Resampling.LANCZOS) for f in frames]
    # Convert RGBA frames cleanly to quantized palette with dedicated transparency index 0
    pal_frames = []
    for f in small_frames:
        arr = np.array(f)
        alpha = arr[:, :, 3]
        rgb = f.convert("RGB")
        q = rgb.quantize(colors=255, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
        q_arr = np.array(q, dtype=np.uint8)
        # Shift palette indices by +1 so 0 is strictly transparent
        old_pal = q.getpalette() or []
        new_pal = [6, 16, 48] + old_pal[: 255 * 3]
        new_pal += [0] * (768 - len(new_pal))
        q_arr = np.where(alpha < 96, 0, q_arr + 1).astype(np.uint8)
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


def build_cursors(pal: dict[str, str]) -> list[dict]:
    CURSORS_OUT.mkdir(parents=True, exist_ok=True)
    P = {
        "ink": hex_to_rgba(pal["ink_outline"]),
        "paper": hex_to_rgba(pal["ink_paper"]),
        "cobalt": hex_to_rgba(pal["royal_cobalt"]),
        "crimson": hex_to_rgba(pal["floppy_crimson"]),
        "amber": hex_to_rgba(pal["floppy_amber"]),
        "cyan": hex_to_rgba(pal["floppy_cyan"]),
    }

    specs = [
        ("ryb_arrow", "Normal Select", [4, 3], False, lambda: [make_cursor_arrow(P)], 0),
        ("ryb_hand", "Link Select", [11, 3], False, lambda: [make_cursor_hand(P)], 0),
        ("ryb_ibeam", "Text Select", [16, 16], False, lambda: [make_cursor_ibeam(P)], 0),
        ("ryb_working", "Working in Background", [4, 3], True, lambda: make_cursor_working_frames(P, 8), 100),
        ("ryb_busy", "Busy", [16, 16], True, lambda: make_cursor_busy_frames(P, 8), 110),
        ("ryb_help", "Help Select", [4, 3], False, lambda: [make_cursor_help(P)], 0),
        ("ryb_no", "Unavailable", [16, 16], False, lambda: [make_cursor_no(P)], 0),
        ("ryb_cross", "Precision Select", [16, 16], False, lambda: [make_cursor_cross(P)], 0),
        ("ryb_ns", "Vertical Resize", [16, 16], False, lambda: [make_cursor_ns(P)], 0),
        ("ryb_ew", "Horizontal Resize", [16, 16], False, lambda: [make_cursor_ew(P)], 0),
        ("ryb_nwse", "Diagonal Resize 1", [16, 16], False, lambda: [make_cursor_nwse(P)], 0),
        ("ryb_nesw", "Diagonal Resize 2", [16, 16], False, lambda: [make_cursor_nesw(P)], 0),
        ("ryb_move", "Move", [16, 16], False, lambda: [make_cursor_move(P)], 0),
        ("ryb_up", "Alternate Select", [16, 3], False, lambda: [make_cursor_up(P)], 0),
        ("ryb_pen", "Handwriting", [5, 27], False, lambda: [make_cursor_pen(P)], 0),
    ]

    manifest = []
    for name, role, hotspot, animated, builder, dur_ms in specs:
        frames = builder()
        f0 = frames[0]
        f0.resize((96, 96), Image.Resampling.LANCZOS).save(CURSORS_OUT / f"{name}.png", "PNG")
        f0.resize((32, 32), Image.Resampling.LANCZOS).save(CURSORS_OUT / f"{name}_32.png", "PNG")
        gif_file = None
        if animated:
            gif_file = f"{name}.gif"
            save_gif(frames, CURSORS_OUT / gif_file, dur_ms, size=96)
        manifest.append({
            "name": name,
            "role": role,
            "hotspot": hotspot,
            "animated": animated,
            "frames": len(frames),
            "png": f"{name}.png",
            "png32": f"{name}_32.png",
            "gif": gif_file,
        })

    (CURSORS_OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


# ---------------------------------------------------------------------------
# 3. Icons (1024x1024 supersampled -> 256x256 PNGs)
# ---------------------------------------------------------------------------

def make_icon_this_pc(P: dict[str, tuple[int, int, int, int]]) -> Image.Image:
    """1985 CRT Monitor matching 01_computer.jpg."""
    img, d = new_canvas(1024)
    ink = P["ink"]
    stroke = 28
    # Desktop CPU tower base (indigo-cobalt)
    d.rounded_rectangle([140, 626, 884, 836], radius=22, fill=P["indigo"], outline=ink, width=stroke)
    # Two crimson floppy drive slots on left
    for sx in (194, 388):
        d.rectangle([sx, 678, sx + 168, 756], fill=P["crimson"], outline=ink, width=22)
        d.line([(sx + 28, 717), (sx + 140, 717)], fill=ink, width=18)
    # Ventilation louvers on right
    for vx in range(626, 826, 28):
        d.line([(vx, 672), (vx, 790)], fill=ink, width=14)
    # Monitor neck pedestal
    d.rectangle([404, 558, 620, 640], fill=P["crimson"], outline=ink, width=stroke)
    # CRT outer bezel (crimson pop-art frame)
    d.rounded_rectangle([208, 128, 816, 584], radius=48, fill=P["crimson"], outline=ink, width=stroke)
    # Recessed royal cobalt screen
    d.rounded_rectangle([274, 194, 750, 518], radius=26, fill=P["cobalt"], outline=ink, width=24)
    # Retro amber prompt line + cyan block cursor on CRT screen
    d.rectangle([338, 282, 540, 326], fill=P["amber"])
    d.rectangle([558, 282, 608, 326], fill=P["cyan"])
    d.rectangle([338, 358, 668, 386], fill=P["cyan"])
    d.rectangle([338, 414, 512, 442], fill=P["paper"])
    # Subtle keyboard shelf slab beneath desktop unit
    kb_pts = [(146, 858), (878, 858), (944, 944), (80, 944)]
    draw_outlined_poly(d, kb_pts, P["cyan"], ink, stroke=stroke)
    for kx in range(190, 810, 68):
        d.rounded_rectangle([kx, 882, kx + 42, 916], radius=6, fill=ink)
    return img


def make_icon_user_files(P: dict[str, tuple[int, int, int, int]]) -> Image.Image:
    """Iconic 5.25-inch Amber Floppy matching 01_floppydisks.jpg."""
    img, d = new_canvas(1024)
    ink = P["ink"]
    stroke = 30
    d.rectangle([144, 144, 880, 880], fill=P["amber"], outline=ink, width=stroke)
    # Top label window
    d.rectangle([240, 224, 624, 380], fill=P["cobalt"], outline=ink, width=24)
    # Subtle label accent bars
    d.rectangle([280, 266, 560, 294], fill=P["paper"])
    d.rectangle([280, 316, 468, 342], fill=P["cyan"])
    # Write-protect notch cutout on right edge
    d.rectangle([756, 316, 868, 446], fill=ink)
    # Center spindle hub ring + hole
    d.ellipse([388, 434, 636, 682], fill=P["cobalt"], outline=ink, width=26)
    # Bottom read slot cutout
    d.rectangle([476, 704, 548, 870], fill=ink)
    return img


def make_icon_network(P: dict[str, tuple[int, int, int, int]]) -> Image.Image:
    """Striped-O Retro Globe matching 03_pattern.jpg & 05_logopattern.jpg."""
    img, d = new_canvas(1024)
    ink = P["ink"]
    stroke = 28
    # Outer circle filled cobalt with crisp outline
    d.ellipse([128, 128, 896, 896], fill=P["cobalt"], outline=ink, width=stroke)
    # Horizontal cyan 80s bands clipped to circle
    band_layer = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    bd = ImageDraw.Draw(band_layer)
    for y in (190, 310, 430, 550, 670, 790):
        bd.rectangle([128, y, 896, y + 66], fill=P["cyan"])
    # Center core disc cutout matching the iconic striped-O logo
    bd.ellipse([334, 334, 690, 690], fill=P["cobalt"])
    # Circular mask
    mask = Image.new("L", (1024, 1024), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([148, 148, 876, 876], fill=255)
    img.paste(band_layer, (0, 0), mask)
    # Re-stroke outer edge & inner hub cleanly with bold amber equatorial pips
    d.ellipse([128, 128, 896, 896], outline=ink, width=stroke)
    d.ellipse([334, 334, 690, 690], fill=P["cobalt"], outline=ink, width=26)
    # Horizontal center globe bar
    d.rectangle([346, 476, 678, 548], fill=P["amber"], outline=ink, width=18)
    d.line([(512, 346), (512, 678)], fill=P["amber"], width=18)
    d.ellipse([334, 334, 690, 690], outline=ink, width=26)
    return img


def make_icon_recycle(P: dict[str, tuple[int, int, int, int]], full: bool) -> Image.Image:
    """Geometric 80s Desktop Bin (empty or overflowing with RYB mini floppies)."""
    img, d = new_canvas(1024)
    ink = P["ink"]
    stroke = 28

    if full:
        # Mini RYB floppies peeking cleanly out the top of the bin
        f_red = draw_mini_floppy_frame(356, 330, 270, P["crimson"], -16, P, canvas_size=1024)
        f_amber = draw_mini_floppy_frame(536, 260, 280, P["amber"], 7, P, canvas_size=1024)
        f_cyan = draw_mini_floppy_frame(688, 344, 250, P["cyan"], 22, P, canvas_size=1024)
        img.alpha_composite(f_red)
        img.alpha_composite(f_amber)
        img.alpha_composite(f_cyan)

    # Bin body trapezoid
    body = [(216, 366), (808, 366), (736, 894), (288, 894)]
    draw_outlined_poly(d, body, P["cobalt"], ink, stroke=stroke)

    # Three bold vertical cyan ribs inside bin (cleanly outlined pills)
    for top_x, bot_x in [(360, 400), (512, 512), (664, 624)]:
        rib_pts = [
            (top_x - 28, 466),
            (top_x + 28, 466),
            (bot_x + 24, 822),
            (bot_x - 24, 822),
        ]
        draw_outlined_poly(d, rib_pts, P["cyan"], ink, stroke=16)

    # Rim collar bar
    d.rounded_rectangle([176, 338, 848, 418], radius=22, fill=P["cyan"], outline=ink, width=stroke)

    if not full:
        # Clean resting lid with amber handle when empty
        d.rounded_rectangle([404, 200, 620, 278], radius=16, fill=P["amber"], outline=ink, width=stroke)
        d.rounded_rectangle([196, 252, 828, 332], radius=22, fill=P["crimson"], outline=ink, width=stroke)
    return img


def make_icon_folder(P: dict[str, tuple[int, int, int, int]], fill_col: tuple[int, int, int, int], stripe_col: tuple[int, int, int, int]) -> Image.Image:
    """Clean bold-outlined 80s folder silhouette."""
    img, d = new_canvas(1024)
    ink = P["ink"]
    stroke = 28
    # Back tab shape
    back = [
        (112, 232),
        (430, 232),
        (492, 316),
        (912, 316),
        (912, 820),
        (112, 820),
    ]
    draw_outlined_poly(d, back, P["cobalt"], ink, stroke=stroke)
    # Front flap with flat 80s offset
    d.rounded_rectangle([112, 344, 912, 820], radius=28, fill=fill_col, outline=ink, width=stroke)
    # Signature top edge stripe + mini square emblem on right
    d.rectangle([168, 404, 856, 444], fill=stripe_col, outline=ink, width=14)
    d.rectangle([710, 624, 836, 750], fill=P["cobalt"], outline=ink, width=18)
    d.rectangle([742, 656, 804, 718], fill=stripe_col)
    return img


def build_icons(pal: dict[str, str]) -> list[dict]:
    ICONS_OUT.mkdir(parents=True, exist_ok=True)
    P = {
        "ink": hex_to_rgba(pal["ink_outline"]),
        "paper": hex_to_rgba(pal["ink_paper"]),
        "cobalt": hex_to_rgba(pal["royal_cobalt"]),
        "indigo": hex_to_rgba("#483698"),
        "crimson": hex_to_rgba(pal["floppy_crimson"]),
        "amber": hex_to_rgba(pal["floppy_amber"]),
        "cyan": hex_to_rgba(pal["floppy_cyan"]),
    }

    specs = [
        ("this_pc.png", "This PC", "Desktop CLSID", make_icon_this_pc(P)),
        ("user_files.png", "User Files", "Desktop CLSID", make_icon_user_files(P)),
        ("network.png", "Network", "Desktop CLSID", make_icon_network(P)),
        ("recycle_empty.png", "Recycle Bin (Empty)", "Desktop CLSID", make_icon_recycle(P, full=False)),
        ("recycle_full.png", "Recycle Bin (Full)", "Desktop CLSID", make_icon_recycle(P, full=True)),
        ("folder_red.png", "Crimson Folder", "Optional Folder", make_icon_folder(P, P["crimson"], P["amber"])),
        ("folder_amber.png", "Amber Folder", "Optional Folder", make_icon_folder(P, P["amber"], P["crimson"])),
        ("folder_cyan.png", "Cyan Folder", "Optional Folder", make_icon_folder(P, P["cyan"], P["amber"])),
    ]

    manifest = []
    for fname, label, category, img in specs:
        out = img.resize((256, 256), Image.Resampling.LANCZOS)
        out.save(ICONS_OUT / fname, "PNG")
        manifest.append({"file": fname, "label": label, "category": category})
    (ICONS_OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


# ---------------------------------------------------------------------------
# 4. Sounds (5 original Windows T WAVs + 9 synthesized 80s FM WAVs)
# ---------------------------------------------------------------------------

SR = 44100


def wav_metrics(path: Path) -> tuple[float, float, float]:
    """Return (duration_s, rms, peak) for 16-bit PCM WAV."""
    with wave.open(str(path), "rb") as w:
        nf = w.getnframes()
        ch = w.getnchannels()
        fr = w.getframerate()
        raw = w.readframes(nf)
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
    if ch > 1:
        arr = arr.reshape(-1, ch)
    rms = float(np.sqrt(np.mean(arr ** 2)))
    peak = float(np.max(np.abs(arr)))
    return nf / fr, rms, peak


def fm_tone(
    freqs: list[tuple[float, float, float]],
    dur: float,
    mod_ratio: float = 2.0,
    mod_index: float = 1.4,
    stereo_detune: float = 0.0025,
    decay_rate: float = 6.5,
) -> np.ndarray:
    """Synthesize a crisp 80s stereo 2-operator FM voice sequence.

    freqs: list of (start_s, end_s, hz)
    """
    n = int(dur * SR)
    left = np.zeros(n, dtype=np.float64)
    right = np.zeros(n, dtype=np.float64)
    for t0, t1, f in freqs:
        i0 = max(0, int(t0 * SR))
        i1 = min(n, int(t1 * SR))
        if i1 <= i0:
            continue
        t = np.arange(i1 - i0, dtype=np.float64) / SR
        seg_dur = t1 - t0
        # Fast attack, exponential decay, clean 5ms anti-click tail
        env = np.minimum(1.0, t / 0.006) * np.exp(-decay_rate * t / max(0.08, seg_dur))
        tail = int(min(len(env), 0.006 * SR))
        if tail > 0:
            env[-tail:] *= np.linspace(1.0, 0.0, tail)
        mi = mod_index * np.exp(-8.0 * t / max(0.08, seg_dur))
        # Left & right subtle chorus detune
        fl = f * (1.0 - stereo_detune)
        fr = f * (1.0 + stereo_detune)
        sig_l = np.sin(2 * np.pi * fl * t + mi * np.sin(2 * np.pi * fl * mod_ratio * t))
        sig_r = np.sin(2 * np.pi * fr * t + mi * np.sin(2 * np.pi * fr * mod_ratio * t))
        # Warm triangle harmonic blend
        sig_l = 0.78 * sig_l + 0.22 * (2 / np.pi * np.arcsin(np.sin(2 * np.pi * fl * t)))
        sig_r = 0.78 * sig_r + 0.22 * (2 / np.pi * np.arcsin(np.sin(2 * np.pi * fr * t)))
        left[i0:i1] += sig_l * env
        right[i0:i1] += sig_r * env
    return np.stack([left, right], axis=1)


def fm_sweep(f0: float, f1: float, dur: float, mod_index: float = 0.9, click: bool = False) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    freqs = f0 * ((f1 / f0) ** (t / dur))
    phase_l = 2 * np.pi * np.cumsum(freqs * 0.998) / SR
    phase_r = 2 * np.pi * np.cumsum(freqs * 1.002) / SR
    env = np.minimum(1.0, t / 0.005) * np.exp(-4.0 * t / dur)
    tail = int(0.008 * SR)
    env[-tail:] *= np.linspace(1.0, 0.0, tail)
    sig_l = np.sin(phase_l + mod_index * np.sin(2 * phase_l)) * env
    sig_r = np.sin(phase_r + mod_index * np.sin(2 * phase_r)) * env
    if click:
        rng = np.random.default_rng(1985)
        click_len = int(0.035 * SR)
        burst = rng.normal(0.0, 0.55, click_len) * np.exp(-np.arange(click_len) / (0.008 * SR))
        sig_l[:click_len] += burst
        sig_r[:click_len] += burst
    return np.stack([sig_l, sig_r], axis=1)


def write_normalized_wav(path: Path, stereo: np.ndarray, target_rms: float) -> tuple[float, float, float]:
    rms = float(np.sqrt(np.mean(stereo ** 2)))
    if rms > 1e-6:
        stereo = stereo * (target_rms / rms)
    peak = float(np.max(np.abs(stereo)))
    if peak > 0.90:
        stereo = stereo * (0.90 / peak)
    pcm = np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return wav_metrics(path)


def build_sounds() -> list[dict]:
    SOUNDS_OUT.mkdir(parents=True, exist_ok=True)
    manifest = []
    target_rms = 0.08
    for fname, event, source in ORIGINAL_SOUNDS:
        src = WINDOWS_T_DIR / fname
        if not src.exists():
            raise FileNotFoundError(f"Missing original WAV: {src}")
        dst = SOUNDS_OUT / fname
        shutil.copy2(src, dst)
        dur, rms, peak = wav_metrics(dst)
        if fname == "s_windows_default2.wav":
            # Balance synthesized FM level smoothly with the louder Windows T cues
            target_rms = min(max(rms, 0.018), 0.032)
        manifest.append({
            "file": fname,
            "event": event,
            "source": source,
            "duration": round(dur, 2),
            "rms": round(rms, 4),
            "peak": round(peak, 4),
        })

    # 9 synthesized 80s FM/triangle sounds matched to s_ding2.wav RMS
    synth_specs = [
        ("ryb_notify.wav", "System Notification", fm_tone([(0.0, 0.18, 523.25), (0.10, 0.36, 783.99)], 0.36, 2.0, 1.2, decay_rate=5.0)),
        ("ryb_usb_in.wav", "Device Connect (USB In)", fm_tone([(0.0, 0.11, 523.25), (0.08, 0.19, 659.25), (0.16, 0.32, 783.99)], 0.32, 2.0, 1.1, decay_rate=4.8)),
        ("ryb_usb_out.wav", "Device Disconnect (USB Out)", fm_tone([(0.0, 0.11, 783.99), (0.08, 0.19, 659.25), (0.16, 0.32, 523.25)], 0.32, 2.0, 1.1, decay_rate=5.0)),
        ("ryb_recycle.wav", "Empty Recycle Bin", fm_sweep(640.0, 130.0, 0.42, mod_index=1.0, click=True)),
        ("ryb_minimize.wav", "Window Minimize", fm_sweep(680.0, 260.0, 0.16, mod_index=0.8)),
        ("ryb_maximize.wav", "Window Maximize", fm_sweep(260.0, 680.0, 0.16, mod_index=0.8)),
        ("ryb_open.wav", "Open Program", fm_tone([(0.0, 0.09, 440.0), (0.06, 0.18, 587.33)], 0.18, 3.0, 0.9, decay_rate=5.5)),
        ("ryb_close.wav", "Close Program", fm_tone([(0.0, 0.09, 587.33), (0.06, 0.18, 440.0)], 0.18, 3.0, 0.9, decay_rate=5.5)),
        ("ryb_menu_cmd.wav", "Menu Command", fm_tone([(0.0, 0.08, 987.77)], 0.08, 2.0, 0.8, decay_rate=8.0)),
    ]

    for fname, event, audio in synth_specs:
        dur, rms, peak = write_normalized_wav(SOUNDS_OUT / fname, audio, target_rms=target_rms)
        manifest.append({
            "file": fname,
            "event": event,
            "source": "Synthesized FM",
            "duration": round(dur, 2),
            "rms": round(rms, 4),
            "peak": round(peak, 4),
        })

    (SOUNDS_OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


# ---------------------------------------------------------------------------
# 5. QA Contact Sheets (split dark #061030 / light #F4F2E8)
# ---------------------------------------------------------------------------

def build_cursor_contact_sheet(cursors: list[dict], pal: dict[str, str]) -> None:
    cols = 5
    rows = math.ceil(len(cursors) / cols)
    cell_w, cell_h = 220, 170
    sheet = Image.new("RGBA", (cols * cell_w, rows * cell_h), hex_to_rgba(pal["canvas_deep"]))
    d = ImageDraw.Draw(sheet)
    font = load_ui_font(15)
    sub = load_ui_font(12)
    dark = hex_to_rgba(pal["canvas_deep"])
    light = hex_to_rgba(pal["ink_paper"])
    rule = hex_to_rgba(pal["cobalt_rule"])

    for idx, c in enumerate(cursors):
        r, col = divmod(idx, cols)
        x0, y0 = col * cell_w, r * cell_h
        # Split dark/light tile backdrop
        d.rectangle([x0, y0, x0 + cell_w // 2, y0 + cell_h - 36], fill=dark)
        d.rectangle([x0 + cell_w // 2, y0, x0 + cell_w, y0 + cell_h - 36], fill=light)
        d.rectangle([x0, y0 + cell_h - 36, x0 + cell_w, y0 + cell_h], fill=hex_to_rgba(pal["surface_cobalt"]))
        d.rectangle([x0, y0, x0 + cell_w - 1, y0 + cell_h - 1], outline=rule, width=1)
        with Image.open(CURSORS_OUT / c["png"]) as cur_img:
            cur_rgba = cur_img.convert("RGBA")
            sheet.alpha_composite(cur_rgba, (x0 + (cell_w - 96) // 2, y0 + 18))
        label = f"{c['name']}" + (" [GIF]" if c["animated"] else "")
        d.text((x0 + 10, y0 + cell_h - 32), label, fill=light, font=font)
        d.text((x0 + 10, y0 + cell_h - 15), c["role"], fill=hex_to_rgba(pal["ink_muted"]), font=sub)

    sheet.convert("RGB").save(ASSETS_DIR / "contact_cursors.png", "PNG")


def build_icon_contact_sheet(icons: list[dict], pal: dict[str, str]) -> None:
    cols = 4
    rows = math.ceil(len(icons) / cols)
    cell_w, cell_h = 260, 230
    sheet = Image.new("RGBA", (cols * cell_w, rows * cell_h), hex_to_rgba(pal["canvas_deep"]))
    d = ImageDraw.Draw(sheet)
    font = load_ui_font(16)
    sub = load_ui_font(13)
    dark = hex_to_rgba(pal["canvas_deep"])
    light = hex_to_rgba(pal["ink_paper"])
    rule = hex_to_rgba(pal["cobalt_rule"])

    for idx, ic in enumerate(icons):
        r, col = divmod(idx, cols)
        x0, y0 = col * cell_w, r * cell_h
        d.rectangle([x0, y0, x0 + cell_w // 2, y0 + cell_h - 46], fill=dark)
        d.rectangle([x0 + cell_w // 2, y0, x0 + cell_w, y0 + cell_h - 46], fill=light)
        d.rectangle([x0, y0 + cell_h - 46, x0 + cell_w, y0 + cell_h], fill=hex_to_rgba(pal["surface_cobalt"]))
        d.rectangle([x0, y0, x0 + cell_w - 1, y0 + cell_h - 1], outline=rule, width=1)
        with Image.open(ICONS_OUT / ic["file"]) as im:
            im_s = im.convert("RGBA").resize((156, 156), Image.Resampling.LANCZOS)
            sheet.alpha_composite(im_s, (x0 + (cell_w - 156) // 2, y0 + 14))
        d.text((x0 + 12, y0 + cell_h - 40), ic["label"], fill=light, font=font)
        d.text((x0 + 12, y0 + cell_h - 20), ic["category"], fill=hex_to_rgba(pal["ink_muted"]), font=sub)

    sheet.convert("RGB").save(ASSETS_DIR / "contact_icons.png", "PNG")


def main() -> None:
    pal = load_palette()
    wallpapers = build_wallpapers()
    cursors = build_cursors(pal)
    icons = build_icons(pal)
    sounds = build_sounds()
    build_cursor_contact_sheet(cursors, pal)
    build_icon_contact_sheet(icons, pal)

    print(f"Wallpapers: {len(wallpapers)}")
    print(f"Cursors:    {len(cursors)} ({sum(1 for c in cursors if c['animated'])} animated GIFs)")
    print(f"Icons:      {len(icons)}")
    print(f"Sounds:     {len(sounds)} ({sum(1 for s in sounds if s['source'] == 'Synthesized FM')} synthesized FM)")
    print("Contact sheets written to preview/assets/contact_cursors.png and contact_icons.png")


if __name__ == "__main__":
    main()
