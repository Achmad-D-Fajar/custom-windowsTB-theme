"""Experimental +1px #060A18 exterior outline pass (with instant --restore rollback).

Usage:
  python scripts/apply_bold_outline_experiment.py           # backup (first run) + apply bold +1px outline
  python scripts/apply_bold_outline_experiment.py --restore # revert verbatim to thin 1px outline backup
"""

from __future__ import annotations

from collections import deque
import json
import math
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "preview" / "assets"
ICONS_DIR = ASSETS_DIR / "icons"
NATIVE_DIR = ICONS_DIR / "native48"
CURSORS_DIR = ASSETS_DIR / "cursors"
FRAMES_DIR = CURSORS_DIR / "frames"
BACKUP_DIR = ROOT / "backup_thin_outline"

INK = (6, 10, 24, 255)


def load_ui_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in (r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"):
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def rgba(h: str) -> tuple[int, int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 255)


def ensure_backup() -> None:
    if BACKUP_DIR.exists():
        return
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ICONS_DIR, BACKUP_DIR / "icons")
    shutil.copytree(CURSORS_DIR, BACKUP_DIR / "cursors")
    for sheet in ("contact_icons.png", "contact_cursors.png", "qa_hourglass_frames.png"):
        src = ASSETS_DIR / sheet
        if src.exists():
            shutil.copy2(src, BACKUP_DIR / sheet)
    print(f"Created clean rollback backup at {BACKUP_DIR}")


def restore_backup() -> None:
    if not BACKUP_DIR.exists():
        print("No backup_thin_outline/ found to restore.")
        return
    shutil.rmtree(ICONS_DIR, ignore_errors=True)
    shutil.rmtree(CURSORS_DIR, ignore_errors=True)
    shutil.copytree(BACKUP_DIR / "icons", ICONS_DIR)
    shutil.copytree(BACKUP_DIR / "cursors", CURSORS_DIR)
    for sheet in ("contact_icons.png", "contact_cursors.png", "qa_hourglass_frames.png"):
        src = BACKUP_DIR / sheet
        if src.exists():
            shutil.copy2(src, ASSETS_DIR / sheet)
    print("Restored original thin 1px outline icons, cursors, and QA sheets verbatim.")


def _exterior_mask(opaque: np.ndarray) -> np.ndarray:
    """Return boolean mask of transparent pixels connected to the image perimeter (4-connected)."""
    h, w = opaque.shape
    ext = np.zeros((h, w), dtype=bool)
    q: deque[tuple[int, int]] = deque()
    for x in range(w):
        if not opaque[0, x] and not ext[0, x]:
            ext[0, x] = True
            q.append((x, 0))
        if not opaque[h - 1, x] and not ext[h - 1, x]:
            ext[h - 1, x] = True
            q.append((x, h - 1))
    for y in range(h):
        if not opaque[y, 0] and not ext[y, 0]:
            ext[y, 0] = True
            q.append((0, y))
        if not opaque[y, w - 1] and not ext[y, w - 1]:
            ext[y, w - 1] = True
            q.append((w - 1, y))
    while q:
        x, y = q.popleft()
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            nx, ny = x + dx, y + dy
            if 0 <= nx < w and 0 <= ny < h and not opaque[ny, nx] and not ext[ny, nx]:
                ext[ny, nx] = True
                q.append((nx, ny))
    return ext


def _connected_components(opaque: np.ndarray) -> tuple[np.ndarray, int]:
    """Label 4-connected opaque components (1..N) for composite separation."""
    h, w = opaque.shape
    labels = np.zeros((h, w), dtype=np.int32)
    cur = 0
    for y in range(h):
        for x in range(w):
            if not opaque[y, x] or labels[y, x] != 0:
                continue
            cur += 1
            q: deque[tuple[int, int]] = deque([(x, y)])
            labels[y, x] = cur
            while q:
                cx, cy = q.popleft()
                for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                    nx, ny = cx + dx, cy + dy
                    if 0 <= nx < w and 0 <= ny < h and opaque[ny, nx] and labels[ny, nx] == 0:
                        labels[ny, nx] = cur
                        q.append((nx, ny))
    return labels, cur


