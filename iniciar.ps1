$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$radarPython = Join-Path $PSScriptRoot ".venv/Scripts/python.exe"
if (-not (Test-Path -LiteralPath $radarPython)) {
    & (Join-Path $PSScriptRoot "instalar.bat") --no-pause
    if ($LASTEXITCODE -ne 0) { throw "No se pudieron instalar las dependencias." }
}
Write-Host "My Friend Radar: http://127.0.0.1:8765"
Write-Host "Deja esta consola abierta para investigar. Ctrl+C para detener."
& $radarPython -m uvicorn app:app --host 127.0.0.1 --port 8765
