# Run after the host C tests and a local development build.
[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Push-Location $root
try {
    $py=(Resolve-Path '.work/venv/Scripts/python.exe').Path
    $env:PYTHONUTF8='1'
    $log=Join-Path $root '.work/service-local.log'
    $device=Join-Path $root '.work/service-firmware.log'
    & $py -m unittest -v tests.test_station tests.test_exchange tests.test_factory tests.test_http.TestHTTP.test_published_images tests.test_http.TestHTTP.test_session_isolation_and_inputs tests.test_http.TestHTTP.test_two_demo_views > $log 2>&1
    if ($LASTEXITCODE -ne 0){Get-Content $log -Tail 40;throw 'Service tests failed'}
    & wsl.exe -d Ubuntu -- python3 -m unittest -v tests.test_http.TestHTTP.test_device_to_sqlite > $device 2>&1
    if ($LASTEXITCODE -ne 0){Get-Content $device -Tail 40;throw 'C device / HTTP tests failed'}
    $lines=Get-Content $log,$device
    if($lines -match 'skipped'){throw 'Run tests/native.sh and build all four targets before this suite'}
    $lines=$lines | Where-Object {$_ -match '^test_|^Ran|^OK'} | ForEach-Object {$_ -replace ' in [0-9.]+s$',''}
    $lines
    [IO.File]::WriteAllText((Join-Path $root 'verification/service.txt'),($lines -join [char]10)+[char]10,[Text.UTF8Encoding]::new($false))
} finally {
    Pop-Location
}
