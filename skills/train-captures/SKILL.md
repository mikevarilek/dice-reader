---
name: train-captures
description: After process-captures, render newly matched dice, fine-tune an offline Dice Reader candidate on approved real and synthetic data, and report paired accuracy and changes in test difficulty. Use for training requests or comparing saved trials.
---

Work from the repository root with the [developer tools](../../DEVELOPMENT.md). Keep trials local. For report-only requests skip rendering and training. For a final-only evaluation go directly to the reserved procedure. Verify the trial-time split, installed baseline and predeclared count. Use `--declare` only before collection and never infer the expected count from existing photos. Never change them to make scoring succeed. Never replace the installed reader, promote a candidate, hand-edit assignments or approve labels as part of this workflow.

## Choose the data before training

1. Run `python -B dice-reader/learning/capture_loop.py process`. Read `local-data/review/intake.json`, especially `blocked`, `trial`, `training_jobs`, `validation_jobs`, `backgrounds` and `candidates`. Use accepted rolls only. Report pending exceptions separately. If either side is empty, more distinct accepted rolls are needed. A single session is fine. Never require IDs, separate sets, manual verification of accepted validation rolls or a final test for routine training.
2. Use the automatic [roll assignments](../../docs/guides/capture-trials.md#decide-which-dice-to-set-aside). The trial seals validation labels before training. Keep all views and derivatives of one roll together. Compare the previous report, manifest, checkpoints, approvals and proofs before looking at scores. Use `--previous` only with a valid native development report. These trials restart from installed weights. Include all eligible prior matched batches with unchanged settings, sources and proofs. Report additions, withdrawals and corrections.
3. For each new physical die on the training side, find its exact profile by SHA-256 from a **Reviewed close** proof. Look in `local-data/profiles/` and the recorded handoff. Check all profile and proof source jobs against `training_jobs`. For missing or inaccurate matches with enough views follow [match-dice](../match-dice/SKILL.md), including independent visual review. Keep new profiles under `local-data/profiles/`. Never relabel a proof as training. Report unavailable matches and the reason. If no new dice qualify, clearly describe the reduced scope before using the existing synthetic corpus.
4. Review current training-side background notes. The detector consumes approved whole frames, including empty trays and marked lookalikes. Choose varied supported rigs for the new renders. Follow the procedural recipe below for a new surface. Record unsupported patterns separately. Never claim an existing wood rig reproduces an unseen illustration. Check that validation photographs and their derivatives stay out of training. Physical sets and backgrounds can repeat across rolls.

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

## Render an observed background

Use a reviewed training observation with status new or covered. Create a JSON recipe at `$recipe` in local-data/profiles. Copy the job, revision, surface and optional artwork ID exactly. Set `note_sha256` to the lowercase SHA-256 of the note file. Choose a supported `design` from grain, desk, map, mousepad, worn, border and gingham. Supply `palette` as two six-digit RGB strings without #, dark then light. Set `scale` between 0.25 and 4 for grain frequency, or 1 for other designs. Use a fresh seed and training folder.

~~~powershell
& $blender @base blender-dice/renderer/render_locator_scenes.py -- --out $surfaceBatch --surface-profile $recipe --split train --seed $seed --trays 12
python -B dice-reader/learning/review_surface.py $surfaceBatch
~~~

Inspect surface.jpg and the full PNGs. Check the two empty controls, mixed rolls, printed patterns, desk objects, lighting and every box. Reject inaccurate variants. Only after inspection, run the same review command with `--reviewer $runID --notes $observations`. Never use a reserved design. Record which details still need work.

## Train and replay

Read [matched trials](../../docs/guides/capture-trials.md#train-with-matched-dice-and-whole-trays). Check the local checkpoint and dataset prerequisites. Pick a fresh lowercase trial name and an epoch limit and patience before running. For each validated profile and batch append one pair of arguments to an initially empty PowerShell array.

~~~powershell
$inputs = @()
$inputs += @('--matched', $profile, $batch)
$inputs += @('--background', $surfaceBatch)
$inputs += @('--previous', $previousReport)
python -B dice-reader/learning/capture_trial.py $name --epochs 5 --patience 2 @inputs
~~~

Omit each unavailable input, including the previous report on a first trial. Verify the actual inputs in `dice-reader/out/checkpoints/trials/<name>/trial.json` and `dice-reader/out/cache/trials/<name>/training.jsonl`. Check model hashes, changed models, parity logs and training counts. Read each model's per-example normal and shifted counts in `epochs/<number>/*.jsonl`. Check every eligible example has a normal draw. Check `excluded_patches`, the stopping epoch and detector-only, readers-only and no-reference results. State any omissions. Preserve failures. Do not tune on final test results.

## Explain what changed

The trial replays development rolls automatically. Use the [reserved procedure](../../docs/guides/capture-trials.md#score-a-frozen-candidate) only for an explicitly requested final evaluation after freezing the candidate. Keep the two histories separate. Set `$report` and `$previousReport` to the respective `report.json` files. Development trials already write changes.html. For a final or archived report without it, run once, omitting `--previous` on a first run. Reuse an existing `changes.html` for repeat requests.

~~~powershell
python -B dice-reader/evaluation/trial_changes.py $report --previous $previousReport
~~~

If a previous trial is available, check `paired.html` and `previous/report.json` for the prior candidate on today's photos. Read `changes.html`, `index.html` and the underlying `report.json`. Write a short interpretation beside them in `findings.md`. Lead with the paired exact-roll change, wrong totals, withheld results, misses, extras, false empty totals and latency with denominators. Give type and value breakdowns, changed roll IDs and links to evidence. Check for tradeoffs even when the headline improves.

Separate the fixed reader's change on the expanded set from the new reader's change on identical frames. Compare unchanged, added, relabeled and removed examples. If the old reader also scores worse on additions, quantify that gap and check sizes, type mix, number of dice, empty references, labels and representative failure frames. Support a difficulty hypothesis with actual subgroup counts and counterexamples. Do not infer a cause from a falling average, equate a changed split with added cases, or dismiss a paired regression. State uncertainty when overlap, sample size or protocol is inadequate. Report untouched reserved rolls separately from reused regression cases. Link the report, notes and candidate and identify the next useful captures.

## Refresh the synthetic library

After finishing new synthetic batches, run `python -B blender-dice/galleries/build_library.py` from the repository root. Link [the offline library](../../render-review/library.html) in the handoff and name the new finishes or backgrounds. Only synthetic renders belong in this page.
