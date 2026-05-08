<#
.SYNOPSIS
    One-click setup for PC Monitor. Installs Python dependencies and launches the app.
.DESCRIPTION
    Works on both x64 (Intel/AMD) and ARM64 (Snapdragon) Windows devices.
    Run: Right-click → Run with PowerShell, or execute from a terminal.
#>

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

Write-Host ""
Write-Host "╔══════════════════════════════════════╗" -ForegroundColor Cyan
Write-Host "║       PC Monitor — Setup             ║" -ForegroundColor Cyan
Write-Host "╚══════════════════════════════════════╝" -ForegroundColor Cyan
Write-Host ""

# Check Python
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    Write-Host "ERROR: Python not found. Install Python 3.10+ from https://python.org" -ForegroundColor Red
    Write-Host "       Make sure to check 'Add Python to PATH' during install." -ForegroundColor Yellow
    pause
    exit 1
}

$ver = python --version 2>&1
Write-Host "[OK] $ver" -ForegroundColor Green

# Install dependencies
Write-Host ""
Write-Host "Installing Python dependencies..." -ForegroundColor Yellow
pip install -r requirements.txt --quiet
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: pip install failed. Check the output above." -ForegroundColor Red
    pause
    exit 1
}
Write-Host "[OK] Dependencies installed" -ForegroundColor Green

# Detect architecture
$arch = [System.Runtime.InteropServices.RuntimeInformation]::ProcessArchitecture
Write-Host "[OK] Detected architecture: $arch" -ForegroundColor Green

if ($arch -eq 'Arm64') {
    # ARM64 needs .NET 6 for pywebview context menu support
    $dotnet6 = Join-Path $env:LOCALAPPDATA 'dotnet6'
    if (-not (Test-Path $dotnet6)) {
        Write-Host ""
        Write-Host "NOTE: For best experience on ARM64, install .NET 6 Desktop Runtime." -ForegroundColor Yellow
        Write-Host "      Without it, the app will run in browser mode (still works fine)." -ForegroundColor Yellow
        Write-Host "      Download: https://dotnet.microsoft.com/download/dotnet/6.0" -ForegroundColor Cyan
    }
}

Write-Host ""
Write-Host "╔══════════════════════════════════════╗" -ForegroundColor Green
Write-Host "║       Setup complete!                ║" -ForegroundColor Green
Write-Host "╚══════════════════════════════════════╝" -ForegroundColor Green
Write-Host ""
Write-Host "To run:  python app.py" -ForegroundColor White
Write-Host "Hotkey:  Win+M or Ctrl+Shift+M to toggle" -ForegroundColor White
Write-Host ""

$run = Read-Host "Launch now? (Y/n)"
if ($run -ne 'n') {
    python app.py
}
