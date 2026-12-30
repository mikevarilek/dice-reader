"""DiceDataset: loads images from the dice-image-set labels.jsonl."""
import io
import json
import random as _random
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image, ImageFilter
from torch.utils.data import Dataset
from torchvision import transforms

from model import DICE_TYPES, NONE_IDX

# ImageNet normalization (MobileNetV2 was pretrained on ImageNet)
_NORMALIZE = transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])


class _CLAHETransform:
    """Apply CLAHE to the L channel of LAB colorspace (PIL Image → PIL Image).

    Creates the cv2.CLAHE object inside __call__ so instances remain picklable
    across DataLoader worker processes.
    """

    def __init__(self, clip_limit: float = 2.0, tile_grid: tuple = (8, 8)):
        self.clip_limit = clip_limit
        self.tile_grid = tile_grid

    def __call__(self, img: Image.Image) -> Image.Image:
        clahe = cv2.createCLAHE(clipLimit=self.clip_limit, tileGridSize=self.tile_grid)
        rgb = np.array(img)
        lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
        l, a, b = cv2.split(lab)
        l = clahe.apply(l)
        lab = cv2.merge([l, a, b])
        return Image.fromarray(cv2.cvtColor(lab, cv2.COLOR_LAB2RGB))


_TRAIN_TRANSFORM = transforms.Compose([
    _CLAHETransform(),
    transforms.Resize((224, 224)),
    transforms.RandomHorizontalFlip(),
    transforms.RandomVerticalFlip(),
    transforms.RandomRotation(20),
    transforms.ColorJitter(brightness=0.4, contrast=0.4, saturation=0.3, hue=0.1),
    transforms.ToTensor(),
    _NORMALIZE,
])

_EVAL_TRANSFORM = transforms.Compose([
    _CLAHETransform(),
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    _NORMALIZE,
])


# ---------------------------------------------------------------------------
# Custom transforms for heavy augmentation (1.1)
# ---------------------------------------------------------------------------

class _JPEGArtifacts:
    """Simulate JPEG compression artifacts via PIL encode/decode roundtrip."""

    def __call__(self, img: Image.Image) -> Image.Image:
        quality = _random.randint(40, 85)
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=quality)
        buf.seek(0)
        return Image.open(buf).copy()


class _MotionBlur:
    """Horizontal or vertical motion blur via PIL kernel (3×3 or 5×5)."""

    # Kernels: (size, flat_coefficients, scale)
    _KERNELS = [
        ImageFilter.Kernel((3, 3), [0,0,0, 1,1,1, 0,0,0], scale=3),  # h-3
        ImageFilter.Kernel((3, 3), [0,1,0, 0,1,0, 0,1,0], scale=3),  # v-3
        ImageFilter.Kernel((5, 5), [0]*5 + [0]*5 + [1,1,1,1,1] + [0]*5 + [0]*5, scale=5),  # h-5
    ]

    def __call__(self, img: Image.Image) -> Image.Image:
        return img.filter(_random.choice(self._KERNELS))


class _GaussianNoise:
    """Add small Gaussian noise to a float tensor in [0, 1]."""

    def __call__(self, t: torch.Tensor) -> torch.Tensor:
        noise = torch.randn_like(t) * _random.uniform(0.01, 0.05)
        return (t + noise).clamp(0.0, 1.0)


