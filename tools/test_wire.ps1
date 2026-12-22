[CmdletBinding()]
param([string]$FirmwareVersion=(Get-Content -LiteralPath (Join-Path $PSScriptRoot '../firmware/release.txt') -Raw).Trim())
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Push-Location $root
$originalImages=$env:YAAR_IMAGES
try {
    $env:YAAR_IMAGES=(Resolve-Path (Join-Path '.work/images' $FirmwareVersion)).Path
    $lines=& node --test --test-reporter=tap tests/web.mjs
    if($LASTEXITCODE -ne 0){ $lines; throw 'Protocol tests failed' }
    $results=$lines | Where-Object {$_ -match '^(ok |# (tests|pass|fail|skipped) )'}
    $report=@("Node $(node -v) / WASM $( (Get-FileHash 'web/bench.wasm').Hash.ToLowerInvariant() )","Firmware $FirmwareVersion")+$results
    [IO.File]::WriteAllText((Join-Path $root 'verification/browser-protocol.txt'),($report -join [char]10)+[char]10,[Text.UTF8Encoding]::new($false))
    $report
} finally {
    $env:YAAR_IMAGES=$originalImages
    Pop-Location
}
