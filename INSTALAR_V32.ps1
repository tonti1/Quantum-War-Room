param([string]$Destino="D:\tradingBot")
$ErrorActionPreference = 'Stop'
$Source = (Resolve-Path $PSScriptRoot).Path
if (-not (Test-Path $Destino)) { throw "No existe la carpeta de proyecto: $Destino" }
$Target = (Resolve-Path $Destino).Path
if ($Source.TrimEnd('\') -ieq $Target.TrimEnd('\')) {
    throw "La fuente y destino son el mismo directorio. Extrae el ZIP FUERA de D:\tradingBot."
}
# Si el instalador quedó en la carpeta raíz del ZIP, ubicar el código.
if (-not (Test-Path (Join-Path $Source 'worker.py'))) {
    $Source = Join-Path $Source 'Quantum_War_Room_V3_2'
}
if (-not (Test-Path (Join-Path $Source 'worker.py'))) { throw 'Falta worker.py en la extracción. Extrae el ZIP completo.' }
$Backup = Join-Path $Target ("backup_codigo_v32_" + (Get-Date -Format 'yyyyMMdd_HHmmss'))
New-Item -ItemType Directory -Force -Path $Backup | Out-Null
$Ignore = @('.env','.venv','state.db','ui_preferences.json','data','reports','logs','__pycache__','.pytest_cache','INSTALAR_V32.ps1','INSTALAR_V32.bat')
Get-ChildItem -LiteralPath $Source -File | Where-Object { $Ignore -notcontains $_.Name -and $_.Name -notlike '_*' } | ForEach-Object {
    $DestFile = Join-Path $Target $_.Name
    if (Test-Path -LiteralPath $DestFile) { Copy-Item -LiteralPath $DestFile -Destination (Join-Path $Backup $_.Name) -Force }
    Copy-Item -LiteralPath $_.FullName -Destination $DestFile -Force
}
$Tests = Join-Path $Target 'tests'
if (Test-Path $Tests) { Move-Item -LiteralPath $Tests -Destination (Join-Path $Backup 'tests') }
Copy-Item -LiteralPath (Join-Path $Source 'tests') -Destination $Tests -Recurse -Force
Write-Host "Código V3.2 instalado. Copia de seguridad de código: $Backup" -ForegroundColor Green
Write-Host 'NO se tocaron .env, .venv, state.db, ui_preferences.json, data, reports ni logs.'
Write-Host 'Comprueba: .\.venv\Scripts\python.exe -m pytest -q'
