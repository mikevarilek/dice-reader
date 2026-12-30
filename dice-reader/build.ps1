param([switch]$ChecksOnly)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$csc = Get-ChildItem 'C:\Program Files\Microsoft Visual Studio\2022\*\MSBuild\Current\Bin\Roslyn\csc.exe','C:\Program Files (x86)\Microsoft Visual Studio\2022\*\MSBuild\Current\Bin\Roslyn\csc.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
$metadata = Get-ChildItem 'C:\Program Files (x86)\Windows Kits\10\UnionMetadata\10.*\Windows.winmd' | Sort-Object FullName -Descending | Select-Object -First 1
$fx = 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319'
if (!$csc -or !$metadata) { throw 'Install VS 2022 C# build tools and a Windows 10/11 SDK.' }
New-Item -ItemType Directory -Force -Path out | Out-Null
$facade = Get-ChildItem 'C:\Program Files (x86)\Reference Assemblies\Microsoft\Framework\.NETFramework\v4.*\Facades\System.Runtime.dll' | Sort-Object FullName -Descending | Select-Object -First 1
$refs = @("/r:$($facade.FullName)", "/r:$($metadata.FullName)", "/r:$fx\System.Runtime.WindowsRuntime.dll", "/r:$fx\System.Runtime.InteropServices.WindowsRuntime.dll", "/r:$fx\System.Drawing.dll", "/r:$fx\System.Windows.Forms.dll", "/r:$fx\System.Web.Extensions.dll")
& $csc.FullName /nologo /langversion:latest /optimize+ /target:exe /main:Dice.Check /platform:x64 /out:out\Check.exe @refs desktop\*.cs checks\*.cs
if ($LASTEXITCODE) { throw 'Check build failed' }

if ($ChecksOnly) { return }
$models = 'marks','shape','refine','token','guard','face','apex','alternate','arms','interior','small','oriented'
foreach ($name in $models) {
    if (!(Test-Path -LiteralPath "out\$name.onnx")) {
        throw "Missing out/$name.onnx. See STUDIO.md and learning/stage_studio.ps1 before building the desktop package."
    }
}
$app = 'out\DiceReader'
New-Item -ItemType Directory -Force -Path "$app\sample" | Out-Null
& $csc.FullName /nologo /langversion:latest /optimize+ /target:winexe /platform:x64 "/out:$app\DiceReader.exe" @refs desktop\*.cs
if ($LASTEXITCODE) { throw 'Desktop build failed' }
$trays = '..\render-review\numbered-d6\trays'
Copy-Item -LiteralPath "$trays\wood_empty.png" -Destination "$app\sample\empty.png"
Copy-Item -LiteralPath "$trays\wood_tray_003.png" -Destination "$app\sample\roll.png"
$poly = '..\render-review\studio-demos\trays'
foreach ($name in $models) {
    Copy-Item -LiteralPath "out\$name.onnx" -Destination $app
}
Copy-Item -LiteralPath "$poly\empty.png" -Destination "$app\sample\mixed-empty.png"
Copy-Item -LiteralPath "$poly\aurora_startup.png" -Destination "$app\sample\mixed.png"
Copy-Item -LiteralPath "$poly\aurora_diagnostic.png" -Destination "$app\sample\review.png"
Copy-Item -LiteralPath .\QUICKSTART.txt -Destination $app
New-Item -ItemType Directory -Force -Path "$app\RollLab" | Out-Null
foreach ($file in 'rolllab.json','tray.png','set0.png','set1.png','set2.png','set3.png') {
    Copy-Item -LiteralPath "out\RollLab\$file" -Destination "$app\RollLab"
}