def tidy_bold_outline(
    im: Image.Image,
    square_corners: bool = False,
    preserve_holes: bool = True,
    keep_components_apart: bool = False,
) -> Image.Image:
    """Tidy +1px exterior #060A18 outline preserving interior holes, crisp corners, and separation."""
    arr = np.array(im.convert("RGBA"), dtype=np.uint8)
    out = arr.copy()
    h, w, _ = arr.shape
    opaque = arr[:, :, 3] > 0
    eligible = _exterior_mask(opaque) if preserve_holes else ~opaque

    # Compute 4-connected original neighbor counts to distinguish flat box corners from 1px tips
    orig_n4 = np.zeros((h, w), dtype=np.int32)
    for y in range(h):
        for x in range(w):
            if not opaque[y, x]:
                continue
            cnt = 0
            for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and opaque[ny, nx]:
                    cnt += 1
            orig_n4[y, x] = cnt

    labels, n_comp = _connected_components(opaque) if keep_components_apart else (None, 0)

    # Pass 1: 4-neighbor exterior dilation
    added = np.zeros((h, w), dtype=bool)
    for y in range(h):
        for x in range(w):
            if not eligible[y, x]:
                continue
            touch_labels = set()
            touches = False
            for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and opaque[ny, nx]:
                    touches = True
                    if labels is not None:
                        touch_labels.add(int(labels[ny, nx]))
            if not touches:
                continue
            # Never fuse separate components (e.g. arrow and '?' in ryb_help)
            if keep_components_apart and n_comp > 1 and len(touch_labels) > 1:
                continue
            added[y, x] = True

    # On composite cursors, also keep a crisp 1px gap against opposing-component pixels if newly added
    if keep_components_apart and n_comp > 1 and labels is not None:
        # Build source label for each added pixel
        added_lbl = np.zeros((h, w), dtype=np.int32)
        for y in range(h):
            for x in range(w):
                if not added[y, x]:
                    continue
                for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and 0 <= ny < h and opaque[ny, nx]:
                        added_lbl[y, x] = int(labels[ny, nx])
                        break
        to_drop = np.zeros((h, w), dtype=bool)
        for y in range(h):
            for x in range(w):
                if not added[y, x]:
                    continue
                my_l = int(added_lbl[y, x])
                for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and 0 <= ny < h and added[ny, nx] and int(added_lbl[ny, nx]) != my_l:
                        # Drop the side that sits in the narrow gap (keep the arrow clean)
                        if my_l > int(added_lbl[ny, nx]):
                            to_drop[y, x] = True
        added[to_drop] = False

    # Pass 2: Convex 90-degree corner completion for box/folder icons (never squares off sharp 1px tips!)
    if square_corners:
        corner_fill = np.zeros((h, w), dtype=bool)
        diag_pairs = [
            ((-1, 0), (0, -1), (-1, -1)),
            ((1, 0), (0, -1), (1, -1)),
            ((-1, 0), (0, 1), (-1, 1)),
            ((1, 0), (0, 1), (1, 1)),
        ]
        for y in range(h):
            for x in range(w):
                if not eligible[y, x] or added[y, x]:
                    continue
                for (ax, ay), (bx, by), (cx, cy) in diag_pairs:
                    if (
                        0 <= x + ax < w and 0 <= y + ay < h and added[y + ay, x + ax]
                        and 0 <= x + bx < w and 0 <= y + by < h and added[y + by, x + bx]
                        and 0 <= x + cx < w and 0 <= y + cy < h and opaque[y + cy, x + cx]
                        and orig_n4[y + cy, x + cx] >= 2
                    ):
                        # Avoid closing diagonal step-stair edges unless corner is truly orthogonal
                        # (require the two pixels adjacent to the diagonal corner to both be opaque)
                        ox1, oy1 = x + ax, y + ay
                        ox2, oy2 = x + bx, y + by
                        # Check straight edge continuation along both axes *inside* the original box
                        in_a = (0 <= x + cx + ax < w and 0 <= y + cy + ay < h and opaque[y + cy + ay, x + cx + ax])
                        in_b = (0 <= x + cx + bx < w and 0 <= y + cy + by < h and opaque[y + cy + by, x + cx + bx])
                        if in_a and in_b:
                            corner_fill[y, x] = True
                            break
        added |= corner_fill

    # Pass 3: Added-spur pruning — erase dangling 1px whisker pixels attached by only 1 face
    combined = opaque | added
    spurs = np.zeros((h, w), dtype=bool)
    for y in range(h):
        for x in range(w):
            if not added[y, x]:
                continue
            n4 = 0
            for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and combined[ny, nx]:
                    n4 += 1
            if n4 <= 1:
                spurs[y, x] = True
    added[spurs] = False

    out[added] = INK
    return Image.fromarray(out, mode="RGBA")


