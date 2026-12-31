# Compare a real die with its Blender proof

Have someone outside the modeling work compare the same printed face in the camera and Blender images. A clear numeral can still have the wrong outline, bevel, color gradient or decoration. [See the six amber development comparisons](../../render-review/amber-review-aligned/review.html) on this machine.

## Prepare a private comparison

1. Refresh the [die library](review-loop.md) and choose an `approved/<set>/<type>/<die_id>` key from `local-data/dice/index.json`. Keep camera photos, crops, sheets and review notes private. Exclude reserved sets and sessions.
2. Make a development proof with the [match-dice skill](../../skills/match-dice/SKILL.md). Keep the exact style JSON used for the proof and wait for `settings.json`. Complete the [mesh and pixel checks](mesh-audit.md) separately.
3. From the repository root, run the [comparison tool](../../blender-dice/galleries/review_reproduction.py). Supply your proof folder, style file, approved die key and a new output folder. Use `local-data/proofs/your-review` for a camera comparison so [Capture intake](review-loop.md#process-new-captures) can track it.

~~~powershell
python blender-dice/galleries/review_reproduction.py render-review/your-proof --profile .local/your-style.json --die approved/your-set/d20/your-id --out local-data/proofs/your-review
~~~

Open the new `index.html`. Each readable reference gets the first matching printed value from the proof. The d4 comparison uses the upward vertex. On a d10, a printed 0 scores 10. A printed 10 has no matching face in a zero-marked proof. The tool refuses mismatched profiles, missing faces, stale approvals and non-development renders. It checks the profile against the batch settings. You must still confirm that you chose the right physical die for that profile.

## Request an independent review

Give the reviewer fresh context, the numbered comparison sheets and `feedback-template.json`. Ask them to inspect each pair before seeing earlier comments. Save a separate `review.json` in the same folder. Keep every sheet name and checksum in order. Record the reviewer, a verdict of `close`, `revise` or `uncertain` for each pair and concrete observations about the following details.

- Compare resin texture and reflections. Allow for differences in lighting, orientation and camera noise.
- Trace where gradients, borders, wear, stripes and corner symbols start and end.
- Compare ink, glyph shape, outline and 6/9 cues. Check the size of the print relative to the face.
- Review the bevel and silhouette separately. Explain what the camera angle hides.
- Propose a specific change or the next view needed to resolve uncertainty.

~~~powershell
python blender-dice/galleries/review_reproduction.py local-data/proofs/your-review --check local-data/proofs/your-review/review.json
~~~

Open `review.html` beside the sheets. Checking `review.json` also records the file hashes and verdict in `verified.json`. The check verifies completeness and image identity. It cannot establish visual accuracy. Use fresh filenames for subsequent reviews. Keep camera-derived training and proof data in their original split.

## Reproduce the amber example

The [existing amber proof](../../blender-dice/STATUS.md) and its six named development photos support a separate demonstration. This example uses the local profile `.local/amber-face.json` and no private review decisions. Choose a fresh output folder.

~~~powershell
python blender-dice/galleries/review_reproduction.py render-review/amber-faces --profile .local/amber-face.json --amber-example --out render-review/amber-review-replay
~~~

The amber guide supplies corner coordinates for upright alignment. Ordinary camera images retain the captured orientation. The [recorded feedback](../../render-review/amber-review-aligned/review.json) calls for revising 1, 4 and 6. It rates 2 and 5 close and leaves 3 uncertain because the camera image is blurry. The underline under 6 is shorter and thinner in the render. The resin around 1 loses fine streaks. These are visual observations on six development views, with no estimate of reader accuracy.
