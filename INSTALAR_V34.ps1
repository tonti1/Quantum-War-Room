param([string]$Destino='D:\tradingBot')
$ErrorActionPreference='Stop'
$Source=[System.IO.Path]::GetFullPath($PSScriptRoot).TrimEnd('\')
if(-not (Test-Path -LiteralPath $Destino -PathType Container)){throw "No existe: $Destino"}
$Target=[System.IO.Path]::GetFullPath((Resolve-Path -LiteralPath $Destino).Path).TrimEnd('\')
if ($Source -ieq $Target -or $Source.StartsWith($Target+'\',[System.StringComparison]::OrdinalIgnoreCase) -or $Target.StartsWith($Source+'\',[System.StringComparison]::OrdinalIgnoreCase)) {
    throw 'Extrae el ZIP en Descargas u otra carpeta FUERA de D:\tradingBot.'
}
foreach($name in @('worker.py','autonomous_campaign.py','gemini_quota.py','symbolic_formulas.py','app.py','tests')){
    if(-not (Test-Path -LiteralPath (Join-Path $Source $name))){throw "ZIP incompleto: $name"}
}
$Backup=Join-Path $Target ('backup_codigo_v34_'+(Get-Date -Format 'yyyyMMdd_HHmmss'))
New-Item -ItemType Directory -Path $Backup -Force | Out-Null
$Ignore=@('.env','.venv','state.db','ui_preferences.json','data','reports','logs','__pycache__','.pytest_cache',
    'INSTALAR_V34.ps1','INSTALAR_V34.bat','INSTALAR_V33.ps1','INSTALAR_V33.bat','INICIAR_WINDOWS.bat')
try {
    foreach($item in Get-ChildItem -LiteralPath $Source -File){
        if($Ignore -contains $item.Name){continue}
        $dest=Join-Path $Target $item.Name
        if(Test-Path -LiteralPath $dest){Copy-Item -LiteralPath $dest -Destination (Join-Path $Backup $item.Name) -Force}
        Copy-Item -LiteralPath $item.FullName -Destination $dest -Force
    }
    $testTarget=Join-Path $Target 'tests'
    if(Test-Path -LiteralPath $testTarget){
        Copy-Item -LiteralPath $testTarget -Destination (Join-Path $Backup 'tests') -Recurse -Force
        Remove-Item -LiteralPath $testTarget -Recurse -Force
    }
    Copy-Item -LiteralPath (Join-Path $Source 'tests') -Destination $testTarget -Recurse -Force
    Write-Host 'OK: Quantum War Room V3.4 instalado. Pruebas de versiones anteriores reemplazadas.' -ForegroundColor Green
    Write-Host "Backup del codigo anterior: $Backup"
    Write-Host 'Conservados: .env, .venv, state.db, ui_preferences.json, data, reports, logs, Obsidian.'
    Write-Host 'Ejecuta: .\.venv\Scripts\python.exe -m pip install -r requirements.txt'
    Write-Host 'Despues: .\.venv\Scripts\python.exe -m pytest -q'
} catch {
    Write-Host 'Instalacion interrumpida. El codigo anterior se encuentra en la carpeta backup.' -ForegroundColor Red
    throw
}