def _make_heavy_train_transform() -> transforms.Compose:
    """Build the heavy augmentation pipeline (1.1).

    Adds on top of the standard pipeline:
      - Random perspective warp
      - JPEG compression artifacts
      - Motion blur
      - Gaussian blur (varying sigma)
      - Gaussian noise
      - Random erasing (cutout)
    """
    return transforms.Compose([
        _CLAHETransform(),
        transforms.Resize((224, 224)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomVerticalFlip(),
        transforms.RandomRotation(30),
        transforms.ColorJitter(brightness=0.6, contrast=0.6, saturation=0.5, hue=0.2),
        transforms.RandomGrayscale(p=0.05),
        transforms.RandomPerspective(distortion_scale=0.4, p=0.5),
        transforms.RandomApply([_JPEGArtifacts()], p=0.4),
        transforms.RandomApply([_MotionBlur()], p=0.3),
        transforms.RandomApply([transforms.GaussianBlur(kernel_size=5, sigma=(0.5, 3.0))], p=0.5),
        transforms.ToTensor(),
        _GaussianNoise(),
        transforms.RandomErasing(p=0.05, scale=(0.01, 0.05)),
        _NORMALIZE,
    ])


class DiceDataset(Dataset):
    """Loads a split of the dice-image-set dataset.

    Records can come from one or more label files (e.g. a large synthetic file
    plus a small real-image file).  Each record may carry a ``source`` field
    (``"synthetic"`` | ``"real"``); records without the field default to
    ``"synthetic"``.  Use :func:`real_sample_weights` to obtain per-sample
    weights for ``WeightedRandomSampler``.

    Args:
        labels_jsonl:   Path to labels.jsonl produced by dice-image-set.
        dataset_root:   Directory containing the ``images/`` folder.
        split:          ``"train"`` or ``"test"``.
        heavy_augment:  Enable the heavy augmentation pipeline.
        extra_labels:   Optional list of additional ``(labels_jsonl, dataset_root)``
                        tuples to merge in.  Useful for adding real-image labels
                        without touching the synthetic labels file.
    """

    def __init__(
        self,
        labels_jsonl: str,
        dataset_root: str,
        split: str = "train",
        heavy_augment: bool = False,
        extra_labels: "list[tuple[str, str]] | None" = None,
    ):
        self.root = Path(dataset_root)
        if split == "train":
            self.transform = _make_heavy_train_transform() if heavy_augment else _TRAIN_TRANSFORM
        else:
            self.transform = _EVAL_TRANSFORM

        def _load(path: str, root: str) -> list[dict]:
            r = Path(root)
            with open(path) as f:
                records = [json.loads(line) for line in f if line.strip()]
            for rec in records:
                # Attach absolute root so __getitem__ knows which folder to use.
                rec.setdefault("_root", str(r))
                rec.setdefault("source", "synthetic")
            return [rec for rec in records if rec["split"] == split]

        self.records = _load(labels_jsonl, dataset_root)
        for extra_path, extra_root in (extra_labels or []):
            self.records.extend(_load(extra_path, extra_root))

        if not self.records:
            raise ValueError(f"No records found for split='{split}'")

    # ------------------------------------------------------------------
    # Weighted sampling helpers
    # ------------------------------------------------------------------

    def real_sample_weights(self, real_weight: float = 10.0) -> list[float]:
        """Return per-sample weights for WeightedRandomSampler.

        Real images get ``real_weight``; synthetic images get 1.0.  With a
        100:1 synthetic:real ratio and ``real_weight=10``, each real image
        appears ~10× more often than each synthetic image per epoch.
        """
        return [
            real_weight if r.get("source") == "real" else 1.0
            for r in self.records
        ]

    @property
    def real_count(self) -> int:
        return sum(1 for r in self.records if r.get("source") == "real")

    @property
    def synthetic_count(self) -> int:
        return sum(1 for r in self.records if r.get("source") != "real")

    # ------------------------------------------------------------------

    def __len__(self) -> int:
        return len(self.records)

    def __getitem__(self, idx: int):
        r = self.records[idx]
        root = Path(r.get("_root", self.root))
        img = Image.open(root / r["file"]).convert("RGB")
        rotation = r.get("_rotation", 0)
        if rotation:
            from torchvision.transforms import functional as TF
            img = TF.rotate(img, rotation)
        img = self.transform(img)
        type_label = DICE_TYPES.index(r["dice_type"])
        # "none" images have no value; use -1 as a sentinel.
        # The training loop masks these out before computing value loss.
        value = r.get("value")
        value_label = -1 if value is None else (value - 1)  # 0-indexed
        return img, type_label, value_label


def expand_with_rotations(records: list[dict], n_rotations: int) -> list[dict]:
    """Return records expanded with evenly-spaced rotations.

    Each original record produces ``n_rotations`` copies, each with a
    ``_rotation`` field (degrees).  0° is always included so the original
    orientation is preserved alongside the rotated variants.
    """
    angles = [round(i * 360 / n_rotations) for i in range(n_rotations)]
    expanded = []
    for rec in records:
        for angle in angles:
            copy = dict(rec)
            copy["_rotation"] = angle
            expanded.append(copy)
    return expanded
