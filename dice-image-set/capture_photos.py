#!/usr/bin/env python3
"""
Real Dice Image Capture Tool

Displays a live webcam feed at full camera resolution (scaled to fit screen)
and lets you label + capture dice images to build a real-photo training dataset.

Controls:
  Drag mouse          -- draw / redraw the crop region (persists between captures)
  A / D  or  <- / ->  -- cycle through dice types (d4 d6 d8 d10 d12 d20)
  N                   -- toggle "none / background" capture mode
  0-9                 -- build up a 1-or-2-digit value (1-20)  [die mode only]
  ENTER / RETURN      -- capture the cropped region
  BACKSPACE           -- clear the current value entry
  ESC / Q             -- quit

Output:
  real-images/
      d4/<id>_d4_<value>.png
      d6/<id>_d6_<value>.png
      none/<id>_none.png
"""

import argparse
import sys
import uuid
from pathlib import Path

import cv2
import numpy as np

# -- constants -----------------------------------------------------------------

DICE_TYPES = ["d4", "d6", "d8", "d10", "d12", "d20"]

DICE_MAX = {
    "d4": 4,
    "d6": 6,
    "d8": 8,
    "d10": 10,
    "d12": 12,
    "d20": 20,
}

OUT_DIR = Path(__file__).parent / "real-images"

# UI colours (BGR)
C_BG        = (30, 30, 30)
C_WHITE     = (255, 255, 255)
C_GREEN     = (80, 200, 80)
C_RED       = (80, 80, 220)
C_DARK      = (90, 90, 90)
C_HIGHLIGHT = (255, 160, 0)
C_CROP      = (0, 220, 255)    # cyan crop rect
C_CROP_LO   = (0, 140, 160)   # darker cyan for handles
C_NONE      = (180, 80, 255)   # purple for none/background mode
C_LOW       = (60, 80, 255)    # red-orange for lowest-count values

PANEL_H       = 190
DISPLAY_MAX_W = 1280
DISPLAY_MAX_H = 890
HANDLE_R      = 7


# -- dataset counts ------------------------------------------------------------

def load_counts() -> dict:
    """Scan image directories and return {die_type: {value_or_'none': count}}."""
    counts: dict = {dt: {} for dt in DICE_TYPES}
    counts["none"] = {"none": 0}

    for dt in DICE_TYPES:
        subdir = OUT_DIR / dt
        if not subdir.exists():
            continue
        for p in subdir.glob("*.png"):
            # filename: {uid}_{dice_type}_{value}.png
            parts = p.stem.split("_")
            if len(parts) >= 3:
                try:
                    val = int(parts[-1])
                    counts[dt][val] = counts[dt].get(val, 0) + 1
                except ValueError:
                    pass

    none_dir = OUT_DIR / "none"
    if none_dir.exists():
        counts["none"]["none"] = len(list(none_dir.glob("*.png")))

    return counts


# -- mouse handler -------------------------------------------------------------

class CropHandler:
    """Tracks mouse drag to define and persist a crop rectangle."""

    def __init__(self):
        self._drawing  = False
        self._start    = None
        self._live     = None
        self.crop_rect = None   # persistent (x1,y1,x2,y2) in display-video coords
        self.video_h   = 0

    def callback(self, event, x, y, _flags, _param):
        y = min(y, self.video_h - 1)

        if event == cv2.EVENT_LBUTTONDOWN:
            self._drawing = True
            self._start   = (x, y)
            self._live    = None

        elif event == cv2.EVENT_MOUSEMOVE and self._drawing:
            sx, sy = self._start
            self._live = (min(sx, x), min(sy, y), max(sx, x), max(sy, y))

        elif event == cv2.EVENT_LBUTTONUP and self._drawing:
            self._drawing = False
            sx, sy = self._start
            x1, y1 = min(sx, x), min(sy, y)
            x2, y2 = max(sx, x), max(sy, y)
            if (x2 - x1) > 10 and (y2 - y1) > 10:
                self.crop_rect = (x1, y1, x2, y2)
            self._live = None

    @property
    def active_rect(self):
        return self._live if (self._drawing and self._live) else self.crop_rect


# -- drawing helpers -----------------------------------------------------------

def put_text(img, text, pos, scale=0.7, color=C_WHITE, thickness=1, bold=False):
    font = cv2.FONT_HERSHEY_DUPLEX
    if bold:
        cv2.putText(img, text, pos, font, scale, color, thickness + 1, cv2.LINE_AA)
    cv2.putText(img, text, pos, font, scale, color, thickness, cv2.LINE_AA)


