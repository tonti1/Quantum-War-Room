param([string]$Destino='D:\tradingBot')
$ErrorActionPreference='Stop'
$Source=[IO.Path]::GetFullPath($PSScriptRoot).TrimEnd('\')
if (-not (Test-Path -LiteralPath $Destino -PathType Container)) { throw "No existe el destino $Destino" }
$Target=[IO.Path]::GetFullPath((Resolve-Path -LiteralPath $Destino).Path).TrimEnd('\')
if ($Source -ieq $Target -or
    $Source.StartsWith($Target+'\',[StringComparison]::OrdinalIgnoreCase) -or
    $Target.StartsWith($Source+'\',[StringComparison]::OrdinalIgnoreCase)) {
    throw 'Extrae este paquete en Descargas, fuera de D:\tradingBot. No copies archivos sobre sí mismos.'
}
foreach($name in @('worker.py','campaign_launch.py','synthetic_execution.py','autonomous_campaign.py','tests','requirements.txt')) {
    if(-not (Test-Path -LiteralPath (Join-Path $Source $name))) { throw "Paquete incompleto: $name" }
}
$Backup=Join-Path $Target ('backup_v35_'+(Get-Date -Format 'yyyyMMdd_HHmmss'))
New-Item -ItemType Directory -Path $Backup -Force | Out-Null
Write-Host "Copia de seguridad: $Backup"
foreach($name in @('state.db','ui_preferences.json','.env')) {
    $old=Join-Path $Target $name
    if(Test-Path -LiteralPath $old) { Copy-Item -LiteralPath $old -Destination (Join-Path $Backup $name) -Force }
}
$Ignore=@('.env','.venv','state.db','ui_preferences.json','data','reports','logs','__pycache__','.pytest_cache')
foreach($file in Get-ChildItem -LiteralPath $Source -File) {
    if($Ignore -contains $file.Name -or $file.Name -like 'INSTALAR_V3*') { continue }
    $dest=Join-Path $Target $file.Name
    if(Test-Path -LiteralPath $dest) { Copy-Item -LiteralPath $dest -Destination (Join-Path $Backup $file.Name) -Force }
    Copy-Item -LiteralPath $file.FullName -Destination $dest -Force
}
$tests=Join-Path $Target 'tests'
if(Test-Path -LiteralPath $tests) {
    Copy-Item -LiteralPath $tests -Destination (Join-Path $Backup 'tests') -Recurse -Force
    Remove-Item -LiteralPath $tests -Recurse -Force
}
Copy-Item -LiteralPath (Join-Path $Source 'tests') -Destination $tests -Recurse -Force
Write-Host 'V3.5 instalada. Datos historicos, memoria, logs y Obsidian sin modificaciones.' -ForegroundColor Green
Write-Host 'Ejecuta: .\.venv\Scripts\python.exe -m pip install -r requirements.txt'
Write-Host 'Ejecuta: .\.venv\Scripts\python.exe -m pytest -q'
