# Consecutive throws on the frozen Studio reader

At normal priority, Studio read five consecutive synthetic throws correctly. Under heavy load it timed out on a twelve-die roll. The test supplied the count and a matching empty tray. See [Capture results](../../STATUS.md#camera-checks) for automatic detection on a recorded webcam session.

## Run the Studio check

From `dice-reader` on Windows x64, run the standalone [driver](Run.ps1) with the [desktop build tools](../../../docs/guides/studio-desktop.md). It needs the existing Studio package, ZIP, local checker, [release catalog](../release.sha256), and the local [Studio Dozen](../../../render-review/studio-dozen/scenes.jsonl) and [demo](../../../render-review/studio-demos/scenes.jsonl) fixtures.

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\checks\StudioLive\Run.ps1
```

The driver checks all 22 desktop sources and 25 packaged files, including 12 ONNX models, against the frozen hashes. It verifies the folder and ZIP entries and checks that the local checker stays unchanged. It compiles the same desktop sources with [a separate entry point](StudioLive.cs) into a fresh `out/evaluations/studio/live-extra` subfolder. Each run writes `verified.txt`, `summary.txt`, `ticks.jsonl` and `decisions.jsonl`.

The harness calls [ReaderForm.Tick](../../desktop/ReaderForm.cs) directly at a nominal 110 ms interval. It supplies a new buffer on every acquisition, stamping unused alpha bytes so the confirmed exposure can be traced. Settled RGB pixels are repeated. An empty reference and the correct expected count are supplied. Partial arrival and removal frames paste a subset of the rendered die boxes onto the tray. There is no camera, live window painting, user profile or physical rolling motion.

## Normal priority

[Summary](../../out/evaluations/studio/live-extra/20261230-090113-692038c8/summary.txt) · [Decisions](../../out/evaluations/studio/live-extra/20261230-090113-692038c8/decisions.jsonl) · [Ticks](../../out/evaluations/studio/live-extra/20261230-090113-692038c8/ticks.jsonl)

The five fixed ashwood images come from the Studio Dozen test split. This post-freeze diagnostic reused those images. It adds no new accuracy samples. All 42 dice matched at 0.50 or greater box overlap with the correct type and value. Each row includes only its first decision, timed from the start of the settling segment. The run used Windows ML CPU on a Ryzen 7 5800.

| Throw in replay order | Dice | Mode | Total | Polls | Elapsed |
|---|---:|---|---:|---:|---:|
| 0000 | 6 | Lock | 35 | 12 | 1.50 s |
| 0002 | 6 | Lock | 27 | 12 | 1.44 s |
| 0001 | 12 | Automatic | 57 | 20 | 2.48 s |
| 0003 | 12 | Automatic | 91 | 18 | 2.26 s |
| 0004 | 6 | Automatic | 27 | 11 | 1.38 s |

- Twenty attempted polls acquired no frames while locked. New roll ignored four unchanged frames on each request, including after count changes. Read again reused the roll ID with a new exposure.
- Automatic mode cleared the prior total on the first poll of a different twelve-die layout and on partial removal. An empty tray withheld the total. Motion during an unfinished six-die read discarded it.
- In a separate demo check, only a 74 × 88 pixel patch over the d10 changed. The printed 4 became 0 and then 4 again. The prior total stayed visible for two polls and cleared on the third in each direction, about 0.24 s after the first changed image. The resulting totals were 40 → 46 → 40.

## Heavy contention

An [earlier run](../../out/evaluations/studio/live-extra/20261230-084430-472ca84b/ticks.jsonl) at below-normal priority reached the first two totals, then timed out after 45 seconds on 0001. Sixteen gaps exceeded the reader’s 800 ms stale-frame limit. The longest reached 3.09 s, compared with 158 ms in the normal run. Both priority and machine load changed. Adding `-BelowNormal` to the command changes priority alone. Sustained delays can still prevent a decision.
