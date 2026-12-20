param(
  [Parameter(Mandatory=$true)][string]$Log,
  [Parameter(Mandatory=$true)][string]$Script,
  [string]$ScriptArgs = "",
  [int]$SleepSeconds = 3,
  [int]$Attempts = 60
)
# Generic wrapper: runs a Quad Cortex command and retries when another local session holds the device lock,
# when USB is re-enumerating, or when WASAPI 5+6 endpoints / CorOS negotiation are momentarily unavailable.
$root = $PSScriptRoot
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"
$argList = @()
if ($ScriptArgs.Trim().Length -gt 0) { $argList = $ScriptArgs.Trim() -split '\s+' }
for ($try = 0; $try -lt $Attempts; $try++) {
  & $py $Script @argList *> $Log
  $content = Get-Content -Raw -Encoding utf8 $Log -ErrorAction SilentlyContinue
  $retry = ($content -match 'Another local tool session') -or ($content -match 'WASAPI .* endpoint') -or ($content -match 'Device not found') -or ($content -match 'could not negotiate a valid CorOS') -or ($content -match 'did not confirm recall') -or ($content -match 'complete 4x8 preset') -or ($content -match 'did not supply its model catalog')
  if (-not $retry) {
    Write-Output ("ran on try " + $try)
    exit $LASTEXITCODE
  }
  Write-Output ("retry " + $try + " (device busy / USB re-enumerating)")
  Start-Sleep -Seconds $SleepSeconds
}
Write-Output "gave up after retries"
exit 1
