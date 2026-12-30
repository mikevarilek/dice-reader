"""Train DiceNet from a dice-image-set dataset.

Usage:
  python train.py \\
    --labels ../../dice-image-set/labels.jsonl \\
    --dataset-root ../../dice-image-set \\
    --output dice_model.pth
"""
import argparse
import time

import torch
import torch.nn as nn
from torch.utils.data import DataLoader, WeightedRandomSampler

from dataset import DiceDataset
from model import DICE_FACES, DICE_TYPES, NONE_IDX, DiceNet


def _value_loss(criterion, value_outs: dict, type_labels: torch.Tensor,
                value_labels: torch.Tensor) -> torch.Tensor:
    """Compute cross-entropy value loss using each sample's ground-truth type.

    "none" samples (type index == NONE_IDX) are automatically excluded because
    the loop only iterates over die names that exist in value_outs.
    """
    loss = torch.tensor(0.0, device=type_labels.device)
    for die_idx, die in enumerate(DICE_TYPES):
        if die not in DICE_FACES:   # skip "none"
            continue
        mask = type_labels == die_idx
        if mask.any():
            loss = loss + criterion(value_outs[die][mask], value_labels[mask])
    return loss


def _value_accuracy(value_outs: dict, type_labels: torch.Tensor,
                    value_labels: torch.Tensor) -> tuple[int, int]:
    """Count correct value predictions for die samples only (exclude none).

    Returns (correct, total_die_samples) so the caller can compute accuracy
    over dice only, avoiding dilution by none samples that have no value.
    """
    correct = total = 0
    for die_idx, die in enumerate(DICE_TYPES):
        if die not in DICE_FACES:   # skip "none"
            continue
        mask = type_labels == die_idx
        if mask.any():
            preds    = value_outs[die][mask].argmax(dim=1)
            correct += (preds == value_labels[mask]).sum().item()
            total   += mask.sum().item()
    return correct, total


def _backbone_tail_params(model: "DiceNet", n_blocks: int = 3) -> list:
    """Return parameters from the last n_blocks of model.features (for phase-2 unfreeze)."""
    blocks = list(model.features.children())
    return [p for block in blocks[-n_blocks:] for p in block.parameters()]


def _head_params(model: "DiceNet") -> list:
    return list(model.type_head.parameters()) + list(model.value_heads.parameters())


def _parse_extra_labels(raw: "list[str] | None") -> "list[tuple[str, str]]":
    """Parse repeated --real-labels ROOT:PATH pairs into (path, root) tuples."""
    result = []
    for item in (raw or []):
        if ":" not in item:
            raise ValueError(
                f"--real-labels must be ROOT:PATH (e.g. ../real-images:real_labels.jsonl), got: {item}"
            )
        root, path = item.split(":", 1)
        result.append((path, root))
    return result


def _fmt(seconds: float) -> str:
    """Format a duration as 'Xm Ys' or 'X.Xs'."""
    if seconds >= 60:
        m, s = divmod(int(seconds), 60)
        return f"{m}m {s}s"
    return f"{seconds:.1f}s"


