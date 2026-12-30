"""Live webcam dice reader.

Detection runs every frame (fast OpenCV).
ML inference runs in a background thread at ~4 Hz (configurable).

Usage:
  python webcam.py dice_model.pth
  python webcam.py dice_model.pth --camera 1 --interval 0.15

  # 2.1 – suppress labels below 60% type confidence:
  python webcam.py dice_model.pth --conf-gate 0.6

  # 2.4+3.4 – temporal consistency + vote ensemble (show only after 3 stable
  #            frames; display majority-voted type/value over last 5 frames):
  python webcam.py dice_model.pth --temporal-window 5 --temporal-min 3

  # Lock-in: lock best (type+value) reading per die; only update on higher
  # confidence or if the die moves more than --lock-move-thresh pixels:
  python webcam.py dice_model.pth --lock-move-thresh 40

  # All options combined:
  python webcam.py dice_model.pth --conf-gate 0.6 --temporal-window 5 --lock-move-thresh 40
"""
from __future__ import annotations

import argparse
import threading
import time
import uuid
from collections import Counter, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from detect import detect_dice
from infer import DiceInferencer

# ---------------------------------------------------------------------------
# Correction / save constants  (matches capture_photos.py conventions)
# ---------------------------------------------------------------------------

DICE_TYPES = ["d4", "d6", "d8", "d10", "d12", "d20"]
DICE_MAX   = {"d4": 4, "d6": 6, "d8": 8, "d10": 10, "d12": 12, "d20": 20}

# Output dir: experiments/dice-reader/real-images/
# Copy to dice-image-set/real-images/ manually after reviewing quality.
OUT_DIR = Path(__file__).parent / "real-images"

MIN_SAVE_SIZE  = 256   # minimum px on each side for saved correction images
SAVE_PAD       = 0.15  # fractional padding added around the bounding box
DISPLAY_MAX_W  = 1280
DISPLAY_MAX_H  = 890


def _save_correction(frame: np.ndarray, box, dice_type: str, value: int) -> str:
    """Crop the die from *frame*, pad, upscale to ≥256×256, and save.

    Returns the relative path written (e.g. 'd6/abc123_d6_4.png').
    """
    fh, fw = frame.shape[:2]
    pw = int(box.w * SAVE_PAD)
    ph = int(box.h * SAVE_PAD)
    x1 = max(0,  box.x - pw)
    y1 = max(0,  box.y - ph)
    x2 = min(fw, box.x + box.w + pw)
    y2 = min(fh, box.y + box.h + ph)
    crop = frame[y1:y2, x1:x2]

    ch, cw = crop.shape[:2]
    if cw < MIN_SAVE_SIZE or ch < MIN_SAVE_SIZE:
        scale  = max(MIN_SAVE_SIZE / cw, MIN_SAVE_SIZE / ch)
        crop   = cv2.resize(crop, (int(cw * scale), int(ch * scale)),
                            interpolation=cv2.INTER_LANCZOS4)

    out_dir = OUT_DIR / dice_type
    out_dir.mkdir(parents=True, exist_ok=True)
    uid      = uuid.uuid4().hex[:14]
    filename = f"{uid}_{dice_type}_{value}.png"
    cv2.imwrite(str(out_dir / filename), crop)
    return f"{dice_type}/{filename}"


# ---------------------------------------------------------------------------
# 2.4 + 3.4 – Temporal consistency filter + vote ensemble
# ---------------------------------------------------------------------------

@dataclass
class _Track:
    cx: float
    cy: float
    frames_seen: int = 0
    history: deque = field(default_factory=deque)
    last_box: object = None   # most recent DieBox
    # Best-confidence lock: persists until the die moves or confidence is beaten
    lock_pred: Optional[dict] = None
    lock_score: float = 0.0
    lock_cx: float = 0.0   # centroid when lock was recorded
    lock_cy: float = 0.0


