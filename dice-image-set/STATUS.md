# Dataset status · 2026-12-29

The active builder handles real photos only. The default 240 labels, their ordering and their splits matched the previous manifest byte for byte. Synthetic labels come from Blender.

The [capture tool](capture_photos.py) and [label builder](build_labels.py) are separate from [the retired simulator](legacy/). The dry run still finds 240 local photos. The [annotation validator](../dice-reader/evaluation/validate_d6_boxes.py) passed on that collection.

**Present.** The label builder dry run finds 240 real numbered d6 crops, 40 per value. Each value contributes 32 train and 8 test photos under the default split. There are no other recognized samples. The reader's [center annotations](../dice-reader/d6_centers.csv) cover these 240 files.

**Gaps.** Physical die and session identities are unknown. No full tray annotations, verified negatives or real d4, d8, d10, d12 or d20 photos are included. The builder does not ingest camera background captures.

**Next.** Preserve full frames and stable grouping metadata, include negative scenes, and make the final holdout independent of model selection. Verify d4 conventions and d10 zero mapping across acquisition sources.
