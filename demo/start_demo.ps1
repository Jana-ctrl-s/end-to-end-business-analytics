<#
.SYNOPSIS
    Launch the NovaMetrics FastAPI inference service and Streamlit executive dashboard
    for the live project defense demo.
#>
[CmdletBinding()]
param(
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"

$DemoDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ParentDir = Split-Path -Parent $DemoDir
if (Test-Path (Join-Path $ParentDir "api\main.py")) {
    $RepoDir = $ParentDir
} else {
    $RepoDir = Join-Path $ParentDir "end-to-end-business-analytics"
}
$PythonExe = Join-Path $RepoDir ".venv\Scripts\python.exe"
$LogDir = Join-Path $DemoDir "logs"
$PidFile = Join-Path $LogDir "demo_pids.json"

$ApiHost = "127.0.0.1"
$ApiPort = 8000
$DashboardPort = 8501
$ApiUrl = "http://${ApiHost}:${ApiPort}"
$DashboardUrl = "http://${ApiHost}:${DashboardPort}"

if (-not (Test-Path (Join-Path $RepoDir "api\main.py"))) {
    Write-Host "[ERROR] Repository root not found from: $DemoDir" -ForegroundColor Red
    exit 1
}

if (-not (Test-Path $PythonExe)) {
    Write-Host "[ERROR] Virtual environment not found: $PythonExe" -ForegroundColor Red
    Write-Host "        Run demo\Setup_First_Time.bat first (one-time setup)." -ForegroundColor Yellow
    exit 1
}

if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
}

function Test-PortListening {
    param([int]$Port)
    $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    return ($null -ne $conn)
}

function Wait-ForHttpHealth {
    param(
        [string]$Url,
        [int]$TimeoutSeconds = 30,
        [scriptblock]$Validator = $null
    )
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
            if ($resp.StatusCode -eq 200) {
                if ($null -eq $Validator) {
                    return $true
                }
                if (& $Validator $resp) {
                    return $true
                }
            }
        } catch {
            # Service still warming up
        }
        Start-Sleep -Seconds 1
    }
    return $false
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  NovaMetrics Project Defense Demo Launcher" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "Repo : $RepoDir"
Write-Host "Logs : $LogDir"
Write-Host ""

$prevPythonPath = $env:PYTHONPATH
$prevApiBaseUrl = $env:API_BASE_URL

$apiPid = $null
$dashboardPid = $null

