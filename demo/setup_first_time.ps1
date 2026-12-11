<#
.SYNOPSIS
    One-time Windows environment setup for teammates running the NovaMetrics defense demo.
    Creates .venv inside the repository root (if missing), installs requirements.txt,
    and verifies core packages import cleanly.
#>
$ErrorActionPreference = "Stop"

$DemoDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ParentDir = Split-Path -Parent $DemoDir
if (Test-Path (Join-Path $ParentDir "api\main.py")) {
    $RepoDir = $ParentDir
} else {
    $RepoDir = Join-Path $ParentDir "end-to-end-business-analytics"
}

$ReqFile = Join-Path $RepoDir "requirements.txt"
$VenvDir = Join-Path $RepoDir ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  NovaMetrics First-Time Demo Environment Setup" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "Repo : $RepoDir"
Write-Host ""

if (-not (Test-Path $ReqFile)) {
    Write-Host "[ERROR] requirements.txt not found at: $ReqFile" -ForegroundColor Red
    exit 1
}

# Locate base Python if .venv doesn't exist yet
if (-not (Test-Path $VenvPython)) {
    $baseCmd = $null
    $baseArgs = @()

    if (Get-Command "python" -ErrorAction SilentlyContinue) {
        try {
            $ver = & python --version 2>&1
            if ($LASTEXITCODE -eq 0 -and $ver -match "Python 3\.") {
                $baseCmd = "python"
            }
        } catch {}
    }

    if (-not $baseCmd -and (Get-Command "py" -ErrorAction SilentlyContinue)) {
        try {
            $ver = & py -3 --version 2>&1
            if ($LASTEXITCODE -eq 0 -and $ver -match "Python 3\.") {
                $baseCmd = "py"
                $baseArgs = @("-3")
            }
        } catch {}
    }

    if (-not $baseCmd) {
        Write-Host "[ERROR] Python 3 is not installed or not on PATH." -ForegroundColor Red
        Write-Host "        Install Python 3.10 - 3.12 from https://www.python.org/downloads/ (check 'Add Python to PATH') and re-run." -ForegroundColor Yellow
        exit 1
    }

    Write-Host "[1/3] Creating virtual environment at $VenvDir ..." -ForegroundColor White
    & $baseCmd @baseArgs -m venv $VenvDir
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $VenvPython)) {
        Write-Host "[ERROR] Failed to create .venv." -ForegroundColor Red
        exit 1
    }
} else {
    Write-Host "[1/3] Existing virtual environment found at $VenvDir." -ForegroundColor Green
}

Write-Host "[2/3] Upgrading pip and installing dependencies from requirements.txt ..." -ForegroundColor White
& $VenvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) {
    Write-Host "[WARN] pip upgrade returned a non-zero exit code; continuing with requirements install..." -ForegroundColor Yellow
}

& $VenvPython -m pip install -r $ReqFile
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Dependency installation failed. Check your internet connection and Python version (3.10 - 3.12 recommended)." -ForegroundColor Red
    exit 1
}

Write-Host "[3/3] Verifying core demo packages..." -ForegroundColor White
& $VenvPython -c "import fastapi, uvicorn, streamlit, xgboost, sklearn, plotly; print('OK:', 'sklearn=' + sklearn.__version__, 'xgboost=' + xgboost.__version__, 'streamlit=' + streamlit.__version__)"
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Package verification failed." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "------------------------------------------------------------" -ForegroundColor Green
Write-Host "  SETUP COMPLETE" -ForegroundColor Green
Write-Host "------------------------------------------------------------" -ForegroundColor Green
Write-Host "  You are ready to present offline!"
Write-Host "  Double-click Start_Demo.bat to launch the dashboard & API."
Write-Host "------------------------------------------------------------" -ForegroundColor Green
Write-Host ""
