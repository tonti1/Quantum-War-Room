param([string]$Destino='D:\tradingBot')
$ErrorActionPreference = 'Stop'
$Source = [System.IO.Path]::GetFullPath($PSScriptRoot).TrimEnd('\')
if (-not (Test-Path -LiteralPath $Destino -PathType Container)) { throw "No existe destino: $Destino" }
$Target = [System.IO.Path]::GetFullPath((Resolve-Path -LiteralPath $Destino).Path).TrimEnd('\')
if ($Source -ieq $Target -or $Source.StartsWith($Target + '\',[System.StringComparison]::OrdinalIgnoreCase) -or $Target.StartsWith($Source + '\',[System.StringComparison]::OrdinalIgnoreCase)) {
    throw 'Extrae Quantum War Room V3.3 FUERA de D:\tradingBot. Fuente y destino no pueden ser el mismo directorio ni carpetas anidadas.'
}
if (-not (Test-Path -LiteralPath (Join-Path $Source 'worker.py'))) { throw 'No se encontro worker.py; vuelve a extraer el ZIP completo.' }
if (-not (Test-Path -LiteralPath (Join-Path $Source 'train_risk_recovery.py'))) { throw 'El ZIP no contiene el modulo nuevo.' }
$Backup = Join-Path $Target ('backup_codigo_v33_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
New-Item -ItemType Directory -Path $Backup -Force | Out-Null
$Ignore = @('.env','.venv','state.db','ui_preferences.json','data','reports','logs','__pycache__','.pytest_cache','INSTALAR_V33.ps1','INSTALAR_V33.bat','INSTALAR_V32.ps1','INSTALAR_V32.bat','INICIAR_WINDOWS.bat')
try {
    Get-ChildItem -LiteralPath $Source -File | Where-Object { $Ignore -notcontains $_.Name } | ForEach-Object {
        $destFile=Join-Path $Target $_.Name
        if (Test-Path -LiteralPath $destFile) { Copy-Item -LiteralPath $destFile -Destination (Join-Path $Backup $_.Name) -Force }
        Copy-Item -LiteralPath $_.FullName -Destination $destFile -Force
    }
    $testPath=Join-Path $Target 'tests'
    if (Test-Path -LiteralPath $testPath) {
        Copy-Item -LiteralPath $testPath -Destination (Join-Path $Backup 'tests') -Recurse -Force
        Remove-Item -LiteralPath $testPath -Recurse -Force
    }
    Copy-Item -LiteralPath (Join-Path $Source 'tests') -Destination $testPath -Recurse -Force
    Write-Host 'OK: V3.3 instalada; archivos de pruebas reemplazados sin mezclar versiones.' -ForegroundColor Green
    Write-Host "Copia de codigo anterior: $Backup"
    Write-Host 'No se modificaron .env, .venv, state.db, ui_preferences.json, data, reports, logs ni Obsidian.'
    Write-Host 'Ejecuta: .\.venv\Scripts\python.exe -m pytest -q'
} catch {
    Write-Host 'Error en instalacion; revisa la copia de seguridad del codigo.' -ForegroundColor Red
    throw
}
