$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$documentsRoot = Split-Path -Parent $projectRoot
$portableRoot = if ($args.Count -gt 0) { [IO.Path]::GetFullPath($args[0]) } else { Join-Path $documentsRoot 'LQTAC_Voice_Studio_Electron_Portable_v0.1.0' }
$appRoot = Join-Path $portableRoot 'resources\app'

if (-not (Test-Path -LiteralPath (Join-Path $appRoot 'main.cjs'))) {
    throw "No se encuentra una versión portable válida en: $portableRoot"
}

foreach ($file in @('main.cjs', 'preload.cjs', 'package.json')) {
    Copy-Item -LiteralPath (Join-Path $projectRoot $file) -Destination $appRoot -Force
}
foreach ($directory in @('backend', 'src', 'assets', 'mcp')) {
    Copy-Item -LiteralPath (Join-Path $projectRoot $directory) -Destination $appRoot -Recurse -Force
}
if (Test-Path -LiteralPath (Join-Path $projectRoot 'VOICE_STUDIO_MCP.cmd')) {
    Copy-Item -LiteralPath (Join-Path $projectRoot 'VOICE_STUDIO_MCP.cmd') -Destination $portableRoot -Force
}

$sttSource = Join-Path $projectRoot 'data\stt'
$sttTarget = Join-Path $portableRoot 'data\stt'
$fasterTarget = Join-Path $sttTarget 'faster\bin\lqtac-faster-whisper.exe'
# Sin base_library.zip el ejecutable de Faster Whisper existe pero no arranca.
$fasterLibrary = 'faster\bin\_internal\base_library.zip'
$sttComplete = (Test-Path -LiteralPath $fasterTarget) -and (Test-Path -LiteralPath (Join-Path $sttTarget $fasterLibrary))
if (-not $sttComplete) {
    if (Test-Path -LiteralPath (Join-Path $sttSource $fasterLibrary)) {
        # Robocopy omite los archivos iguales y conserva los modelos propios del portable.
        & robocopy $sttSource $sttTarget /E /XJ /R:1 /W:1 /NFL /NDL /NJH /NJS /NP /XD __pycache__ /XF whisper-bin-x64.zip
        if ($LASTEXITCODE -gt 7) { throw "Robocopy no pudo copiar los motores STT. Codigo: $LASTEXITCODE" }
        $global:LASTEXITCODE = 0
        Write-Host 'Motores STT independientes copiados al portable.' -ForegroundColor Green
    } else {
        Write-Warning "Faster Whisper no funcionara en el portable: falta $fasterLibrary tambien en $sttSource"
    }
}
if (Test-Path -LiteralPath (Join-Path $projectRoot 'README.md')) {
    Copy-Item -LiteralPath (Join-Path $projectRoot 'README.md') -Destination (Join-Path $portableRoot 'README.md') -Force
}

Write-Host "Aplicación portable actualizada en: $portableRoot" -ForegroundColor Green
Write-Host 'Los modelos y el runtime Python existentes se han conservado.'
