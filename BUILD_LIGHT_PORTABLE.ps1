param(
    [Parameter(Mandatory = $true)][string]$FullPortable,
    [string]$OutputRoot,
    [string]$PacksRoot,
    [string]$BaseUrl,
    [switch]$SkipPacks
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$version = (Get-Content -LiteralPath (Join-Path $projectRoot 'package.json') -Raw | ConvertFrom-Json).version
$full = [IO.Path]::GetFullPath($FullPortable)
if (-not (Test-Path -LiteralPath (Join-Path $full 'resources\app\main.cjs'))) {
    throw "No se encuentra un portable completo en $full"
}
if (-not $OutputRoot) { $OutputRoot = Join-Path (Split-Path -Parent $full) "Voice_Studio_by_LQTAC_Light_v$version" }
if (-not $PacksRoot) { $PacksRoot = Join-Path (Split-Path -Parent $full) "Voice_Studio_by_LQTAC_Packs_v$version" }
if (-not $BaseUrl) { $BaseUrl = "https://github.com/felixdroidhuerta/LQTAC_VS_Electron/releases/download/v$version" }
$light = [IO.Path]::GetFullPath($OutputRoot)
$packs = [IO.Path]::GetFullPath($PacksRoot)
if ($light.Equals($full, [StringComparison]::OrdinalIgnoreCase) -or
    $light.StartsWith($full + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase) -or
    $packs.Equals($full, [StringComparison]::OrdinalIgnoreCase) -or
    $packs.StartsWith($full + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'La salida debe estar fuera del portable completo.'
}
if (Test-Path -LiteralPath $light) { throw "La salida Light ya existe: $light" }
if (-not $SkipPacks -and (Test-Path -LiteralPath $packs)) { throw "La salida de paquetes ya existe: $packs" }

$excluded = @(
    (Join-Path $full 'resources\LQTAC_VS\runtime\.venv_qwen'),
    (Join-Path $full 'resources\LQTAC_VS\runtime\.venv'),
    (Join-Path $full 'resources\LQTAC_VS\runtime\.venv_melo'),
    (Join-Path $full 'resources\LQTAC_VS\runtime\.venv_qwen_export'),
    (Join-Path $full 'resources\LQTAC_VS\runtime\models'),
    (Join-Path $full 'resources\LQTAC_VS\runtime\openvoice'),
    (Join-Path $full 'resources\LQTAC_VS\data\voice_samples'),
    (Join-Path $full 'resources\app\data\outputs'),
    (Join-Path $full 'data'),
    (Join-Path $full 'resources\LQTAC_VS\logs'),
    (Join-Path $full 'resources\LQTAC_VS\downloads')
)
$excludedFiles = @('voice_profiles.json', '*.bak*', '*.pyc', '*.log', '.env*')
Write-Host "Creando Voice Studio Light en $light"
$arguments = @($full, $light, '/E', '/XJ', '/R:1', '/W:1', '/NFL', '/NDL', '/NJH', '/NJS', '/NP', '/XD') + $excluded + @('/XF') + $excludedFiles
& robocopy @arguments
if ($LASTEXITCODE -gt 7) { throw "Robocopy terminó con código $LASTEXITCODE" }

$basePython = Join-Path $light 'resources\LQTAC_VS\tools\python\Python311\python.exe'
$baseVenv = Join-Path $light 'resources\LQTAC_VS\runtime\.venv_light'
& $basePython -m venv $baseVenv
if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear Python base de Light.' }
& (Join-Path $baseVenv 'Scripts\python.exe') -m pip install edge-tts azure-cognitiveservices-speech gradio-client
if ($LASTEXITCODE -ne 0) { throw 'No se pudieron instalar las dependencias online.' }

$appRoot = Join-Path $light 'resources\app'
foreach ($file in @('main.cjs', 'preload.cjs', 'package.json')) {
    Copy-Item -LiteralPath (Join-Path $projectRoot $file) -Destination (Join-Path $appRoot $file) -Force
}
foreach ($directory in @('backend', 'src', 'assets', 'mcp')) {
    Copy-Item -LiteralPath (Join-Path $projectRoot $directory) -Destination $appRoot -Recurse -Force
}
foreach ($file in @('README.md', 'LIGHT.md')) {
    Copy-Item -LiteralPath (Join-Path $projectRoot $file) -Destination $light -Force
}
$profilePath = Join-Path $light 'resources\LQTAC_VS\config\voice_profiles.json'
Set-Content -LiteralPath $profilePath -Value '{}' -Encoding Ascii
New-Item -ItemType Directory -Force -Path (Join-Path $light 'resources\LQTAC_VS\data\voice_samples'), (Join-Path $light 'data\outputs'), (Join-Path $light 'data\projects'), (Join-Path $appRoot 'data\outputs') | Out-Null

if (-not $SkipPacks) {
    $python = Join-Path $full 'resources\LQTAC_VS\tools\python\Python311\python.exe'
    if (-not (Test-Path -LiteralPath $python)) { throw "Falta Python 3.11 en $full" }
    & $python (Join-Path $projectRoot 'backend\components.py') build --source $full --output $packs --base-url $BaseUrl --version $version
    if ($LASTEXITCODE -ne 0) { throw 'No se pudieron crear los paquetes opcionales.' }
    Copy-Item -LiteralPath (Join-Path $packs 'component_manifest.json') -Destination (Join-Path $appRoot 'component_manifest.json')
}

$readme = @"
Voice Studio Light v$version

Ejecuta LQTAC Voice Studio Electron.exe. La edición y las voces online funcionan con el runtime base.
Los motores Qwen/OpenVINO, Melo/OpenVoice y STT local se instalan desde Configuración.
La descarga de componentes requiere Internet. Los archivos se verifican con SHA-256 antes de instalarse.
"@
Set-Content -LiteralPath (Join-Path $light 'README_LIGHT.txt') -Value $readme -Encoding UTF8
if (-not $SkipPacks) {
    & $python (Join-Path $projectRoot 'backend\components.py') package-light --source $light --output $packs --version $version
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear el ZIP Light.' }
}
Write-Host "Voice Studio Light preparado: $light"
if (-not $SkipPacks) { Write-Host "Paquetes opcionales preparados: $packs" }
