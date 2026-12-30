# CPU timing on the Windows release

These are controlled timing checks on **one** AMD Ryzen 7 5800 machine with 8 cores and 16 logical processors. They show whether the reader keeps up when Windows schedules it on fewer processors. They cannot predict the speed of other CPUs. In particular, Windows ML still detected the full physical machine when the process was restricted. Runtime thread scheduling on a native two- or four-core machine could differ considerably.

[Check the script](../../dice-reader/evaluation/benchmark_cpu.ps1) · [Sequence design](roll-sequences.md) · [Full results](studio-results.md)

## Inputs

The checker executable comes from the recorded release snapshot. All model files and app assets were compared with the shipping digests. Windows ML runs CPU inference. No physical webcam or network stream is involved. The child process inherits a restricted mask before startup. This changes no system-wide setting. Each checker run loads its models afresh.

- **Live** feeds successive copies of the six-die demo at 1200 × 800, then two identical sets side by side at 2400 × 800. Time to lock includes settling, motion checks and confirmation over several frames. The test stops after a failure. The camera driver and painting are excluded.
- **Perf** changes the size of the same six-die PNG and matching empty tray. The frames are resampled inputs. It times 12 single-frame tray analyses per size following two warmups. It does not include the rest of the live loop. A separate [native render study](../../render-review/studio-native.html) checks recognition when image detail changes.
- **Masks** are decimal bitsets of the logical processors allowed for the checker. 65535 selects the 16 available threads. 85 allows processors 0, 2, 4 and 6. 5 allows 0 and 2. 1 allows only processor 0. The script refuses unavailable masks.

## Measurements

| Logical processors allowed | Lock with 6 dice | Lock with 12 dice | 720p single | 1080p single | 2160p single |
|---:|---:|---:|---:|---:|---:|
| 16 | 1.34 s | 2.15 s | 272 ms | 280 ms | 328 ms |
| 4 | 3.80 s | 8.14 s | 1,420 ms | 1,226 ms | 1,403 ms |
| 2 | 9.46 s | 18.14 s | 3,964 ms | 4,902 ms | 5,182 ms |
| 1 | Timeout after 30 s | Skipped | 2,938 ms | 2,858 ms | 3,235 ms |

The single-frame check returned the expected total in all 12 measured attempts per size and mask. The single-processor condition still failed the live lock test with a longest polling gap of 1,609 ms. In this run, the single-frame median time was actually higher with two processors than one. This reinforces the limits of artificially restricting a threaded runtime. Do not treat these figures as hardware rankings. They are from a single repeat series on one computer.

The live check compares full layouts and the expected totals of 40 and 80. A long callback can be mistaken for a stale camera stream. The existing protection discards an unfinished decision across a gap longer than 800 ms. On the two-processor limit the longest observed gaps were already 779 ms and 775 ms. In a separate [contention check](../../dice-reader/checks/StudioLive/README.md) sustained gaps prevented the reader from locking. A stable decision is separate from an accurate one.

The [original measurements](../../dice-reader/out/evaluations/studio/cpu) are per-process logs. The first script captured the checker output, but its parent PowerShell process failed to retain the exit code after the child ended. The current script caches the handle, checks the exit code explicitly and records a four-minute limit per child. Read the actual result and timeout lines in the logs. Timing varies with background load, scheduling and processor speed.

A [second live run](../../dice-reader/out/evaluations/studio/cpu-live.log) confirmed the result with exit codes. On 16, four and two logical processors the checker exited successfully. It locked the six-die roll in 1.35, 3.47 and 8.51 seconds respectively and the twelve-die roll in 2.33, 7.73 and 15.48 seconds. On one logical processor it exited with code 1 after 30.54 seconds. The longest polling gap was 1.47 seconds. Both single-processor runs failed on six dice, so neither reached twelve.

## Reproduction

From dice-reader use 64-bit Windows PowerShell. Choose a new directory for each run. The following assumes the masks above are available. Use -LiveOnly to skip the resolution benchmark. To test a different mask, supply -Masks in a PowerShell session. The original affinity is restored even if the command fails.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\evaluation\benchmark_cpu.ps1 -Output out/evaluations/studio/cpu-new
~~~