def _nms(pairs: list[tuple], overlap_thresh: float = 0.4) -> list[tuple]:
    """Non-maximum suppression based on overlap coefficient.

    When two detections share more than *overlap_thresh* of the smaller
    box's area, only the higher-confidence one is kept.  This handles both
    fully-contained duplicates and same-die detections with slightly
    different bounding boxes.

    Score = type_conf + value_conf (value term is 0 when value is unknown),
    so detections with a confident value reading beat type-only reads.
    """
    if len(pairs) <= 1:
        return pairs

    def _score(pred: dict) -> float:
        tc = pred.get("type_conf", 0.0)
        vc = pred.get("value_conf", 0.0) if pred.get("value") is not None else 0.0
        return tc + vc

    def _overlap(a, b) -> float:
        """Intersection area / area of the smaller box."""
        x1 = max(a.x, b.x);  y1 = max(a.y, b.y)
        x2 = min(a.x + a.w, b.x + b.w);  y2 = min(a.y + a.h, b.y + b.h)
        inter = max(0, x2 - x1) * max(0, y2 - y1)
        min_area = min(a.w * a.h, b.w * b.h)
        return inter / min_area if min_area > 0 else 0.0

    ordered = sorted(pairs, key=lambda bp: _score(bp[1]), reverse=True)
    kept: list[tuple] = []
    for box_i, pred_i in ordered:
        if all(_overlap(box_i, box_j) < overlap_thresh for box_j, _ in kept):
            kept.append((box_i, pred_i))
    return kept


def _combined_score(pred: dict) -> float:
    """Confidence that factors in both dice type AND value.

    Requires a readable value — a confident type with no value scores 0 so
    the lock is never set until we have a complete (type, value) read.
    """
    if pred.get("type") == "none" or pred.get("value") is None:
        return 0.0
    return pred["type_conf"] * pred["value_conf"]


class TemporalFilter:
    """Track detections across inference cycles, require N stable frames,
    and return majority-voted type/value (2.4 + 3.4 combined).

    Lock-in behaviour: each track remembers the highest-confidence
    (type × value) reading seen so far.  That reading is displayed until
    either a higher-confidence read arrives OR the die's centroid moves
    more than ``lock_move_thresh`` pixels (indicating a new roll).

    Args:
        window:           Rolling history length (frames) used for voting.
                          Set to 1 to disable voting (passthrough).
        min_frames:       Minimum consecutive detections before a label is shown.
        max_dist:         Maximum centroid distance (px) to match a detection
                          to an existing track.
        lock_move_thresh: Centroid movement (px) that clears the lock,
                          treating the die as having been moved/re-rolled.
                          0 disables movement-based lock clearing.
    """

    def __init__(self, window: int = 5, min_frames: int = 3,
                 max_dist: float = 80.0,
                 lock_move_thresh: float = 40.0) -> None:
        self._window = max(window, 1)
        self._min_frames = min_frames
        self._max_dist = max_dist
        self._lock_move_thresh = lock_move_thresh
        self._tracks: list[_Track] = []

    def update(self, boxes_preds: list[tuple]) -> list[tuple]:
        """Feed the latest inference results; return display-ready pairs.

        Unmatched tracks are dropped immediately (no grace period).
        Tracks younger than min_frames are suppressed from the output.
        Each returned prediction is either the locked-in best read (cyan) or
        the current majority-voted result (green).
        """
        matched_ids: set[int] = set()

        for box, pred in boxes_preds:
            cx = box.x + box.w / 2
            cy = box.y + box.h / 2

            best: _Track | None = None
            best_dist = self._max_dist
            for t in self._tracks:
                if id(t) in matched_ids:
                    continue
                d = ((t.cx - cx) ** 2 + (t.cy - cy) ** 2) ** 0.5
                if d < best_dist:
                    best_dist = d
                    best = t

            if best is not None:
                matched_ids.add(id(best))
                best.cx = cx
                best.cy = cy
                best.frames_seen += 1
                best.history.append(pred)
                best.last_box = box
            else:
                t = _Track(
                    cx=cx, cy=cy, frames_seen=1,
                    history=deque([pred], maxlen=self._window),
                    last_box=box,
                    lock_cx=cx, lock_cy=cy,
                )
                self._tracks.append(t)
                matched_ids.add(id(t))

        # Drop tracks with no matching detection this cycle
        self._tracks = [t for t in self._tracks if id(t) in matched_ids]

        display = []
        for t in self._tracks:
            if t.frames_seen < self._min_frames:
                continue

            current = _vote(t.history) if self._window > 1 else dict(t.history[-1])

            # Movement check: clear lock if die has shifted since it was recorded
            if (t.lock_pred is not None and self._lock_move_thresh > 0):
                dist = ((t.cx - t.lock_cx) ** 2 + (t.cy - t.lock_cy) ** 2) ** 0.5
                if dist > self._lock_move_thresh:
                    t.lock_pred = None
                    t.lock_score = 0.0

            # Promote current reading to lock if it beats the stored best
            score = _combined_score(current)
            if score > t.lock_score:
                t.lock_pred = dict(current)
                t.lock_score = score
                t.lock_cx = t.cx
                t.lock_cy = t.cy

            if t.lock_pred is not None:
                display.append((t.last_box, {**t.lock_pred, "locked": True}))
            else:
                display.append((t.last_box, {**current, "locked": False}))

        return display


