# Working on the offline dice reader

Read [README](README.md), the [d6 investigation](dice-reader/INVESTIGATION.md) and the relevant project's STATUS.md first. Follow the [writing guide](WRITING_GUIDE.md) for names, documentation, UI text and reports. Use the same terms in code and on screen. Explain constraints and decisions that the names alone cannot convey. Check current source and available artifacts before repeating older claims.

## Work safely

- Use the [checkout guide](DEVELOPMENT.md). Run `python tools/check_workspace.py --git` before staging. Add `--surfaces` after changing tray scans. Version the checksums and keep the PNGs local.
- Preserve photos, annotations, projects, weights and experiment evidence. Use new output folders. Never run a blanket clean of ignored files. Keep retired material and a recovery inventory in `.local/retired/`. Some ignored files are the only copies.
- Keep inference, frames, profiles and corrections on the device. Target consumer CPUs and cameras. Keep developer dependencies out of the package. No runtime downloads, remote inference, LLMs or telemetry.
- Build small experiments autonomously. Update the affected README and STATUS when behavior or evidence changes. Put procedures in [docs/guides](docs/guides/) and results in [docs/reports](docs/reports/). Include negative results, exact commands, hardware, corpus, split and limitations. Preserve paths inside historical logs.
- Remove Markdown and other documentation files when they no longer serve a purpose. Keep any still-needed instructions in the relevant existing guide, remove stale links and check the remaining links in the same change.

## Where changes belong

