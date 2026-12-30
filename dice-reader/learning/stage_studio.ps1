param([switch]$Replace)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot)
$weights = Get-Content -Raw -LiteralPath "learning\studio_weights.json" | ConvertFrom-Json
$files = foreach ($key in 'shape','token','guard','refine','face','apex','alternate','arms','interior','small','oriented') {
    $stem = $weights.$key
    if (!$stem -or $stem -notmatch '^[a-z0-9-]+(/[a-z0-9-]+)?$') {
        throw "Missing or invalid Studio weight selection for $key"
    }
    foreach ($extension in 'onnx','check') {
        $source = Get-Item -LiteralPath "out\checkpoints\studio\$stem.$extension"
        $target = "out\$key.$extension"
        $hash = (Get-FileHash -LiteralPath $source.FullName).Hash
        if ((Test-Path -LiteralPath $target) -and (Get-FileHash -LiteralPath $target).Hash -ne $hash -and !$Replace) {
            throw "Different staged model at $target. Archive it before running again with -Replace."
        }
        [PSCustomObject]@{Source=$source.FullName; Target=$target; Hash=$hash}
    }
}
foreach ($pair in $files) {
    Copy-Item -LiteralPath $pair.Source -Destination $pair.Target
    if ((Get-FileHash -LiteralPath $pair.Target).Hash -ne $pair.Hash) {throw "Staged model differs from source"}
    Write-Host $pair.Target $pair.Hash
}
