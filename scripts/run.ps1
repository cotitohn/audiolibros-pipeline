# Activa el entorno virtual del repositorio y ejecuta audiolibros.
# Si PowerShell bloquea el script, ver docs/instalacion-laptop.md (RemoteSigned).
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $raiz
$activar = Join-Path $raiz ".venv\Scripts\Activate.ps1"
if (-not (Test-Path -LiteralPath $activar)) {
    Write-Host "No existe el entorno .venv. Crealo con: py -3 -m venv .venv"
    exit 1
}
. $activar
& audiolibros @args
if ($null -ne $LASTEXITCODE) {
    exit $LASTEXITCODE
}
