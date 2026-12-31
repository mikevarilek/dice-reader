---
name: train-captures
description: After process-captures, render newly matched dice, fine-tune an offline Dice Reader candidate on approved real and synthetic data, and report paired accuracy and changes in test difficulty. Use for training requests or comparing saved trials.
---

Work from the repository root with the [developer tools](../../DEVELOPMENT.md). Keep trials local. For report-only requests skip rendering and training. Never replace the installed reader, promote a candidate, edit a split or approve labels as part of this workflow.

## Choose the data before training

1. Run `python -B dice-reader/learning/capture_loop.py refresh`. Read `local-data/review/intake.json`, especially `blocked`, `trial`, `training_jobs`, `backgrounds` and `candidates`. Follow [trial eligibility](../../docs/guides/capture-trials.md#decide-which-dice-to-set-aside). Stop for disputed duplicate photos or missing approvals and name what is missing. If there is no safe comparison, preserve the pool and explain which separate session or set is needed. Never move a comparison into training.
2. Compare the previous trial's `assisted.json`, `trial.json` and proof hashes with today's intake. Choose the previous comparable report before looking at scores. Use every current eligible approved roll. These trials restart from the installed weights, so include earlier still-eligible matched batches too. Reuse only batches with unchanged settings, sources, audit and proof. Record what was added, removed or corrected.
3. For each new physical die on the training side, find its exact profile by SHA-256 from a **Reviewed close** proof. Look in `local-data/profiles/` and the recorded handoff. Check all profile and proof source jobs against `training_jobs`. For missing or inaccurate matches with enough views follow [match-dice](../match-dice/SKILL.md), including independent visual review. Keep new profiles under `local-data/profiles/`. Never relabel a proof as training. Report unavailable matches and the reason. If no new dice qualify, clearly describe the reduced scope before using the existing synthetic corpus.
4. Review current training-side background notes. The detector consumes approved whole frames, including empty trays and marked lookalikes. Choose varied supported rigs for the new renders. Record novel patterns needing a new procedural rig separately. Never claim an existing wood rig reproduces an unseen illustration. Check that evaluation artwork and physical sets have stayed out of design and training.

## Make training images

Use a fresh batch and seed for each new finish. Set the variables below to the selected profile, physical side count, distinct seed, fresh batch path under `render-review/datasets/` and one or more comma-separated [supported rigs](../../blender-dice/renderer/render_polyhedra.py). Start with two different rigs when available. Keep the profile on the verified die type. Run one command at a time and stop that batch on failure.

~~~powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.0/blender.exe'
$base = '--background','--factory-startup','--python-exit-code','1','--python'
& $blender @base blender-dice/renderer/render_polyhedra.py -- --photo-style $profile --sides $sides --out $batch --rigs $rigs --poses 3 --trays 12 --samples 18 --split train --seed $seed
& $blender @base blender-dice/validation/audit_meshes.py -- --batch $batch --output "$batch/audit"
python -B blender-dice/validation/audit_pixels.py $batch "$batch/audit" --rays --output "$batch/pixels.json"
python -B blender-dice/galleries/build_batch_gallery.py $batch
~~~

Wait for `settings.json`. Check [mesh and pixel results](../../docs/guides/mesh-audit.md), contact sheets, actual crop sizes, masks and labels across faces, small marks, empty trays and difficult views. Inspect uncertain prints. Regenerate invalid batches under fresh names. Keep source IDs, commands, seeds, hardware, render counts and limitations in the local trial notes.

## Train and replay

Read [matched trials](../../docs/guides/capture-trials.md#train-with-matched-dice-and-whole-trays). Check the local checkpoint and dataset prerequisites. Pick a fresh lowercase trial name and a fixed update budget before running. For each validated profile and batch append one pair of arguments to an initially empty PowerShell array.

~~~powershell
$inputs = @()
$inputs += @('--matched', $profile, $batch)
python -B dice-reader/learning/capture_trial.py $name --steps 100 --locator-steps 100 @inputs
~~~

Omit the addition to the array when no batch qualifies. Verify the actual inputs in `dice-reader/out/checkpoints/trials/<name>/trial.json` and `detector/training.jsonl`. Check model hashes, changed models, parity logs and training counts. Compare the inventory with `trial_draws` for actual detector sampling and the `Synthetic updates` line in each reader log for batch coverage. State any omissions. Preserve failures. Do not tune on final test results.

## Explain what changed

The trial replays development rolls automatically. Use the [reserved procedure](../../docs/guides/capture-trials.md#score-a-frozen-candidate) only for an explicitly requested final evaluation after freezing the candidate. Keep the two histories separate. Set `$report` and `$previousReport` to the respective `report.json` files. Run once per fresh report, omitting `--previous` on a first run. Reuse an existing `changes.html` for repeat requests.

~~~powershell
python -B dice-reader/evaluation/trial_changes.py $report --previous $previousReport
~~~

Read `changes.html`, `index.html` and the underlying `report.json`. Write a short interpretation beside them in `findings.md`. Lead with the paired exact-roll change, wrong totals, withheld results, misses, extras, false empty totals and latency with denominators. Give type and value breakdowns, changed roll IDs and links to evidence. Check for tradeoffs even when the headline improves.

Separate the fixed reader's change on the expanded set from the new reader's change on identical frames. Compare unchanged, added, relabeled and removed examples. If the old reader also scores worse on additions, quantify that gap and check sizes, type mix, number of dice, empty references, labels and representative failure frames. Support a difficulty hypothesis with actual subgroup counts and counterexamples. Do not infer a cause from a falling average, equate a changed split with added cases, or dismiss a paired regression. State uncertainty when overlap, sample size or protocol is inadequate. Report untouched reserved rolls separately from reused regression cases. Link the report, notes and candidate and identify the next useful captures.
