# Try a new reader on your own dice

Open [Review Dice.cmd](../../Review%20Dice.cmd) and choose **Capture plan**. The plan shows what you have, where the reader made mistakes and what to photograph next. The reader keeps running with its current models throughout a trial.

## Decide which dice to set aside

Before collecting data, give each physical set a short name. Keep three groups separate, including their camera sessions.

| Group | How to use it |
|---|---|
| Training | Photograph missing faces and repeat difficult cases. Approve labels in the [review page](review-loop.md). |
| Comparison | Roll different physical dice naturally. Label the first snapshot of each roll in Capture, including the set ID. Include empty trays, failures and unreadable dice. Use these rolls repeatedly to compare versions. |
| Final test | Keep these dice and sessions untouched for a future [independent test](physical-rolls.md). |

After the first refresh, edit `local-data/splits.json`. Replace the example names below with the full session folder names from `local-data/captures/` and the set or tray IDs you entered in Capture. Add the session as soon as you know its name, before refreshing the review page. Do this even when some photos lack set IDs.

~~~json
{
  "comparison_sessions": ["session-b"],
  "comparison_sets": ["blue", "blue-tray"],
  "reserved_sessions": ["session-c"],
  "reserved_sets": ["copper"]
}
~~~

Reopen the launcher. A match on **either** a session or a set removes the roll from the active review queue, die library and assisted training export. The comparison requires **both** a listed session and a listed set. It uses the original in-app annotations. If the first saved frame lacks a label, a later retry cannot replace it. A set used for fitting a Blender style already influenced development. Moving it to a new list cannot undo that.

## Collect examples that help

1. Check pending rolls first. The plan counts approved scores across all six types, then lists missing scores for each physical die. A printed d10 zero scores 10. A literal 10 counts as recorded only. The plan offers missing scores alongside retries and retires a retry after up to two later correct reads. Deliberately placing a face up is useful for training. Keep those staged examples out of the comparison.
2. Try the suggested angle and light. In review, record **overhead** or **oblique** and use **diffuse**, **side** or **dim** for comparable counts. Save clear trays too. If the reader counts a lookalike, box it as **No die**. A blank tray alone supplies no negative patch.
3. Check any proposed physical ID. The tool compares a marked die to approved views of the same type using body color, texture and ink. Suggestions require matching printed numbers and similar glyph shapes. It skips close ties and conflicting matches. Use the proposed ID only if you recognize the object. Changing a box, type or print invalidates that suggestion.
4. Approve and import the decisions. The **Die library** groups confirmed views. Use [match-dice](../../skills/match-dice/SKILL.md) to fit a finish, then [review the Blender proof](review-reproduction.md) with a second reviewer. Trial training uses the existing synthetic cache. New proof images stay separate.

## Run a local comparison

This developer workflow needs the [Capture build and checker](../../DEVELOPMENT.md), NumPy, Pillow, the packed synthetic training set under `dice-reader/out/cache/poly/train/` and the matching Studio checkpoints in `dice-reader/out/checkpoints/studio/`. A source-only checkout lacks these local inputs. Run from the repository root with a fresh lowercase trial name.

~~~powershell
& ".\Review Dice.cmd" --trial first-pass
~~~

The trial exports approved examples and checks the comparison split before training. It rejects overlapping session IDs, set IDs and duplicate training images in the comparison. It checks every checkpoint array and re-exports the loaded weights in memory. The result must match the installed ONNX bytes before an update. It starts from the existing weights and runs 100 updates per changed model. Each batch holds 32 patches. **Shape** learns die types and print locations, **token** learns the printed value and **guard** checks whether a candidate resembles a die. Shape takes four real dice and four explicit background patches when available. Token takes four real dice. Guard takes four background patches. Synthetic data fills the other slots. Without positive examples the trial skips token. Without negative examples it skips guard.

The capture plan can request another view after either a live mistake or a mistake on the saved photo. It shows these counts separately. For new automatic snapshots, the sampler compares approved boxes with guesses made on the saved pixels. An earlier live mistake alone leaves that photo at its ordinary sampling weight. It gives a wrong accepted read or accepted background a weight of 4, a withheld read 2 and other patches 1. Positive slots keep the same class mix in both runs. Within each class the weighted sampler mixes equal and error-weighted probabilities equally. Explicit background boxes use the full weights. Misses stay on the capture plan. The detector itself does not train on cropped patches. Unreviewed predictions cannot create targets.

For a control, run the same budget on the same approvals without the error weights.

~~~powershell
python dice-reader/learning/capture_trial.py control --steps 100 --uniform
~~~

For a stronger comparison, run both samplers from the same starting weights with three different seeds.

~~~powershell
python dice-reader/learning/capture_trial.py sampling --steps 100 --pairs 3
~~~

This runs six training trials. Each pair shares synthetic sampling, class slots and camera variation. The images selected within each class can differ. Open `dice-reader/out/evaluations/trials/sampling/index.html` for paired counts and individual comparisons. The same comparison rolls appear six times. Count them once when describing the size of the dataset.

## Read the results

Open `dice-reader/out/evaluations/trials/first-pass/index.html`. Compare exact rolls, wrong totals, withheld rolls, misses, extra boxes and false totals on empty trays. Check whether a drop in errors came at the cost of fewer answers. Expand **Changed outcomes** for the original photo, exact labels, per-die guesses and extra boxes. Check **Same outcome** too. Two wrong rolls can have different errors. Inspect individual predictions, box matches, timings, label sources and excluded frames in `report.json`. Commands, model hashes, Windows ML checks and training logs live under `out/checkpoints/trials/first-pass/`. The training manifest and patch weights live under `out/cache/trials/first-pass/` in the same project.

Both readers see the same pixels and any saved empty reference. They estimate the count themselves. Timing includes the first prediction and excludes opening the image and loading the models. This one-frame replay cannot test locking, flicker or rerolls. It can guide development. Reserve new sessions for an accuracy claim. No trial installs weights or changes the production recipe.

Open the [local synthetic example](../../dice-reader/out/evaluations/trials/demo-synthetic/index.html) to see the comparison page. To exercise the pipeline without personal data, run `python dice-reader/evaluation/smoke_capture_trial.py`. It uses generated labels, a temporary training fixture and the bundled demo images. It discards the temporary models when finished.