def train(args: argparse.Namespace) -> None:
    if not torch.cuda.is_available():
        if not args.allow_cpu:
            print("No CUDA GPU detected. Run with a GPU or use --allow-cpu to override.")
            raise SystemExit(1)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    gpu_name = torch.cuda.get_device_name(0) if device.type == "cuda" else "cpu"
    print(f"Device: {device} ({gpu_name})")

    extra = _parse_extra_labels(args.real_labels)

    train_ds = DiceDataset(
        args.labels, args.dataset_root,
        split="train",
        heavy_augment=args.augment_heavy,
        extra_labels=extra,
    )
    # Val set: always real-only when real labels are provided, so the metric
    # reflects true sim-to-real performance rather than synthetic accuracy.
    if extra:
        val_ds = DiceDataset.__new__(DiceDataset)
        val_ds.root = train_ds.root
        val_ds.transform = __import__("dataset")._EVAL_TRANSFORM
        import dataset as _ds_mod
        val_ds.records = []
        for path, root in extra:
            val_ds.records.extend(_ds_mod.DiceDataset(path, root, split="test").records)
        if not val_ds.records:
            # fall back to synthetic val if no real test split exists yet
            val_ds = DiceDataset(args.labels, args.dataset_root, split="test")
            print("No real test split found — validating on synthetic images.")
        else:
            print(f"Validating on {len(val_ds)} real images (sim-to-real metric).")
    else:
        val_ds = DiceDataset(args.labels, args.dataset_root, split="test")

    if args.test_rotations > 0 and val_ds.records:
        import dataset as _ds_mod
        val_ds.records = _ds_mod.expand_with_rotations(val_ds.records, args.test_rotations)
        angles = [round(i * 360 / args.test_rotations) for i in range(args.test_rotations)]
        print(
            f"Test-time rotation: {args.test_rotations} angles {angles} → "
            f"{len(val_ds)} total val samples"
        )

    if args.augment_heavy:
        print("Heavy augmentation enabled (blur, noise, JPEG artifacts, perspective, erasing)")
    print(
        f"Train: {len(train_ds)} "
        f"(synthetic={train_ds.synthetic_count}, real={train_ds.real_count})  "
        f"Val: {len(val_ds)}"
    )

    num_workers = 0 if device.type == "cpu" else 4

    # Weighted sampling: oversample real images so they appear proportionally
    # more often despite being vastly outnumbered by synthetic images.
    if train_ds.real_count > 0 and args.real_weight > 1.0:
        weights = train_ds.real_sample_weights(args.real_weight)
        sampler = WeightedRandomSampler(weights, num_samples=len(weights), replacement=True)
        print(
            f"WeightedRandomSampler: real images upweighted {args.real_weight}× "
            f"({train_ds.real_count} real / {train_ds.synthetic_count} synthetic)"
        )
        train_loader = DataLoader(
            train_ds, batch_size=args.batch_size,
            sampler=sampler, num_workers=num_workers, pin_memory=True,
        )
    else:
        train_loader = DataLoader(
            train_ds, batch_size=args.batch_size,
            shuffle=True, num_workers=num_workers, pin_memory=True,
        )
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, num_workers=num_workers, pin_memory=True)

    model = DiceNet(pretrained=True).to(device)
    criterion = nn.CrossEntropyLoss(label_smoothing=0.1)

    # --- 4.1 backbone freeze schedule ---
    freeze_epochs = args.freeze_epochs if args.freeze_backbone else 0
    if freeze_epochs > 0:
        for p in model.features.parameters():
            p.requires_grad = False
        print(
            f"Backbone frozen for first {freeze_epochs} epoch(s); "
            f"will unfreeze last {args.unfreeze_blocks} block(s) at LR={args.lr / 10:.2e}"
        )
        optimizer = torch.optim.Adam(_head_params(model), lr=args.lr)
    else:
        optimizer = torch.optim.Adam(model.parameters(), lr=args.lr)

    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.epochs)

    best_score = 0.0
    best_type_acc = best_value_acc = 0.0
    phase2_started = False
    train_start = time.time()
    phase1_elapsed = 0.0
    phase2_elapsed = 0.0

    for epoch in range(1, args.epochs + 1):
        # Transition from phase 1 (heads only) → phase 2 (heads + tail blocks)
        if freeze_epochs > 0 and epoch == freeze_epochs + 1 and not phase2_started:
            phase2_started = True
            tail_params = _backbone_tail_params(model, args.unfreeze_blocks)
            for p in tail_params:
                p.requires_grad = True
            optimizer.add_param_group({"params": tail_params, "lr": args.lr / 10})
            print(f"  [4.1] Unfroze last {args.unfreeze_blocks} backbone block(s) at LR={args.lr / 10:.2e}")

        epoch_start = time.time()

        # --- train ---
        model.train()
        total_loss = 0.0
        for imgs, type_labels, value_labels in train_loader:
            imgs = imgs.to(device)
            type_labels = type_labels.to(device)
            value_labels = value_labels.to(device)

            optimizer.zero_grad()
            type_out, value_outs = model(imgs)
            loss = criterion(type_out, type_labels) + _value_loss(criterion, value_outs, type_labels, value_labels)
            loss.backward()
            optimizer.step()
            total_loss += loss.item()

        scheduler.step()
        avg_loss = total_loss / len(train_loader)

        # --- validate ---
        model.eval()
        type_correct = total = 0
        value_correct = value_total = 0
        with torch.no_grad():
            for imgs, type_labels, value_labels in val_loader:
                imgs         = imgs.to(device)
                type_labels  = type_labels.to(device)
                value_labels = value_labels.to(device)
                type_out, value_outs = model(imgs)
                type_correct += (type_out.argmax(1) == type_labels).sum().item()
                vc, vt = _value_accuracy(value_outs, type_labels, value_labels)
                value_correct += vc
                value_total   += vt
                total += len(imgs)

        type_acc  = type_correct / total
        value_acc = value_correct / value_total if value_total > 0 else 0.0
        score     = type_acc + value_acc
        elapsed   = time.time() - epoch_start

        print(
            f"Epoch {epoch:3d}/{args.epochs} | "
            f"{elapsed:.1f}s | "
            f"loss={avg_loss:.3f} | "
            f"type={type_acc:.1%} | "
            f"value={value_acc:.1%} (dice only)"
        )

        if score > best_score:
            best_score = score
            best_type_acc  = type_acc
            best_value_acc = value_acc
            torch.save(model.state_dict(), args.output)
            print(f"  Saved {args.output} (type={type_acc:.1%}, value={value_acc:.1%})")

        if freeze_epochs > 0 and epoch <= freeze_epochs:
            phase1_elapsed += elapsed
        else:
            phase2_elapsed += elapsed

    main_elapsed = time.time() - train_start
    print(f"\nDone. Best model: {args.output}")

    # ------------------------------------------------------------------
    # Optional phase 3: fine-tune on real images only (sim-to-real adapt)
    # ------------------------------------------------------------------
    ft_elapsed = 0.0
    if args.finetune_real and train_ds.real_count > 0:
        print("\n--- Phase 3: fine-tuning on real images only ---")

        # Build a real-only train dataset with the same heavy augmentation.
        real_train_ds = DiceDataset.__new__(DiceDataset)
        real_train_ds.root = train_ds.root
        import dataset as _ds_mod
        real_train_ds.transform = (
            _ds_mod._make_heavy_train_transform() if args.augment_heavy
            else _ds_mod._TRAIN_TRANSFORM
        )
        real_train_ds.records = [r for r in train_ds.records if r.get("source") == "real"]
        print(f"  Real train set: {len(real_train_ds)} images")

        real_loader = DataLoader(
            real_train_ds, batch_size=min(args.batch_size, len(real_train_ds)),
            shuffle=True, num_workers=num_workers, pin_memory=True,
        )

        # Load the best checkpoint from phase 1/2 and freeze the backbone.
        model.load_state_dict(torch.load(args.output, map_location=device))
        for p in model.features.parameters():
            p.requires_grad = False
        ft_optimizer = torch.optim.Adam(_head_params(model), lr=args.finetune_lr)
        ft_scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
            ft_optimizer, T_max=args.finetune_epochs
        )

        best_ft_score = 0.0
        ft_output = args.output.replace(".pth", "_finetune.pth")
        ft_start = time.time()

        for ft_epoch in range(1, args.finetune_epochs + 1):
            model.train()
            total_loss = 0.0
            for imgs, type_labels, value_labels in real_loader:
                imgs         = imgs.to(device)
                type_labels  = type_labels.to(device)
                value_labels = value_labels.to(device)
                ft_optimizer.zero_grad()
                type_out, value_outs = model(imgs)
                loss = criterion(type_out, type_labels) + _value_loss(
                    criterion, value_outs, type_labels, value_labels
                )
                loss.backward()
                ft_optimizer.step()
                total_loss += loss.item()

            ft_scheduler.step()

            model.eval()
            type_correct = total = 0
            value_correct = value_total = 0
            with torch.no_grad():
                for imgs, type_labels, value_labels in val_loader:
                    imgs         = imgs.to(device)
                    type_labels  = type_labels.to(device)
                    value_labels = value_labels.to(device)
                    type_out, value_outs = model(imgs)
                    type_correct += (type_out.argmax(1) == type_labels).sum().item()
                    vc, vt = _value_accuracy(value_outs, type_labels, value_labels)
                    value_correct += vc
                    value_total   += vt
                    total += len(imgs)

            type_acc  = type_correct / total
            value_acc = value_correct / value_total if value_total > 0 else 0.0
            score     = type_acc + value_acc
            avg_loss  = total_loss / len(real_loader)

            print(
                f"  FT Epoch {ft_epoch:3d}/{args.finetune_epochs} | "
                f"loss={avg_loss:.3f} | "
                f"type={type_acc:.1%} | "
                f"value={value_acc:.1%}"
            )
            if score > best_ft_score:
                best_ft_score = score
                torch.save(model.state_dict(), ft_output)
                print(f"    Saved {ft_output} (type={type_acc:.1%}, value={value_acc:.1%})")

        ft_elapsed = time.time() - ft_start
        print(f"\nFine-tune done. Best model: {ft_output}")

    # ------------------------------------------------------------------
    # Timing summary
    # ------------------------------------------------------------------
    total_elapsed = main_elapsed + ft_elapsed
    print("\n" + "─" * 52)
    print("  Training summary")
    print("─" * 52)
    if freeze_epochs > 0:
        print(f"  Phase 1  heads only          ({freeze_epochs} epochs):  {_fmt(phase1_elapsed)}")
        phase2_epochs = args.epochs - freeze_epochs
        print(f"  Phase 2  + backbone tail     ({phase2_epochs} epochs):  {_fmt(phase2_elapsed)}")
    else:
        print(f"  Main training               ({args.epochs} epochs):  {_fmt(main_elapsed)}")
    if ft_elapsed > 0:
        print(f"  Phase 3  real fine-tune  ({args.finetune_epochs} epochs):  {_fmt(ft_elapsed)}")
    print(f"  Total                                    {_fmt(total_elapsed)}")
    print("─" * 52)
    print(f"  Best checkpoint: {args.output}")
    print(f"    type={best_type_acc:.1%}  value={best_value_acc:.1%}")
    print("─" * 52)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train DiceNet")
    parser.add_argument("--labels", required=True, help="Path to labels.jsonl")
    parser.add_argument("--dataset-root", required=True, help="Directory containing images/")
    parser.add_argument("--output", default="dice_model.pth", help="Output model path")
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--allow-cpu", action="store_true", help="Allow training on CPU (slow)")
    parser.add_argument(
        "--augment-heavy", action="store_true",
        help="Enable heavy augmentation (1.1): blur, noise, JPEG artifacts, perspective warp, erasing",
    )
    parser.add_argument(
        "--freeze-backbone", action="store_true",
        help=(
            "4.1: Freeze MobileNetV2 backbone for --freeze-epochs, then unfreeze the last "
            "--unfreeze-blocks blocks at LR/10 for the rest of training."
        ),
    )
    parser.add_argument(
        "--freeze-epochs", type=int, default=5,
        help="Number of head-only epochs before unfreezing backbone blocks (default: 5). "
             "Only used with --freeze-backbone.",
    )
    parser.add_argument(
        "--unfreeze-blocks", type=int, default=3,
        help="Number of trailing backbone blocks to unfreeze in phase 2 (default: 3). "
             "Only used with --freeze-backbone.",
    )

    # --- Sim-to-real options ---
    parser.add_argument(
        "--real-labels", action="append", metavar="ROOT:PATH",
        help=(
            "Add a real-image label file.  Format: ROOT:PATH where ROOT is the "
            "dataset root directory and PATH is the labels.jsonl for real images.  "
            "May be repeated for multiple real datasets.  "
            "Real images are automatically tagged source=real and upsampled by "
            "--real-weight during training.  If a 'test' split exists in the real "
            "labels, it becomes the validation set so accuracy reflects real-image "
            "performance.  Example: --real-labels ../real-images:real_labels.jsonl"
        ),
    )
    parser.add_argument(
        "--real-weight", type=float, default=10.0,
        help=(
            "Upsample weight for real images in WeightedRandomSampler (default: 10). "
            "A value of 10 means each real image is sampled ~10× more often than each "
            "synthetic image per epoch.  Set to 1 to disable upsampling."
        ),
    )
    parser.add_argument(
        "--finetune-real", action="store_true",
        help=(
            "After main training, run a fine-tune phase on real images only with a "
            "frozen backbone.  Saves a separate *_finetune.pth checkpoint.  "
            "Requires --real-labels to be set."
        ),
    )
    parser.add_argument(
        "--finetune-epochs", type=int, default=20,
        help="Number of fine-tune epochs (default: 20).  Only used with --finetune-real.",
    )
    parser.add_argument(
        "--finetune-lr", type=float, default=1e-4,
        help="Learning rate for real fine-tune phase (default: 1e-4).  "
             "Should be much lower than --lr to avoid forgetting synthetic knowledge.",
    )
    parser.add_argument(
        "--test-rotations", type=int, default=0, metavar="N",
        help=(
            "Expand the real validation set with N evenly-spaced rotations per image "
            "(e.g. 4 → 0°/90°/180°/270°, 8 → every 45°).  Images are rotated in "
            "memory only — no files are written.  Default: 0 (disabled)."
        ),
    )

    args = parser.parse_args()
    train(args)
