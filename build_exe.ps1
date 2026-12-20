# Builds a single-file Windows app at dist\ShutterShuttle.exe
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python -m pip install --quiet -r requirements.txt pyinstaller
.\.venv\Scripts\pyinstaller --noconfirm --onefile --windowed --name ShutterShuttle `
    --icon shuttershuttle\assets\icon.ico `
    --add-data "shuttershuttle\assets;shuttershuttle\assets" `
    --hidden-import pystray._win32 `
    --collect-all pillow_heif `
    --collect-submodules comtypes `
    --collect-all zeroconf `
    ShutterShuttle.pyw
Write-Host "Built dist\ShutterShuttle.exe"