def draw_crop_overlay(img, rect):
    if rect is None:
        h, w = img.shape[:2]
        put_text(img, "drag to set crop region", (w // 2 - 130, h // 2),
                 scale=0.7, color=C_DARK)
        return

    x1, y1, x2, y2 = rect
    h, w = img.shape[:2]

    overlay = img.copy()
    for rx1, ry1, rx2, ry2 in [
        (0, 0, w, y1), (0, y2, w, h), (0, y1, x1, y2), (x2, y1, w, y2)
    ]:
        if rx2 > rx1 and ry2 > ry1:
            cv2.rectangle(overlay, (rx1, ry1), (rx2, ry2), (0, 0, 0), -1)
    cv2.addWeighted(overlay, 0.55, img, 0.45, 0, img)

    cv2.rectangle(img, (x1, y1), (x2, y2), C_CROP, 2)

    for cx, cy in [(x1, y1), (x2, y1), (x1, y2), (x2, y2)]:
        cv2.circle(img, (cx, cy), HANDLE_R, C_CROP, -1)
        cv2.circle(img, (cx, cy), HANDLE_R, C_CROP_LO, 1)

    label = f"{x2 - x1} x {y2 - y1} px"
    (lw, lh), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_DUPLEX, 0.42, 1)
    lx = max(x1, min(x1, w - lw - 4))
    ly = max(lh + 4, y1 - 6)
    put_text(img, label, (lx, ly), scale=0.42, color=C_CROP)


def _draw_counts_row(img, counts: dict, dice_type: str, value_str: str,
                     x_left: int, y: int, panel_w: int):
    """Render a compact per-value count strip for the active die type."""
    die_counts = counts.get(dice_type, {})
    max_val    = DICE_MAX[dice_type]
    values     = list(range(1, max_val + 1))

    # split into two rows when there are more than 10 values
    rows = [values] if max_val <= 10 else [values[:10], values[10:]]

    active_v  = int(value_str) if value_str and value_str.isdigit() else None
    min_count = min(die_counts.get(v, 0) for v in values)

    font_scale  = 0.55
    row_spacing = 26

    for row_i, row_vals in enumerate(rows):
        x = x_left
        for v in row_vals:
            n         = die_counts.get(v, 0)
            token     = f"{v}:{n}"
            is_active = (v == active_v)
            is_low    = (n == min_count)

            if is_active:
                color = C_HIGHLIGHT
            elif is_low:
                color = C_LOW
            elif n == 0:
                color = C_DARK
            else:
                # green fades brighter the more samples we have (caps at ~20)
                intensity = min(255, 80 + int(n / 20 * 175))
                color = (40, intensity, 40)

            (tw, _), _ = cv2.getTextSize(token, cv2.FONT_HERSHEY_DUPLEX, font_scale, 1)
            put_text(img, token, (x, y + row_i * row_spacing), scale=font_scale, color=color)
            x += tw + 10


EXPOSURE_MIN = -13
EXPOSURE_MAX =   0


def _apply_exposure(cap, exposure_val) -> None:
    """Push exposure setting to the camera."""
    if exposure_val is None:
        cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.75)
    else:
        cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)
        cap.set(cv2.CAP_PROP_EXPOSURE, exposure_val)


