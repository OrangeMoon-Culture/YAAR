# Local physical ASCII source staging works around Windows CMake + Unicode roots.
# The cache and three junctions belong to this workspace. No recursive deletion.
[CmdletBinding()]
param(
    [switch]$Dev,
    [string]$Keys,
    [ValidatePattern('^[0-9]+\.[0-9]+\.[0-9]+$')][string]$FirmwareVersion=(Get-Content -LiteralPath (Join-Path $PSScriptRoot '../firmware/release.txt') -Raw).Trim(),
    [ValidateSet('AK50','EF47','AK50D','EF47D','AK50E','EF47E','C2','D2','E1','Both','All')][string]$Board='All',
    [switch]$BootOnly,
    [ValidateRange(1,64)][int]$Jobs=8,
    [switch]$Incremental,
    [switch]$RefreshDependencies
)
$ErrorActionPreference='Stop'
if ([bool]$Dev -eq [bool]$Keys) { throw 'Pass either -Dev for prototypes or -Keys <private directory>' }
$root=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$work=Join-Path $root '.work'
$record=Join-Path $work 'stageroot'
$utf8=[System.Text.UTF8Encoding]::new($false)
function Copy-YaarTree([string]$Source,[string]$Target) {
    & robocopy.exe $Source $Target /E /XJ /R:1 /W:1 /NFL /NDL /NP /NJH /NJS /XD .git .west __pycache__ | Out-Null
    if ($LASTEXITCODE -ge 8) {throw "Could not copy $Source"}
}
function New-YaarLink([string]$Name,[string]$Path) {
    $pathExpected=(Resolve-Path -LiteralPath $Path).Path
    $link=Join-Path $stageWork $Name
    if (-not (Test-Path -LiteralPath $link)) {
        New-Item -ItemType Junction -Path $link -Target $pathExpected | Out-Null
    }
    $node=Get-Item -LiteralPath $link -Force
    if ($node.LinkType -ne 'Junction' -or [string]$node.Target -ne $pathExpected) {
        throw "Unexpected staging link $link"
    }
}
foreach ($dependency in 'venv/Scripts/python.exe','z/zephyr/VERSION','z/bootloader/mcuboot/scripts/imgtool.py','tools/arm/bin/arm-none-eabi-gcc.exe') {
    if (-not (Test-Path -LiteralPath (Join-Path $work $dependency))) { throw "Missing .work/$dependency" }
}
if ($Keys) {
    $Keys=(Resolve-Path -LiteralPath $Keys).Path
    if ($Keys -match '[^\x00-\x7f]') {throw 'Use an ASCII path to the signing key directory'}
}
$temp=[IO.Path]::GetFullPath($env:TEMP).TrimEnd('\')
if ($temp -match '[^\x00-\x7f]') {throw 'Select an ASCII TEMP path for CMake'}
$stage=''
if (Test-Path -LiteralPath $record) {$stage=[IO.File]::ReadAllText($record).Trim()}
if (-not $stage -or -not (Test-Path -LiteralPath $stage)) {
    $stage=Join-Path $temp ('yr-'+[guid]::NewGuid().ToString('N').Substring(0,10))
    New-Item -ItemType Directory -Path $stage | Out-Null
    [IO.File]::WriteAllText((Join-Path $stage '.yaar-source'),$root,$utf8)
    [IO.File]::WriteAllText($record,$stage,$utf8)
}
if ((Split-Path -Parent $stage) -ne $temp -or (Split-Path -Leaf $stage) -notmatch '^yr-[a-zA-Z0-9_-]+$' -or
    (Get-Item -LiteralPath $stage -Force).LinkType -or
    [IO.File]::ReadAllText((Join-Path $stage '.yaar-source')).Trim() -ne $root) {throw 'Unexpected stage directory'}
$stageWork=Join-Path $stage '.work'
if (-not (Test-Path -LiteralPath $stageWork)){New-Item -ItemType Directory -Path $stageWork | Out-Null}
if ($Dev) {
    $devDir=Join-Path $work 'signing-dev'
    if (-not (Test-Path -LiteralPath $devDir)){New-Item -ItemType Directory -Path $devDir | Out-Null}
    New-YaarLink 'signing-dev' $devDir
}
New-YaarLink 'venv' (Join-Path $work 'venv')
New-YaarLink 'tools' (Join-Path $work 'tools')
if ($RefreshDependencies -or -not (Test-Path -LiteralPath (Join-Path $stage 'z/zephyr/VERSION'))) {
    Copy-YaarTree (Join-Path $work 'z') (Join-Path $stage 'z')
}
foreach($folder in 'firmware','tools') {Copy-YaarTree (Join-Path $root $folder) (Join-Path $stage $folder)}
$profileDir=Join-Path $stage 'client'
if(-not (Test-Path -LiteralPath $profileDir)){New-Item -ItemType Directory -Path $profileDir | Out-Null}
foreach($name in '__init__.py','models.py'){
    Copy-Item -LiteralPath (Join-Path $root "client/$name") -Destination (Join-Path $profileDir $name)
}
$previousBase=$env:ZEPHYR_BASE
$previousUtf8=$env:PYTHONUTF8
Push-Location -LiteralPath $stage
try {
    $env:ZEPHYR_BASE=Join-Path $stage 'z/zephyr'
    $env:PYTHONUTF8='1'
    $cli=@('tools/build_firmware.py','--version',$FirmwareVersion,'--jobs',"$Jobs")
    if($Dev){$cli+='--dev'}else{$cli+=@('--keys',$Keys)}
    if($Incremental){$cli+='--incremental'}
    $models=switch($Board){
        'All'  { 'AK50'; 'EF47'; 'AK50D'; 'EF47D'; 'AK50E'; 'EF47E' }
        'Both' { 'AK50'; 'EF47' }
        'C2'   { 'AK50'; 'EF47' }
        'D2'   { 'AK50D'; 'EF47D' }
        'E1'   { 'AK50E'; 'EF47E' }
        default { $Board }
    }
    if($BootOnly){$cli+=@('--only','boot')}
    $cli+=@($models)
    & (Join-Path $stageWork 'venv/Scripts/python.exe') @cli
    if ($LASTEXITCODE -ne 0) {throw "Firmware build failed ($LASTEXITCODE)"}
    if($BootOnly){Write-Host 'Bootloader build only';return}
    foreach ($model in $models) {
        $rel="images/$FirmwareVersion/$model"
        Copy-YaarTree (Join-Path $stageWork $rel) (Join-Path $work $rel)
        & (Join-Path $stageWork 'venv/Scripts/python.exe') tools/provision.py (Join-Path $work $rel) --verify
        if ($LASTEXITCODE -ne 0){throw "Verification failed: $model"}
    }
    Write-Host "Output: $work/images/$FirmwareVersion"
} finally {
    $env:ZEPHYR_BASE=$previousBase
    $env:PYTHONUTF8=$previousUtf8
    Pop-Location
}
