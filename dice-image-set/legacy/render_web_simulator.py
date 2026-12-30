#!/usr/bin/env python3
"""
Dice Image Dataset Generator

Automates https://dice-simulator.com/app/ to produce a labeled image dataset
for training ML models to identify: dice type (d4/d6/d8/d10/d12/d20),
rolled value, and dice color.

Usage:
    python render_web_simulator.py --count 500
    python render_web_simulator.py --count 2000 --balanced

Output structure:
    <output-dir>/
        images/
            train/
                d4/<id>_d4_<value>.png
                d6/<id>_d6_<value>.png
                ...
            test/
                d4/<id>_d4_<value>.png
                ...
        labels.jsonl       # one JSON object per line, one per image
        dataset_stats.json # distribution summary
"""

import asyncio
import argparse
import json
import math
import random
import shutil
import time
import uuid
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

try:
    from playwright.async_api import async_playwright, Page
except ImportError:
    print("playwright not installed. Run:")
    print("  pip install playwright")
    print("  python -m playwright install chromium")
    sys.exit(1)

try:
    import numpy as np
    from PIL import Image as _PILImage
    _CROP_AVAILABLE = True
except ImportError:
    _CROP_AVAILABLE = False
    print("WARNING: numpy/Pillow not installed — die cropping disabled.")
    print("  Run: pip install numpy Pillow")


DEFAULT_URL = "https://dice-simulator.com/app/"

DICE_TYPES = ["d4", "d6", "d8", "d10", "d12", "d20"]

DICE_MAX_VALUE = {
    "d4": 4,
    "d6": 6,
    "d8": 8,
    "d10": 10,
    "d12": 12,
    "d20": 20,
}

# Color slot names in the order they appear in the Settings panel.
# Adjust if the site's Settings panel uses a different order.
# Map from settings button ID → label stored in the label record.
# These IDs were confirmed from the live Settings dialog HTML.
COLOR_PICKERS = [
    ("settings-dialog-dice-color-picker",      "dice"),
    ("settings-dialog-dice-text-color-picker", "text"),
    ("settings-dialog-dice-box-color-picker",  "box"),
    ("settings-dialog-sky-box-color-picker",   "background"),
]

# Three.js OrbitControls rotation formula (default rotateSpeed=1):
#   phi_delta   = PI * deltaY / element.clientHeight  (elevation)
#   theta_delta = PI * deltaX / element.clientHeight  (azimuth — also uses height)
# => pixels needed for N degrees of elevation = (N/180) * clientHeight
MAX_CAMERA_TILT_DEG = 15   # maximum elevation from straight-down (keep die face visible)
MAX_CAMERA_SPIN_FRAC = 0.3  # horizontal spin as fraction of canvas width (was 0.6)


