# Standalone replay for the frozen Studio build. The normal build glob
# checks\*.cs deliberately excludes this subdirectory.
param([switch]$BelowNormal)
$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..\..')
try {
    $run = Join-Path 'out\evaluations\studio\live-extra' ([DateTime]::UtcNow.ToString('yyyyMMdd-HHmmss') + '-' + [guid]::NewGuid().ToString('N').Substring(0,8))
    New-Item -ItemType Directory -Path $run | Out-Null
    Write-Output "Replay folder $run"

    $manifest = 'checks\release.sha256'
    $catalog = (Get-FileHash -LiteralPath $manifest).Hash
    if ($catalog -ne '28883AD331FF4900AED297EBB72FAB4C805462CB540465D019A5C7C35BB20C03') {
        throw 'This replay requires the original Studio release catalog.'
    }
    $expected = @{}
    foreach ($line in Get-Content -LiteralPath $manifest) {
        if ($line -match '^([0-9a-f]{64})  (.+)$') { $expected.Add($Matches[2], $Matches[1]) }
    }
    $records = [Collections.Generic.List[string]]::new()
    # Freeze the five selected ashwood images and reference independently.
    $inputs = @{
        'studio-demos/scenes.jsonl' = 'F3C0CBFFB0FED6B2F7B6E6285A7BE6272ADE8964C1A8B3C0057434FFF8839C4E'
        'studio-dozen/scenes.jsonl' = '1C469BF4550D9BC19678D14FD193AC23DE13AE5EE67DC350BD655D44581CB5FF'
        'studio-dozen/trays/ashwood_000_empty.png' = 'CB65D792C0BC68AE13BA0E8A95119164D436346D99D31B6DAB000398C59E4231'
        'studio-dozen/trays/ashwood_tray_0000.png' = 'A87B366022ED394A327D874ED4EBDECB151A99B092DFBC080DA86D5139AB838E'
        'studio-dozen/trays/ashwood_tray_0001.png' = 'B0C773D9937CABF309D102839975912004582C01DE417DF96C4BBFDBE2A4E71C'
        'studio-dozen/trays/ashwood_tray_0002.png' = 'B2B02A3EDEE10A8DE459CD406EF0C4B26798949DD34D0C3D0E0B393A79A1D32B'
        'studio-dozen/trays/ashwood_tray_0003.png' = '802DF364717E281B1CA9FF9A47178D3E843B3B35CE8FA90937585B54369E3E0A'
        'studio-dozen/trays/ashwood_tray_0004.png' = '70AE4AEE7F278433FA1844F508BDBD61396BA6FEE37E48892D55295D267FDE45'
    }
    function Assert-StudioFile([string]$relative) {
        $digest = (Get-FileHash -LiteralPath $relative).Hash
        if ($digest -ne $expected[$relative]) { throw "Release mismatch in $relative" }
        $records.Add("$digest  $relative")
    }
    foreach ($key in $inputs.Keys) {
        $relative = "../render-review/$key"
        $expected.Add($relative, $inputs[$key])
        Assert-StudioFile $relative
    }
    $sources = @(Get-ChildItem -Path desktop\*.cs -File | Sort-Object Name)
    $sourceCatalog = @($expected.Keys | Where-Object { $_ -like 'desktop/*.cs' })
    if ($sources.Count -ne $sourceCatalog.Count) { throw 'Desktop source inventory changed.' }
    foreach ($source in $sources) { Assert-StudioFile ('desktop/' + $source.Name) }

    $package = 'out/releases/DiceReader-Studio-win-x64.zip'
    $expected[$package] = $expected['out/DiceReader-Studio-win-x64.zip']
    Assert-StudioFile $package
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = [IO.Compression.ZipFile]::OpenRead((Resolve-Path -LiteralPath $package).Path)
    try {
        $files = @($expected.Keys | Where-Object { $_ -like 'out/DiceReader/*' } | Sort-Object)
        foreach ($path in $files) {
            Assert-StudioFile $path
            $entry = $zip.GetEntry($path.Substring(4))
            if (!$entry) { throw "ZIP entry missing for $path" }
            $stream = $entry.Open()
            try { $digest = (Get-FileHash -InputStream $stream -Algorithm SHA256).Hash }
            finally { $stream.Dispose() }
            if ($digest -ne $expected[$path]) { throw "ZIP mismatch in $path" }
        }
    } finally { $zip.Dispose() }
    $models = @($files | Where-Object { $_ -like '*.onnx' })
    Write-Output "Verified $($sources.Count) desktop sources and $($files.Count) package files including $($models.Count) ONNX models in the folder and ZIP."
    $checker = (Get-FileHash -LiteralPath out\Check.exe).Hash
    $records.Add("$checker  out/Check.exe (before)")
    $records.Add("$catalog  $manifest")
    $records | Set-Content -LiteralPath "$run\verified.txt" -Encoding ASCII

    # Same compiler and Windows references as build.ps1, with a separate
    # entry point, no normal checker sources and a fresh output path.
    $csc = Get-ChildItem 'C:\Program Files\Microsoft Visual Studio\2022\*\MSBuild\Current\Bin\Roslyn\csc.exe','C:\Program Files (x86)\Microsoft Visual Studio\2022\*\MSBuild\Current\Bin\Roslyn\csc.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
    $metadata = Get-ChildItem 'C:\Program Files (x86)\Windows Kits\10\UnionMetadata\10.*\Windows.winmd' | Sort-Object FullName -Descending | Select-Object -First 1
    $fx = 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319'
    $facade = Get-ChildItem 'C:\Program Files (x86)\Reference Assemblies\Microsoft\Framework\.NETFramework\v4.*\Facades\System.Runtime.dll' | Sort-Object FullName -Descending | Select-Object -First 1
    if (!$csc -or !$metadata -or !$facade) { throw 'Install VS 2022 C# build tools and a Windows 10/11 SDK.' }
    $refs = @("/r:$($facade.FullName)", "/r:$($metadata.FullName)", "/r:$fx\System.Runtime.WindowsRuntime.dll", "/r:$fx\System.Runtime.InteropServices.WindowsRuntime.dll", "/r:$fx\System.Drawing.dll", "/r:$fx\System.Windows.Forms.dll", "/r:$fx\System.Web.Extensions.dll")
    $inputs = @($sources | ForEach-Object { $_.FullName })
    $exe = Join-Path $run 'StudioLive.exe'
    & $csc.FullName /nologo /langversion:latest /optimize+ /target:exe /main:Dice.StudioLive /platform:x64 "/out:$exe" @refs @inputs "$PSScriptRoot\StudioLive.cs"
    if ($LASTEXITCODE) { throw 'StudioLive build failed.' }
    $priority = if ($BelowNormal) { 'BelowNormal' } else { 'Normal' }
    & $exe $run $priority
    $status = $LASTEXITCODE
    foreach ($source in $sources) { Assert-StudioFile ('desktop/' + $source.Name) }
    foreach ($path in $files) { Assert-StudioFile $path }
    Assert-StudioFile $package
    if ((Get-FileHash -LiteralPath out\Check.exe).Hash -ne $checker) { throw 'The original checker changed during the run.' }
    Add-Content -LiteralPath "$run\verified.txt" -Encoding ASCII -Value 'Desktop sources, package, ZIP and original Check.exe verified again after replay.'
    if ($status) { throw "Replay returned $status. Inspect $run." }
} finally { Pop-Location }