Use the [code map](DEVELOPMENT.md#find-the-code-for-a-change) to find the module that owns a behavior.

| Change | Location |
|---|---|
| Private originals, decisions and die references | `local-data/incoming/`, `processing/`, `needs-review/`, `dataset/`, `excluded/`, `review/` and `dice/` under the same ignored root. |
| Capture interface and tests | `dice-reader/capture/` and `dice-reader/checks/capture/` |
| Model training, replay and packaging | `dice-reader/learning/`, `dice-reader/evaluation/` and `dice-reader/release/` |
| Packed arrays, weights, reports and ZIPs | `dice-reader/out/` under `cache/`, `checkpoints/`, `evaluations/` and `releases/`. Studio stages model pairs directly under `out/`. |
| Blender scripts, independent checks and viewers | `blender-dice/renderer/`, `blender-dice/validation/` and `blender-dice/galleries/` |
| Training batches and other renders | `render-review/datasets/` for training and `render-review/` for reviews, demos and testing |

Keep reusable vision separate from devices and display code. Use Python for analysis and Blender tools. To recreate a physical die in Blender, follow the [match-dice skill](skills/match-dice/SKILL.md). Use the existing geometry and inspect the reference and rendered marks.

## Desktop changes

The original Studio ZIP, `desktop/` sources, build script and [catalog](dice-reader/checks/release.sha256) are frozen. Build Capture with [build_capture.py](dice-reader/release/build_capture.py). Use `RunIsolated` for temporary profile, save and recovery checks. Save report images outside scratch. Check source hashes against [runner.sha256](dice-reader/checks/runner.sha256) for the Studio checker. Follow [Studio](dice-reader/STUDIO.md) to run `out/Check.exe test` with local fixtures.

- Keep provisional reads off the overlay. Vote on whole layouts and bound observations. Test incorrect first reads, count changes, movement, stale input, explicit rerolls at the same location and retries. Verify a locked snapshot stops polling. In automatic mode test clustered glare, brief shifts and independent noise. A stable lock can be wrong.
- Keep original sensor pixels. Tray selection changes the coordinate system for motion, empty reference, overlay, saved frames and annotations. Preserve `sensor_wh` and `tray_xywh`. Check delivered sizes, refused formats and clearing of area and reference on camera changes. Simulated controls cannot establish hardware support.
- Keep the models, samples, QUICKSTART.txt and executable together. Only frozen Studio includes RollLab. Capture requires all 13 models including the pinned locator.onnx. Keep that build input beside the Studio ZIP under `dice-reader/out/releases/`. The frozen Studio package has 12 models, eleven for mixed mode and marks.onnx for cubes. Never include captures or profiles. Verify the frozen package with `python dice-reader/release/verify_release.py`. Use a fresh export and recorded ZIP after packaging or Git attribute changes. Check extracted startup. Test on a clean offline CPU machine before claiming offline readiness.

## Rendering and labels

Use Blender factory startup, a fresh output folder and a nonzero Python exit code. Wait for settings.json. Follow [dataset capture](docs/guides/render-training-data.md) and [mesh and pixel checks](docs/guides/mesh-audit.md). Test all 60 results with [geometry tests](blender-dice/validation/test_polyhedra.py). Verify actual visible paint past bevels. Run the panel probe after authoring changes.

Check the d4 apex group, d10 printed zero scoring ten, 6/9 cues and numbered d6s. Pips, percentile dice and unreadable marks need separate handling. For [custom rolls](blender-dice/CUSTOM_ROLLS.md) keep demos separate. Compare actual world poses across resolutions using a common placement projection per aspect ratio. A shared seed alone changes pixel margins. Inspect marbling, small marks and overlapping glyphs.

For the [numbered d6 workflow](docs/guides/render-numbered-d6.md) run the validator and inspect gallery overlays. The mask stores projected top paint IDs before glare and blur. Use `python dice-image-set/build_labels.py --dry-run` to inventory photos. Omitting the flag rewrites the output. `python dice-reader/evaluation/probe_d6_centers.py` measures the old printed-numeral diagnostic only.

## Reviewing new camera captures

For requests to train after capture review, follow [train-captures](skills/train-captures/SKILL.md). Check current training membership for every matched finish and background. Report paired changes separately from changes in the evaluation set. Keep reserved scoring separate from development.

When the user asks to process new dice captures, follow the [process-captures skill](skills/process-captures/SKILL.md). It coordinates independent reviews and finds possible Blender references. For agent review of new captures, follow [the review procedure](docs/guides/review-loop.md#agent-review). Use the queue and assigned visual tasks only. Preserve original labels. Keep agent responses separate from explicit user approvals. Never import an agent response as a human decision. Read the current die library index before matching a physical die. Only approved development references can supply training styles. Use [independent proof review](docs/guides/review-reproduction.md) to check the artwork and finish.

For [capture trials](docs/guides/capture-trials.md), run `capture_loop.py process` to route whole rolls. Use the persistent 85/15 training and validation assignments. A session, physical set, surface or artwork can occur on both sides. IDs help Blender matching only. Use only current training jobs for synthetic sources. Keep earlier protected inventories separate. Defer final testing until explicitly requested. Preserve original data and all decision history. Check every model’s coverage, proof receipts and ancestor approvals. Never promote a candidate without the user's explicit approval and a live camera test. Refresh the [offline library](render-review/library.html) with `python -B blender-dice/galleries/build_library.py` after adding completed synthetic batches.

## Training and evaluation

Follow [training](docs/guides/train-reader.md), [evaluation](docs/guides/evaluate-studio.md) and the [physical protocol](docs/guides/physical-rolls.md). Confirm inputs exist first. From `dice-reader/` use `learning/run_training.py` for Studio weights, `--workflow locator` for Capture detection, `--workflow evaluation` for photo controls and folds, and `--workflow experiments` for older guard runs. Keep fold predictions with checkpoints. `run_baseline_pipeline.py` covers earlier inputs.

- Use the current accepted review record for each training roll. Mark automatic decisions separately from human approvals. Preserve camera originals, including missed rolls and empty trays. Group all exposures, crops and simulated sensor replays by roll before augmentation. Avoid mirrored text. Exclude validation photos and [Roll Lab sprites](docs/guides/roll-lab.md), including derivatives, from training.
- Use `reviewed_appearance` in [d6_boxes.csv](dice-reader/checks/d6_boxes.csv) and group-excluded models for the 240 development photos. The deployment marks, shape and token models saw all 240. The old groups overlap. Match real folds and example counts in comparisons. Photo-derived styles are development inputs. Published Studio tests are regression cases. Reserve fresh physical sets and sessions for independent tests.
- Check [FaceReader](dice-reader/desktop/FaceReader.cs) for size routing, apex, orientation and disagreement. Match sampling, rotation, contrast, indices and zero conversion between [training](dice-reader/learning/poly_data.py) and [inference](dice-reader/desktop/PolyReader.cs). Recheck logits against the corresponding .check files.
- Run `evaluation/audit_splits.py` and the [prepared split audit](dice-reader/learning/prepare_datasets.py) with `--legacy` and `--packed` against the prepared inventory before leakage claims. Test PolyReader.ConfigureProduction with `evaluation/evaluate_checkpoint.py --installed` and the same models. Replay extracted ZIPs via `evaluation/replay_releases.py`. Quote PowerShell presets beginning with @.
- Keep earlier ZIPs, hashes, decisions and challenge evidence. Stage the chosen weights, rebuild and verify before scoring reserved inputs. Separate synthetic and real results, supplied count and empty tray, hand boxes, suggestions, known type and calibration. Report denominators for detection, type, location, conditional and joint value, exact rolls, accepted errors, abstentions, misses, extras, false empty totals and measured latency. Inspect 1/7 errors and small d4 marks. Separate single frames from temporal tests.
