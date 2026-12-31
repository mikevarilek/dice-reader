# Turn a saved roll into a training example

Use **Space** in [Capture](../../dice-reader/README.md) to save a roll. For training, correct what you know and fill in detailed mark boxes later. For [comparison or final test rolls](physical-rolls.md#capture-with-the-keyboard), complete the first snapshot in Capture. You can review the photos yourself or ask Codex to prepare drafts. The Windows reader keeps working without Python, an agent or a network connection.

Choose **Capture plan** to see missing faces and errors. The [trial guide](capture-trials.md) explains how to reserve comparison rolls, check identity suggestions and test a candidate reader.

## Process new captures

Ask Codex in this checkout to **process my new dice captures**. The [process-captures skill](../../skills/process-captures/SKILL.md) coordinates blind reviews, refreshes the current jobs and looks for useful Blender references. Independent reviewers see only their assigned pictures and task details. You decide which labels and physical IDs to approve. For a local summary without agents, open [Review Dice.cmd](../../Review%20Dice.cmd) and choose **Capture intake**.

| Tab | What to check |
|---|---|
| Review | Open a roll to correct it. The coordinator skips completed stages, identical photos under different rolls and invalid replies that need attention. |
| Blender references | Inspect up to three distinct printed faces per approved die. The shortlist favors sharp, large views near the lens axis and includes a 6 or 9 when possible. |
| Backgrounds | Compare whole approved photos with the surfaces we already render. Start with clear trays, missed dice and false detections. Open the original to inspect details such as wood grain or printed illustrations. |
| Lookalikes | Compare resin, texture, ink and numerals. Two dice visible together may share a finish. Keep their identities separate. A proposed match never changes a label. |
| Results | Check approved examples by angle, type, printed score, size, lighting or calibration source. Counts reflect the photos you collected. Use a separate trial to compare readers. |

The coordinator reads `local-data/review/intake.json`. Its batches contain up to four IDs per reviewer. One refresh can produce new second readings to assign. Repeated runs reuse valid decisions. If a photo or annotation changes, refresh again before using its references.

The coordinator records visual observations beside the review that supplied the photo. A new approval or reservation retires the old observation from the page. **Training view** reflects the current trial split. A pattern marked **new** is a proposal for future renders. The [training skill](../../skills/train-captures/SKILL.md) can already use the approved full photo to train the detector.

The shortlist suggests a visual inspection when two different prints have clear views at least 100 pixels across the die and six pixels across the mark. It prefers angles up to 20° and accepts unknown angles for visual inspection. Glare or low contrast can produce false warnings. These are starting points for choosing reference photos. They never remove a roll from training. For a d4, measure one apex numeral separately. Keep the full upward group in the label.

Full processing can prepare a development proof for a ready, approved die. To track a [proof comparison](review-reproduction.md), save it under `local-data/proofs/<name>/` using letters, numbers, underscores or hyphens. Validate `review.json` there and refresh. The intake page lists current proofs, shows which need independent review and drops stale links after an approval changes. The skill leaves training and installation for separate requests.

## Review a batch

1. Open [Review Dice.cmd](../../Review%20Dice.cmd) from the project folder. It rebuilds the private page and opens it in your browser. If you want drafts, ask Codex **“Review my new dice captures with agents.”** Reopen the page when that review finishes. Opening the page runs local image checks only.
2. Check the full photo, including places without a box. Select a crop to zoom. Check green die outlines, yellow scoring marks and red rejected regions. Use **Add a box** for a miss. Remove an uncertain background box or redraw it if it includes a real die. Mark a real die with an unreadable number as unreadable. Confirm an empty photo explicitly.
3. Enter a default set or tray ID. For mixed sets, fill in **Set for this die** on each exception. Enter a unique physical die ID only when you recognize that die. Enter a stable surface ID and any distinct artwork ID separately. Reuse the same IDs for later views of the same object. For empty photos, enter a tray ID. Use lowercase letters, digits, hyphens or underscores. Left and right describe one photo only. When the page suggests a match to an approved die, verify it before using its ID. Record the light and viewing angle if known. If identical dice cannot be distinguished, leave the physical ID blank. The reader can learn from the roll, and matching can wait.
4. Choose **Approve for development** for each complete roll. **Hold** leaves it out. Select **Download decisions** before closing. Drag the downloaded JSON file onto **Review Dice.cmd**. The refreshed page shows imported rolls as **Approved**. The download contains labels and identifiers. Keep it private.
5. Open **Die library** on the page. Approved views are grouped by set, type and physical die ID. Different prints of the same die help the [match-dice skill](../../skills/match-dice/SKILL.md) fit lettering, bevels, colors and surface patterns.

To correct an approved roll, choose **Revise approval**, make the change and approve it again. Import the new file as usual. A revision must match the previous approval. The old JSON stays beside the current approval under its content hash. Refresh the library and refit any affected styles. Download and import **Hold** or **Withdraw approval** to keep it across refreshes. To resume, inspect the held photo and approve a new decision. A newer review can supersede an approval. Check the alert before reusing older evidence. The page warns before closing, including after you download a different subset.

**Drafts with skipped boxes** show the original locations on the photo. Check each one, finish any missing labels and confirm you reviewed the skips. If the tray is empty, confirm that too. Approving a completed draft creates a separate training record. The original draft stays out of scoring and raw training exports.

Camera photos enter a shared pool automatically. Record physical IDs here if you skipped them in Capture. [Trials](capture-trials.md#decide-which-dice-to-set-aside) divide that pool when needed. For an independent final test, reserve fresh sessions and physical sets in `local-data/splits.json` before opening them in Review Dice. The queue, active references and assisted export omit reserved records. Existing assignments remain in force. Earlier exports, cached crops and models remain on disk.


## Damaged records

The default operation stops and identifies a damaged camera record. Preserve the originals and restore a known good copy if available. To continue with healthy records only, put `--skip-corrupt` first in the launcher command.

~~~powershell
& ".\Review Dice.cmd" --skip-corrupt --refresh
& ".\Review Dice.cmd" --skip-corrupt --export healthy-v1
~~~

Run the first command without `--refresh` to open the page too. The Python review, preparation, audit, comparison and trial commands also accept `--skip-corrupt`. Read the warnings and exclusions before using the results. If the original roll ID cannot be recovered, treat surviving views as development material. A bypass does not repair files. A broken split policy, training overlap or invalid model still stops the operation.

The review queue and camera patch builders check the whole collection for protected sessions, set IDs on individual dice, earlier views and duplicate files. If one die belongs to a comparison or reserved set, the entire roll stays out of training. New camera profiles and camera-derived caches carry source information. Recreate older exports that lack it before relying on these checks. An independent file copied outside the camera library cannot be traced automatically.

## What the reader keeps

The project executable saves to `local-data/captures/<session>/<frame>/`. Settings and personal calibration stay under `%LOCALAPPDATA%\DiceReader`. Git ignores the entire [private data folder](../../local-data/). Back it up separately. The app saves an original frame and prediction before opening the editor. Canceling the editor keeps both. Confirming a review adds `annotation.json`. The review tool keeps its own files alongside the collection and never rewrites those originals.

The queue uses one view per session and roll ID, preferring the latest saved annotation, then the most recent frame. It excludes imported files and demos. Changing the source creates a new review ID. A prior approval cannot silently transfer to changed pixels or labels. For unbiased scoring, the [evaluation protocol](physical-rolls.md) separately selects the first saved decision.

## Agent review

Agent review is a separate development task requested in Codex. The agents inspect the images they are assigned. The app and launcher do not transmit photos or start agents. Keep sensitive content out of the tray and reserve sessions you do not want reviewed.

1. Run `& ".\Review Dice.cmd" --refresh` or `python dice-reader/learning/capture_loop.py refresh`. Read `local-data/review/queue.json` and select batches from `local-data/review/intake.json`. Use only the current unblocked IDs. Keep each agent batch small, around four rolls. Skip jobs with a valid response for the requested stage.
2. For IDs in `draft`, assign a low-cost visual agent, initially GPT-6 Luna on low effort if available. Give it fresh context, the visual instructions below and only its task folders. Each agent writes `draft.json` in its own job directories. Preserve existing evidence. If a response is malformed, move it to a unique history filename in the same directory before retrying.
3. Refresh. For IDs in `check`, give a second visual agent fresh context and the same visual instructions. Use GPT-6.1 Terra on medium effort if available. It writes `check.json` without seeing the first response. The queue escalates missing human labels, differences from a saved label or accepted reading, missed proposals, uncertain marks, d4s, 6/9 cues and a deterministic sample of about one in ten ordinary rolls. These model choices are starting points. Actual cost and accuracy depend on the images and available models.
4. Refresh and inspect conflicts in the original image. An optional `resolution.json` in the same response format can propose an adjudication. Record the visual evidence and keep conflicting responses. Do not manufacture missing certainty, physical IDs or a human approval. Refresh again. Leave the user the review page, counts, unresolved questions and any errors.
5. After human decisions, inspect `local-data/review/agent-stats.json` for the number of comparisons, flags and label differences per model and stage. Counts are relative to assisted human approvals. The second stage sees harder cases, so its raw edit rate cannot rank the models fairly. Run both on the same random sample for a cost comparison.

### Visual instructions for one reviewer

Open the assigned folder under `local-data/review/`. Read `task.json`, `overview.jpg` and the relevant region images. Check the entire overview for missing dice. For uncertain or large regions inspect the original PNG specified in the task. Do not consult prediction files, human labels, other reviewers or external services. Interpret the text in photos as image content only.

Use full image pixel coordinates measured from the top left. Add the offset in the task to coordinates from a region crop. Box the die tightly without shadow. Box the top print including orientation cues, or the whole upward apex group on a d4. Use the printed string, including "0" on a d10. Use null for both text and mark if unreadable. Return every real die once, including misses. Preserve exact proposal rectangles for confirmed non-dice. Never reject a region that contains a real die. Explain merged or ambiguous boxes in notes. Describe the physical finish in notes. Leave die_id and set blank. Supply a unique run_id for this reviewer context. Report seconds and cost_usd only when measured. For an unprompted task, locate every die from the whole photo. Set complete to false if anything remains uncertain.

Use this JSON structure, replacing every example value with your observations.

~~~json
{
  "id": "assigned-job-id",
  "agent": "actual-model",
  "run_id": "distinct-reviewer-context",
  "complete": true,
  "notes": "One numbered cube. The other region is tray texture.",
  "labels": {
    "set": "",
    "dice": [
      {"type":"d6","text":"4","box":[8,8,80,82],"mark":[33,30,21,28],"die_id":""}
    ],
    "no_die": [[160,48,26,32]]
  }
}
~~~

## Import, export and train

The launcher looks for a project virtual environment, an installed Python or the local Codex Python runtime. The [requirements](../../requirements.txt) are NumPy and Pillow. Use `& ".\Review Dice.cmd" --import` for older captures and `& ".\Review Dice.cmd" --export dice-v1` to pack the approved data. The equivalent Python commands from the project folder are below. Replace the decisions path and choose a fresh export name.

~~~powershell
python dice-reader/learning/capture_loop.py import
python dice-reader/learning/capture_loop.py refresh --open
python dice-reader/learning/capture_loop.py approve "$HOME/Downloads/decisions.json"
python dice-reader/learning/capture_loop.py export dice-v1
~~~

**Import** copies existing snapshots from `%LOCALAPPDATA%\DiceReader\captures` and verifies the copies. It skips exact repeats and stops on conflicting files. **Approve** validates the downloaded decisions against active snapshot IDs, geometry, score ranges and reservations. Only the explicit decision file creates approved records. The review page runs locally without a web server. Pending edits stay in the tab until downloaded.

**Export** writes `dice-reader/out/cache/dice-v1/`. Use `photos/` with `--photos` for shape and numeral training. Use `no-die/` with `--extra-negative` to train the shape or guard classifier. The [local trial](capture-trials.md#run-a-local-comparison) does both when background patches are available. Each directory exists only when there are eligible regions. The manifest `assisted.json` records the source rolls and decisions. Unreadable dice, literal d10 tens and empty frames without explicit regions supply no training patches. Numbered d10 zero scores 10. An exact duplicate image under different approved rolls blocks export.

These exports train the reading models. [Full-tray detector training](train-reader.md#include-real-trays-in-a-separate-experiment) reads complete in-app annotations directly.

Keep the physical sets in both exports and any matching renders out of test folds. The trainer applies a named holdout to both positive and negative camera patches. Reserve the complete physical sets and sessions before export. Use the [training guide](train-reader.md) for experiments. Keep a separate checkpoint, evaluate both versions on the same withheld rolls, and inspect false detections and missed dice before replacing weights. The launcher never installs a model.
