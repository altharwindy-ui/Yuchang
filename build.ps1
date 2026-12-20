param(
    [string]$MaaHome=$env:MAAPETIT_HOME,
    [string]$TkHome=$env:YUCHANG_TK_HOME
)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
if(!$MaaHome){$MaaHome=Join-Path $env:APPDATA 'HeyboxDesktop/desktop/extension-artifacts/package-local/ai-desktop.maa-petit/maa-petit'}
if(!$TkHome){$TkHome=Join-Path $env:LOCALAPPDATA 'Programs/CodexPythonRuntime'}
if(!(Test-Path "$TkHome/DLLs/_tkinter.pyd")){$TkHome= & py -3.12 -c 'import sys;print(sys.base_prefix)'}
$crt=$env:YUCHANG_CRT
if(!$crt){
    $crt=(Get-ChildItem "${env:ProgramFiles(x86)}\Microsoft Visual Studio\*\*\VC\Redist\MSVC\*\x64\Microsoft.VC*.CRT" -Directory | Sort-Object FullName -Descending | Select-Object -First 1).FullName
}
if(!$crt){throw 'Set YUCHANG_CRT to the x64 VC Redist CRT directory.'}
$payload=Join-Path $PSScriptRoot 'pond.zip'
& "$MaaHome/python/python.exe" bundle.py $MaaHome $TkHome $payload $crt
if($LASTEXITCODE){throw 'Payload build failed'}
& "$env:windir\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /optimize+ /platform:x64 /r:System.IO.Compression.dll /r:System.Windows.Forms.dll /resource:pond.zip,pond.zip /out:Yuchang-Standalone.exe Launcher.cs
if($LASTEXITCODE){throw 'Compilation failed'}
Remove-Item -LiteralPath $payload
Get-Item .\Yuchang-Standalone.exe | Select-Object Name,Length

