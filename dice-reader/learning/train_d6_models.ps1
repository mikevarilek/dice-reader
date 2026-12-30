param([string]$Python="python", [switch]$Folds)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
$env:OPENBLAS_NUM_THREADS = '1'
New-Item -ItemType Directory -Path out -Force | Out-Null
function Invoke-MarkTraining([string]$Variant,[string]$Name,[string]$Holdout) {
    $options = @('--data',$Variant,'--out',"out/$Name.npz")
    if ($Holdout) { $options += @('--exclude',$Holdout) }
    & $Python -s -B -u learning/train_d6_marks.py @options
    if($LASTEXITCODE) { throw "Failed training $Name" }
    & $Python -s -B learning/export_onnx.py "out/$Name.npz"
    if($LASTEXITCODE) { throw "Failed exporting $Name" }
}
Invoke-MarkTraining mixed marks ''
if ($Folds) {
    Invoke-MarkTraining synthetic synthetic ''
    $groups=Import-Csv d6_centers.csv | Select-Object -ExpandProperty appearance -Unique
    foreach($group in $groups) {
        foreach($variant in 'real','mixed') {
            Invoke-MarkTraining $variant "$variant-$group" $group
        }
    }
}
& .\build.ps1
if ($Folds) { & .\out\Check.exe test real mixed synthetic trays }
else { & .\out\Check.exe test trays }
if ($LASTEXITCODE) { throw "Reader checks failed" }