def crop_to_die(img_path: Path, ref_arr=None, padding: int = 40, max_size: int = 256) -> bool:
    """
    Crop a screenshot tightly around the die and overwrite the file.

    When ref_arr is provided (a numpy int16 array of the empty board at the
    same camera angle), we diff the two images — whatever changed is the die.
    This is reliable regardless of colors or lighting.

    Returns True on success, False if no plausible die region found.
    """
    if not _CROP_AVAILABLE:
        return False

    img = _PILImage.open(img_path).convert("RGB")
    arr = np.array(img, dtype=np.int16)
    h, w = arr.shape[:2]

    if ref_arr is not None:
        # Reference diff: pixels that changed since the empty-board reference
        die_mask = np.abs(arr - ref_arr).max(axis=2) > 20
    else:
        # Fallback: median of whole image ≈ background; die is what differs
        bg_rgb = np.median(arr.reshape(-1, 3), axis=0).astype(np.int16)
        die_mask = np.abs(arr - bg_rgb).max(axis=2) >= 35

    ys, xs = np.where(die_mask)
    if len(xs) == 0:
        return False

    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    cw, ch = x1 - x0, y1 - y0

    if cw < 10 or ch < 10:
        return False  # noise
    if cw > max_size or ch > max_size:
        return False  # too large — reference mismatch or lighting shift

    # Pad
    x0 = max(0, x0 - padding)
    y0 = max(0, y0 - padding)
    x1 = min(w, x1 + padding)
    y1 = min(h, y1 + padding)

    # Make square
    cw, ch = x1 - x0, y1 - y0
    if cw > ch:
        d = cw - ch
        y0 = max(0, y0 - d // 2)
        y1 = min(h, y1 + (d - d // 2))
    elif ch > cw:
        d = ch - cw
        x0 = max(0, x0 - d // 2)
        x1 = min(w, x1 + (d - d // 2))

    img.crop((x0, y0, x1, y1)).save(img_path)
    return True


def random_hex_color(min_ch: int = 30, max_ch: int = 220) -> str:
    """Generate a random hex color, avoiding extreme darks and washed-out whites."""
    r, g, b = (random.randint(min_ch, max_ch) for _ in range(3))
    return f"#{r:02x}{g:02x}{b:02x}"


# ── Contrast utilities (WCAG relative luminance) ──────────────────────────────

def _srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color: str) -> float:
    r = _srgb_to_linear(int(hex_color[1:3], 16) / 255)
    g = _srgb_to_linear(int(hex_color[3:5], 16) / 255)
    b = _srgb_to_linear(int(hex_color[5:7], 16) / 255)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _scale_color(hex_color: str, factor: float) -> str:
    """Multiply each channel by factor, clamped to [0, 255]."""
    h = hex_color.lstrip("#")
    r = min(255, max(0, int(int(h[0:2], 16) * factor)))
    g = min(255, max(0, int(int(h[2:4], 16) * factor)))
    b = min(255, max(0, int(int(h[4:6], 16) * factor)))
    return f"#{r:02x}{g:02x}{b:02x}"


def _max_channel_diff(hex1: str, hex2: str) -> int:
    """Max absolute per-channel difference between two hex colors."""
    h1, h2 = hex1.lstrip("#"), hex2.lstrip("#")
    return max(
        abs(int(h1[0:2], 16) - int(h2[0:2], 16)),
        abs(int(h1[2:4], 16) - int(h2[2:4], 16)),
        abs(int(h1[4:6], 16) - int(h2[4:6], 16)),
    )


def contrast_ratio(hex1: str, hex2: str) -> float:
    l1, l2 = relative_luminance(hex1), relative_luminance(hex2)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def random_contrasting_color(against: str, min_ratio: float = 3.0) -> str:
    """
    Return a random hex color that has at least `min_ratio` contrast against
    `against`. Falls back to near-black or near-white after 100 attempts.
    """
    for _ in range(100):
        candidate = random_hex_color()
        if contrast_ratio(against, candidate) >= min_ratio:
            return candidate
    # Guaranteed fallback: pick opposite end of luminance spectrum
    return "#f0f0f0" if relative_luminance(against) < 0.179 else "#1a1a1a"


class DiceDatasetGenerator:
    def __init__(
        self,
        page: Page,
        output_dir: Path,
        train_ratio: float = 0.8,
        balanced: bool = False,
        fast: bool = False,
        color_interval: int = 1,
    ):
        self.page = page
        self.output_dir = output_dir
        self.train_ratio = train_ratio
        self.balanced = balanced
        self.fast = fast
        self.color_interval = max(1, color_interval)
        self._train_count = 0
        self._test_count = 0
        self._records: list[dict] = []
        self._skipped = 0
        self._sample_times: list[float] = []  # total seconds per successful sample
        self._last_colors: dict = {}           # reused when skipping color change
        self._ref_arr = None                   # empty-board reference for diff-based crop

        # Timing constants — reduced in --fast mode
        if fast:
            self._t_page_init     = 2000  # Three.js init wait (ms)
            self._t_settings      = 400   # Settings dialog open
            self._t_picker_open   = 150   # Color picker popover ready
            self._t_picker_close  = 200   # After Accept click
            self._t_picker_gap    = 50    # Between pickers
            self._t_shape         = 80    # Box shape click settle
            self._t_dialog_close  = 200   # After settings close
            self._t_camera_step   = 80    # Wait between individual drags
            self._t_camera_settle = 150   # Wait after final drag before screenshot
            self._roll_min_wait   = 1.0   # Camera ops already consumed ~0.7s of the animation wait
        else:
            self._t_page_init     = 3500
            self._t_settings      = 700
            self._t_picker_open   = 300
            self._t_picker_close  = 400
            self._t_picker_gap    = 100
            self._t_shape         = 150
            self._t_dialog_close  = 400
            self._t_camera_step   = 200   # Between drags
            self._t_camera_settle = 400   # After final drag
            self._roll_min_wait   = 1.2   # Camera ops already consumed ~1.3s of the animation wait

    # ------------------------------------------------------------------ #
    #  Split tracking                                                       #
    # ------------------------------------------------------------------ #

    def _determine_split(self) -> str:
        """Return 'train' or 'test', keeping the running ratio on target."""
        total = self._train_count + self._test_count
        if total == 0 or self._train_count / total < self.train_ratio:
            self._train_count += 1
            return "train"
        self._test_count += 1
        return "test"

    # ------------------------------------------------------------------ #
    #  Balanced die selection                                               #
    # ------------------------------------------------------------------ #

    def _pick_die_type(self) -> str:
        """
        Pick the next die type to roll.

        Random mode (default): uniform random across all 6 types.
        Balanced mode (--balanced): always pick from the set of least-sampled
        types, ensuring equal die-type counts over the run.
        """
        if not self.balanced:
            return random.choice(DICE_TYPES)

        counts = {d: sum(1 for r in self._records if r["dice_type"] == d) for d in DICE_TYPES}
        min_count = min(counts.values())
        candidates = [d for d, c in counts.items() if c == min_count]
        return random.choice(candidates)

    # ------------------------------------------------------------------ #
    #  Die count controls                                                   #
    # ------------------------------------------------------------------ #

    async def _get_die_count(self, die: str) -> int:
        """Read the current count shown in a die's picker widget."""
        picker_id = f"control-panel-desktop-{die}-picker"
        select_btn = self.page.locator(f"#{picker_id} [data-select-trigger]")
        raw = (await select_btn.text_content() or "0").strip()
        token = raw.split()[0] if raw.split() else "0"
        return int(token) if token.isdigit() else 0

    async def _click_die_increment(self, die: str) -> None:
        picker_id = f"control-panel-desktop-{die}-picker"
        await self.page.locator(f"#{picker_id} #dice-value-picker-increment-button").click()
        await self.page.wait_for_timeout(60)

    async def _click_die_decrement(self, die: str) -> None:
        picker_id = f"control-panel-desktop-{die}-picker"
        await self.page.locator(f"#{picker_id} #dice-value-picker-decrement-button").click()
        await self.page.wait_for_timeout(60)

    async def prepare_single_die_roll(self, target_die: str) -> None:
        """Set only target_die to 1; all others to 0."""
        for die in DICE_TYPES:
            desired = 1 if die == target_die else 0
            current = await self._get_die_count(die)
            for _ in range(abs(current - desired)):
                if current > desired:
                    await self._click_die_decrement(die)
                    current -= 1
                else:
                    await self._click_die_increment(die)
                    current += 1
        await self.page.wait_for_timeout(100)

    async def capture_reference_frame(self) -> None:
        """
        Clear the board by rolling 0 dice, reset camera to top-down, then
        capture a reference screenshot of the empty board.
        Stored as self._ref_arr for pixel-diff-based die cropping.
        """
        # Set all dice to 0
        for die in DICE_TYPES:
            current = await self._get_die_count(die)
            for _ in range(current):
                await self._click_die_decrement(die)

        # Reset clears the 3D scene immediately
        await self.click_reset()
        await self.page.wait_for_timeout(800)

        await self.reset_camera_to_top_down()
        await self.page.wait_for_timeout(300)

        ref_path = self.output_dir / "_ref_tmp.png"
        if await self.capture_canvas(ref_path):
            self._ref_arr = np.array(_PILImage.open(ref_path).convert("RGB"), dtype=np.int16)
            ref_path.unlink(missing_ok=True)
            print("ref=ok  ", end="", flush=True)
        else:
            self._ref_arr = None
            print("ref=FAIL  ", end="", flush=True)

    # ------------------------------------------------------------------ #
    #  Camera control                                                       #
    # ------------------------------------------------------------------ #

    async def _canvas_safe_zone(self) -> tuple[float, float, dict] | None:
        """
        Return (cx, safe_top_y, bbox) where safe_top_y is the first Y coordinate
        below the result-text overlay (plus a margin), so no drag ever starts or
        ends inside the overlay and accidentally selects text.
        """
        canvas = self.page.locator("#app-root canvas")
        if await canvas.count() == 0:
            return None
        bbox = await canvas.bounding_box()
        if not bbox:
            return None

        overlay_bottom: float = await self.page.evaluate("""
            () => {
                const appRoot = document.getElementById('app-root');
                if (!appRoot) return 0;
                const rel = appRoot.parentElement;
                const overlay = rel && rel.querySelector('div.absolute');
                return overlay ? overlay.getBoundingClientRect().bottom : 0;
            }
        """)

        MARGIN_PX = 20
        safe_top = max(bbox["y"] + 5, overlay_bottom + MARGIN_PX)
        cx = bbox["x"] + bbox["width"] / 2
        return cx, safe_top, bbox

    async def _drag(self, x0: float, y0: float, x1: float, y1: float, steps: int = 20, settle: bool = False) -> None:
        await self.page.mouse.move(x0, y0)
        await self.page.mouse.down()
        await self.page.mouse.move(x1, y1, steps=steps)
        await self.page.mouse.up()
        t = self._t_camera_settle if settle else self._t_camera_step
        await self.page.wait_for_timeout(t)

    async def reset_camera_to_top_down(self) -> None:
        """
        Drag upward twice (from bottom to just below the overlay) to guarantee
        the camera hits the top-down limit regardless of its starting angle.
        All Y coordinates stay in the safe zone below the result-text overlay.
        """
        info = await self._canvas_safe_zone()
        if info is None:
            return
        cx, safe_top, bbox = info
        bottom = bbox["y"] + bbox["height"] - 5
        await self._drag(cx, safe_top, cx, bottom, steps=25)
        await self._drag(cx, safe_top, cx, bottom, steps=25, settle=True)

    async def apply_random_camera_tilt(self) -> dict:
        """
        From the top-down baseline:
          1. Random horizontal drag  → spins azimuth (full 360°).
          2. Small downward drag     → tilts up to MAX_CAMERA_TILT_DEG from top-down.

        All drags are anchored in the safe zone below the result-text overlay
        so they never accidentally select the "d12 = 12" text.
        """
        info = await self._canvas_safe_zone()
        if info is None:
            return {"spin_px": 0, "tilt_px": 0}

        cx, safe_top, bbox = info
        w = bbox["width"]
        bottom = bbox["y"] + bbox["height"] - 5

        # Safe vertical midpoint within the drag zone
        safe_mid_y = (safe_top + bottom) / 2

        # 1. Horizontal spin — random left or right, limited to keep die in frame.
        spin_px = random.uniform(-w * MAX_CAMERA_SPIN_FRAC, w * MAX_CAMERA_SPIN_FRAC)
        x1 = max(bbox["x"] + 5, min(bbox["x"] + w - 5, cx + spin_px))
        await self._drag(cx, safe_mid_y, x1, safe_mid_y, steps=20)

        # 2. Upward tilt — random 0–MAX_CAMERA_TILT fraction of available drag height.
        drag_h = bottom - safe_top
        max_tilt_px = drag_h * (MAX_CAMERA_TILT_DEG / 90.0) / 2
        tilt_px = random.uniform(0, max_tilt_px)
        y_end = max(safe_mid_y - tilt_px, safe_top)
        await self._drag(cx, safe_mid_y, cx, y_end, steps=15, settle=True)

        return {
            "spin_px": round(spin_px, 1),
            "tilt_px": round(tilt_px, 1),
        }

    # ------------------------------------------------------------------ #
    #  Color randomization via Settings panel                              #
    # ------------------------------------------------------------------ #

    async def _set_one_color(self, btn_id: str, hex_color: str) -> None:
        """
        Click a color swatch button to open the color picker dialog,
        set the hex value, then click Accept Color.

        Color picker dialog structure (confirmed from live HTML):
          - Nested dialog opened by clicking the swatch button
          - input[aria-label="hex color"]  ← 6-char hex, no # prefix
          - id="color-picker-accept-button" to confirm
          - id="color-picker-cancel-button" to dismiss
        """
        # Open the color picker dialog
        await self.page.locator(f"#{btn_id}").click()

        # Wait for the Accept button to be visible (dialog fully open), with a
        # short explicit pause so Svelte's transition finishes before we type.
        accept_btn = self.page.locator("#color-picker-accept-button")
        await accept_btn.wait_for(state="visible", timeout=5000)
        await self.page.wait_for_timeout(self._t_picker_open)

        # Set the hex value.
        # We use JS evaluation to both set .value and fire the 'input' event that
        # the Svelte color picker listens to for reactivity.
        # The hex input expects a leading # (e.g. "#ff3a00").
        hex_value = hex_color if hex_color.startswith("#") else f"#{hex_color}"
        hex_input = self.page.locator("input[aria-label='hex color']")
        await hex_input.evaluate(
            """(el, val) => {
                el.focus();
                el.select();
                el.value = val;
                el.dispatchEvent(new Event('input',  { bubbles: true }));
                el.dispatchEvent(new Event('change', { bubbles: true }));
            }""",
            hex_value,
        )
        # Give Svelte a tick to update its internal state before we accept
        await self.page.wait_for_timeout(self._t_picker_open)

        # Confirm
        await accept_btn.click()
        await self.page.wait_for_timeout(self._t_picker_close)

    async def try_randomize_colors(self) -> dict:
        """
        Open the Settings dialog, set random colors with contrast enforcement,
        randomize the dice box shape, then close the dialog.

        Returns a dict with the colors and box shape used.
        """
        colors: dict = {}

        try:
            await self.page.locator("#control-panel-desktop-settings-button").click()
            await self.page.wait_for_timeout(self._t_settings)

            # Dice color first; text must contrast against it (ratio ≥ 3.0).
            dice_color = random_hex_color()
            text_color = random_contrasting_color(dice_color, min_ratio=3.0)

            # Box must be visually distinct from the die so crop_to_die doesn't
            # accidentally include the box surface in the die bounding box.
            box_color = random_hex_color()
            for _ in range(20):
                if _max_channel_diff(box_color, dice_color) >= 80:
                    break
                box_color = random_hex_color()

            # Background is set 20% lighter than the box to compensate for the
            # 3D renderer darkening the skybox relative to the lit box surface.
            # This keeps both regions close enough that the global median captures
            # both, and only the die stands out.
            sky_color = _scale_color(box_color, 1.50)

            color_map = {
                "settings-dialog-dice-color-picker":      ("dice",       dice_color),
                "settings-dialog-dice-text-color-picker": ("text",       text_color),
                "settings-dialog-dice-box-color-picker":  ("box",        box_color),
                "settings-dialog-sky-box-color-picker":   ("background", sky_color),
            }

            for btn_id, (slot_name, hex_color) in color_map.items():
                colors[slot_name] = hex_color
                await self._set_one_color(btn_id, hex_color)
                await self.page.wait_for_timeout(self._t_picker_gap)

            # Randomize dice box shape (square / octagonal)
            box_shape = random.choice(["square", "octagonal"])
            shape_btn = self.page.locator(f"#option-{box_shape}")
            if await shape_btn.count() > 0:
                await shape_btn.click()
            await self.page.wait_for_timeout(self._t_shape)

        except Exception as e:
            colors["error"] = str(e)

        finally:
            close_btn = self.page.locator("#settings-dialog-close-button")
            if await close_btn.count() > 0:
                await close_btn.click()
            else:
                await self.page.keyboard.press("Escape")
            await self.page.wait_for_timeout(self._t_dialog_close)

        return colors

    # ------------------------------------------------------------------ #
    #  Roll and result reading                                              #
    # ------------------------------------------------------------------ #

    async def click_roll(self) -> None:
        await self.page.locator("#control-panel-desktop-roll-button").click()

    async def click_reset(self) -> None:
        await self.page.locator("#control-panel-desktop-reset-button").click()

    def _parse_result_text(self, text: str | None) -> tuple[str, int] | None:
        """Parse 'd6 = 4' into ('d6', 4). Returns None on mismatch."""
        if not text:
            return None
        for die in DICE_TYPES:
            if text.strip().startswith(die):
                try:
                    value = int(text.split("=")[1].strip().split()[0])
                    if 0 <= value <= DICE_MAX_VALUE[die]:
                        return die, value
                except (IndexError, ValueError):
                    pass
        return None

    async def _read_result(self) -> tuple[str, int] | None:
        """Read and parse the current result display text from the DOM."""
        try:
            span = self.page.locator(".text-white.flex.flex-col.items-center span").first
            text = (await span.text_content() or "").strip()
            return self._parse_result_text(text)
        except Exception:
            return None

    async def wait_for_roll_to_settle(
        self, min_wait: float = 2.5, timeout: float = 12.0
    ) -> tuple[str, int] | None:
        """
        Wait for the dice animation to finish and the result text to stabilize.

        1. Waits min_wait seconds (Three.js animation minimum).
        2. Polls until the result is the same across two reads 0.4 s apart.
        3. Gives up after `timeout` total seconds.
        """
        await asyncio.sleep(min_wait)

        deadline = time.monotonic() + (timeout - min_wait)
        last_seen: tuple | None = None
        stable_since: float = 0.0

        while time.monotonic() < deadline:
            result = await self._read_result()
            if result is not None:
                if result == last_seen:
                    if time.monotonic() - stable_since >= 0.4:
                        return result
                else:
                    last_seen = result
                    stable_since = time.monotonic()
            await asyncio.sleep(0.25)

        return await self._read_result()

    # ------------------------------------------------------------------ #
    #  Screenshot                                                           #
    # ------------------------------------------------------------------ #

    async def capture_canvas(self, path: Path) -> bool:
        """
        Screenshot the Three.js canvas, cropping out the result text overlay
        ("d6 = 4" etc.) that is painted over the top of the canvas by an
        absolutely-positioned HTML div.

        We measure the overlay's bottom edge at runtime so the crop adapts to
        any viewport size, then use page.screenshot(clip=...) to take only the
        area below the overlay.
        """
        canvas = self.page.locator("#app-root canvas")
        if await canvas.count() == 0:
            return False

        bbox = await canvas.bounding_box()
        if not bbox:
            return False

        # Measure how far down the result-text overlay extends into the canvas.
        # The overlay is a div.absolute sibling of #app-root inside .relative.
        overlay_bottom_in_viewport: float = await self.page.evaluate("""
            () => {
                const appRoot = document.getElementById('app-root');
                if (!appRoot) return 0;
                const relative = appRoot.parentElement;
                const overlay = relative && relative.querySelector('div.absolute');
                if (!overlay) return 0;
                return overlay.getBoundingClientRect().bottom;
            }
        """)

        # Convert overlay bottom to an offset within the canvas bounding box,
        # adding a small safety margin (8 px).
        MARGIN_PX = 8
        crop_offset = max(0.0, overlay_bottom_in_viewport - bbox["y"] + MARGIN_PX)

        clip = {
            "x":      bbox["x"],
            "y":      bbox["y"] + crop_offset,
            "width":  bbox["width"],
            "height": max(1.0, bbox["height"] - crop_offset),
        }

        await self.page.screenshot(path=str(path), clip=clip)
        return True

    # ------------------------------------------------------------------ #
    #  Per-sample generation                                                #
    # ------------------------------------------------------------------ #

    async def generate_one(self, iteration: int, total: int) -> dict | None:
        target_die = self._pick_die_type()
        width = len(str(total))
        print(f"  [{iteration:{width}}/{total}] {target_die:>3} → ", end="", flush=True)
        t0 = time.monotonic()

        # 1. Randomize colors every color_interval rolls; reuse last colors otherwise
        if (iteration - 1) % self.color_interval == 0:
            colors = await self.try_randomize_colors()
            self._last_colors = colors
            # Capture empty-board reference for diff-based cropping
            await self.capture_reference_frame()
        else:
            colors = self._last_colors
        t_colors = time.monotonic()

        # 2. Set dice counts: 1 of target_die, 0 of everything else
        await self.prepare_single_die_roll(target_die)

        # 3. Roll
        await self.click_roll()

        # 4. Reset camera to top-down (tilt/spin disabled — screenshot is always top-down)
        await self.reset_camera_to_top_down()
        # camera = await self.apply_random_camera_tilt()

        # 5. Wait for the remainder of the animation + stable result
        result = await self.wait_for_roll_to_settle(min_wait=self._roll_min_wait)
        t_roll = time.monotonic()

        if result is None:
            print("TIMEOUT (skipped)")
            self._skipped += 1
            return None

        dice_type, value = result
        print(f"value={value:>2}  ", end="", flush=True)

        # 6. Assign train/test split
        split = self._determine_split()

        # 7. Build output path
        sample_id = uuid.uuid4().hex[:14]
        filename = f"{sample_id}_{dice_type}_{value}.png"
        rel_path = f"images/{split}/{dice_type}/{filename}"
        abs_path = self.output_dir / rel_path

        # 8. Reset camera to top-down to match the reference frame angle, then screenshot
        await self.reset_camera_to_top_down()
        if not await self.capture_canvas(abs_path):
            print("SCREENSHOT FAILED (skipped)")
            self._skipped += 1
            return None

        # 9. Crop to the die body using reference diff — discard if crop fails
        cropped = crop_to_die(abs_path, ref_arr=self._ref_arr)
        print(f"crop={'ok' if cropped else 'MISS'}  ", end="", flush=True)
        if not cropped:
            abs_path.unlink(missing_ok=True)
            self._skipped += 1
            return None

        t_end = time.monotonic()

        colors_s = t_colors - t0
        roll_s   = t_roll - t_colors
        total_s  = t_end - t0
        self._sample_times.append(total_s)
        print(f"colors={colors_s:.1f}s  roll={roll_s:.1f}s  total={total_s:.1f}s")

        record = {
            "id": sample_id,
            "file": rel_path,
            "split": split,
            "dice_type": dice_type,
            "value": value,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        print(f"[{split:<5}]  {rel_path}")
        return record

    # ------------------------------------------------------------------ #
    #  Main run loop                                                        #
    # ------------------------------------------------------------------ #

    def _load_existing_records(self) -> None:
        """
        Seed _records, _train_count, and _test_count from an existing
        labels.jsonl so that balanced mode and split tracking are accurate
        across multiple runs against the same output directory.
        """
        labels_path = self.output_dir / "labels.jsonl"
        if not labels_path.exists():
            return

        loaded = 0
        with open(labels_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                    self._records.append(rec)
                    if rec.get("split") == "train":
                        self._train_count += 1
                    else:
                        self._test_count += 1
                    loaded += 1
                except json.JSONDecodeError:
                    pass

        if loaded:
            counts = {d: sum(1 for r in self._records if r["dice_type"] == d) for d in DICE_TYPES}
            print(f"Resuming from {loaded} existing records: {counts}")

    async def run(self, url: str, count: int) -> None:
        labels_path = self.output_dir / "labels.jsonl"

        for split in ["train", "test"]:
            for die in DICE_TYPES:
                (self.output_dir / "images" / split / die).mkdir(parents=True, exist_ok=True)

        # Seed counts from any prior run so balanced mode stays balanced
        self._load_existing_records()

        mode = "balanced" if self.balanced else "random"
        speed = "fast" if self.fast else "normal"
        color_str = f"every {self.color_interval}" if self.color_interval > 1 else "every roll"
        print(f"\nNavigating to {url} ...")
        await self.page.goto(url, wait_until="domcontentloaded")
        await self.page.wait_for_timeout(self._t_page_init)  # let Three.js initialize

        print(f"Generating {count} samples  |  die selection: {mode}  |  speed: {speed}  |  colors: {color_str}  |  split: {self.train_ratio:.0%}/{1-self.train_ratio:.0%}\n")

        for i in range(1, count + 1):
            try:
                record = await self.generate_one(i, count)
                if record:
                    self._records.append(record)
                    with open(labels_path, "a", encoding="utf-8") as f:
                        f.write(json.dumps(record) + "\n")
            except Exception as e:
                print(f"ERROR: {e} (skipped)")
                self._skipped += 1

        self._write_stats()

        total = len(self._records)
        print(f"\n{'─' * 62}")
        print(f"Complete:  {total} saved  ({self._skipped} skipped)")
        print(f"  Train:   {self._train_count}")
        print(f"  Test:    {self._test_count}")
        if self._sample_times:
            avg_s = sum(self._sample_times) / len(self._sample_times)
            per_hr = int(3600 / avg_s)
            print(f"  Avg time/sample: {avg_s:.1f}s  (~{per_hr}/hr)")
        print(f"  Labels:  {labels_path}")
        print(f"  Stats:   {self.output_dir / 'dataset_stats.json'}")

    def _write_stats(self) -> None:
        records = self._records
        total = len(records)
        die_dist = dict(Counter(r["dice_type"] for r in records))
        val_dist: dict = {}
        for r in records:
            val_dist.setdefault(r["dice_type"], {})
            key = str(r["value"])
            val_dist[r["dice_type"]][key] = val_dist[r["dice_type"]].get(key, 0) + 1

        stats = {
            "total_samples": total,
            "train_count": self._train_count,
            "test_count": self._test_count,
            "skipped": self._skipped,
            "balanced_mode": self.balanced,
            "train_ratio_target": self.train_ratio,
            "train_ratio_actual": round(self._train_count / total, 4) if total else 0,
            "dice_type_distribution": die_dist,
            "value_distribution_per_type": val_dist,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

        path = self.output_dir / "dataset_stats.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(stats, f, indent=2)


# ------------------------------------------------------------------ #
#  Entry point                                                          #
# ------------------------------------------------------------------ #

def clear_output_dir(output_dir: Path) -> None:
    """Delete images/, labels.jsonl, and dataset_stats.json from output_dir."""
    removed_images = 0
    images_dir = output_dir / "images"
    if images_dir.exists():
        removed_images = sum(1 for _ in images_dir.rglob("*.png"))
        shutil.rmtree(images_dir)

    for fname in ("labels.jsonl", "dataset_stats.json"):
        p = output_dir / fname
        if p.exists():
            p.unlink()

    print(f"Cleared {removed_images} images and metadata from {output_dir}")


async def async_main(args: argparse.Namespace) -> None:
    if not _CROP_AVAILABLE:
        print("ERROR: numpy and Pillow are required. Run: pip install numpy Pillow")
        sys.exit(1)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.clear:
        clear_output_dir(output_dir)

    if args.count == 0:
        return

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            slow_mo=30,
        )
        context = await browser.new_context(viewport={"width": 2560, "height": 1440})
        page = await context.new_page()

        generator = DiceDatasetGenerator(
            page,
            output_dir,
            train_ratio=args.train_ratio,
            balanced=args.balanced,
            fast=args.fast,
            color_interval=args.color_interval,
        )
        await generator.run(args.url, args.count)

        await browser.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate a labeled dice image dataset from dice-simulator.com.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f"""
Default URL: {DEFAULT_URL}

Output folder structure:
  <output-dir>/
    images/
      train/{{d4,d6,d8,d10,d12,d20}}/<id>_<type>_<value>.png
      test/{{d4,d6,d8,d10,d12,d20}}/<id>_<type>_<value>.png
    labels.jsonl         one JSON record per image (append-safe)
    dataset_stats.json   distribution + camera tilt summary

labels.jsonl record format:
  {{"id": "abc...", "file": "images/train/d6/abc_d6_4.png",
   "split": "train", "dice_type": "d6", "value": 4,
   "colors": {{"dice": "#e74c3c", "text": "#fff", "background": "#1a2a3a", "box": "#2c3e50"}},
   "camera": {{"spin_px": -142.3, "tilt_px": 48.2}},
   "timestamp": "2026-..."}}

Examples:
  # Quick visible test
  python render_web_simulator.py --count 20

  # Large balanced run
  python render_web_simulator.py --count 6000 --balanced --output-dir ./dataset

  # Reproducible run
  python render_web_simulator.py --count 500 --balanced --seed 42
        """,
    )

    parser.add_argument(
        "--url",
        default=DEFAULT_URL,
        help=f"Dice simulator URL (default: {DEFAULT_URL})",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=200,
        help="Total number of images to generate (default: 200)",
    )
    parser.add_argument(
        "--output-dir",
        default=".",
        help="Root output directory (default: current directory)",
    )
    parser.add_argument(
        "--train-ratio",
        type=float,
        default=0.8,
        help="Fraction of images for training split (default: 0.8)",
    )
    parser.add_argument(
        "--balanced",
        action="store_true",
        help=(
            "Balance die-type sampling: always roll the least-represented type. "
            "Guarantees equal counts per die type across the dataset. "
            "Without this flag, die type is chosen uniformly at random."
        ),
    )
    parser.add_argument(
        "--fast",
        action="store_true",
        help=(
            "Tighten all UI wait timeouts for faster generation. "
            "May be less reliable on slow connections; test with --count 5 first."
        ),
    )
    parser.add_argument(
        "--color-interval",
        type=int,
        default=1,
        metavar="N",
        help=(
            "Change colors every N rolls (default: 1 = every roll). "
            "E.g. --color-interval 5 reuses the same colors for 5 consecutive rolls "
            "before randomizing again. Speeds up generation significantly."
        ),
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Random seed for reproducible color and die selection.",
    )
    parser.add_argument(
        "--clear",
        action="store_true",
        help=(
            "Delete all existing images, labels.jsonl, and dataset_stats.json "
            "from the output directory before starting. Starts a fresh dataset."
        ),
    )

    args = parser.parse_args()

    if not 0.0 < args.train_ratio < 1.0:
        parser.error("--train-ratio must be between 0 and 1 (exclusive)")

    if args.seed is not None:
        random.seed(args.seed)
        print(f"Random seed: {args.seed}")

    asyncio.run(async_main(args))


if __name__ == "__main__":
    main()