def _vote(history: deque) -> dict:
    """Majority-vote type and value from a history of prediction dicts."""
    types = [p["type"] for p in history]
    voted_type = Counter(types).most_common(1)[0][0]

    values = [
        p["value"] for p in history
        if p["type"] == voted_type and p["value"] is not None
    ]
    voted_value = Counter(values).most_common(1)[0][0] if values else None

    type_confs  = [p["type_conf"]  for p in history if p["type"] == voted_type]
    value_confs = [p["value_conf"] for p in history if p["type"] == voted_type]
    return {
        "type":       voted_type,
        "value":      voted_value,
        "type_conf":  sum(type_confs)  / len(type_confs)  if type_confs  else 0.0,
        "value_conf": sum(value_confs) / len(value_confs) if value_confs else 0.0,
    }


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def _draw_correction_panel(frame: np.ndarray, corr: dict, saved_path: str) -> None:
    """Draw the correction-mode HUD at the bottom of *frame* in-place."""
    h, w = frame.shape[:2]
    panel_h = 70
    py = h - panel_h

    overlay = frame.copy()
    cv2.rectangle(overlay, (0, py), (w, h), (20, 20, 20), -1)
    cv2.addWeighted(overlay, 0.75, frame, 0.25, 0, frame)
    cv2.line(frame, (0, py), (w, py), (0, 100, 255), 2)

    font = cv2.FONT_HERSHEY_DUPLEX
    dt   = DICE_TYPES[corr["type_idx"]]
    prev = DICE_TYPES[(corr["type_idx"] - 1) % len(DICE_TYPES)]
    nxt  = DICE_TYPES[(corr["type_idx"] + 1) % len(DICE_TYPES)]

    cv2.putText(frame, "CORRECTION", (12, py + 22), font, 0.65, (0, 100, 255), 2)
    cv2.putText(frame, f"< {prev}", (140, py + 20), font, 0.45, (90, 90, 90), 1)
    cv2.putText(frame, dt.upper(), (200, py + 22), font, 0.75, (0, 200, 255), 2)
    cv2.putText(frame, f"{nxt} >", (260, py + 20), font, 0.45, (90, 90, 90), 1)

    val_str  = corr["value_str"] if corr["value_str"] else "_"
    val_col  = (80, 220, 80) if corr["value_str"] else (90, 90, 90)
    cv2.putText(frame, f"Value: {val_str}", (w // 2 - 60, py + 22), font, 0.65, val_col, 1)

    hint = "ENTER=save  ESC=cancel  A/D=die  0-9=value  BKSP=clear"
    cv2.putText(frame, hint, (12, py + 52), font, 0.38, (130, 130, 130), 1)

    if saved_path:
        cv2.putText(frame, f"saved: {saved_path}", (w - 360, py + 52),
                    font, 0.35, (80, 200, 80), 1)


def run(
    model_path: str,
    camera: int = 0,
    interval: float = 0.25,
    conf_gate: float = 0.0,
    value_conf_gate: float = 0.0,
    temporal_window: int = 0,
    temporal_min: int = 3,
    lock_move_thresh: float = 40.0,
    exposure: Optional[float] = None,
) -> None:
    inferencer = DiceInferencer(model_path)
    cap = cv2.VideoCapture(camera, cv2.CAP_DSHOW)
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open camera {camera}")

    # Request the highest resolution and framerate the camera supports.
    # CAP_DSHOW honours these without negotiation delays on Windows.
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  9999)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 9999)
    cap.set(cv2.CAP_PROP_FPS,          9999)
    cam_w   = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    cam_h   = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cam_fps = cap.get(cv2.CAP_PROP_FPS)
    scale   = min(1.0, DISPLAY_MAX_W / cam_w, DISPLAY_MAX_H / cam_h)
    disp_w  = int(cam_w * scale)
    disp_h  = int(cam_h * scale)
    print(f"Camera: {cam_w}x{cam_h} @ {cam_fps:.0f} fps  →  display {disp_w}x{disp_h}  (scale={scale:.3f})")

    exposure_val = exposure  # None = auto; mutable during the session

    def _apply_exposure(val) -> None:
        if val is None:
            cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.75)
        else:
            cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)
            cap.set(cv2.CAP_PROP_EXPOSURE, val)

    _apply_exposure(exposure_val)
    if exposure_val is not None:
        actual_exp = cap.get(cv2.CAP_PROP_EXPOSURE)
        print(f"Exposure: manual {int(exposure_val):+d} (actual={actual_exp:.0f})  "
              f"[ ] to adjust  E=auto")
    else:
        print("Exposure: auto  ([ ] to go manual, lower = darker  E=back to auto)")

    # TemporalFilter is always active: it handles both tracking-for-locking and
    # optional voting.  When temporal_window == 0, window=1 (passthrough vote)
    # and min_frames=1 (show immediately) — lock-in still works.
    tf = TemporalFilter(
        window=temporal_window if temporal_window > 0 else 1,
        min_frames=temporal_min if temporal_window > 0 else 1,
        lock_move_thresh=lock_move_thresh,
    )

    # Shared state between display loop and inference thread
    latest_frame: list[np.ndarray | None] = [None]
    results: list[tuple] = []   # [(DieBox, pred_dict), ...]
    frame_lock = threading.Lock()
    running = [True]

    # Mouse position for die selection (updated by callback)
    mouse_pos: list[int] = [0, 0]

    def inference_worker() -> None:
        while running[0]:
            frame = latest_frame[0]
            if frame is None:
                time.sleep(0.05)
                continue

            boxes = detect_dice(frame)
            if boxes:
                crops = [frame[b.crop_slice] for b in boxes]
                preds = inferencer.predict(crops)
                pairs = tf.update(list(zip(boxes, preds)))
                with frame_lock:
                    results[:] = pairs
            else:
                tf.update([])
                with frame_lock:
                    results.clear()

            time.sleep(interval)

    thread = threading.Thread(target=inference_worker, daemon=True)
    thread.start()

    WIN = "Dice Reader"
    cv2.namedWindow(WIN)
    cv2.setMouseCallback(WIN, lambda e, x, y, *_: mouse_pos.__setitem__(slice(None), [x, y]))

    # Correction mode state
    corr: dict = {
        "active":    False,
        "box":       None,   # DieBox snapshot when C was pressed
        "type_idx":  DICE_TYPES.index("d6"),
        "value_str": "",
    }
    last_saved = ""   # shown briefly after saving

    opts = []
    if conf_gate > 0.0:
        opts.append(f"type-gate={conf_gate:.0%}")
    if value_conf_gate > 0.0:
        opts.append(f"value-gate={value_conf_gate:.0%}")
    if temporal_window > 0:
        opts.append(f"temporal window={temporal_window} min={temporal_min}")
    if lock_move_thresh > 0:
        opts.append(f"lock-move-thresh={lock_move_thresh:.0f}px")
    print("Dice Reader  |  press Q to quit" + (f"  [{', '.join(opts)}]" if opts else ""))
    print("  cyan=locked  green=current  |  C=correct wrong read  (A/D + digits + ENTER)")

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        latest_frame[0] = frame.copy()

        with frame_lock:
            current = _nms(list(results))

        # Resize to display size (inference always runs on full-res latest_frame)
        disp = cv2.resize(frame, (disp_w, disp_h)) if scale < 1.0 else frame.copy()

        # ---- draw detections (coordinates scaled to display space) ----------
        for box, pred in current:
            if pred["type"] == "none":
                continue
            if conf_gate > 0.0 and pred["type_conf"] < conf_gate:
                continue
            if value_conf_gate > 0.0 and pred.get("value_conf", 0.0) < value_conf_gate:
                continue

            # In correction mode, highlight the selected die in orange
            if corr["active"] and corr["box"] is box:
                color = (0, 100, 255)
            else:
                locked = pred.get("locked", False)
                color  = (255, 220, 0) if locked else (0, 220, 0)

            score_str = f"{pred['type_conf']:.0%}/{pred['value_conf']:.0%}"
            label     = f"{pred['type']}={pred['value']}  {score_str}"
            dx = int(box.x * scale);  dy = int(box.y * scale)
            dw = int(box.w * scale);  dh = int(box.h * scale)
            cv2.rectangle(disp, (dx, dy), (dx + dw, dy + dh), color, 2)
            cv2.putText(disp, label, (dx, max(dy - 8, 12)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.65, color, 2)

        if corr["active"]:
            _draw_correction_panel(disp, corr, last_saved)

        # exposure indicator – top-right corner
        if exposure_val is None:
            exp_str, exp_col = "exp: auto", (90, 90, 90)
        else:
            exp_str, exp_col = f"exp: {int(exposure_val):+d}", (0, 200, 255)
        cv2.putText(disp, exp_str,    (disp_w - 130, 22),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.50, exp_col, 1)
        cv2.putText(disp, "[ ] E=auto", (disp_w - 130, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.35, (60, 60, 60), 1)

        cv2.imshow(WIN, disp)
        key  = cv2.waitKeyEx(1)
        key8 = key & 0xFF

        # ---- global keys ----------------------------------------------------
        if key8 in (ord("q"), ord("Q"), 27) and not corr["active"]:
            break

        elif key8 == ord("[") and not corr["active"]:                   # [ darker
            exposure_val = max(-13,
                               (exposure_val if exposure_val is not None else 0) - 1)
            _apply_exposure(exposure_val)
            print(f"  exposure: {int(exposure_val):+d}")

        elif key8 == ord("]") and not corr["active"]:                   # ] brighter
            exposure_val = min(0,
                               (exposure_val if exposure_val is not None else 0) + 1)
            _apply_exposure(exposure_val)
            print(f"  exposure: {int(exposure_val):+d}")

        elif key8 in (ord("e"), ord("E")) and not corr["active"]:       # E auto
            exposure_val = None
            _apply_exposure(None)
            print("  exposure: auto")

        # ---- enter correction mode ------------------------------------------
        elif key8 in (ord("c"), ord("C")) and not corr["active"]:
            visible = [(b, p) for b, p in current
                       if p["type"] != "none"
                       and (conf_gate == 0.0 or p["type_conf"] >= conf_gate)]
            if not visible:
                continue

            # mouse_pos is in display space; convert to full-res for box comparison
            mx = mouse_pos[0] / scale
            my = mouse_pos[1] / scale
            # pick die whose bounding-box centre is closest to the mouse
            def _dist(bp):
                b = bp[0]
                return ((b.x + b.w / 2 - mx) ** 2 + (b.y + b.h / 2 - my) ** 2) ** 0.5

            chosen_box, chosen_pred = min(visible, key=_dist)

            # Pre-fill type/value from the current (possibly locked) read
            pred_type  = chosen_pred.get("type", "d6")
            pred_value = chosen_pred.get("value")
            type_idx   = DICE_TYPES.index(pred_type) if pred_type in DICE_TYPES \
                         else DICE_TYPES.index("d6")

            corr.update({
                "active":    True,
                "box":       chosen_box,
                "type_idx":  type_idx,
                "value_str": str(pred_value) if pred_value is not None else "",
            })

        # ---- correction mode keys -------------------------------------------
        elif corr["active"]:
            if key8 in (27,):                                         # ESC – cancel
                corr["active"] = False

            elif key in (2424832, 65361) or key8 in (ord("a"), ord("A")):  # <- / A
                corr["type_idx"] = (corr["type_idx"] - 1) % len(DICE_TYPES)
                corr["value_str"] = ""

            elif key in (2555904, 65363) or key8 in (ord("d"), ord("D")):  # -> / D
                corr["type_idx"] = (corr["type_idx"] + 1) % len(DICE_TYPES)
                corr["value_str"] = ""

            elif key8 == 8:                                           # BACKSPACE
                corr["value_str"] = corr["value_str"][:-1]

            elif ord("0") <= key8 <= ord("9"):                        # digit
                candidate = corr["value_str"] + chr(key8)
                max_v = DICE_MAX[DICE_TYPES[corr["type_idx"]]]
                if candidate != "0" and int(candidate) <= max_v:
                    corr["value_str"] = candidate

            elif key8 in (13, 10):                                    # ENTER – save
                dt  = DICE_TYPES[corr["type_idx"]]
                val = int(corr["value_str"]) if corr["value_str"] else None
                max_v = DICE_MAX[dt]
                if val is not None and 1 <= val <= max_v:
                    snap = latest_frame[0]
                    if snap is not None:
                        rel = _save_correction(snap, corr["box"], dt, val)
                        last_saved = rel
                        print(f"  correction saved: {rel}")
                    corr["active"] = False

    running[0] = False
    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Live webcam dice reader",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  python webcam.py dice_model.pth
  python webcam.py dice_model.pth --conf-gate 0.6
  python webcam.py dice_model.pth --temporal-window 5 --temporal-min 3
  python webcam.py dice_model.pth --lock-move-thresh 40
  python webcam.py dice_model.pth --conf-gate 0.6 --temporal-window 5 --lock-move-thresh 40
  python webcam.py dice_model.pth --lock-move-thresh 0   # disable movement reset
""",
    )
    parser.add_argument("model", help="Path to dice_model.pth")
    parser.add_argument("--camera", type=int, default=0, help="Camera index (default 0)")
    parser.add_argument(
        "--interval", type=float, default=0.25,
        help="Seconds between inference passes (default 0.25 → ~4 Hz)",
    )
    parser.add_argument(
        "--conf-gate", type=float, default=0.0, metavar="THRESH",
        help="Suppress labels below this type confidence (e.g. 0.6). "
             "Default 0.0 = disabled.",
    )
    parser.add_argument(
        "--value-conf-gate", type=float, default=0.0, metavar="THRESH",
        help="Suppress labels below this value confidence (e.g. 0.5). "
             "Default 0.0 = disabled.",
    )
    parser.add_argument(
        "--temporal-window", type=int, default=0, metavar="N",
        help="(2.4+3.4) Rolling history size for temporal consistency + vote ensemble. "
             "0 = disabled (default). Recommended: 5.",
    )
    parser.add_argument(
        "--temporal-min", type=int, default=3, metavar="N",
        help="(2.4) Minimum consecutive detections before showing a label "
             "(only used when --temporal-window > 0). Default 3.",
    )
    parser.add_argument(
        "--lock-move-thresh", type=float, default=40.0, metavar="PX",
        help="Centroid movement in pixels that clears the locked-in reading, "
             "treating the die as re-rolled.  0 = never clear on movement. "
             "Default 40.",
    )
    parser.add_argument(
        "--exposure", type=float, default=None, metavar="N",
        help="Manual exposure value (disables auto-exposure). Log-scale integer, "
             "typically -13 (very dark) to 0 (very bright). "
             "Omit to leave auto-exposure enabled. Try -6 or -7 for a start.",
    )
    args = parser.parse_args()
    run(
        args.model,
        camera=args.camera,
        interval=args.interval,
        conf_gate=args.conf_gate,
        value_conf_gate=args.value_conf_gate,
        temporal_window=args.temporal_window,
        temporal_min=args.temporal_min,
        lock_move_thresh=args.lock_move_thresh,
        exposure=args.exposure,
    )
