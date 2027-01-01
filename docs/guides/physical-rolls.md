# Check physical rolls

Save the first decision for every throw, including missed dice, empty trays and withheld totals. The [audit script](../../dice-reader/learning/review_captures.py) compares saved readings with your labels locally. It leaves the photos and labels untouched.

## Capture with the keyboard

For everyday collection, follow the [review loop](review-loop.md). The instructions below describe a separate first-exposure audit.

1. Use [automatic roll assignments](capture-trials.md#decide-which-dice-to-set-aside) for development. For a separate physical audit record the camera, lighting, build and number of throws before starting. Keep independent test recordings outside the development pool.
2. Decide whether to provide an empty photo. The detector can start with dice in view. For a printed mat, clear the tray and click **Set empty tray**. Capture can also reuse a clear view after movement. Record which rolls used a reference.
3. When the roll settles, press **Space** to label the photo behind the held decision. Check the entire tray. For independent boxes, **drag a new rectangle on the photo** around each suggested die. Moving or resizing the suggestion still counts as assistance. Use **A** for a missed die. Press **M** to mark the scoring ink.
4. Use **Ctrl+D** for set ID, physical die ID and lighting. Confirm each visible die with **Enter**. Use **U** for an unreadable value and **N** for a box containing no die. A photo can contain both dice and rejected objects. Choose **Save no dice** only when you see no dice anywhere in the tray.
5. Resolve any skipped boxes before saving. **Delete** leaves the roll incomplete. **Ctrl+Z** undoes the last action, including a skip. Press **Enter** again to save and wait for the live view to return before moving the dice.

Capture infers the count. The compatibility field `expected` records the number of proposals, with a minimum of one. The audit separates automatic inputs from supplied counts using the `AUTO` or `PHOTO` source prefix. A missed die still counts as a miss.

Capture records rejected boxes in `no_die_boxes`. Each entry has `box_xywh`, `suggested` and the original `proposal_xywh` or null for a drawn box. The audit counts these as `marked_no_die`. A false prediction still counts as an extra. Older annotations remain valid.

## Record a session with Studio

1. Choose the dice, camera, lighting and number of throws **before** you start. Record the reader build and model versions with the session ID. Set aside entire physical sets and sessions for a final test. Use different rolls to tune settings or teach **My dice**. Keep that calibrated mode separate from **Mixed dice** and **Numbered d6**.
2. Mount the camera, choose a format in **Camera settings**, and set the exposure. Record the delivered frame size and the approximate size of a die in pixels. Clear the tray and click **Set empty tray**. Repeat after a camera change.
3. Set **Expected dice** to the intended count. Use **New roll** before a different throw. Once the reading settles, choose **Save raw frame + result** even when the sum is wrong or absent. Save the first decision before **Read again**. Capture misses and glare, along with easy cases. A manually frozen frame gives a single-image reading. A settled live result can come from a vote across frames.
4. Include no-die checks. After calibrating the background, keep the tray empty and save a **later analyzed frame**, for example with **Freeze** and an expected count of one. Include a few trials with foreign objects but no dice. Record that condition in the notes, or use a separate session. Saving only the calibration frame gives no decision to score.
5. In the label dialog, enter a consistent **Set or die ID** and **Lighting**. Draw a tight box around each real die, even if the reader missed it. Include the visible sides and exclude the shadow. For a separate check of the reading location, drag a second box around just the scoring ink, including its orientation cue. For an apex d4, enclose the visible matching apex marks together.
6. Choose the die type and enter its score. For a d10 marked 0 enter **10** and check **Printed 0**. Use **Unreadable** if the image cannot establish the result. This leaves the value and mark box blank. Click **Add die** and repeat for all dice. Select **Empty tray** only when there are no dice. Check the summary before **Save labels**. Free text alone cannot provide a scored roll.

Use numbered d6s, apex-reading d4s and ordinary single d10s. Keep pips, base-reading d4s, percentile dice and custom symbols outside the supported accuracy set. If a missing dot or bar makes 6 and 9 impossible to distinguish, mark the die unreadable.

**Box source matters twice.** Dragging boxes in **Open photo** gives the reader help locating the dice. Clicking a gray outline in the later review dialog instead reuses a reader proposal as a reference label. The report separates both kinds of assistance. For automatic detection measurements use camera or paired tray inputs and independently draw every reference box. Even drawn labels can be influenced by seeing a proposal. Have another person check difficult cases when possible.

## Run the local audit

Run this developer check from the repository root with Python and Pillow.

```powershell
python dice-reader/learning/review_captures.py --by-type
```

The legacy audit defaults to `local-data/captures`. Pass the current `local-data/incoming` folder for new raw photos before processing. Use the trial report for reviewed validation rolls. For Studio or a portable build, pass `$env:LOCALAPPDATA\DiceReader\captures` explicitly or [import the sessions](review-loop.md). Supply a different root as the first argument for a separate local collection. Use `--session` with a session folder name to restrict the comparison. Repeat the option to include another session. Each frame folder beneath a session contains `frame.png`, `prediction.json`, an optional `empty.png` and, after labeling, `annotation.json`. Keep these local. A raw camera frame can include people and private objects.

Corrupt records stop the command by default. Use [the explicit bypass](review-loop.md#damaged-records) only for a partial audit.

The default counts **one first saved decision per session and roll ID**. In automatic mode **Space** preserves the selected exposure and its reading. **Shift+Space** scores a fresh photo and can include the earlier vote in `live_decision`. The audit scores the photo once. Older automatic captures may pair a burst decision with a later exposure. The script uses the saved UTC time, with the frame path breaking ties. It chooses before inspecting labels, so an unlabeled or bad first decision cannot be replaced by a successful labeled retry. Saves without a decision and photos still waiting for a box are skipped. An analyzed frame with zero detections counts. Check the skipped counts before quoting results. The script cannot detect unsaved attempts.

`--frames` includes retries for debugging. Those views are correlated. Keep them together in any training split. Reopening a photo in another app session or restarting the camera can assign a new ID to the same scene. A roll ID alone cannot prove independent throws. A changed count, mode or set label on a retry does not grant that roll another first attempt.

## Interpret the output

Each JSON line groups the same source, mode, set, input method and reference-box origin. Separate `demo`, `imported` and `camera` sources. An imported image might itself be synthetic. Inputs distinguish live `burst` decisions, camera `single` frames, paired `tray` images, `manual boxes` and the unboxed `single photo` numbered-d6 path. A `suggested` reference group contains at least one clicked proposal. Older captures missing the box-source flags have an unknown provenance. Keep those groups separate. Use different sessions when switching camera, lighting or reader builds, since these are not grouping keys.

For boxes the audit pairs detections and labels one to one at intersection over union of at least 0.5. It maximizes the number of matches, then their combined overlap, without looking at the scores. The single-photo d6 reader reports the entire frame as its box, so one photo prediction pairs with one labeled die without a detection test. Missing count keys mean zero. A zero denominator means no measurement.

| Question | Counts to use |
| --- | --- |
| How many dice were located? | `matched / dice`, alongside `missed` and `extra`. Only interpret this as detection on automatic inputs with independently drawn boxes. |
| Was the shape right? | `type_correct / matched`. The numbered d6 mode assumes the type. |
| Were type and value both right? | `raw_joint / readable` includes misses. For value conditional on correct type, use `raw_joint / readable_type_correct`. Raw means the saved guess, even if rejected. An unstable read can contain no guess. |
| How often did the reader answer? | `(right + wrong) / readable` for labeled readable dice. Error among those answers is `wrong / (right + wrong)`. Also report `accepted_extra` and `accepted_unreadable`. These are included in `accepted`. |
| Did the reader look in the right place? | `inside_mark / mark_estimates` counts matched estimates inside optional scoring boxes, using the saved mixed reader's center. `marks` counts all supplied scoring boxes. |
| Was the entire roll right? | `exact / readable_rolls` requires all dice matched, correct and accepted, no extras, and the correct displayed total. `wrong_roll` counts other releases. `incorrect_sum` counts numerical discrepancies separately. `withheld` counts readable rolls without a total. |
| Did it answer when it should abstain? | Report `unreadable_sent / unreadable_rolls` and `empty_sent / empty` separately. `empty_with_boxes` includes proposals even if no sum appeared. |

Use `--by-type` for counts by actual die type. Extra detections have no true type. Keep them in the overall report. `count_setting_mismatch` flags an incorrect supplied count on a nonempty tray. `inconsistent` flags contradictions between a released total, the saved predictions, expected count and displayed decision. Inspect these before publishing results. A correct sum can conceal wrong individual readings.

## Check the auditor

```powershell
python dice-reader/learning/test_review_captures.py -v
```

The [fixture checks](../../dice-reader/learning/test_review_captures.py) use temporary images and schema-2 JSON only. They cover repeat selection, box matching, source grouping, missing and corrupt records, unreadable and empty cases, d4 and d10 conventions and errors that cancel in a sum. They establish how the audit counts examples. Physical accuracy still requires recorded trials.

## Optional developer step for future training

For full-tray detection, follow [the detector training steps](train-reader.md#include-real-trays-in-a-separate-experiment). For independently drawn training patches, [prepare_captures.py](../../dice-reader/learning/prepare_captures.py) checks the camera collection for reserved rolls and duplicates, then exports only the sessions named on the command line. It verifies each prediction and annotation pair and exports human labels only. Give each physical set an ID, draw your own body and scoring rectangles and label the actual outcome. For d4, include the repeated marks at the upward vertex. Avoid mixing several physical sets under one ID. With a tray area selected the coordinates are relative to that area. The prediction also records the sensor dimensions and selected rectangle.

Choose separate evaluation sessions and physical sets before preparing data. A session ID is the directory immediately inside `local-data/captures`. For Studio, use `--root $env:LOCALAPPDATA\DiceReader\captures`. In the following example replace the session and reserved set IDs with your own. Use NumPy and Pillow. Run from the workspace root.

```powershell
$session = 'training-session-id'
$held = 'reserved-set-id'
python dice-reader/learning/prepare_captures.py --train-session $session --exclude-set $held
python dice-reader/learning/prepare_captures.py --train-session $session --exclude-set $held --out dice-reader/out/cache/local-training
```

The first command reports eligibility only. The second creates new local pixel patches, labels, a source manifest and an index. Repeat either selector for more sessions or excluded sets. Demos and imports are excluded. Suggestions, missing mark boxes, unreadable results and printed tens on d10s cannot become positive examples. The converter uses the latest saved review for rolls with the new no-die field, so a correction supersedes the previous labels. For older rolls it prefers the view with the most eligible labels. It rejects exact duplicates under different roll IDs. The camera and session tags still rely on honest labeling. A set ID typo, copied frame or repeated physical throw under a new identifier can defeat grouping.

These patches can replace the `--photos` input to [train_mixed.py](../../dice-reader/learning/train_mixed.py) alongside synthetic training images. Use `--holdout` with a lower-case set ID to omit that set if included, or `--holdout all` to include every already-selected training set. Use a new output checkpoint and leave the release unchanged. The d6-specific fold runner validates its own inventory and should not be used on arbitrary mixed sessions.

### Training the type classifier on false detections

The mixed reader scores each candidate as background or one of the six die types. Its second classifier also checks for lookalikes. To collect real examples of background, use **Ctrl+D** to name the physical set or tray setup and **N** to reject each false detection. You can also draw a box and press **N**. Empty photos without explicit regions, skipped boxes and regions intersecting a labeled die are excluded from this export.

```powershell
python dice-reader/learning/prepare_captures.py --train-session $session --exclude-set $held --no-die --out dice-reader/out/cache/local-no-die
```

Omit `--out` for a dry run. In a separate `train_mixed.py shape` experiment add `--extra-negative dice-reader/out/cache/local-no-die` alongside the usual training inputs. This feeds class 0 examples to the type classifier. It does not teach the numeral reader a new value. Exclude test sets and sessions at export time. The trainer also filters negative camera patches for a named holdout. Saving a label or exporting patches leaves the installed weights unchanged.

The [preparation tests](../../dice-reader/learning/test_prepare_captures.py) use synthetic schema fixtures for all six types. A two-update smoke test passed the generated six-type patches through both trainers and Windows ML parity. This tests file compatibility only. No personal captures were read or used to update the package.
