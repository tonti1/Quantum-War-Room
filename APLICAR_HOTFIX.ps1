param(
    [string]$Destino = "D:\tradingBot"
)
$ErrorActionPreference = 'Stop'
$files = @('worker.py', 'pytest.ini', 'conftest.py')
$files += (Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'tests') -Filter '*.py' -File | ForEach-Object { Join-Path 'tests' $_.Name })
if (!(Test-Path -LiteralPath (Join-Path $Destino 'app.py'))) {
    throw "No existe app.py en '$Destino'. Indica la carpeta correcta mediante -Destino."
}
$base = $PSScriptRoot
$backup = Join-Path $Destino ('backup_hotfix_v311_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
New-Item -ItemType Directory -Path $backup -Force | Out-Null
foreach ($file in $files) {
    $source = Join-Path $base $file
    $target = Join-Path $Destino $file
    if (!(Test-Path -LiteralPath $source)) { throw "Falta archivo del hotfix: $source" }
    $old = Join-Path $backup $file
    New-Item -ItemType Directory -Path (Split-Path $old) -Force | Out-Null
    if (Test-Path -LiteralPath $target) { Copy-Item -LiteralPath $target -Destination $old -Force }
    New-Item -ItemType Directory -Path (Split-Path $target) -Force | Out-Null
    Copy-Item -LiteralPath $source -Destination $target -Force
    Write-Host "Actualizado: $file"
}
Write-Host "Copias de los archivos anteriores: $backup"
Write-Host 'No se tocaron .env, .venv, state.db, data/, reports/ ni Obsidian.'
