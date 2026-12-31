---
name: process-captures
description: Process new Dice Reader webcam rolls. Coordinate blind annotation, identify dice for match-dice, scout unfamiliar tray backgrounds for synthetic detection scenes and plan the next captures.
---

If assigned a single reviewer stage, follow only the [visual instructions](../../docs/guides/review-loop.md#visual-instructions-for-one-reviewer) for the assigned IDs and return after writing the requested response. Only the coordinator refreshes the queue or reads the report.

Work from the repository root. Read the [review procedure](../../docs/guides/review-loop.md) and the local AGENTS.md. Use the project's Python with NumPy and Pillow. Run `python -B dice-reader/learning/capture_loop.py refresh` at the start, between review stages and before reporting. This also rebuilds the intake report. Never import from a Windows profile unless explicitly requested. No capture, label, profile or model deletion belongs to this skill.

## Process the queue

1. Read `local-data/review/intake.json` and `queue.json`. Use only the current jobs. Old folders can outlive an approval or a reservation. If the pool is empty, report that and stop. If validation fails, identify the file. Preserve corrupt records and exclude them only when requested with `--skip-corrupt`.
2. For requested capture processing, dispatch independent visual reviewers in batches from `batches.draft`. Give each fresh context, just the [visual instructions and response schema](../../docs/guides/review-loop.md#visual-instructions-for-one-reviewer) and its assigned task folders. Reviewers may read only task.json, overview, region images and the referenced original. Each writes only its own draft.json. Use the economical visual model in the review guide when available. Use the actual model name. Never give a reviewer the intake report, predictions or other labels.
3. Refresh, then dispatch fresh reviewers for `batches.check` with the same blind inputs and a stronger model. Give each reviewer only its role, the assigned IDs, the visual instructions and the response schema. They write check.json. Never ask an agent to independently verify its own work. If delegation is unavailable, make a blind draft only when you can isolate it from prior answers. Leave independent checks pending. Do not send images to external services or use the app to run agents.
4. Refresh. Inspect disputed regions at original resolution. A resolution.json may propose a correction with evidence. Preserve the conflicting drafts. Leave unclear values unreadable. Report blocked duplicate photos and malformed replies separately. Never overwrite a valid reply or loop retrying the same job. Import only the user's explicit approval file as described in the guide. No agent may create an approval.

## Identify references

Open `local-data/intake.html`. Compare the appearance groups, original frames and current die library. Look at ink, font, wear, bevels, resin gradients, veins, borders and symbols under multiple angles. Separate a common finish across a set from a possible individual match across rolls. Two objects in the same exposure cannot be one die. Record evidence and ask for a human identity decision on ties. Do not combine pending crops, invent IDs or approve them on appearance.

For each approved candidate use its exact group, current revision, face selections and missing views in `review/intake.json`. When a trial split is available, only fit groups whose source jobs are in `training_jobs`. Keep profiles under `local-data/profiles/`. Check the originals for clipping, glare and distinctive details. Favor two or three clear different numerals including a 6 or 9 when available. A d4 needs a separate single-inscription box for fitting. Check existing proof status before repeating work.

On a full processing run, follow [match-dice](../match-dice/SKILL.md) on current approved development views only. Start with the highest ranked unmatched die marked "Inspect for matching" that passes visual inspection. Skip rendering for intake-only requests, insufficient evidence or missing Blender. Report remaining candidates. Pass the selected `fit_args` as individual arguments. Preserve job IDs and revisions with every derivative. Use a fresh development proof and [independent visual comparison](../../docs/guides/review-reproduction.md). Put each private comparison under `local-data/proofs/<fresh-name>/` and validate feedback there. Refresh to update proof status. A stale proof needs review against current references. Keep reserved data and its derivatives out of fitting. Never count a fitted die as independent evidence.

## Scout backgrounds

If all approvals are still pending, flag promising surface details from active overviews for later inspection. When a split is pending, you may record observations on approved photos. Wait for training membership before turning any observation into a render.

After blind review, open **Backgrounds** in `local-data/intake.html`. Inspect whole original frames across sessions, including plain successes. Prefer approved empty rolls, then look for misses and false accepts near repeated markings. Check uncovered areas from different rolls. The optional empty reference may contain a die or show a different view. Never treat it as a verified clear tray.

Compare with [existing tray scans](../../assets/surfaces/README.md), [printed scenes](../../blender-dice/README.md#detector-scenes), training examples under `render-review/datasets/locator-train-*/` and current background notes. Look for grain width, knots, seams, contrasting edges, dice-sized shapes, faux numerals, line art and specular finishes. Separate lighting, zoom and wear from a new pattern. Group related views by a consistent surface name. Identify which visual detail the existing generator misses and how to recreate it procedurally. A familiar wood color can hide a novel grain pattern.

For each distinct finding use a representative approved row in `backgrounds`. When the trial split is available, restrict this step to `training: true` rows. Write a JSON object under `local-data/` at its exact `note_file` with that row's `job` and `revision`, a short `surface`, `status` (`new`, `covered` or `uncertain`), `evidence` comparing specific features with existing scenes and `next_step` describing a variation or missing clear photo. Include example roll IDs and measured misses or marked false accepts when available. A single failure cannot establish the cause. Keep prior notes intact. Refresh and check the tab. Never copy private imagery or turn occupied pixels into empty labels.

## Return the result

Link the intake report, review page and capture plan. Summarize active rolls, drafts and checks completed, unresolved decisions, rejected or excluded records, useful matches, background candidates and the next specific photos to take. Use measured angle bands, type, score, size and lighting counts from approved labels only. Separate live mistakes from saved predictions. Hand off approved training jobs, profile paths and proof directories to [train-captures](../train-captures/SKILL.md) when a trial is possible. Run training, a large render batch or deployment only when requested. Keep local-only outputs out of Git.