def save_gif(frames32: list[Image.Image], path: Path, duration_ms: int = 110) -> None:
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


def apply_icons() -> list[dict]:
    src_native = BACKUP_DIR / "icons" / "native48"
    manifest = json.loads((BACKUP_DIR / "icons" / "manifest.json").read_text(encoding="utf-8"))
    NATIVE_DIR.mkdir(parents=True, exist_ok=True)
    ICONS_DIR.mkdir(parents=True, exist_ok=True)

    for ic in manifest:
        with Image.open(src_native / ic["file"]) as im:
            raw = im.convert("RGBA")
        # Pad 1px on every side (48x48 -> 50x50) so exterior outline never clips
        padded = Image.new("RGBA", (raw.width + 2, raw.height + 2), (0, 0, 0, 0))
        padded.alpha_composite(raw, (1, 1))
        bold = tidy_bold_outline(padded, square_corners=True, preserve_holes=True)
        bold.save(NATIVE_DIR / ic["file"], "PNG")

        # 5x exact integer NEAREST upscale (50*5 = 250) centered on 256x256
        up = bold.resize((250, 250), Image.Resampling.NEAREST)
        canvas = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        canvas.alpha_composite(up, (3, 3))
        canvas.save(ICONS_DIR / ic["file"], "PNG")
        ic["native_size"] = [bold.width, bold.height]

    (ICONS_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def apply_cursors() -> tuple[list[dict], list[str]]:
    src_cur = BACKUP_DIR / "cursors"
    src_frames = src_cur / "frames"
    manifest = json.loads((src_cur / "manifest.json").read_text(encoding="utf-8"))
    CURSORS_DIR.mkdir(parents=True, exist_ok=True)
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    notes: list[str] = []

    for c in manifest:
        name = c["name"]
        with Image.open(src_cur / c["png32"]) as im:
            raw = im.convert("RGBA")
        arr = np.array(raw)
        nudge_y = 0
        # If silhouette touches top row y=0 (e.g. ryb_hand), shift down 1px if bottom row is free
        if np.any(arr[0, :, 3] > 0) and not np.any(arr[31, :, 3] > 0):
            shifted = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
            shifted.alpha_composite(raw, (0, 1))
            raw = shifted
            nudge_y = 1
            c["hotspot"] = [c["hotspot"][0], c["hotspot"][1] + 1]
            notes.append(f"{name}: nudged +1px down (hotspot -> {c['hotspot']})")

        keep_apart = name in ("ryb_help", "ryb_working")
        bold = tidy_bold_outline(raw, square_corners=True, preserve_holes=True, keep_components_apart=keep_apart)
        bold.save(CURSORS_DIR / c["png32"], "PNG")
        bold.resize((96, 96), Image.Resampling.NEAREST).save(CURSORS_DIR / c["png"], "PNG")

        if c["animated"]:
            frame_files = sorted(src_frames.glob(f"{name}_*.png"), key=lambda p: int(p.stem.rsplit("_", 1)[1]))
            bold_frames: list[Image.Image] = []
            for fp in frame_files:
                with Image.open(fp) as fim:
                    fraw = fim.convert("RGBA")
                if nudge_y:
                    sh = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
                    sh.alpha_composite(fraw, (0, nudge_y))
                    fraw = sh
                fbold = tidy_bold_outline(fraw, square_corners=True, preserve_holes=True, keep_components_apart=keep_apart)
                fbold.save(FRAMES_DIR / fp.name, "PNG")
                bold_frames.append(fbold)
            save_gif(bold_frames, CURSORS_DIR / c["gif"], duration_ms=110)

    (CURSORS_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest, notes


def rebuild_icon_sheet(manifest: list[dict]) -> None:
    cols = 4
    rows = math.ceil(len(manifest) / cols)
    cell_w, cell_h = 260, 230
    dark, light, surf, rule, muted = rgba("#061030"), rgba("#F4F2E8"), rgba("#0B1B4D"), rgba("#2A52C8"), rgba("#9EB4E8")
    sheet = Image.new("RGBA", (cols * cell_w, rows * cell_h), dark)
    d = ImageDraw.Draw(sheet)
    font, sub = load_ui_font(16), load_ui_font(13)

    for idx, ic in enumerate(manifest):
        r, col = divmod(idx, cols)
        x0, y0 = col * cell_w, r * cell_h
        d.rectangle([x0, y0, x0 + cell_w // 2, y0 + cell_h - 46], fill=dark)
        d.rectangle([x0 + cell_w // 2, y0, x0 + cell_w, y0 + cell_h - 46], fill=light)
        d.rectangle([x0, y0 + cell_h - 46, x0 + cell_w, y0 + cell_h], fill=surf)
        d.rectangle([x0, y0, x0 + cell_w - 1, y0 + cell_h - 1], outline=rule, width=1)
        with Image.open(NATIVE_DIR / ic["file"]) as im50:
            im_s = im50.convert("RGBA").resize((150, 150), Image.Resampling.NEAREST)
            sheet.alpha_composite(im_s, (x0 + (cell_w - 150) // 2, y0 + 18))
        d.text((x0 + 12, y0 + cell_h - 40), ic["label"], fill=light, font=font)
        d.text((x0 + 12, y0 + cell_h - 20), ic["category"] + " (+1px ink)", fill=muted, font=sub)
    sheet.convert("RGB").save(ASSETS_DIR / "contact_icons.png", "PNG")


def rebuild_cursor_sheet(manifest: list[dict]) -> None:
    cols = 5
    rows = math.ceil(len(manifest) / cols)
    cell_w, cell_h = 220, 170
    dark, light, surf, rule, muted = rgba("#061030"), rgba("#F4F2E8"), rgba("#0B1B4D"), rgba("#2A52C8"), rgba("#9EB4E8")
    sheet = Image.new("RGBA", (cols * cell_w, rows * cell_h), dark)
    d = ImageDraw.Draw(sheet)
    font, sub = load_ui_font(15), load_ui_font(12)

    for idx, c in enumerate(manifest):
        r, col = divmod(idx, cols)
        x0, y0 = col * cell_w, r * cell_h
        d.rectangle([x0, y0, x0 + cell_w // 2, y0 + cell_h - 36], fill=dark)
        d.rectangle([x0 + cell_w // 2, y0, x0 + cell_w, y0 + cell_h - 36], fill=light)
        d.rectangle([x0, y0 + cell_h - 36, x0 + cell_w, y0 + cell_h], fill=surf)
        d.rectangle([x0, y0, x0 + cell_w - 1, y0 + cell_h - 1], outline=rule, width=1)
        with Image.open(CURSORS_DIR / c["png"]) as cur_img:
            sheet.alpha_composite(cur_img.convert("RGBA"), (x0 + (cell_w - 96) // 2, y0 + 18))
        label = f"{c['name']}" + (" [GIF]" if c["animated"] else "")
        d.text((x0 + 10, y0 + cell_h - 32), label, fill=light, font=font)
        d.text((x0 + 10, y0 + cell_h - 15), f"{c['role']} ({c['hotspot'][0]},{c['hotspot'][1]})", fill=muted, font=sub)
    sheet.convert("RGB").save(ASSETS_DIR / "contact_cursors.png", "PNG")


def rebuild_hourglass_strip() -> None:
    strip = Image.new("RGBA", (12 * 100, 2 * 104), rgba("#061030"))
    for row, name in enumerate(["ryb_working", "ryb_busy"]):
        files = sorted(FRAMES_DIR.glob(f"{name}_*.png"), key=lambda p: int(p.stem.rsplit("_", 1)[1]))
        for i, fp in enumerate(files):
            with Image.open(fp) as im:
                up = im.convert("RGBA").resize((96, 96), Image.Resampling.NEAREST)
                strip.alpha_composite(up, (i * 100 + 2, row * 104 + 4))
    strip.convert("RGB").save(ASSETS_DIR / "qa_hourglass_frames.png", "PNG")


def main() -> None:
    if "--restore" in sys.argv:
        restore_backup()
        return

    ensure_backup()
    icon_manifest = apply_icons()
    cursor_manifest, notes = apply_cursors()
    rebuild_icon_sheet(icon_manifest)
    rebuild_cursor_sheet(cursor_manifest)
    rebuild_hourglass_strip()
    print(f"Applied +1px bold outline to {len(icon_manifest)} icons and {len(cursor_manifest)} cursors (including 24 animation frames).")
    for n in notes:
        print("  NOTE:", n)


if __name__ == "__main__":
    main()
