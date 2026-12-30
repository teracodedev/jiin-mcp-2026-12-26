# Start Jiin MCP Server.
$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Error "uv was not found. Install uv and reopen PowerShell."
    exit 1
}

$env:PYTHONUTF8 = "1"

$uvArgs = @("run", "--locked")
if (Test-Path ".env") {
    $uvArgs += @("--env-file", ".env")
}
$uvArgs += "jiin-mcp"

& uv @uvArgs
exit $LASTEXITCODE
