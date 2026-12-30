param([switch]$Replace)
$ErrorActionPreference='Stop'
Set-Location (Split-Path $PSScriptRoot)
$weights=[ordered]@{shape='adapt3\shape-all';token='adapt3\token-all';refine='refine3';guard='hard3'}
$files=foreach($key in $weights.Keys) {
    foreach($extension in 'onnx','check') {
        $source=Get-Item -LiteralPath "out\checkpoints\poly\$($weights[$key]).$extension"
        $target="out\$key.$extension"
        if((Test-Path -LiteralPath $target) -and (Get-FileHash $source.FullName).Hash -ne (Get-FileHash $target).Hash -and !$Replace) {
            throw "Staged model differs at $target. Preserve the original first and use -Replace."
        }
        [PSCustomObject]@{Source=$source.FullName;Target=$target}
    }
}
foreach($pair in $files) {
    Copy-Item -LiteralPath $pair.Source -Destination $pair.Target
    if((Get-FileHash $pair.Source).Hash -ne (Get-FileHash $pair.Target).Hash) {throw "Staged copy did not match"}
    Write-Host $pair.Target (Get-FileHash $pair.Target).Hash
}
