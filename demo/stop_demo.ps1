<#
.SYNOPSIS
    Stop the NovaMetrics FastAPI and Streamlit processes started for the defense demo.
#>
$ErrorActionPreference = "Continue"

$DemoDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ParentDir = Split-Path -Parent $DemoDir
if (Test-Path (Join-Path $ParentDir "api\main.py")) {
    $RepoDir = $ParentDir
} else {
    $RepoDir = Join-Path $ParentDir "end-to-end-business-analytics"
}
$LogDir = Join-Path $DemoDir "logs"
$PidFile = Join-Path $LogDir "demo_pids.json"

$Ports = @(8000, 8501)

function Stop-ProcessTree {
    param([int]$ProcessId)
    if ($ProcessId -le 0) { return }
    try {
        $children = Get-CimInstance Win32_Process -Filter "ParentProcessId = $ProcessId" -ErrorAction SilentlyContinue
        foreach ($child in $children) {
            Stop-ProcessTree -ProcessId ([int]$child.ProcessId)
        }
    } catch {
        # Best effort child lookup
    }
    $proc = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
    if ($null -ne $proc) {
        Stop-Process -Id $ProcessId -Force -ErrorAction SilentlyContinue
        Write-Host "  Stopped PID $ProcessId ($($proc.ProcessName))." -ForegroundColor Yellow
    }
}

Write-Host ""
Write-Host "Stopping NovaMetrics Defense Demo servers..." -ForegroundColor Cyan

if (Test-Path $PidFile) {
    try {
        $pidData = Get-Content -Path $PidFile -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($pidData.api_pid) {
            Stop-ProcessTree -ProcessId ([int]$pidData.api_pid)
        }
        if ($pidData.dashboard_pid) {
            Stop-ProcessTree -ProcessId ([int]$pidData.dashboard_pid)
        }
    } catch {
        Write-Host "[WARN] Could not parse ${PidFile}: $($_.Exception.Message)" -ForegroundColor Yellow
    }
    Remove-Item -Path $PidFile -Force -ErrorAction SilentlyContinue
} else {
    Write-Host "  No demo_pids.json found; checking repo processes on ports 8000 and 8501..." -ForegroundColor DarkGray
}

foreach ($port in $Ports) {
    $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
        $ownerPid = [int]$c.OwningProcess
        if ($ownerPid -le 0) { continue }
        $procInfo = Get-CimInstance Win32_Process -Filter "ProcessId = $ownerPid" -ErrorAction SilentlyContinue
        $cmdLine = if ($procInfo) { "$($procInfo.ExecutablePath) $($procInfo.CommandLine)" } else { "" }
        if ($cmdLine -like "*$RepoDir*" -or $cmdLine -like "*end-to-end-business-analytics*" -or $cmdLine -like "*uvicorn*" -or $cmdLine -like "*streamlit*") {
            Stop-ProcessTree -ProcessId $ownerPid
        }
    }
}

$deadline = (Get-Date).AddSeconds(5)
do {
    $busy = @()
    foreach ($port in $Ports) {
        $still = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
        if ($still) { $busy += $port }
    }
    if ($busy.Count -eq 0) { break }
    Start-Sleep -Milliseconds 300
} while ((Get-Date) -lt $deadline)

$allFree = $true
foreach ($port in $Ports) {
    $still = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if ($still) {
        $allFree = $false
        $pids = ($still | Select-Object -ExpandProperty OwningProcess -Unique) -join ", "
        Write-Host "[WARN] Port $port is still listening (PID: $pids)." -ForegroundColor Red
    } else {
        Write-Host "  Port $port is free." -ForegroundColor Green
    }
}

if ($allFree) {
    Write-Host "All demo ports (8000, 8501) are stopped and free." -ForegroundColor Green
}
Write-Host ""
