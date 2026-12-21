param(
    [string]$GameDir='E:\miHoYo Launcher\games\PetitPlanet Game',
    [string]$Program='Yuchang-Standalone.exe'
)
$ErrorActionPreference='Stop'
$game=(Resolve-Path -LiteralPath $GameDir).Path
if(!(Test-Path -LiteralPath (Join-Path $game 'PetitPlanet.exe') -PathType Leaf)){throw 'PetitPlanet.exe missing'}
$kit=Join-Path $PSScriptRoot 'isolation-kit'
New-Item -ItemType Directory -Path $kit -Force | Out-Null
if((Get-Item -LiteralPath $kit).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Unexpected link'}
Copy-Item -LiteralPath (Join-Path $PSScriptRoot $Program) -Destination (Join-Path $kit 'Yuchang.exe') -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'sandbox-start.cmd') -Destination $kit -Force
if(Get-ChildItem -LiteralPath $kit -Force | Where-Object {$_.Name -notin @('Yuchang.exe','sandbox-start.cmd','sandbox_relay.py','relay2.py')}){throw 'Unexpected files in kit'}
$g=[Security.SecurityElement]::Escape($game)
$k=[Security.SecurityElement]::Escape($kit)
$xml=@"
<Configuration>
  <VGpu>Enable</VGpu>
  <Networking>Enable</Networking>
  <MemoryInMB>8192</MemoryInMB>
  <AudioInput>Disable</AudioInput>
  <ClipboardRedirection>Disable</ClipboardRedirection>
  <MappedFolders>
    <MappedFolder><HostFolder>$k</HostFolder><SandboxFolder>C:\YuchangKit</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>
    <MappedFolder><HostFolder>$g</HostFolder><SandboxFolder>C:\PondGame</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>
  </MappedFolders>
  <LogonCommand><Command>cmd.exe /d /c C:\YuchangKit\sandbox-start.cmd</Command></LogonCommand>
</Configuration>
"@
$file=Join-Path $PSScriptRoot 'Yuchang.wsb'
[xml]$config=$xml
$config.Save($file)
Write-Output $file
