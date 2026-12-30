# The environment lives outside OneDrive so thousands of library files are not synced.
$env:UV_PROJECT_ENVIRONMENT = "$env:LOCALAPPDATA\portable-vn\venv"
$env:PYTHONUTF8 = "1"
Set-Location $PSScriptRoot
uv run server.py
