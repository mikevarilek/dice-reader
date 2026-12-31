* When we train, do we iterate on the existing model or do we fully retrain, just on the same data + new data?
* process-captures should also be on the lookout for new potential backgrounds for the synthetic data (like a wood pattern or illustration that we haven't seen before) I assume this would mainly benefit the dice detector ML
* Another skill for post process-captures skill, that generates the new synthetic data using the new dice, does the training on the new real data and synthetic data, and generates a report on the changes in accuracy (we may see regression as we add more final test data that is more difficult or just different, the report should note this if the agent believes that is the case and back it up with real data).


# Open work on Capture

Start with the [installed reader](dice-reader/README.md). The [current results](dice-reader/STATUS.md#ml-detection) cover synthetic rolls and one recorded session. The checks below need fresh evidence.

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
- [ ] Press **Space** while the desk vibrates. Verify the held reading and photo stay paired. With **Shift+Space**, sustained shaking should time out without saving.
- [ ] Correct a label and reopen the same roll with **Space**. Check that the correction survives and clears on the next throw.
- [ ] Add a missed die with **A**, save and clear the tray. Check for a phantom die, then roll again in the same spot.

## Physical camera comparison

1. [ ] Reserve different dice sets, sessions and artwork for evaluation before training. Collect empty trays, lookalikes and rolls of all six die types on maps, mousepads, worn tables, decorated trays, patterned cloth and cluttered desks. [Review every visible die](docs/guides/review-loop.md), including unreadable ones.
2. [ ] [Compare a basic 1080p webcam at 15 fps with the 4K camera](docs/guides/capture-trials.md#compare-two-physical-webcams) on the same rolls. Check how well the 100-pixel warning predicts misses and wrong values. Count each pair once.
3. [ ] Compare synthetic-only training with training that adds approved camera rolls. Keep the comparison rolls identical. Freeze the candidate before scoring the reserved sessions.
4. [ ] Report missing and extra dice, exact rolls, wrong and withheld totals, startup time and sustained CPU latency for both cameras. Before distribution, test the extracted app on a clean Windows PC with networking disabled.
