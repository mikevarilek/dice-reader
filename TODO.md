Dice Reader text often makes no sense - example - empty tray and it says dice are too near edge. Or I wasn't allowed to do shift + space even though it was labeling everything correctly - it said move dice away from edge still.

# Open work on Capture

Start with the [installed reader](dice-reader/README.md). The [current results](dice-reader/STATUS.md#ml-detection) cover synthetic rolls and one recorded session. The checks below need fresh evidence.

## Capture integrity and recovery

Address these before processing large batches. Keep repeated views of one roll together. Different rolls can share the same dice and background.

- [ ] **Detect partial restores.** Check `roles.json` against saved assignments before moving any photos. A valid but older file silently moved both validation rolls into training in a ten-roll test. Stop on conflicts, explain how to recover and still allow interrupted moves to resume.
- [ ] **Catch duplicate pixels.** Check image dimensions and decoded pixels so changing PNG compression cannot put the same photo in training and validation. Verify this at intake and again before scoring.
- [ ] **Keep the best annotated copy.** When duplicate photos arrive together, prefer a complete reviewed record over an unlabeled one regardless of filename or arrival order. Preserve the originals and flag conflicting labels for review.
- [ ] **Isolate conflicting retries.** If a retry connects rolls already assigned to different groups, flag the affected records and keep them out of export. Allow unrelated rolls to proceed without changing earlier assignments.
- [ ] **Check empty references before assigning rolls.** Test both save orders when one roll's `frame.png` is another roll's `empty.png`. Prevent overlap before committing assignments. Keep the benchmark overlap check.
- [ ] **Recover damaged review summaries.** Rebuild a corrupt `review.json` from verified inputs when possible. Otherwise identify the file and let `--skip-corrupt` exclude the affected record without altering the original.
- [ ] **Allow small shifts in “No die” boxes.** Test a one-pixel shift agreed on by both reviewers. Still flag meaningful disagreement or overlap with a real die.

## Training and model selection

- [ ] **Count active validation rolls.** Fill vacancies from newly accepted rolls without moving existing training examples. Test withdrawing both validation rolls from a ten-roll pool and then adding five more rolls.
- [ ] **Require readable rolls to select a model.** An empty tray alone allowed epoch 1 to win. Keep empty controls for false detections, report readable counts by die type and flag untested types. Withhold model selection when no readable validation rolls remain.
- [ ] **Recheck evidence before preview and promotion.** Verify the original validation photos, labels and approval status against the trial report at both steps. Require fresh scoring after a correction or withdrawal. Unrelated new captures should leave the report valid.
- [ ] **Separate Blender metadata from training inputs.** Adding set, die, surface or artwork IDs alone should leave checkpoint reuse intact. Recheck affected synthetic recipes separately. Keep blocking reuse after training inputs change or a source is withdrawn.
- [ ] **Protect independent tests.** Close the legacy path that accepts a retrospective declaration of prior review. Record which rolls were reserved before results were inspected. Keep routine validation separate from independent accuracy claims.
- [ ] **Compare individual dice during video replay.** Check types and values as well as counts and totals. Flag a change from 4 + 6 to 5 + 5 while allowing the same dice to appear in a different order.

## Synthetic library

- [ ] **Show distinct recipes alongside gallery entries.** The audit found 104 dice recipes across 107 cards and 50 background recipes across 51 entries. Keep alternate views and renders accessible without counting each as a new recipe.

## Detection improvements

- [ ] **Prevent partial totals.** Reproduce the three missed-die failures on the [map and mousepad](dice-reader/out/evaluations/locator/index.html) and the four totals on 24 deliberately incomplete rolls. Check stacks, clipped dice, hands and adjacent dice of different sizes. Withhold the total if the reader cannot account for the full roll.
- [ ] **Find small dice at 4K.** Investigate the two misses in the six-case test with 100-pixel dice. Check dice near the edges and across the boundaries between image tiles.
- [ ] **Reject lookalikes.** Test keycaps, coins and tiles. Record false totals with and without an empty reference. On the 87 controls, the reader gave four false totals without a reference and six with one.
- [ ] **Check unreliable references.** Leave a die in the empty photo, shift the mat, change exposure and vary focus. Check that a bad reference cannot hide a real die or create a new one.

## Physical webcam check

Use the [camera controls](dice-reader/README.md#webcam-controls) and save the original frames and corrections.

- [ ] [Check the angle guides](dice-reader/README.md#angle-guides) against marks on the mat at two camera heights. Compare the camera’s calibration, if available, with the measured width and height.
- [ ] Verify the delivered resolution and exposure. Start with dice in view, clear the tray and roll again. Each throw should replace the last result automatically.
- [ ] At 4K, roll a small die into view without passing a hand over the tray. Repeat beside a stationary die. Check the count and total.
- [ ] Check **Shift+Space** on a physical camera during desk vibrations. Verify it saves the exact held reading once. Check that **Ctrl+Space** times out during sustained shaking.
- [ ] Correct a label and reopen the same roll with **Space**. Check that the correction survives and clears on the next throw.
- [ ] Add a missed die with **A**, save and clear the tray. Check for a phantom die, then roll again in the same spot.

## Physical camera comparison

1. [ ] Collect empty trays, lookalikes and all six die types on maps, mousepads, worn tables, decorated trays, patterned cloth and cluttered desks. Spot-check automatic decisions against the original frames.
2. [ ] [Compare a basic 1080p webcam at 15 fps with the 4K camera](docs/guides/capture-trials.md#compare-two-physical-webcams) on the same rolls. Check how well the 100-pixel warning predicts misses and wrong values. Count each pair once.
3. [ ] Compare synthetic training with training that adds real camera rolls. Score both readers on the same validation rolls.
4. [ ] Report missing and extra dice, exact rolls, wrong and withheld totals, startup time and sustained CPU latency for both cameras. Before distribution, test the extracted app on a clean Windows PC with networking disabled.
