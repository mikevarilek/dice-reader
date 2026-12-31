# Guides and results

Start with [Capture](../dice-reader/README.md) to read or label dice. Use the [checkout guide](../DEVELOPMENT.md) to build the app. Reports link to images and logs that require [local files](../README.md#what-git-leaves-out).

[Explore the interactive system map](architecture/index.html) to inspect the Blender labels, explore the detector and compare the twelve reading models and try the vote on a live roll.

## Guides

| Task | Instructions |
|---|---|
| Review camera labels and build a die library | [Capture, review and export](guides/review-loop.md) |
| Plan new captures and compare two readers | [Run a local trial](guides/capture-trials.md) |
| Check a Blender reproduction against a real die | [Review matching faces](guides/review-reproduction.md) |
| Collect a physical test set | [Record and review rolls](guides/physical-rolls.md) · [Photograph single dice](../dice-image-set/README.md) |
| Make dice in Blender | [Match a photo](../skills/match-dice/SKILL.md) · [Edit geometry](../blender-dice/GEOMETRY.md) · [Request a roll](../blender-dice/CUSTOM_ROLLS.md) |
| Generate examples | [Render training data](guides/render-training-data.md) · [Check the meshes and visible marks](guides/mesh-audit.md) |
| Work with the models | [Prepare data and train](guides/train-reader.md) · [Evaluate a release](guides/evaluate-studio.md) |
| Reproduce Studio | [Original desktop controls](guides/studio-desktop.md) · [Roll Lab sprites](guides/roll-lab.md) |
| Reproduce earlier training inputs | [Baseline renderer](guides/baseline-renderer.md) · [Numbered d6](guides/render-numbered-d6.md) |

## Measurements

| Question | Report |
|---|---|
| Which rolls did the published build read correctly? | [Studio results](reports/studio-results.md) · [First mixed reader](reports/first-mixed-reader.md) |
| How well did it handle motion and load? | [CPU timing](reports/cpu-performance.md) · [Roll sequences](reports/roll-sequences.md) · [Repeated throws](../dice-reader/checks/StudioLive/README.md) |
| Which camera changes caused errors? | [Simulated camera](reports/camera-simulation.md) · [Camera angles](reports/camera-angles.md) |
| What happened with many dice? | [Tray detection](reports/tray-detection.md) · [Eleven-die roll](reports/eleven-dice.md) |
| Why was the original d6 reader unreliable? | [Numeral position](../dice-reader/INVESTIGATION.md) · [Reviewed photo groups](reports/reviewed-d6-boxes.md) · [D6 experiments](reports/numbered-d6.md) |
| How were the renders checked? | [Photo match](../blender-dice/STATUS.md) · [Renderer experiments](reports/renderer-experiments.md) · [Batch inventory](../render-review/README.md) |