try {
    if ([string]::IsNullOrWhiteSpace($prevPythonPath)) {
        $env:PYTHONPATH = $RepoDir
    } elseif ($prevPythonPath -notlike "*$RepoDir*") {
        $env:PYTHONPATH = "$RepoDir;$prevPythonPath"
    }
    $env:API_BASE_URL = $ApiUrl

    # 1. Start FastAPI on port 8000
    if (Test-PortListening -Port $ApiPort) {
        Write-Host "[WARN] Port $ApiPort is already listening; skipping FastAPI launch." -ForegroundColor Yellow
    } else {
        $apiOutLog = Join-Path $LogDir "api.out.log"
        $apiErrLog = Join-Path $LogDir "api.err.log"
        Write-Host "[1/2] Starting FastAPI inference server on $ApiUrl ..." -ForegroundColor White
        $apiProc = Start-Process -FilePath $PythonExe `
            -ArgumentList @("-m", "uvicorn", "api.main:app", "--host", $ApiHost, "--port", "$ApiPort") `
            -WorkingDirectory $RepoDir `
            -RedirectStandardOutput $apiOutLog `
            -RedirectStandardError $apiErrLog `
            -WindowStyle Hidden `
            -PassThru
        $apiPid = $apiProc.Id

        $apiReady = Wait-ForHttpHealth -Url "$ApiUrl/health" -TimeoutSeconds 30 -Validator {
            param($r)
            try {
                $j = $r.Content | ConvertFrom-Json
                return ($j.status -eq "ok" -and $j.models_loaded -eq $true)
            } catch {
                return $false
            }
        }

        if (-not $apiReady) {
            Write-Host "[ERROR] FastAPI failed health check within 30s." -ForegroundColor Red
            Write-Host "        Check logs: $apiErrLog" -ForegroundColor Yellow
            if ($apiPid) {
                Stop-Process -Id $apiPid -Force -ErrorAction SilentlyContinue
            }
            exit 1
        }
        Write-Host "      FastAPI healthy (PID $apiPid, models_loaded=true)." -ForegroundColor Green
    }

    # 2. Start Streamlit Dashboard on port 8501
    if (Test-PortListening -Port $DashboardPort) {
        Write-Host "[WARN] Port $DashboardPort is already listening; skipping Streamlit launch." -ForegroundColor Yellow
    } else {
        $dashOutLog = Join-Path $LogDir "dashboard.out.log"
        $dashErrLog = Join-Path $LogDir "dashboard.err.log"
        Write-Host "[2/2] Starting Streamlit executive dashboard on $DashboardUrl ..." -ForegroundColor White
        $dashProc = Start-Process -FilePath $PythonExe `
            -ArgumentList @(
                "-m", "streamlit", "run", "dashboard/app.py",
                "--server.port", "$DashboardPort",
                "--server.address", $ApiHost,
                "--server.headless", "true"
            ) `
            -WorkingDirectory $RepoDir `
            -RedirectStandardOutput $dashOutLog `
            -RedirectStandardError $dashErrLog `
            -WindowStyle Hidden `
            -PassThru
        $dashboardPid = $dashProc.Id

        $dashReady = Wait-ForHttpHealth -Url "$DashboardUrl/_stcore/health" -TimeoutSeconds 30
        if (-not $dashReady) {
            Write-Host "[ERROR] Streamlit failed health check within 30s." -ForegroundColor Red
            Write-Host "        Check logs: $dashErrLog" -ForegroundColor Yellow
            if ($dashboardPid) {
                Stop-Process -Id $dashboardPid -Force -ErrorAction SilentlyContinue
            }
            if ($apiPid) {
                Stop-Process -Id $apiPid -Force -ErrorAction SilentlyContinue
            }
            exit 1
        }
        Write-Host "      Streamlit healthy (PID $dashboardPid, API_BASE_URL=$ApiUrl)." -ForegroundColor Green
    }

    $pidRecord = [ordered]@{
        api_pid       = $apiPid
        dashboard_pid = $dashboardPid
        api_url       = $ApiUrl
        dashboard_url = $DashboardUrl
        started_at    = (Get-Date).ToString("o")
    }
    $pidRecord | ConvertTo-Json -Depth 3 | Set-Content -Path $PidFile -Encoding UTF8

    if (-not $NoBrowser) {
        Write-Host ""
        Write-Host "Opening demo URLs in default browser..." -ForegroundColor White
        Start-Process $DashboardUrl
        Start-Process "$ApiUrl/docs"
    }

    Write-Host ""
    Write-Host "------------------------------------------------------------" -ForegroundColor Green
    Write-Host "  DEMO READY FOR DEFENSE" -ForegroundColor Green
    Write-Host "------------------------------------------------------------" -ForegroundColor Green
    Write-Host "  Dashboard (Streamlit) : $DashboardUrl"
    Write-Host "  API Swagger UI        : $ApiUrl/docs"
    Write-Host "  API Health Check      : $ApiUrl/health"
    Write-Host ""
    Write-Host "  Next commands:"
    Write-Host "    - Scripted API demo : powershell -ExecutionPolicy Bypass -File `"$DemoDir\run_api_demo.ps1`""
    Write-Host "    - Stop demo servers : `"$DemoDir\Stop_Demo.bat`" (or stop_demo.ps1)"
    Write-Host "    - Presenter script  : `"$DemoDir\DEFENSE_DEMO_GUIDE.md`""
    Write-Host "------------------------------------------------------------" -ForegroundColor Green
    Write-Host ""
}
finally {
    $env:PYTHONPATH = $prevPythonPath
    $env:API_BASE_URL = $prevApiBaseUrl
}
