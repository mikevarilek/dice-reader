"""Batched inference: feed cropped die images, get (type, value) predictions."""
from __future__ import annotations

import cv2
import numpy as np
import torch
from PIL import Image
from torchvision import transforms

from model import DICE_TYPES, DICE_FACES, NONE_IDX, DiceNet, load_model

_TRANSFORM = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
])

# Must match the clip_limit / tile_grid used in dataset._CLAHETransform
_CLAHE = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))


def _apply_clahe(bgr: np.ndarray) -> np.ndarray:
    """Apply CLAHE to the L channel of a BGR crop; return BGR."""
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    l = _CLAHE.apply(l)
    return cv2.cvtColor(cv2.merge([l, a, b]), cv2.COLOR_LAB2BGR)



class DiceInferencer:
    """Wraps DiceNet for fast batched inference on cropped die images.

    Args:
        model_path: Path to a saved DiceNet .pth file.
        device:     "cuda", "cpu", or None (auto-detect).
    """

    def __init__(self, model_path: str, device: str | None = None):
        if device is None:
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = torch.device(device)
        self.model = load_model(model_path, device)

    def predict(self, crops: list[np.ndarray]) -> list[dict]:
        """Run inference on a batch of BGR numpy crops.

        Returns a list of dicts with keys:
            type        – die type string e.g. "d6", or "none"
            value       – integer face value, or None for "none" predictions
            type_conf   – softmax confidence for type prediction (0-1)
            value_conf  – softmax confidence for value prediction (0-1), 0 for "none"
        """
        if not crops:
            return []

        tensors = [_TRANSFORM(Image.fromarray(_apply_clahe(c)[:, :, ::-1])) for c in crops]
        batch   = torch.stack(tensors).to(self.device)

        with torch.no_grad():
            type_logits, value_logits = self.model(batch)

        type_probs = type_logits.softmax(dim=1)

        results = []
        for i, tp in enumerate(type_probs):
            die_type_idx = int(tp.argmax())
            die_type     = DICE_TYPES[die_type_idx]

            if die_type_idx == NONE_IDX:
                # Background / none — no value prediction
                results.append({
                    "type":       "none",
                    "value":      None,
                    "type_conf":  float(tp[die_type_idx]),
                    "value_conf": 0.0,
                })
            else:
                vp        = value_logits[die_type][i].softmax(dim=0)
                value_idx = int(vp.argmax())
                results.append({
                    "type":       die_type,
                    "value":      value_idx + 1,
                    "type_conf":  float(tp[die_type_idx]),
                    "value_conf": float(vp[value_idx]),
                })

        return results
