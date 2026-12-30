# Exercise the exact desktop assembly, without a second copy of the inference rules.
[CmdletBinding()]
param(
    [int]$Seed = 642193,
    [ValidateRange(1,2000)][int]$Rolls = 240,
    [string]$Output = 'out\evaluations\studio\practice.csv'
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Set-Location (Split-Path -Parent $PSScriptRoot)
if (!$([Environment]::Is64BitProcess) -or $PSVersionTable.PSEdition -ne 'Desktop') {
    throw 'Run using 64-bit Windows PowerShell.'
}
if (Test-Path -LiteralPath $Output) { throw "Use a fresh output path for $Output" }
foreach ($rec in (Get-Content -LiteralPath checks\release.sha256)) {
    $hash, $name = $rec -split '  ',2
    if ($name.StartsWith('out/DiceReader/')) {
        if ((Get-FileHash -Algorithm SHA256 -LiteralPath $name).Hash -ne $hash) {
            throw "Changed release artifact $name"
        }
    }
}
$folder = (Resolve-Path out\DiceReader).Path
$desktop = [Reflection.Assembly]::LoadFrom((Join-Path $folder 'DiceReader.exe'))
$lab = [Activator]::CreateInstance($desktop.GetType('Dice.RollLab',$true),[object[]]@("$folder\RollLab"))
$cameraType = $desktop.GetType('Dice.LabCamera',$true)
$cameras = [Enum]::GetValues($cameraType)
$sceneType = $desktop.GetType('Dice.LabScene',$true)
$reader = [Activator]::CreateInstance($desktop.GetType('Dice.PolyReader',$true),[object[]]@($folder))
$dest = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Output)
[IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($dest)) | Out-Null
$exact = 0
$trial = 0
try {
    $file = [IO.File]::Open($dest,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::Read)
    $csv = [IO.StreamWriter]::new($file)
    try {
        $csv.WriteLine('roll,seed,capture,style,n,width,camera,true_total,total,outcome,matched,held,wrong,missed,extra,ms,dice')
        for ($idx = 0; $idx -lt $Rolls; $idx++) {
            # Six or twelve dice. Each block covers mixed colors and all four single finishes.
            $n = 1 + $idx % 2
            $counts = [int[]]@($n,$n,$n,$n,$n,$n)
            $finish = [int][Math]::Floor(($idx % 10)/2) - 1
            $name = if ($finish -lt 0) { 'Mixed' } else { $lab.Names[$finish] }
            $rng = [Random]::new($Seed+$idx)
            $faces = $lab.Choose($rng,$counts,$finish,$null)
            $original = $lab.Compose($rng,$faces)
            # Replace the automatic noise seed only, preserving the entire rendered image.
            $sensor = $rng.Next()
            $scene = [Activator]::CreateInstance($sceneType,[object[]]@($original.Image,$original.Empty,$original.Dice,$sensor))
            foreach ($half in @($false,$true)) {
                foreach ($camera in $cameras) {
                    $r = $scene.Read($reader,$half,$camera)
                    $trial++
                    $outcome = if ($r.Exact) { $exact++; 'exact' } elseif ($null -ne $r.Reader.Total) { 'wrong' } else { 'held' }
                    $results = @{Match=0;Check=0;Wrong=0;Missed=0;Extra=0}
                    $notes = foreach ($item in $r.Rows) {
                        $label = $item.Verdict.ToString()
                        $results[$label]++
                        $die = if ($null -eq $item.Actual) { '-' } else { 'd{0}={1}' -f $item.Actual.Face.sides,$item.Actual.Face.value }
                        $prediction = if ($item.Seen -and $item.Seen.Accepted) { 'd{0}={1}' -f $item.Seen.Sides,$item.Seen.Guess } else { '?' }
                        "$die/$label/$prediction"
                    }
                    $csv.WriteLine((@(($idx+1),($Seed+$idx),$sensor,$name,$r.Count,$r.Image.W,$camera,
                        $r.TrueTotal,$r.Reader.Total,$outcome,$results.Match,$results.Check,$results.Wrong,
                        $results.Missed,$results.Extra,$r.Milliseconds,($notes -join ' ')) -join ','))
                }
            }
            $csv.Flush()
            if (($idx+1) % 10 -eq 0 -or ($idx+1) -eq $Rolls) {
                Write-Output "$($idx+1) of $Rolls rolls, $exact exact in $trial paired views"
            }
        }
    } finally { $csv.Dispose() }
} finally { $reader.Dispose() }
Import-Csv -LiteralPath $dest | Group-Object n,width,camera | ForEach-Object {
    $nExact = @($_.Group | Where-Object outcome -eq exact).Length
    $nWrong = @($_.Group | Where-Object outcome -eq wrong).Length
    $nHeld = $_.Count - $nExact - $nWrong
    Write-Output "$($_.Name)   $nExact exact, $nWrong wrong, $nHeld withheld"
}
