$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$payload=Join-Path $PSScriptRoot 'pond.zip'
$stream=[IO.File]::Create($payload)
$zip=[IO.Compression.ZipArchive]::new($stream,[IO.Compression.ZipArchiveMode]::Create)
try {
    foreach($name in @('console.py','index.html','pond.py','fishing.py','settings.py','terrain.py','satiety.py','digits.npz','sit.png')){
        [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip,(Join-Path $PSScriptRoot $name),$name,[IO.Compression.CompressionLevel]::Optimal)
    }
} finally { $zip.Dispose(); $stream.Dispose() }
& "$env:windir\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /optimize+ /platform:anycpu /r:System.IO.Compression.dll /r:System.Windows.Forms.dll /resource:pond.zip,pond.zip /out:Yuchang.exe Launcher.cs
if($LASTEXITCODE){throw 'Compilation failed'}
Remove-Item -LiteralPath $payload
Get-Item -LiteralPath .\Yuchang.exe | Select-Object Name,Length

