<#
.SYNOPSIS
    Run a 5-step live FastAPI inference demonstration against http://127.0.0.1:8000
    using verified real UCI Online Retail II customer profiles.
#>
$ErrorActionPreference = "Stop"

$DemoDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PayloadPath = Join-Path $DemoDir "api_demo_payloads.json"
$BaseUrl = "http://127.0.0.1:8000"

if (-not (Test-Path $PayloadPath)) {
    Write-Host "[ERROR] Payload file not found: $PayloadPath" -ForegroundColor Red
    exit 1
}

$payloads = Get-Content -Path $PayloadPath -Raw -Encoding UTF8 | ConvertFrom-Json

function Invoke-DemoRequest {
    param(
        [string]$Method,
        [string]$Path,
        [object]$Body = $null
    )
    $uri = "$BaseUrl$Path"
    $params = @{
        Uri             = $uri
        Method          = $Method
        UseBasicParsing = $true
        TimeoutSec      = 10
    }
    if ($null -ne $Body) {
        $json = $Body | ConvertTo-Json -Depth 6
        $params["ContentType"] = "application/json"
        $params["Body"] = $json
    }
    $resp = Invoke-WebRequest @params
    $procMs = $resp.Headers["X-Process-Time-Ms"]
    if ($procMs -is [array]) { $procMs = $procMs[0] }
    if ([string]::IsNullOrWhiteSpace($procMs)) { $procMs = "n/a" }
    return [pscustomobject]@{
        StatusCode    = $resp.StatusCode
        ProcessTimeMs = $procMs
        Data          = ($resp.Content | ConvertFrom-Json)
    }
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  NovaMetrics FastAPI Live Inference Showcase" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

# Check API availability first
try {
    $health = Invoke-DemoRequest -Method "GET" -Path "/health"
} catch {
    Write-Host "[ERROR] FastAPI is not reachable at $BaseUrl." -ForegroundColor Red
    Write-Host "        Run Start_Demo.bat or start_demo.ps1 first." -ForegroundColor Yellow
    exit 1
}

# 1. GET /health
Write-Host "`n[1/5] GET /health  (HTTP $($health.StatusCode), $($health.ProcessTimeMs) ms)" -ForegroundColor Yellow
Write-Host "      status=$($health.Data.status) | models_loaded=$($health.Data.models_loaded) | version=$($health.Data.version)" -ForegroundColor Green

# 2. GET /api/v1/models/metadata
$meta = Invoke-DemoRequest -Method "GET" -Path "/api/v1/models/metadata"
$m = $meta.Data
Write-Host "`n[2/5] GET /api/v1/models/metadata  (HTTP $($meta.StatusCode), $($meta.ProcessTimeMs) ms)" -ForegroundColor Yellow
Write-Host ("      Classification : {0} (Test F1={1:N4}, ROC-AUC={2:N4})" -f $m.classification_champion, $m.classification_test_f1, $m.classification_roc_auc) -ForegroundColor White
Write-Host ('      Regression     : {0} (Test R2={1:N4}, RMSE=${2:N2})' -f $m.regression_champion, $m.regression_test_r2, $m.regression_test_rmse) -ForegroundColor White
Write-Host ("      Clustering     : {0} (Silhouette={1:N4})" -f $m.clustering_champion, $m.clustering_silhouette) -ForegroundColor White

# 3. POST /api/v1/predict/customer-360 (Lapsed SMB Customer)
$rLapsed = Invoke-DemoRequest -Method "POST" -Path "/api/v1/predict/customer-360" -Body $payloads.lapsed_smb_customer
$dL = $rLapsed.Data
Write-Host "`n[3/5] POST /api/v1/predict/customer-360 [Lapsed SMB]  (HTTP $($rLapsed.StatusCode), $($rLapsed.ProcessTimeMs) ms)" -ForegroundColor Yellow
Write-Host ("      Churn Prob     : {0:P1} (pred={1}, {2})" -f $dL.churn_probability, $dL.churn_prediction, $dL.risk_tier) -ForegroundColor White
Write-Host ('      Next 12M CLV   : ${0:N2} (80% Band: ${1:N0}-${2:N0})' -f $dL.predicted_next_12m_revenue_usd, $dL.prediction_interval_low_usd, $dL.prediction_interval_high_usd) -ForegroundColor White
Write-Host ("      Persona        : {0} (Cluster #{1})" -f $dL.cluster_label, $dL.cluster_id) -ForegroundColor White
Write-Host ("      Risk Drivers   : {0}" -f ($dL.top_risk_drivers -join ", ")) -ForegroundColor White
Write-Host ("      Action         : {0}" -f $dL.recommended_action) -ForegroundColor Green

# 4. POST /api/v1/predict/customer-360 (Top Wholesale Buyer - CUST-18102)
$rTop = Invoke-DemoRequest -Method "POST" -Path "/api/v1/predict/customer-360" -Body $payloads.top_wholesale_buyer
$dT = $rTop.Data
Write-Host "`n[4/5] POST /api/v1/predict/customer-360 [Top Wholesale CUST-18102]  (HTTP $($rTop.StatusCode), $($rTop.ProcessTimeMs) ms)" -ForegroundColor Yellow
Write-Host ("      Churn Prob     : {0:P1} (pred={1}, {2})" -f $dT.churn_probability, $dT.churn_prediction, $dT.risk_tier) -ForegroundColor White
Write-Host ('      Next 12M CLV   : ${0:N2} (80% Band: ${1:N0}-${2:N0})' -f $dT.predicted_next_12m_revenue_usd, $dT.prediction_interval_low_usd, $dT.prediction_interval_high_usd) -ForegroundColor White
Write-Host ("      Persona        : {0} (Cluster #{1})" -f $dT.cluster_label, $dT.cluster_id) -ForegroundColor White
Write-Host ("      Risk Drivers   : {0}" -f ($dT.top_risk_drivers -join ", ")) -ForegroundColor White
Write-Host ("      Action         : {0}" -f $dT.recommended_action) -ForegroundColor Green

# 5. POST /api/v1/predict/batch (3 customers vectorized)
$rBatch = Invoke-DemoRequest -Method "POST" -Path "/api/v1/predict/batch" -Body $payloads.batch_3_customers
$dB = $rBatch.Data
Write-Host "`n[5/5] POST /api/v1/predict/batch [3 Customers Vectorized]  (HTTP $($rBatch.StatusCode), $($rBatch.ProcessTimeMs) ms)" -ForegroundColor Yellow
Write-Host ("      Records Scored : {0}" -f $dB.count) -ForegroundColor White

$labels = @("Lapsed SMB", "Moderate Mid-Market", "Top Wholesale (CUST-18102)")
$rows = for ($i = 0; $i -lt $dB.predictions.Count; $i++) {
    $p = $dB.predictions[$i]
    [pscustomobject]@{
        Profile       = $labels[$i]
        ChurnPct      = "{0:P1}" -f $p.churn_probability
        ChurnFlag     = $p.churn_prediction
        Predicted12M  = '${0:N2}' -f $p.predicted_next_12m_revenue_usd
        Persona       = "$($p.cluster_label) (#$($p.cluster_id))"
    }
}
$rows | Format-Table -AutoSize | Out-String | ForEach-Object { Write-Host $_ -NoNewline }
Write-Host "API Demo completed successfully." -ForegroundColor Green
Write-Host ""
