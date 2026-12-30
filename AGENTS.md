# Working on the offline dice reader

This workspace contains the Windows reader, Blender renderer, camera photo tools and render reviews. Read [README.md](README.md), [the investigation](dice-reader/INVESTIGATION.md) and the relevant project's STATUS.md first. Older design notes describe proposals. Check the source and available artifacts before repeating their claims.

## Repository layout

Use [the checkout guide](DEVELOPMENT.md) and run `python tools/check_workspace.py --git` before staging. Keep generated media out of source folders. Leave the published release manifest and byte-sensitive inputs intact when reorganizing tools. Check a fresh export with the recorded ZIP when changing packaging or Git attributes. Never use a blanket clean of ignored paths in this workspace. Some contain the only copies of local data.

Blender scripts belong in `blender-dice/renderer/`, independent checks in `validation/` and viewer builders in `galleries/`. Write training batches to `render-review/datasets/` and development, test and demo batches to `render-review/`. Under `dice-reader/`, put C# regressions in `checks/`, training scripts in `learning/`, replay and comparison tools in `evaluation/` and Windows packaging in `release/`. Put packed arrays in `out/cache/`, learned weights in `out/checkpoints/`, reports in `out/evaluations/` and shipping ZIPs in `out/releases/`. The build stages models directly under `out/`. Use `.local/retired/` for superseded reader experiments and release records with a recovery inventory. Keep the previous project in its separate repository.

Use the production plan in `learning/run_training.py` for shipping weights. Pass `--workflow evaluation` for the photo controls and held-out folds or `--workflow experiments` for superseded guard runs. Keep fold predictions beside their checkpoints. Published commands inside old logs retain their original paths.

Run temporary profile, save and recovery checks inside `RunIsolated`. Preserve report images outside the scratch directory. The Studio ZIP, application sources and original catalog remain frozen. Review checker changes separately against `checks/runner.sha256` and verify the package after rebuilding the checks.

## Product and workflow

- Build and test small working experiments autonomously. Share evidence and open questions after the experiment. Keep dependencies minimal.
- Target a local CPU, a consumer camera and simple offline startup. Keep inference, frames and corrections on the device. No remote inference, LLM, telemetry or runtime asset downloads. Separate developer training dependencies from the user package.
- Work in the existing sibling folders. Use Python for analysis and Blender tools. Keep reusable vision logic independent of camera and display code.
- Preserve raw photos, labels, projects and weights. Prefer dry runs and separate output paths. Avoid committing secrets, bulky generated assets or local environments. Confirm that a checkpoint or dataset exists before prescribing a command that requires it.
- Keep each project's README and STATUS current when its workflow or evidence changes. Keep this file focused on repeatable working practices. Record negative results and the exact command, corpus, split, hardware and limitations with any benchmark.

## Mixed dice workflow

- [Polyhedral capture](blender-dice/renderer/render_polyhedra.py) and the [Blender panel](blender-dice/renderer/dice_panel.py) share [geometry](blender-dice/renderer/polyhedra.py). Use a factory-startup scene, a new output directory and a nonzero Python exit code for batch jobs. Wait for settings.json before packing data.
- Check all 60 results with [the pure geometry tests](blender-dice/validation/test_polyhedra.py) and the [finished mesh and pixel audit](render-review/POLY_AUDIT.md). A normal or a projected polygon alone cannot tell whether the paint is visible past a bevel. Run the Blender panel probe when touching the authoring workflow.
- The mixed reader predicts type and mark location, refines that location and compares several readings of the print. Check the d4 apex, size-dependent branch, 6/9 rules and disagreement handling in [FaceReader.cs](dice-reader/desktop/FaceReader.cs). Keep the center sampling, angular transforms, contrast channels, token indices and d10 zero mapping aligned between [training](dice-reader/learning/poly_data.py) and [inference](dice-reader/desktop/PolyReader.cs). Recheck exported logits against the matching .check files.
- Use [Studio capture](blender-dice/STUDIO_CAPTURE.md), [training](dice-reader/learning/STUDIO_TRAINING.md), [evaluation protocol](dice-reader/checks/STUDIO_PLAN.md) and [current results](dice-reader/STUDIO.md). The older run_baseline_pipeline.py covers earlier inputs only. Distinguish full rolls with an empty tray and supplied count from single-die photos with a supplied box. Keep synthetic sensor replays paired with their source rolls. Record shape, location and reading failures separately.
- For the 240 development photos, use reviewed_appearance in [the reviewed inventory](dice-reader/checks/d6_boxes.csv). The original group labels overlap across old comparison folds. Report results from group-excluded models only. Treat synthetic styles inspired by those images as development work. A fresh physical set and session are still needed for independent validation.
- Preserve all raw capture files. The saved prediction is a hypothesis. Only use manually reviewed labels from annotation.json for supervised work and keep repeated views of one roll together. Empty trays, missed dice and unreadable results are different cases.

## Desktop reader checks

The current reader lives in dice-reader/desktop. Use the [Studio instructions](dice-reader/STUDIO.md) to build and run out/Check.exe test. The [older d6-only experiments](dice-reader/RESULTS.md) use a separate set of checkpoints and splits. Keep all twelve models, samples, RollLab, QUICKSTART.txt and executable together. Eleven models serve mixed mode. marks.onnx serves the separate cube reader. Run release/verify_release.py to verify the frozen package or use its --pack option for a new archive. Never include captures or calibration files. Test the packaged demo after extraction. Check a changed expected count, motion, stale input, an incorrect first read and an explicit reroll before trusting changes to burst handling.