def draw_panel(img, dice_idx: int, value_str: str, last_saved: str,
               count: int, has_crop: bool, none_mode: bool, counts: dict,
               exposure_val):
    h, w = img.shape[:2]
    py = h - PANEL_H

    cv2.rectangle(img, (0, py), (w, h), C_BG, -1)
    accent = C_NONE if none_mode else C_HIGHLIGHT
    cv2.line(img, (0, py), (w, py), accent, 2)

    if none_mode:
        # -- background / none mode --
        none_n = counts.get("none", {}).get("none", 0)
        put_text(img, "BACKGROUND", (w // 2 - 68, py + 40),
                 scale=1.1, color=C_NONE, thickness=2, bold=True)
        put_text(img, "N  back to die mode", (16, py + 58), scale=0.40, color=C_DARK)
        enter_col = C_GREEN if has_crop else C_DARK
        put_text(img, "ENTER to capture background patch",
                 (w // 2 - 140, py + 76), scale=0.55, color=enter_col)
        put_text(img, f"none captured: {none_n}", (w // 2 - 70, py + 104),
                 scale=0.42, color=C_DARK)
    else:
        # -- die mode --
        current = DICE_TYPES[dice_idx]
        max_val = DICE_MAX[current]
        prev_d  = DICE_TYPES[(dice_idx - 1) % len(DICE_TYPES)]
        next_d  = DICE_TYPES[(dice_idx + 1) % len(DICE_TYPES)]

        put_text(img, f"< {prev_d}", (16, py + 34), scale=0.55, color=C_DARK)
        put_text(img, current.upper(), (w // 2 - 28, py + 40),
                 scale=1.1, color=C_HIGHLIGHT, thickness=2, bold=True)
        put_text(img, f"{next_d} >", (w - 90, py + 34), scale=0.55, color=C_DARK)
        put_text(img, "A/D or arrows change die  |  N  background mode",
                 (16, py + 58), scale=0.38, color=C_DARK)

        disp_val  = value_str if value_str else "_"
        val_color = C_GREEN if value_str else C_DARK
        put_text(img, f"Value: {disp_val}", (w // 2 - 70, py + 78),
                 scale=0.8, color=val_color)

        if value_str:
            v = int(value_str)
            if 1 <= v <= max_val:
                hint, hint_col = f"ENTER to capture  (1-{max_val})", C_GREEN
            else:
                hint, hint_col = f"out of range (1-{max_val})", C_RED
        else:
            hint, hint_col = f"type 1-{max_val}, ENTER to capture", C_DARK
        put_text(img, hint, (w // 2 - 115, py + 100), scale=0.41, color=hint_col)

        # counts strip
        _draw_counts_row(img, counts, current, value_str, 16, py + 122, w)

    # always shown
    put_text(img, f"saved: {count}", (w - 130, py + 50), scale=0.5, color=C_WHITE)
    if last_saved:
        short = last_saved[-32:] if len(last_saved) > 32 else last_saved
        put_text(img, short, (w - 250, py + 70), scale=0.34, color=C_DARK)

    # exposure indicator (right column)
    if exposure_val is None:
        exp_str, exp_col = "exp: auto", C_DARK
    else:
        exp_str, exp_col = f"exp: {int(exposure_val):+d}", C_HIGHLIGHT
    put_text(img, exp_str,         (w - 130, py + 95),  scale=0.45, color=exp_col)
    put_text(img, "[ ] E=auto",    (w - 130, py + 113), scale=0.33, color=C_DARK)

    crop_msg   = "crop: SET  (drag to redraw)" if has_crop else "crop: none  (drag to set)"
    crop_color = C_CROP if has_crop else C_DARK
    put_text(img, crop_msg, (16, py + 178), scale=0.38, color=crop_color)


def flash_overlay(img, color=(0, 220, 0)):
    overlay = img.copy()
    cv2.rectangle(overlay, (0, 0), (img.shape[1], img.shape[0]), color, -1)
    cv2.addWeighted(overlay, 0.28, img, 0.72, 0, img)


# -- capture / save ------------------------------------------------------------

def _crop_frame(full_frame, crop_rect_display, display_scale: float):
    """Map display-space crop rect back to full-res frame and slice."""
    if crop_rect_display is None:
        return full_frame
    x1d, y1d, x2d, y2d = crop_rect_display
    fh, fw = full_frame.shape[:2]
    x1 = max(0,  int(x1d / display_scale))
    y1 = max(0,  int(y1d / display_scale))
    x2 = min(fw, int(x2d / display_scale))
    y2 = min(fh, int(y2d / display_scale))
    return full_frame[y1:y2, x1:x2]


def save_image(full_frame, crop_rect_display, display_scale: float,
               dice_type: str, value) -> dict:
    """Crop and save PNG."""
    img = _crop_frame(full_frame, crop_rect_display, display_scale)

    subdir = OUT_DIR / dice_type
    subdir.mkdir(parents=True, exist_ok=True)

    uid = uuid.uuid4().hex[:14]
    if value is None:
        filename = f"{uid}_none.png"
    else:
        filename = f"{uid}_{dice_type}_{value}.png"
    rel_path = f"{dice_type}/{filename}"

    cv2.imwrite(str(subdir / filename), img)

    return {"file": rel_path}


# -- main ----------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Real Dice Image Capture Tool")
    parser.add_argument("--camera", type=int, default=0, help="Camera index (default 0)")
    parser.add_argument(
        "--exposure", type=float, default=None, metavar="N",
        help="Manual exposure value (disables auto-exposure). Log-scale integer, "
             "typically -13 (very dark) to 0 (very bright). "
             "Omit to leave auto-exposure enabled. Try -6 or -7 to start.",
    )
    args = parser.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(args.camera, cv2.CAP_DSHOW)
    if not cap.isOpened():
        print(f"ERROR: could not open webcam (index {args.camera}).")
        sys.exit(1)

    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  9999)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 9999)
    cam_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    cam_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"Camera: {cam_w}x{cam_h}")

    if args.exposure is not None:
        cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)
        cap.set(cv2.CAP_PROP_EXPOSURE, args.exposure)
        actual_exp = cap.get(cv2.CAP_PROP_EXPOSURE)
        print(f"Exposure: manual, requested={args.exposure}, actual={actual_exp:.0f}")
    else:
        cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.75)
        print("Exposure: auto  (use --exposure -6 to go manual, lower = darker)")

    video_max_h = DISPLAY_MAX_H - PANEL_H
    scale  = min(1.0, DISPLAY_MAX_W / cam_w, video_max_h / cam_h)
    disp_w = int(cam_w * scale)
    disp_h = int(cam_h * scale)
    print(f"Display: {disp_w}x{disp_h}  (scale={scale:.3f})")

    cv2.namedWindow("Dice Capture", cv2.WINDOW_AUTOSIZE)
    mouse = CropHandler()
    mouse.video_h = disp_h
    cv2.setMouseCallback("Dice Capture", mouse.callback)

    dice_idx     = 1      # start on d6
    value_str    = ""
    none_mode    = False
    last_saved   = ""
    saved_count  = 0
    flash_frames = 0
    counts       = load_counts()
    exposure_val = args.exposure  # None = auto

    total = sum(sum(v.values()) for v in counts.values())
    print(f"Found {total} existing images in {OUT_DIR}")
    print("Controls: drag=crop  A/D=die  N=background mode  digits+ENTER=capture  "
          "[/]=exposure  E=auto-exposure  ESC/Q=quit")

    while True:
        ret, frame = cap.read()
        if not ret:
            continue

        video = cv2.resize(frame, (disp_w, disp_h)) if scale < 1.0 else frame.copy()

        if flash_frames > 0:
            flash_color = (180, 80, 255) if none_mode else (0, 220, 0)
            flash_overlay(video, flash_color)
            flash_frames -= 1

        draw_crop_overlay(video, mouse.active_rect)

        panel   = np.zeros((PANEL_H, disp_w, 3), dtype=np.uint8)
        display = np.vstack([video, panel])
        draw_panel(display, dice_idx, value_str, last_saved, saved_count,
                   mouse.crop_rect is not None, none_mode, counts, exposure_val)

        cv2.imshow("Dice Capture", display)

        key  = cv2.waitKeyEx(1)
        key8 = key & 0xFF

        if key8 in (27, ord("q"), ord("Q")):                             # ESC / Q
            break

        elif key8 in (ord("n"), ord("N")):                               # N -- toggle mode
            none_mode = not none_mode
            value_str = ""

        elif not none_mode and (
            key in (2424832, 65361) or key8 in (ord("a"), ord("A"))     # <- / A
        ):
            dice_idx  = (dice_idx - 1) % len(DICE_TYPES)
            value_str = ""

        elif not none_mode and (
            key in (2555904, 65363) or key8 in (ord("d"), ord("D"))     # -> / D
        ):
            dice_idx  = (dice_idx + 1) % len(DICE_TYPES)
            value_str = ""

        elif key8 in (13, 10):                                           # ENTER
            if none_mode:
                # capture a background / none patch (no value required)
                rec = save_image(frame, mouse.crop_rect, scale, "none", None)
                saved_count += 1
                last_saved   = rec["file"]
                flash_frames = 6
                counts["none"]["none"] = counts["none"].get("none", 0) + 1
                print(f"  captured: {rec['file']}")
            elif value_str:
                v     = int(value_str)
                max_v = DICE_MAX[DICE_TYPES[dice_idx]]
                if 1 <= v <= max_v:
                    dt  = DICE_TYPES[dice_idx]
                    rec = save_image(frame, mouse.crop_rect, scale, dt, v)
                    saved_count += 1
                    last_saved   = rec["file"]
                    value_str    = ""
                    flash_frames = 6
                    counts[dt][v] = counts[dt].get(v, 0) + 1
                    print(f"  captured: {rec['file']}")

        elif key8 == ord("["):                                           # [ darker
            exposure_val = max(EXPOSURE_MIN,
                               (exposure_val if exposure_val is not None else 0) - 1)
            _apply_exposure(cap, exposure_val)
            print(f"  exposure: {int(exposure_val):+d}")

        elif key8 == ord("]"):                                           # ] brighter
            exposure_val = min(EXPOSURE_MAX,
                               (exposure_val if exposure_val is not None else 0) + 1)
            _apply_exposure(cap, exposure_val)
            print(f"  exposure: {int(exposure_val):+d}")

        elif key8 in (ord("e"), ord("E")):                              # E auto
            exposure_val = None
            _apply_exposure(cap, None)
            print("  exposure: auto")

        elif key8 == 8:                                                  # BACKSPACE
            value_str = value_str[:-1]

        elif not none_mode and ord("0") <= key8 <= ord("9"):            # digit
            candidate = value_str + chr(key8)
            if candidate != "0" and int(candidate) <= 20:
                value_str = candidate

    cap.release()
    cv2.destroyAllWindows()
    print(f"\nDone. {saved_count} images saved to {OUT_DIR.resolve()}")


if __name__ == "__main__":
    main()
