"""Contour-based die region detector.

Finds rectangular/polygonal candidate regions in a frame.  Fast enough to
run every frame — the ML inference (infer.py) is the slower step.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class DieBox:
    x: int
    y: int
    w: int
    h: int

    @property
    def crop_slice(self):
        """Returns (row_slice, col_slice) for numpy array indexing."""
        return slice(self.y, self.y + self.h), slice(self.x, self.x + self.w)

    def pad(self, px: int, frame_h: int, frame_w: int) -> "DieBox":
        """Return a copy with uniform padding, clamped to frame bounds."""
        return DieBox(
            x=max(0, self.x - px),
            y=max(0, self.y - px),
            w=min(frame_w - max(0, self.x - px), self.w + 2 * px),
            h=min(frame_h - max(0, self.y - px), self.h + 2 * px),
        )


def detect_dice(frame: np.ndarray, min_area: int = 1500) -> list[DieBox]:
    """Detect candidate die regions in a BGR frame.

    Returns a list of DieBox objects, roughly sorted largest-first.
    """
    h, w = frame.shape[:2]
    max_area = w * h * 0.25  # ignore anything larger than a quarter of the frame

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 30, 100)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=1)

    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    boxes: list[DieBox] = []
    for c in contours:
        area = cv2.contourArea(c)
        if area < min_area or area > max_area:
            continue

        hull_area = cv2.contourArea(cv2.convexHull(c))
        if hull_area < min_area:
            continue

        rx, ry, rw, rh = cv2.boundingRect(c)

        # reject very elongated regions
        aspect = max(rw, rh) / max(min(rw, rh), 1)
        if aspect > 3.0:
            continue

        boxes.append(DieBox(rx, ry, rw, rh))

    return _nms(boxes)


def _nms(boxes: list[DieBox], iou_threshold: float = 0.3) -> list[DieBox]:
    """Greedy NMS: keep larger boxes, drop heavily-overlapping smaller ones."""
    boxes = sorted(boxes, key=lambda b: b.w * b.h, reverse=True)
    keep: list[DieBox] = []
    for box in boxes:
        if all(_iou(box, k) < iou_threshold for k in keep):
            keep.append(box)
    return keep


def _iou(a: DieBox, b: DieBox) -> float:
    ix = max(0, min(a.x + a.w, b.x + b.w) - max(a.x, b.x))
    iy = max(0, min(a.y + a.h, b.y + b.h) - max(a.y, b.y))
    inter = ix * iy
    union = a.w * a.h + b.w * b.h - inter
    return inter / max(union, 1)
