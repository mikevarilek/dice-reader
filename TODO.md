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

# Dice detection on textured backgrounds

- [ ] Start with the flecked mat. Trace why [AutomaticReader](dice-reader/capture/AutomaticReader.cs) rejects all 28 single-die scenes before classification. Improve detection so a busy background alone cannot rule out a visible die. Keep an empty reference optional and support automatic counting.
- [ ] Replay the same scenes with and without a matching empty reference. Track missed and extra boxes separately from type and value errors. Check false totals on empty trays and objects such as keycaps, coins and tiles.
- [ ] Recheck plain mats and the 4K roll video for accuracy, time to decision and stable results while dice are still.

Baseline from the [synthetic development replay](dice-reader/STATUS.md#automatic-count-on-development-renders). Each row uses the same 28 single-die scenes for both runs. [View the local examples](render-review/surface-tour/index.html).

| Surface | Correct without reference | Correct with reference |
|---|---:|---:|
| Flecked mat | 0/28 | 28/28 |
| Woven fabric | 27/28 | 28/28 |
| Embossed leather | 9/28 | 26/28 |

## Expand training and test backgrounds

Add Blender scenes and collect real examples for each surface. Include empty scenes, single dice and mixed rolls across all six types. Reserve distinct designs and physical capture sessions for evaluation before generating variants.

- [ ] Illustrated gaming playmats
- [ ] Printed mousepads
- [ ] Scratched and worn tabletops
- [ ] Dice trays with decorative borders and logos
- [ ] Patterned tablecloths
- [ ] Cluttered desks with everyday objects near the dice
