$ErrorActionPreference='Stop'
$file=Join-Path $env:SystemRoot 'System32\drivers\etc\hosts'
$encoding=[Text.Encoding]::GetEncoding(28591)
$before=$encoding.GetString([IO.File]::ReadAllBytes($file))
$after=[regex]::Replace($before,'(?m)^127\.0\.0\.1 yuchang\.com # Yuchang local console\r?\n?','')
if ($before -ne $after) {
    [IO.File]::WriteAllBytes($file,$encoding.GetBytes($after))
    Write-Output 'Removed Yuchang local mapping.'
}
