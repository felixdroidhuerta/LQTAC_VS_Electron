param(
    [Parameter(Mandatory = $true)][string]$PacksRoot,
    [string]$Repository = 'felixdroidhuerta/LQTAC_VS_Electron',
    [switch]$ValidateOnly,
    [switch]$Publish
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$version = (Get-Content -LiteralPath (Join-Path $projectRoot 'package.json') -Raw | ConvertFrom-Json).version
$tag = "v$version"
$packs = [IO.Path]::GetFullPath($PacksRoot)
$manifestFile = Join-Path $packs 'component_manifest.json'
$hashFile = Join-Path $packs 'SHA256SUMS_LIGHT.json'
if (-not (Test-Path -LiteralPath $manifestFile) -or -not (Test-Path -LiteralPath $hashFile)) {
    throw 'Faltan el manifiesto o los hashes de Voice Studio Light.'
}
$manifest = Get-Content -LiteralPath $manifestFile -Raw | ConvertFrom-Json
$hashes = Get-Content -LiteralPath $hashFile -Raw | ConvertFrom-Json
if ($manifest.version -ne $version -or $manifest.base_url -notmatch "/$tag/?$") {
    throw 'La versión o la URL del manifiesto no coincide con package.json.'
}
$assets = @()
foreach ($component in $manifest.components.PSObject.Properties) {
    foreach ($archive in $component.Value.archives) {
        $file = Join-Path $packs $archive.name
        if (-not (Test-Path -LiteralPath $file)) { throw "Falta $file" }
        $item = Get-Item -LiteralPath $file
        if ($item.Length -ne [int64]$archive.size -or (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant() -ne $archive.sha256) {
            throw "El hash o tamaño de $file no coincide con el manifiesto."
        }
        $assets += $file
    }
}
$lightZip = Join-Path $packs "Voice_Studio_by_LQTAC_Light_v$version.zip"
if (-not (Test-Path -LiteralPath $lightZip)) { throw "Falta $lightZip" }
$expected = $hashes.PSObject.Properties[$(Split-Path -Leaf $lightZip)].Value
if (-not $expected -or (Get-FileHash -LiteralPath $lightZip -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected.sha256) {
    throw 'El hash del ZIP Light no coincide con SHA256SUMS_LIGHT.json.'
}
$assets += $lightZip, $manifestFile, $hashFile
foreach ($asset in $assets) {
    if ((Get-Item -LiteralPath $asset).Length -ge 2GB) { throw "GitHub no admite este archivo de 2 GiB o más: $asset" }
}
if ($ValidateOnly) {
    Write-Host "Validados $($assets.Count) archivos para la Release $tag. No se ha subido nada."
    return
}
$existing = & gh release view $tag --repo $Repository --json isDraft --jq '.isDraft' 2>$null
if ($LASTEXITCODE -eq 0 -and $existing -ne 'true') { throw "La Release $tag ya está publicada; no se modificarán sus archivos." }
if ($LASTEXITCODE -ne 0) {
    & gh release create $tag --repo $Repository --target main --draft --title "Voice Studio by LQTAC $tag" --notes 'Voice Studio Light y paquetes locales opcionales. Descarga el ZIP Light; los motores se instalan desde Configuración.'
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear el borrador de Release.' }
}
& gh release upload $tag @assets --repo $Repository
if ($LASTEXITCODE -ne 0) { throw 'No se pudieron subir todos los archivos de Light.' }
if ($Publish) {
    & gh release edit $tag --repo $Repository --draft=false
    if ($LASTEXITCODE -ne 0) { throw 'Los archivos se subieron, pero no se pudo publicar la Release.' }
}
Write-Host "Voice Studio Light preparado en la Release $tag. Publicado: $([bool]$Publish)"
