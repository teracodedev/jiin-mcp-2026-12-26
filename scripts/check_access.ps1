# Diagnose the Access ODBC environment for Jiin MCP Server.
$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Error "uv was not found. Install uv and reopen PowerShell."
    exit 1
}

$env:PYTHONUTF8 = "1"

Write-Host "=== Python ==="
uv run python -c "import platform, struct, sys; print('version:', sys.version.split()[0]); print('bits:', struct.calcsize('P') * 8); print('machine:', platform.machine())"

Write-Host "=== Access ODBC drivers visible to this Python ==="
uv run python -c "import pyodbc; wanted = ('Microsoft Access Driver (*.mdb)', 'Microsoft Access Driver (*.mdb, *.accdb)'); drivers = [d for d in pyodbc.drivers() if d in wanted]; print('\n'.join(drivers) if drivers else '(none)')"

Write-Host "=== MCP environment check ==="
uv run python -c "from jiin_mcp.tools.database import check_access_environment; import json; print(json.dumps(check_access_environment(), ensure_ascii=False, indent=2))"
