param([string]$PythonExe = '')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path '.venv\Scripts\python.exe')) {
    if (-not $PythonExe) {
        $bundled = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
        if (Test-Path $bundled) { $PythonExe = $bundled }
        else { $PythonExe = 'python' }
    }
    & $PythonExe -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao criar ambiente. Informe -PythonExe com Python 3.10+.' }
}
& '.\.venv\Scripts\python.exe' -m ensurepip --upgrade
if ($LASTEXITCODE -ne 0) { throw 'Falha ao instalar pip.' }
$requirements = if (Test-Path requirements.lock.txt) { 'requirements.lock.txt' } else { 'requirements.txt' }
& '.\.venv\Scripts\python.exe' -m pip install -r $requirements
if ($LASTEXITCODE -ne 0) { throw 'Falha ao instalar dependencias.' }
if (-not (Test-Path '.env')) { Copy-Item '.env.example' '.env' }
Write-Host 'Setup concluido. Execute .\run.ps1'
