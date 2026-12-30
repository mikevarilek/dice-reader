* The dice reader is still too complex. Get rid of the function buttons and just make it tabbing through for the dice types. I don't want to have to say "empty tray", I don't want to have to "start a new roll", I just want it to work heuristically. Tapping Space isn't using the latest labels. I don't love that it opens in a fully new window. Think more deeply about what a good UX and UI for this is.


# Dice Reader work log

The five tasks are implemented. The remaining check needs a physical webcam on the desk where typing shakes the image.

## Work completed in order

- [x] **Audit Git before moving files.** No tracked files matched the existing ignore rules. The [workspace check](tools/check_workspace.py) now detects tracked local artifacts.
- [x] **Simplify the app and save labeled snapshots.** [Capture](dice-reader/README.md) waits for a steady frame, saves the original and supports keyboard labeling with or without suggested boxes. The Studio release stays frozen.
- [x] **Use those labels to match real dice.** The [Blender skill](skills/match-dice/SKILL.md) accepts one or more photos or labeled snapshots. [The example](blender-dice/STATUS.md) records the font, engraving, finish and remaining differences.
- [x] **Organize code and documentation.** Camera simulations and prediction comparisons live in [evaluation](dice-reader/evaluation/). [Guides and evidence](docs/README.md) are separate. [AGENTS.md](AGENTS.md) links to the [writing guide](WRITING_GUIDE.md).
- [x] **Verify a checkout and document missing assets.** The [README](README.md#what-git-leaves-out) describes what to restore or generate. A fresh source export built and tested both Windows packages with the archived Studio ZIP.

## Physical check

- [ ] With the actual webcam, check the delivered resolution and exposure. Press **Space** while typing on the desk, then let it settle. Verify that continued shake times out without saving a frame. Check that the saved photo is sharp, the labels match and **N** starts a new roll. Repeat with and without an empty tray reference.