Evaluate real crops with their held-out group models. The bundled marks.onnx, shape.onnx and token.onnx used all 240 development photos. Never use them to claim held-out accuracy on those images. Report the supplied count and known die type, raw predictions, coverage, errors among accepted reads and independent whole-roll results. Keep personal calibration distinct from automatic type detection. Treat saved predictions as unverified until someone labels the roll.

Keep provisional readings out of the live overlay. Vote on complete layouts and bound the number of observations. Verify the default locked snapshot stops camera polling until explicitly released. Test automatic mode with spatially clustered glare, brief camera shifts and independent noise. Verify real motion, stale input and manual retries invalidate automatic tracking. Use the desktop stability checks and keep single-frame accuracy separate from temporal behavior.

Preserve original sensor pixels for inference and saving. An explicit tray selection changes the origin and bounds for motion, empty reference, overlay and annotations. Keep sensor_wh and tray_xywh in capture metadata. Clear the area and reference on camera changes. Verify delivered dimensions, handle refused formats, and clear the tray calibration after changes. The camera dialog tests use simulated controls. They do not establish capabilities of a physical device.

Run both dice-reader/evaluation/audit_splits.py and the [Studio split audit](dice-reader/learning/prepare_datasets.py) with --legacy and --packed against the prepared inventory before drawing conclusions about leakage. The production path is PolyReader.ConfigureProduction. Evaluate with --installed in evaluation/evaluate_checkpoint.py and the same model files. For a release, replay the actual extracted ZIP through evaluation/replay_releases.py. In PowerShell quote preset names starting with @ to avoid splatting. Keep the [release hashes](dice-reader/checks/release.sha256), challenge results, matched per-die errors, extras, false empty totals and complete-roll scores together. The published test seeds are now regression inputs. Reserve new data for future accuracy claims. Use [the physical capture protocol](dice-reader/checks/CAPTURES.md), including withheld and empty trials. Separate automatic input, supplied boxes and suggested annotation boxes.

Keep [Roll Lab](dice-reader/checks/ROLL_LAB.md) and every derivative of its 240 sprites out of training and independent evaluation. A successful sprite replay proves that the interface, compositor and reader work on those assets. Use newly rendered scenes for accuracy claims. Treat alternate resolutions, angles, sensor variations and repeated views as paired. A stable lock can still be wrong. Inspect 1/7 confusions, small d4 marks, false objects and failures as well as exact reads.

When replacing a preview, preserve the previous archive and its evidence. Stage the selected weights, rebuild, verify fresh hashes, then score the reserved inputs. Keep old runs readable. Publish the source and decision records alongside every comparison. The Studio blind, clean, dozen, angle and camera cases are now public within this workspace and belong to the regression suite.

For [user-specified Blender combinations](blender-dice/CUSTOM_ROLLS.md), distinguish the demo split from training and testing. Verify actual world poses and labels across camera sizes. Scatter uses pixel margins, so reusing the seed alone failed to hold layouts fixed. Use the common placement projection for each aspect ratio. Compare visible mark masks with geometry and known-position appearance. Keep failures on marbling and overlapping glyphs in the record. The optional --read launcher waits for the completed settings.json before handling a stalled background shutdown.

## Checks from the workspace root

```powershell
python dice-image-set/build_labels.py --dry-run
python dice-reader/evaluation/probe_d6_centers.py
```

The first command inventories files recognized by the label builder. The second uses NumPy and Pillow on a fixed 240-photo snapshot named in dice-reader/d6_centers.csv. It is a diagnostic for printed d6 numerals. Treat these images as development data now. Do not use this score as release accuracy.

## Data and evaluation

- Save full camera frames before overlays, including empty trays and failures. Use stable set, die, session, camera and roll IDs. Label die boxes, type, readable result region, visible mark, interpreted value and unreadable cases. Keep adjacent frames, crops and augmentations of a roll together.
- Partition before augmentation. Hold out physical sets and sessions for generalization tests. Keep a separate known-set calibration test. Never tune thresholds or pick a checkpoint on the final test rolls.
- Document d4 reading convention, d10 zero mapping, percentile scope, 6/9 orientation cues and numbered versus pip d6s. Mark impossible reads as unknown. Use in-plane rotations and realistic capture variations. Avoid mirror flips of printed text.
- Compare the same preprocessing and crop policy in training, replay and deployment. Inspect examples at actual camera resolution. Test predicted boxes and hand-labeled boxes separately.
- Report detection, type, value given correct type, joint type and value using predicted type, missed and extra dice, exact rolls, wrong accepted results, abstentions and latency. Include denominators. Keep synthetic, real and hand-assisted scores separate.
- Recheck the live state machine with wrong first readings, background, movement, rerolls at the same location and stale frames. Every new roll must discard old predictions.
- Validate on CPU with networking disabled and no development environment before calling any package offline-ready. Do not assume a nominal polling interval measures throughput.

## Local hazards

The label builder rewrites its output without `--dry-run`. Use scratch scenes and explicit output directories. See the project READMEs for details.

**Numbered d6 training batches.** Use [Blender capture](render-review/CYCLES.md) in background factory mode with a fresh output folder. Run [the validator](blender-dice/validation/validate_d6.py) and [the gallery builder](blender-dice/galleries/build_d6_gallery.py) against the batch and inspect overlays. The mask stores per-die IDs for projected top paint before blur and glare. Keep synthetic batches out of real evaluation. Do not infer real tray accuracy from the transfer probe on pre-cropped dice. Compare real-only and mixed training with identical real folds, and match example counts when comparing renderers.

Use [shared surface maps](assets/surfaces/README.md) for scanned trays. Both renderers resolve the paths with `render_d6.surface_map`. Run `python tools/check_workspace.py --git --surfaces` after a texture change. Keep the PNGs local and version the checksums.
