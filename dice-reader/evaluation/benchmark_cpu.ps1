# Compare the live callback and repeated tray inference on the same CPU.
# Start in a separate Windows PowerShell process. No system setting is changed.
param(
    [string]$Output = "out/evaluations/studio/cpu",
    [int[]]$Masks = @(65535,85,5,1),
    [switch]$LiveOnly
)
$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest
Set-Location (Split-Path -Parent $PSScriptRoot)
if (Test-Path -LiteralPath $Output) { throw 'Choose a fresh output directory' }
$hostProcess = [System.Diagnostics.Process]::GetCurrentProcess()
$original = $hostProcess.ProcessorAffinity
$checker = (Resolve-Path "out/evaluations/studio/release/weights/Check.exe").Path
$snapshot = Get-Content -Raw "out/evaluations/studio/release/weights.json" | ConvertFrom-Json
if ((Get-FileHash -LiteralPath $checker).Hash -ne $snapshot.files.'Check.exe') { throw "Checker changed" }
foreach ($record in (Get-Content checks/release.sha256)) {
    $hash,$file = $record -split "  ",2
    if ($file.StartsWith('out/DiceReader/') -and ((Get-FileHash -LiteralPath $file).Hash -ne $hash)) {
        throw "Changed release artifact $file"
    }
}
foreach ($mask in $Masks) {
    if ($mask -le 0 -or ($mask -band $original.ToInt64()) -ne $mask) { throw "Unavailable mask $mask on this host" }
}
$directory = (New-Item -ItemType Directory -Path $Output).FullName
try {
    foreach ($mask in $Masks) {
        # The child inherits this mask before it initializes the Windows ML runtime.
        $hostProcess.ProcessorAffinity = [IntPtr]$mask
        $n = [Convert]::ToString($mask,2).Replace('0','').Length
        $cases = if ($LiveOnly) { "live" } else { "live","perf" }
        foreach ($case in $cases) {
            $tag = "$case-$mask"
            $log = Join-Path $directory "$tag.log"
            $err = Join-Path $directory "$tag.err"
            $p = Start-Process -FilePath $checker -ArgumentList $case -PassThru -WindowStyle Hidden -WorkingDirectory (Get-Location).Path -RedirectStandardOutput $log -RedirectStandardError $err
            # Windows PowerShell can release the handle before ExitCode is read.
            $null = $p.Handle
            $startMask = $p.ProcessorAffinity.ToInt64()
            if (!$p.WaitForExit(240000)) {
                # Only the benchmark child launched above is subject to the time limit.
                if (!$p.HasExited) { $p.Kill() }
                $p.WaitForExit()
                Write-Output "$tag exceeded four minutes"
                $p.Dispose()
                continue
            }
            $p.WaitForExit()
            if ($startMask -ne $mask) { throw "Expected $mask but got $startMask" }
            if ($null -eq $p.ExitCode) { throw "Missing exit status for $tag" }
            Write-Output "$case mask $startMask, $n logical processors, exit $($p.ExitCode)"
            Get-Content -LiteralPath $log
            if ($p.ExitCode -ne 0) { Get-Content -LiteralPath $err -Tail 6 }
            $p.Dispose()
        }
    }
} finally {
    $hostProcess.ProcessorAffinity = $original
    $hostProcess.Dispose()
}
