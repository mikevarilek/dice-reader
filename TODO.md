# Physical webcam check

- [ ] Verify the delivered resolution and exposure on the actual camera.
- [ ] Start with dice in view, then try a clear tray. Check that each new throw replaces the previous result without a button press.
- [ ] Press **Space** as the desk vibrates. Check that the held result and its photo stay paired. Try **Shift+Space** and check that continued shaking times out without saving.
- [ ] Correct a label and press **Space** again on the same roll. Check that the correction survives and clears on the next throw.
- [ ] At 4K, roll a small die into view without passing a hand over the tray. Repeat beside a stationary die and check both the count and the new total.
- [ ] Add a missed die with **A**, save, then clear the tray. Check for a phantom die and roll again in the same spot.

See the [Capture guide](dice-reader/README.md) for controls.

# Physical camera comparison

- [ ] [Compare a basic 1080p webcam at 15 fps with the 4K camera](docs/guides/capture-trials.md#compare-two-physical-webcams) on the same physical rolls across all six types. Check the 100-pixel warning against missed dice, wrong values and exact rolls. Count each paired roll once.

# ML dice detection

[Reader and build instructions](dice-reader/README.md#ml-detection) · [Results and commands](dice-reader/STATUS.md#ml-detection) · [Blender scenes](blender-dice/README.md#detector-scenes)

- [x] Measure automatic and supplied boxes, trace flecked surfaces, and keep per-frame predictions, model hashes, false totals and timings.
- [x] Train a CPU detector on full synthetic trays for all six types. Validate paint masks, separate training and evaluation, and compare Python with Windows ML.
- [x] Add procedural maps, printed mousepads, worn tables, decorative trays, patterned cloth and desk clutter. Test an optional reference, close pairs, small dice and the packaged reader.
- [x] Pass the original development targets without a reference. All three mats reached 27/28, false totals fell from 5 to 4 in 87 controls, and Studio reached 117/128 automatically and 122/128 with a reference, with no wrong Studio totals.
- [x] Replay the annotated 4K recording. Keep four decisions under a second with no clipped totals, repeated reads or drifting photos.
- [x] Make ML detection standard in Capture, training trials and replay. Require the pinned model in each build.

## Detection improvements

- [ ] Prevent partial totals. Inspect the three missed-dice failures on the map and mousepad, the four unsafe totals on 24 deliberately incomplete rolls and the two misses in the six-case 100-pixel 4K check. Test stacks, clipping, hands and neighbors of different sizes.
- [ ] Reduce false totals on keycaps, coins and tiles. Test contaminated and shifted references, printing, exposure changes and focus drift. A reference increased false totals to 6/87 in development.
- [ ] Collect physical sessions on all six surface families above. Reserve different artwork, dice sets and sessions before training. Review all visible boxes including unreadable dice, empty frames and lookalikes. Compare synthetic-only and mixed training on the same untouched test rolls.
- [ ] Freeze a new candidate before collecting fresh test results. Compare recall, extras, exact rolls, wrong totals, refusals, startup and sustained CPU latency on both physical cameras. Verify the extracted app offline on a clean Windows system before distribution.
