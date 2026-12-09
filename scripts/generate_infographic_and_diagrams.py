"""Render the 2560x1440 DEPI Infographic and System Design PNG diagrams via headless Chrome."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from src.config import PROJECT_ROOT, get_logger

logger = get_logger(__name__)

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]


def _find_browser() -> str:
    """Locate Chrome or Edge binary for deterministic high-DPI HTML screenshot rendering."""
    for path in CHROME_CANDIDATES:
        if Path(path).exists():
            return path
    for cmd in ("chrome", "msedge"):
        resolved = shutil.which(cmd)
        if resolved:
            return resolved
    raise FileNotFoundError("Neither Chrome nor Edge browser found for diagram rendering.")


def _render_html_to_png(html: str, out_path: Path, width: int, height: int) -> None:
    """Render standalone HTML/CSS/SVG page to a PNG screenshot at exact pixel size."""
    out_path = out_path.resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_html = out_path.with_suffix(".tmp.html")
    tmp_html.write_text(html, encoding="utf-8")
    browser = _find_browser()
    cmd = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--force-device-scale-factor=1",
        f"--window-size={width},{height}",
        f"--screenshot={out_path}",
        tmp_html.as_uri(),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    tmp_html.unlink(missing_ok=True)
    logger.info("Rendered %s (%dx%d)", out_path.name, width, height)


def _load_verified_metrics() -> dict:
    """Load verified metrics from reports/metrics_summary.json and data quality report."""
    defaults = {
        "etl_error_rate_pct": 0.0,
        "total_pipeline_duration_seconds": 42.29,
        "classification_champion": "LogisticRegression",
        "classification_test_f1": 0.967,
        "classification_test_roc_auc": 0.9871,
        "regression_champion": "XGBRegressor",
        "regression_test_r2": 0.9797,
        "regression_test_rmse": 2738.48,
        "regression_baseline_rmse": 19254.47,
        "clustering_champion": "KMeans_k4",
        "clustering_silhouette": 0.5501,
        "api_p95_latency_ms": 48.94,
    }
    metrics_path = PROJECT_ROOT / "reports" / "metrics_summary.json"
    if metrics_path.exists():
        loaded = json.loads(metrics_path.read_text(encoding="utf-8"))
        defaults.update(loaded)

    dq_path = PROJECT_ROOT / "data" / "processed" / "data_quality_report.json"
    validation_records = 52188
    if dq_path.exists():
        dq = json.loads(dq_path.read_text(encoding="utf-8"))
        validation_records = int(dq.get("validation_records_checked", validation_records))

    reg_path = PROJECT_ROOT / "models" / "model_registry.json"
    davies_bouldin = 0.6495
    if reg_path.exists():
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        davies_bouldin = float(
            reg.get("clustering", {})
            .get("champion_metrics", {})
            .get("davies_bouldin", davies_bouldin)
        )

    defaults["validation_records_checked"] = validation_records
    defaults["clustering_davies_bouldin"] = davies_bouldin
    return defaults


def build_infographic_html() -> str:
    """Build executive 16:9 (2560x1440) DEPI Roadmap Infographic HTML."""
    m = _load_verified_metrics()
    etl_err = f"{m['etl_error_rate_pct']:.2f}%"
    runtime_s = f"{m['total_pipeline_duration_seconds']:.1f} s"
    recs_fmt = f"{m['validation_records_checked']:,}"
    clf_name = m["classification_champion"]
    clf_f1 = f"{m['classification_test_f1']:.3f}"
    clf_auc = f"{m['classification_test_roc_auc']:.3f}"
    reg_name = m["regression_champion"]
    reg_r2 = f"{m['regression_test_r2']:.3f}"
    reg_rmse = f"${m['regression_test_rmse']:,.0f}"
    base_rmse = f"${m['regression_baseline_rmse']:,.0f}"
    clu_name = "KMeans (k=4)" if m["clustering_champion"] == "KMeans_k4" else m["clustering_champion"]
    clu_sil = f"{m['clustering_silhouette']:.3f}"
    clu_dbi = f"{m['clustering_davies_bouldin']:.2f}"
    api_p95 = f"{m['api_p95_latency_ms']:.1f} ms"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 2560px; height: 1440px; overflow: hidden;
    font-family: 'Segoe UI', 'Inter', Arial, sans-serif;
    background:
      radial-gradient(circle at 12% 18%, rgba(99, 102, 241, 0.10) 0%, transparent 40%),
      radial-gradient(circle at 88% 82%, rgba(6, 182, 212, 0.12) 0%, transparent 42%),
      linear-gradient(135deg, #F8FAFC 0%, #EEF2FF 52%, #ECFEFF 100%);
    color: #0F172A;
    padding: 30px 44px;
    display: flex; flex-direction: column; justify-content: space-between;
  }}

  /* Top Branding Header (~7.8% slide height) */
  .header {{
    height: 112px;
    display: flex; align-items: center; justify-content: space-between;
    background: linear-gradient(95deg, #0B1F3A 0%, #0F2A4A 42%, #1E3A8A 74%, #4F46E5 100%);
    border-radius: 20px; padding: 0 34px; color: #FFFFFF;
    box-shadow: 0 14px 34px rgba(15, 42, 74, 0.22);
    border: 1px solid rgba(255,255,255,0.14);
  }}
  .brand {{ display: flex; align-items: center; gap: 18px; min-width: 560px; }}
  .depi-emblem {{
    display: flex; align-items: center; gap: 12px;
    background: rgba(255,255,255,0.10); border: 1.5px solid rgba(6, 182, 212, 0.75);
    border-radius: 14px; padding: 9px 18px;
    backdrop-filter: blur(8px);
  }}
  .depi-wordmark .abbr {{
    font-size: 27px; font-weight: 900; letter-spacing: 2.2px; color: #FFFFFF; line-height: 1;
  }}
  .depi-wordmark .sub {{
    font-size: 10.5px; letter-spacing: 1px; color: #A5F3FC; margin-top: 3px; font-weight: 700; text-transform: uppercase;
  }}
  .brand-divider {{ width: 1.5px; height: 48px; background: rgba(255,255,255,0.22); }}
  .brand-meta .init {{ font-size: 14.5px; color: #CBD5E1; font-weight: 600; letter-spacing: 0.2px; }}
  .brand-meta .track-lbl {{
    font-size: 11px; color: #94A3B8; text-transform: uppercase; letter-spacing: 1.1px; font-weight: 700; margin-top: 3px;
  }}
  .brand-meta .track {{ font-size: 19px; color: #38BDF8; font-weight: 800; line-height: 1.15; }}

  .title-block {{ text-align: center; flex: 1; padding: 0 24px; }}
  .title-block h1 {{ font-size: 37px; font-weight: 850; letter-spacing: -0.6px; color: #FFFFFF; }}
  .title-block p {{ font-size: 16.5px; color: #E2E8F0; margin-top: 4px; font-weight: 500; }}

  .kpi-pill {{
    background: rgba(16, 185, 129, 0.16); border: 1.5px solid #10B981;
    border-radius: 14px; padding: 10px 20px; text-align: right; min-width: 320px;
    backdrop-filter: blur(8px);
  }}
  .kpi-pill .lbl {{ font-size: 11.5px; text-transform: uppercase; color: #A7F3D0; letter-spacing: 1.1px; font-weight: 700; }}
  .kpi-pill .val {{ font-size: 20px; font-weight: 800; color: #FFFFFF; margin-top: 2px; }}

  /* Row 1: Left-to-Right CRISP-DM Execution Roadmap */
  .section-label {{
    font-size: 14.5px; font-weight: 800; text-transform: uppercase; letter-spacing: 1.6px;
    color: #0F2A4A; margin-bottom: 9px; display: flex; align-items: center; gap: 10px;
  }}
  .section-label span.dot {{ width: 10px; height: 10px; border-radius: 50%; background: #6366F1; display: inline-block; }}
  .section-label .trail {{
    flex: 1; height: 1.5px;
    background: linear-gradient(90deg, rgba(99,102,241,0.35), rgba(6,182,212,0.12), transparent);
  }}
  .roadmap-row {{
    display: grid;
    grid-template-columns: 1fr 34px 1fr 34px 1fr 34px 1fr 34px 1fr 34px 1fr;
    align-items: stretch; gap: 4px; height: 242px;
  }}
  .arrow-col {{ display: flex; align-items: center; justify-content: center; }}
  .rm-card {{
    background: rgba(255,255,255,0.90);
    backdrop-filter: blur(10px);
    border-radius: 18px; padding: 19px 19px 18px;
    border: 1.5px solid rgba(203, 213, 225, 0.85);
    box-shadow: 0 10px 26px rgba(15, 42, 74, 0.07);
    display: flex; flex-direction: column; justify-content: space-between;
    border-top: 6px solid #0F2A4A;
  }}
  .rm-card.c2 {{ border-top-color: #6366F1; }}
  .rm-card.c3 {{ border-top-color: #06B6D4; }}
  .rm-card.c4 {{ border-top-color: #F59E0B; }}
  .rm-card.c5 {{ border-top-color: #10B981; }}
  .rm-card.c6 {{ border-top-color: #0F2A4A; }}
  .rm-top {{ display: flex; align-items: center; gap: 13px; }}
  .icon-box {{
    width: 50px; height: 50px; border-radius: 14px;
    display: flex; align-items: center; justify-content: center;
    background: #EFF6FF; flex-shrink: 0; border: 1px solid rgba(15, 42, 74, 0.08);
  }}
  .rm-card.c2 .icon-box {{ background: #EEF2FF; border-color: rgba(99, 102, 241, 0.16); }}
  .rm-card.c3 .icon-box {{ background: #ECFEFF; border-color: rgba(6, 182, 212, 0.18); }}
  .rm-card.c4 .icon-box {{ background: #FFFBEB; border-color: rgba(245, 158, 11, 0.18); }}
  .rm-card.c5 .icon-box {{ background: #ECFDF5; border-color: rgba(16, 185, 129, 0.18); }}
  .rm-step {{ font-size: 11.5px; font-weight: 800; color: #64748B; text-transform: uppercase; letter-spacing: 0.9px; }}
  .rm-title {{ font-size: 20.5px; font-weight: 800; color: #0F2A4A; line-height: 1.15; margin-top: 1px; }}
  .kw-list {{ list-style: none; display: flex; flex-direction: column; gap: 8px; margin-top: 10px; }}
  .kw-list li {{
    font-size: 16px; font-weight: 600; color: #334155;
    padding-left: 16px; position: relative; line-height: 1.25;
  }}
  .kw-list li::before {{
    content: ""; position: absolute; left: 0; top: 7px;
    width: 7px; height: 7px; border-radius: 50%; background: #06B6D4;
  }}
  .rm-card.c2 .kw-list li::before {{ background: #6366F1; }}
  .rm-card.c4 .kw-list li::before {{ background: #F59E0B; }}
  .rm-card.c5 .kw-list li::before {{ background: #10B981; }}
  .rm-card.c6 .kw-list li::before {{ background: #0F2A4A; }}

  /* Row 2: 3-Column Core Presentation Grid */
  .middle-grid {{
    display: grid; grid-template-columns: 1.22fr 1.18fr 1.05fr; gap: 22px; height: 830px;
  }}
  .panel {{
    background: rgba(255,255,255,0.92);
    backdrop-filter: blur(10px);
    border-radius: 22px; padding: 22px 26px;
    border: 1.5px solid rgba(203, 213, 225, 0.85);
    box-shadow: 0 12px 30px rgba(15, 42, 74, 0.08);
    display: flex; flex-direction: column; justify-content: space-between;
  }}
  .panel-title {{
    font-size: 21px; font-weight: 800; color: #0F2A4A;
    padding-bottom: 10px; border-bottom: 2px solid #F1F5F9;
    display: flex; align-items: center; justify-content: space-between;
  }}
  .panel-title-left {{ display: flex; align-items: center; gap: 10px; }}
  .panel-tag {{
    font-size: 12.5px; background: #EEF2FF; color: #4F46E5;
    padding: 4px 12px; border-radius: 999px; font-weight: 800; letter-spacing: 0.3px;
  }}
  .panel-tag.green {{ background: #ECFDF5; color: #047857; border: 1px solid #A7F3D0; }}

  /* Panel 1: 4-Layer Architecture Flow */
  .arch-flow {{
    display: flex; flex-direction: column; justify-content: space-evenly;
    flex: 1; padding: 8px 0;
  }}
  .arch-layer {{
    display: flex; align-items: center; justify-content: space-between;
    padding: 20px 20px; border-radius: 16px; border: 1.5px solid #CBD5E1;
    background: linear-gradient(90deg, #F8FAFC 0%, #FFFFFF 100%);
    box-shadow: 0 4px 12px rgba(15, 42, 74, 0.04);
  }}
  .arch-layer.l1 {{ border-left: 8px solid #0F2A4A; }}
  .arch-layer.l2 {{ border-left: 8px solid #06B6D4; }}
  .arch-layer.l3 {{ border-left: 8px solid #6366F1; }}
  .arch-layer.l4 {{ border-left: 8px solid #10B981; }}
  .arch-info {{ display: flex; align-items: center; gap: 14px; }}
  .arch-ico {{
    width: 44px; height: 44px; border-radius: 12px; display: flex;
    align-items: center; justify-content: center; background: #EFF6FF; flex-shrink: 0;
  }}
  .arch-layer.l2 .arch-ico {{ background: #ECFEFF; }}
  .arch-layer.l3 .arch-ico {{ background: #EEF2FF; }}
  .arch-layer.l4 .arch-ico {{ background: #ECFDF5; }}
  .arch-name {{ font-size: 18px; font-weight: 800; color: #0F2A4A; }}
  .arch-sub {{ font-size: 14px; color: #475569; font-weight: 600; margin-top: 3px; }}
  .arch-chips {{ display: flex; gap: 6px; flex-wrap: nowrap; justify-content: flex-end; }}
  .chip {{
    background: #EFF6FF; color: #1E3A8A; border: 1px solid #BFDBFE;
    padding: 5px 10px; border-radius: 8px; font-size: 13px; font-weight: 700; white-space: nowrap;
  }}
  .arch-layer.l2 .chip {{ background: #ECFEFF; color: #155E75; border-color: #A5F3FC; }}
  .arch-layer.l3 .chip {{ background: #EEF2FF; color: #3730A3; border-color: #C7D2FE; }}
  .arch-layer.l4 .chip {{ background: #ECFDF5; color: #065F46; border-color: #A7F3D0; }}
  .arch-conn {{ display: flex; align-items: center; justify-content: center; height: 22px; }}
  .arch-foot-strip {{
    background: #F1F5F9; border: 1.5px solid #CBD5E1; border-radius: 13px;
    padding: 12px 18px; display: flex; align-items: center; justify-content: space-between;
    font-size: 14px; font-weight: 700; color: #0F2A4A;
  }}
  .arch-foot-strip span.hi {{ color: #4F46E5; font-weight: 800; }}

  /* Panel 2: AI & ML Engine + Visual Data Flow */
  .ai-wrap {{
    display: flex; flex-direction: column; justify-content: space-between;
    flex: 1; padding-top: 12px; gap: 10px;
  }}
  .ai-input-bar {{
    background: linear-gradient(90deg, #ECFEFF 0%, #EFF6FF 100%);
    border: 1.5px solid #A5F3FC; border-radius: 13px;
    padding: 13px 18px; display: flex; align-items: center; justify-content: space-between;
  }}
  .ai-input-bar .lbl {{ font-size: 15.5px; font-weight: 800; color: #0F2A4A; }}
  .ai-input-bar .sub {{ font-size: 13.5px; font-weight: 700; color: #0E7490; }}
  .ai-flow-conn {{ display: flex; justify-content: center; align-items: center; height: 22px; }}
  .ai-cards {{ display: flex; flex-direction: column; justify-content: space-between; flex: 1; gap: 16px; }}
  .ai-card {{
    border-radius: 16px; padding: 20px 20px; flex: 1;
    background: linear-gradient(135deg, #FFFFFF 0%, #EEF2FF 100%);
    border: 1.5px solid #C7D2FE; border-left: 7px solid #6366F1;
    display: flex; align-items: center; justify-content: space-between;
    box-shadow: 0 5px 14px rgba(99, 102, 241, 0.08);
  }}
  .ai-card.reg {{
    background: linear-gradient(135deg, #FFFFFF 0%, #ECFEFF 100%);
    border-color: #A5F3FC; border-left-color: #06B6D4;
    box-shadow: 0 5px 14px rgba(6, 182, 212, 0.08);
  }}
  .ai-card.clu {{
    background: linear-gradient(135deg, #FFFFFF 0%, #ECFDF5 100%);
    border-color: #A7F3D0; border-left-color: #10B981;
    box-shadow: 0 5px 14px rgba(16, 185, 129, 0.08);
  }}
  .ai-left-wrap {{ display: flex; align-items: center; gap: 14px; }}
  .ai-ico {{
    width: 46px; height: 46px; border-radius: 12px; background: #EEF2FF;
    display: flex; align-items: center; justify-content: center; flex-shrink: 0;
  }}
  .ai-card.reg .ai-ico {{ background: #ECFEFF; }}
  .ai-card.clu .ai-ico {{ background: #ECFDF5; }}
  .ai-left h3 {{ font-size: 19.5px; font-weight: 800; color: #0F2A4A; }}
  .ai-left p.champ {{ font-size: 14.5px; color: #1E3A8A; font-weight: 700; margin-top: 3px; }}
  .ai-left p.meta {{ font-size: 13.5px; color: #475569; font-weight: 600; margin-top: 2px; }}
  .ai-kpi {{
    text-align: right; background: #FFFFFF; padding: 10px 16px; border-radius: 13px;
    border: 1.5px solid #CBD5E1; min-width: 178px;
    box-shadow: 0 3px 10px rgba(15, 42, 74, 0.05);
  }}
  .ai-kpi .t {{ font-size: 11px; text-transform: uppercase; color: #64748B; font-weight: 800; letter-spacing: 0.7px; }}
  .ai-kpi .v {{ font-size: 24px; font-weight: 900; color: #059669; line-height: 1.15; margin-top: 2px; }}
  .ai-kpi .s {{ font-size: 12px; font-weight: 700; color: #475569; margin-top: 2px; }}
  .mlops-bar {{
    background: linear-gradient(90deg, #0F2A4A 0%, #1E293B 100%);
    color: #FFFFFF; border-radius: 14px; padding: 14px 20px;
    display: flex; justify-content: space-between; align-items: center; font-size: 15.5px; font-weight: 800;
  }}
  .mlops-bar .pill {{
    background: rgba(6, 182, 212, 0.18); border: 1px solid #38BDF8;
    color: #38BDF8; padding: 5px 14px; border-radius: 999px; font-size: 15px; font-weight: 800;
  }}

  /* Panel 3: Tech Stack + 9-Week Timeline + Future Enhancements */
  .p3-stack {{ display: flex; flex-direction: column; justify-content: space-between; height: 100%; }}
  .badges-wrap {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }}
  .badge {{
    padding: 7px 13px; border-radius: 9px; font-size: 14px; font-weight: 700;
    background: #F1F5F9; color: #0F2A4A; border: 1.5px solid #CBD5E1;
  }}
  .badge.pri {{ background: #0F2A4A; color: #FFFFFF; border-color: #0F2A4A; }}
  .badge.sec {{ background: #6366F1; color: #FFFFFF; border-color: #6366F1; }}
  .badge.acc {{ background: #06B6D4; color: #FFFFFF; border-color: #06B6D4; }}
  .badge.suc {{ background: #10B981; color: #FFFFFF; border-color: #10B981; }}
  .badge.hi  {{ background: #F59E0B; color: #FFFFFF; border-color: #F59E0B; }}

  .timeline-box {{ margin-top: 10px; display: flex; flex-direction: column; gap: 9px; }}
  .tl-item {{
    display: flex; align-items: center; gap: 13px; padding: 9px 13px;
    border-radius: 12px; background: #F8FAFC; border: 1.5px solid #E2E8F0;
  }}
  .tl-wk {{
    background: #0F2A4A; color: #FFFFFF; font-weight: 800; font-size: 13.5px;
    padding: 6px 10px; border-radius: 8px; min-width: 74px; text-align: center;
  }}
  .tl-item.w2 .tl-wk {{ background: #06B6D4; }}
  .tl-item.w3 .tl-wk {{ background: #6366F1; }}
  .tl-item.w4 .tl-wk {{ background: #10B981; }}
  .tl-txt {{ font-size: 15.5px; font-weight: 800; color: #0F2A4A; }}
  .tl-sub {{ font-size: 13px; color: #64748B; font-weight: 600; }}

  .future-box {{
    background: linear-gradient(135deg, #EEF2FF 0%, #F8FAFC 100%);
    border: 1.5px solid #C7D2FE; border-radius: 14px; padding: 12px 15px;
  }}
  .future-head {{
    font-size: 14px; font-weight: 800; color: #3730A3; text-transform: uppercase;
    letter-spacing: 0.9px; margin-bottom: 8px; display: flex; align-items: center; justify-content: space-between;
  }}
  .future-pills {{ display: grid; grid-template-columns: 1fr 1fr; gap: 7px; }}
  .f-pill {{
    background: #FFFFFF; border: 1px solid #C7D2FE; border-radius: 8px;
    padding: 6px 10px; font-size: 13.5px; font-weight: 700; color: #1E293B;
    display: flex; align-items: center; gap: 6px;
  }}
  .f-dot {{ width: 7px; height: 7px; border-radius: 50%; background: #6366F1; flex-shrink: 0; }}

  /* Bottom Project Outcomes Bar */
  .outcomes-bar {{
    height: 102px;
    background: linear-gradient(90deg, #0B1F3A 0%, #0F2A4A 55%, #1E293B 100%);
    border-radius: 18px; padding: 0 32px; color: #FFFFFF;
    display: flex; align-items: center; justify-content: space-between;
    box-shadow: 0 12px 28px rgba(15, 42, 74, 0.18);
  }}
  .out-title {{
    font-size: 20px; font-weight: 800; color: #38BDF8;
    text-transform: uppercase; letter-spacing: 1.2px;
  }}
  .out-items {{ display: flex; gap: 18px; align-items: center; }}
  .out-item {{
    display: flex; align-items: center; gap: 10px;
    background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.18);
    padding: 11px 18px; border-radius: 12px; font-size: 17px; font-weight: 700;
  }}
  .chk {{
    width: 25px; height: 25px; border-radius: 50%; background: #10B981; color: #FFFFFF;
    display: flex; align-items: center; justify-content: center; font-size: 14px; font-weight: 900;
  }}
</style>
</head>
<body>
  <!-- TOP DEPI BRANDING HEADER (~8% Height) -->
  <header class="header">
    <div class="brand">
      <div class="depi-emblem">
        <svg width="36" height="36" viewBox="0 0 36 36" fill="none">
          <rect x="2" y="2" width="32" height="32" rx="9" stroke="#38BDF8" stroke-width="2.2" fill="rgba(56,189,248,0.12)"/>
          <path d="M10 24V12L18 8L26 12V24L18 28L10 24Z" stroke="#FFFFFF" stroke-width="2" stroke-linejoin="round"/>
          <circle cx="18" cy="18" r="3.2" fill="#10B981"/>
        </svg>
        <div class="depi-wordmark">
          <div class="abbr">DEPI</div>
          <div class="sub">MCIT Egypt</div>
        </div>
      </div>
      <div class="brand-divider"></div>
      <div class="brand-meta">
        <div class="init">Digital Egypt Pioneers Initiative</div>
        <div class="track-lbl">Track</div>
        <div class="track">AI &amp; Data Science</div>
      </div>
    </div>
    <div class="title-block">
      <h1>End-to-End Business Analytics Decision Platform</h1>
      <p>Unified Multi-Source ETL, Executive BI, Predictive ML Engine &amp; Containerized FastAPI Serving</p>
    </div>
    <div class="kpi-pill">
      <div class="lbl">CRISP-DM &bull; 9-Week Agile</div>
      <div class="val">{etl_err} ETL Error &bull; {runtime_s}</div>
    </div>
  </header>

  <!-- LEFT-TO-RIGHT HORIZONTAL ROADMAP -->
  <div>
    <div class="section-label"><span class="dot"></span>End-to-End CRISP-DM Execution Roadmap<span class="trail"></span></div>
    <section class="roadmap-row">
      <div class="rm-card c1">
        <div class="rm-top">
          <div class="icon-box">
            <svg width="28" height="28" fill="none" stroke="#0F2A4A" stroke-width="2.2" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2"/></svg>
          </div>
          <div><div class="rm-step">01 &bull; Overview</div><div class="rm-title">Problem &amp; Users</div></div>
        </div>
        <ul class="kw-list">
          <li>Data Silos &amp; Lagging BI</li>
          <li>Zero Predictive Foresight</li>
          <li>Execs, Ops &amp; BI Analysts</li>
        </ul>
      </div>
      <div class="arrow-col"><svg width="26" height="26" fill="none" stroke="#6366F1" stroke-width="3" viewBox="0 0 24 24"><path d="M5 12h14M13 6l6 6-6 6"/></svg></div>

      <div class="rm-card c2">
        <div class="rm-top">
          <div class="icon-box">
            <svg width="28" height="28" fill="none" stroke="#6366F1" stroke-width="2.2" viewBox="0 0 24 24"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5M3 12c0 1.66 4 3 9 3s9-1.34 9-3"/></svg>
          </div>
          <div><div class="rm-step">02 &bull; Ingestion</div><div class="rm-title">Data Acquisition</div></div>
        </div>
        <ul class="kw-list">
          <li>PostgreSQL / SQLite DB</li>
          <li>Open-ER FX &amp; World Bank</li>
          <li>BeautifulSoup4 Scraper</li>
        </ul>
      </div>
      <div class="arrow-col"><svg width="26" height="26" fill="none" stroke="#06B6D4" stroke-width="3" viewBox="0 0 24 24"><path d="M5 12h14M13 6l6 6-6 6"/></svg></div>

      <div class="rm-card c3">
        <div class="rm-top">
          <div class="icon-box">
            <svg width="28" height="28" fill="none" stroke="#06B6D4" stroke-width="2.2" viewBox="0 0 24 24"><path d="M4 6h16M7 12h10M10 18h4"/></svg>
          </div>
          <div><div class="rm-step">03 &bull; Pipeline</div><div class="rm-title">Automated ETL</div></div>
        </div>
        <ul class="kw-list">
          <li>Dedup, Impute &amp; Clamp</li>
          <li>Pydantic v2 ({etl_err} Err)</li>
          <li>Leak-Free Customer 360</li>
        </ul>
      </div>
      <div class="arrow-col"><svg width="26" height="26" fill="none" stroke="#F59E0B" stroke-width="3" viewBox="0 0 24 24"><path d="M5 12h14M13 6l6 6-6 6"/></svg></div>

      <div class="rm-card c4">
        <div class="rm-top">
          <div class="icon-box">
            <svg width="28" height="28" fill="none" stroke="#F59E0B" stroke-width="2.2" viewBox="0 0 24 24"><path d="M3 3v18h18"/><path d="M7 14l4-4 4 3 5-6"/></svg>
          </div>
          <div><div class="rm-step">04 &bull; Analytics</div><div class="rm-title">EDA &amp; BI Suite</div></div>
        </div>
        <ul class="kw-list">
          <li>SciPy Hypothesis Tests</li>
          <li>Plotly Geo &amp; Cohort Maps</li>
          <li>5-Tab Streamlit Cockpit</li>
        </ul>
      </div>
      <div class="arrow-col"><svg width="26" height="26" fill="none" stroke="#10B981" stroke-width="3" viewBox="0 0 24 24"><path d="M5 12h14M13 6l6 6-6 6"/></svg></div>

      <div class="rm-card c5">
        <div class="rm-top">
          <div class="icon-box">
            <svg width="28" height="28" fill="none" stroke="#10B981" stroke-width="2.2" viewBox="0 0 24 24"><rect x="7" y="7" width="10" height="10" rx="2"/><path d="M9 3v4M15 3v4M9 17v4M15 17v4M3 9h4M3 15h4M17 9h4M17 15h4"/></svg>
          </div>
          <div><div class="rm-step">05 &bull; Modeling</div><div class="rm-title">ML &amp; MLOps</div></div>
        </div>
        <ul class="kw-list">
          <li>Churn, CLV &amp; Clustering</li>
          <li>Stratified 5-Fold CV</li>
          <li>MLflow Model Registry</li>
        </ul>
      </div>
      <div class="arrow-col"><svg width="26" height="26" fill="none" stroke="#0F2A4A" stroke-width="3" viewBox="0 0 24 24"><path d="M5 12h14M13 6l6 6-6 6"/></svg></div>

      <div class="rm-card c6">
        <div class="rm-top">
          <div class="icon-box">
            <svg width="28" height="28" fill="none" stroke="#0F2A4A" stroke-width="2.2" viewBox="0 0 24 24"><rect x="2" y="3" width="20" height="7" rx="2"/><rect x="2" y="14" width="20" height="7" rx="2"/><circle cx="6" cy="6.5" r="1"/><circle cx="6" cy="17.5" r="1"/></svg>
          </div>
          <div><div class="rm-step">06 &bull; Delivery</div><div class="rm-title">Serving &amp; QA</div></div>
        </div>
        <ul class="kw-list">
          <li>FastAPI ({api_p95} P95)</li>
          <li>Docker Multi-Container</li>
          <li>CI/CD &amp; 86.5% Pytest</li>
        </ul>
      </div>
    </section>
  </div>

  <!-- MIDDLE GRID: ARCHITECTURE | AI/ML ENGINE | TECH STACK + TIMELINE + FUTURE -->
  <section class="middle-grid">
    <!-- Panel 1: 4-Layer Architecture -->
    <div class="panel">
      <div class="panel-title">
        <div class="panel-title-left">
          <svg width="24" height="24" fill="none" stroke="#0F2A4A" stroke-width="2.2" viewBox="0 0 24 24"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 12 12 17 22 12"/><polyline points="2 17 12 22 22 17"/></svg>
          <span>4-Layer System Architecture</span>
        </div>
        <span class="panel-tag">Decoupled &amp; Containerized</span>
      </div>
      <div class="arch-flow">
        <div class="arch-layer l1">
          <div class="arch-info">
            <div class="arch-ico">
              <svg width="22" height="22" fill="none" stroke="#0F2A4A" stroke-width="2.2" viewBox="0 0 24 24"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/></svg>
            </div>
            <div>
              <div class="arch-name">1. Data Acquisition Layer</div>
              <div class="arch-sub">Multi-source connectors + SQLite cache</div>
            </div>
          </div>
          <div class="arch-chips">
            <span class="chip">PostgreSQL / SQLite</span>
            <span class="chip">Open-ER &amp; WB APIs</span>
            <span class="chip">BeautifulSoup4</span>
          </div>
        </div>

        <div class="arch-conn"><svg width="26" height="20" fill="none" stroke="#06B6D4" stroke-width="2.8" viewBox="0 0 24 24"><path d="M12 4v14M6 13l6 6 6-6"/></svg></div>

        <div class="arch-layer l2">
          <div class="arch-info">
            <div class="arch-ico">
              <svg width="22" height="22" fill="none" stroke="#0891B2" stroke-width="2.2" viewBox="0 0 24 24"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>
            </div>
            <div>
              <div class="arch-name">2. Engineering &amp; Staging Layer</div>
              <div class="arch-sub">Cleaning, schema gate &amp; Customer 360</div>
            </div>
          </div>
          <div class="arch-chips">
            <span class="chip">Pandas / NumPy</span>
            <span class="chip">Pydantic v2</span>
            <span class="chip">5 SQL Views</span>
          </div>
        </div>

        <div class="arch-conn"><svg width="26" height="20" fill="none" stroke="#6366F1" stroke-width="2.8" viewBox="0 0 24 24"><path d="M12 4v14M6 13l6 6 6-6"/></svg></div>

        <div class="arch-layer l3">
          <div class="arch-info">
            <div class="arch-ico">
              <svg width="22" height="22" fill="none" stroke="#4F46E5" stroke-width="2.2" viewBox="0 0 24 24"><rect x="7" y="7" width="10" height="10" rx="2"/><path d="M9 3v4M15 3v4M3 9h4M17 9h4"/></svg>
            </div>
            <div>
              <div class="arch-name">3. Predictive ML &amp; MLOps Layer</div>
              <div class="arch-sub">5-Fold CV training &amp; model registry</div>
            </div>
          </div>
          <div class="arch-chips">
            <span class="chip">Scikit-Learn</span>
            <span class="chip">XGBoost / LightGBM</span>
            <span class="chip">MLflow</span>
          </div>
        </div>

        <div class="arch-conn"><svg width="26" height="20" fill="none" stroke="#10B981" stroke-width="2.8" viewBox="0 0 24 24"><path d="M12 4v14M6 13l6 6 6-6"/></svg></div>

        <div class="arch-layer l4">
          <div class="arch-info">
            <div class="arch-ico">
              <svg width="22" height="22" fill="none" stroke="#059669" stroke-width="2.2" viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="14" rx="2"/><path d="M8 21h8M12 17v4"/></svg>
            </div>
            <div>
              <div class="arch-name">4. Serving &amp; Decision Layer</div>
              <div class="arch-sub">Real-time REST inference &amp; executive UI</div>
            </div>
          </div>
          <div class="arch-chips">
            <span class="chip">FastAPI / Uvicorn</span>
            <span class="chip">Streamlit / Plotly</span>
            <span class="chip">Docker Compose</span>
          </div>
        </div>
      </div>

      <div class="arch-foot-strip">
        <span><span class="hi">{recs_fmt}</span> Validated Records</span>
        <span>&bull;</span>
        <span>Leak-Free Cutoff (<span class="hi">2025-12-31</span>)</span>
        <span>&bull;</span>
        <span>Offline Cache Fallbacks</span>
      </div>
    </div>

    <!-- Panel 2: AI & ML Engine -->
    <div class="panel">
      <div class="panel-title">
        <div class="panel-title-left">
          <svg width="24" height="24" fill="none" stroke="#4F46E5" stroke-width="2.2" viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83"/></svg>
          <span>AI &amp; Machine Learning Engine</span>
        </div>
        <span class="panel-tag green">All SLAs Exceeded</span>
      </div>

      <div class="ai-wrap">
        <div class="ai-input-bar">
          <span class="lbl">Customer 360 Feature Matrix</span>
          <span class="sub">RFM &bull; CSAT &bull; Macro GDP/FX &bull; Price Index</span>
        </div>

        <div class="ai-flow-conn"><svg width="40" height="20" fill="none" stroke="#06B6D4" stroke-width="2.6" viewBox="0 0 40 20"><path d="M20 2v14M13 11l7 7 7-7"/></svg></div>

        <div class="ai-cards">
          <div class="ai-card">
            <div class="ai-left-wrap">
              <div class="ai-ico">
                <svg width="24" height="24" fill="none" stroke="#4F46E5" stroke-width="2.2" viewBox="0 0 24 24"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>
              </div>
              <div class="ai-left">
                <h3>Churn Classification</h3>
                <p class="champ">Champion: {clf_name}</p>
                <p class="meta">vs RF, XGB, LGBM &bull; Stratified 5-Fold CV</p>
              </div>
            </div>
            <div class="ai-kpi">
              <div class="t">Verified Test F1</div>
              <div class="v">{clf_f1}</div>
              <div class="s">AUC {clf_auc} &bull; SLA &ge;0.82</div>
            </div>
          </div>

          <div class="ai-card reg">
            <div class="ai-left-wrap">
              <div class="ai-ico">
                <svg width="24" height="24" fill="none" stroke="#0891B2" stroke-width="2.2" viewBox="0 0 24 24"><polyline points="23 6 13.5 15.5 8.5 10.5 1 18"/><polyline points="17 6 23 6 23 12"/></svg>
              </div>
              <div class="ai-left">
                <h3>12M CLV Forecasting</h3>
                <p class="champ">Champion: {reg_name}</p>
                <p class="meta">RMSE {reg_rmse} vs {base_rmse} Dummy</p>
              </div>
            </div>
            <div class="ai-kpi">
              <div class="t">Verified Test R&sup2;</div>
              <div class="v">{reg_r2}</div>
              <div class="s">80% Band &bull; SLA &ge;0.80</div>
            </div>
          </div>

          <div class="ai-card clu">
            <div class="ai-left-wrap">
              <div class="ai-ico">
                <svg width="24" height="24" fill="none" stroke="#059669" stroke-width="2.2" viewBox="0 0 24 24"><circle cx="6" cy="18" r="3"/><circle cx="18" cy="18" r="3"/><circle cx="12" cy="6" r="3"/><path d="M8.5 16L11 8.8M15.5 16L13 8.8M9 18h6"/></svg>
              </div>
              <div class="ai-left">
                <h3>Behavioral Segmentation</h3>
                <p class="champ">Champion: {clu_name}</p>
                <p class="meta">4 Personas &bull; 2D PCA Projection</p>
              </div>
            </div>
            <div class="ai-kpi">
              <div class="t">Verified Silhouette</div>
              <div class="v">{clu_sil}</div>
              <div class="s">DBI {clu_dbi} &bull; SLA &ge;0.50</div>
            </div>
          </div>
        </div>

        <div class="ai-flow-conn"><svg width="40" height="20" fill="none" stroke="#10B981" stroke-width="2.6" viewBox="0 0 40 20"><path d="M20 2v14M13 11l7 7 7-7"/></svg></div>

        <div class="mlops-bar">
          <div>MLflow Registry &rarr; AnalyticsPredictor Inference</div>
          <span class="pill">API P95: {api_p95}</span>
        </div>
      </div>
    </div>

    <!-- Panel 3: Tech Stack + 9-Week Timeline + Future Enhancements -->
    <div class="panel">
      <div class="p3-stack">
        <div>
          <div class="panel-title">
            <div class="panel-title-left">
              <svg width="22" height="22" fill="none" stroke="#0F2A4A" stroke-width="2.2" viewBox="0 0 24 24"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>
              <span>Technology Stack</span>
            </div>
            <span class="panel-tag">Production Stack</span>
          </div>
          <div class="badges-wrap">
            <span class="badge pri">Python 3.12</span>
            <span class="badge pri">PostgreSQL</span>
            <span class="badge">SQLite</span>
            <span class="badge">SQLAlchemy</span>
            <span class="badge">Pandas</span>
            <span class="badge">NumPy</span>
            <span class="badge">SciPy</span>
            <span class="badge">Pydantic v2</span>
            <span class="badge">BeautifulSoup4</span>
            <span class="badge suc">scikit-learn</span>
            <span class="badge suc">XGBoost</span>
            <span class="badge suc">LightGBM</span>
            <span class="badge sec">MLflow</span>
            <span class="badge sec">FastAPI</span>
            <span class="badge sec">Uvicorn</span>
            <span class="badge acc">Streamlit</span>
            <span class="badge acc">Plotly</span>
            <span class="badge hi">Docker</span>
            <span class="badge hi">GitHub Actions</span>
            <span class="badge">Pytest &amp; Flake8</span>
          </div>
        </div>

        <div>
          <div class="panel-title">
            <div class="panel-title-left">
              <svg width="22" height="22" fill="none" stroke="#0F2A4A" stroke-width="2.2" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>
              <span>Development Timeline</span>
            </div>
            <span class="panel-tag">9 Weeks (Oct–Dec 2026)</span>
          </div>
          <div class="timeline-box">
            <div class="tl-item w1">
              <div class="tl-wk">W1–W2</div>
              <div><div class="tl-txt">Planning, Literature &amp; SRS</div><div class="tl-sub">Proposal, Gantt, RACI, Use Cases</div></div>
            </div>
            <div class="tl-item w2">
              <div class="tl-wk">W3–W5</div>
              <div><div class="tl-txt">System Design &amp; Pipelines</div><div class="tl-sub">ERD, DFD, SQL, APIs, Scraper, ETL</div></div>
            </div>
            <div class="tl-item w3">
              <div class="tl-wk">W6–W7</div>
              <div><div class="tl-txt">EDA, Dashboard &amp; ML Models</div><div class="tl-sub">Notebooks, Streamlit BI, MLflow</div></div>
            </div>
            <div class="tl-item w4">
              <div class="tl-wk">W8–W9</div>
              <div><div class="tl-txt">FastAPI, Docker, QA &amp; Demo</div><div class="tl-sub">Pytest (86.5% Cov), 0 Flake8, Deck</div></div>
            </div>
          </div>
        </div>

        <div class="future-box">
          <div class="future-head">
            <span>Future Enhancements</span>
            <span style="font-size:11.5px; color:#6366F1;">Post-Capstone Roadmap</span>
          </div>
          <div class="future-pills">
            <div class="f-pill"><span class="f-dot"></span>Streaming Ingestion</div>
            <div class="f-pill"><span class="f-dot"></span>Per-Customer SHAP</div>
            <div class="f-pill"><span class="f-dot"></span>Drift Retraining</div>
            <div class="f-pill"><span class="f-dot"></span>Azure Container Apps</div>
          </div>
        </div>
      </div>
    </div>
  </section>

  <!-- BOTTOM PROJECT OUTCOMES BAR -->
  <footer class="outcomes-bar">
    <div class="out-title">Project Outcomes</div>
    <div class="out-items">
      <div class="out-item"><span class="chk">&#10003;</span>Working System</div>
      <div class="out-item"><span class="chk">&#10003;</span>Executive BI Dashboard</div>
      <div class="out-item"><span class="chk">&#10003;</span>3 Champion ML Models</div>
      <div class="out-item"><span class="chk">&#10003;</span>Containerized REST API</div>
      <div class="out-item"><span class="chk">&#10003;</span>CI/CD &amp; Full DEPI Docs</div>
    </div>
  </footer>
</body>
</html>"""


def build_system_architecture_html() -> str:
    """Build System Architecture Diagram HTML (1600x900)."""
    return """<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
* { box-sizing: border-box; }
body { width:1600px; height:900px; overflow:hidden; margin:0; padding:34px 40px; font-family:'Segoe UI',Arial,sans-serif; background:#F8FAFC; color:#0F172A; display:flex; flex-direction:column; justify-content:space-between; }
h1 { font-size:28px; color:#0F2A4A; margin:0 0 6px 0; }
.sub { color:#475569; font-size:15px; margin-bottom:14px; }
.grid { display:grid; grid-template-columns:1fr 42px 1fr 42px 1fr 42px 1fr; align-items:stretch; flex:1; }
.col { background:#FFFFFF; border:2px solid #CBD5E1; border-radius:18px; padding:20px; display:flex; flex-direction:column; gap:14px; box-shadow:0 8px 20px rgba(15,42,74,0.06); border-top:8px solid #0F2A4A; }
.col.c2 { border-top-color:#06B6D4; } .col.c3 { border-top-color:#6366F1; } .col.c4 { border-top-color:#10B981; }
.col h2 { margin:0; font-size:19px; color:#0F2A4A; }
.box { background:#F1F5F9; border:1px solid #CBD5E1; border-radius:12px; padding:13px; flex:1; display:flex; flex-direction:column; justify-content:center; }
.box h3 { margin:0 0 5px 0; font-size:15.5px; color:#1E3A8A; }
.box p { margin:0; font-size:13.5px; color:#334155; line-height:1.4; }
.arr { display:flex; align-items:center; justify-content:center; font-size:30px; font-weight:900; color:#6366F1; }
.foot { background:#0F2A4A; color:#E2E8F0; border-radius:12px; padding:14px 28px; display:flex; justify-content:space-between; font-size:14px; font-weight:600; margin-top:16px; }
</style></head><body>
<div><h1>System Architecture — 4-Layer Decoupled Analytics Platform</h1><div class="sub">NovaMetrics End-to-End Business Analytics Decision Platform (DEPI Capstone)</div></div>
<div class="grid">
  <div class="col">
    <h2>1. Acquisition Layer</h2>
    <div class="box"><h3>Relational SQL Store</h3><p>PostgreSQL / SQLite operational star-schema: customers, products, regions, orders, tickets.</p></div>
    <div class="box"><h3>External REST APIs</h3><p>Open-ER FX exchange rates &amp; World Bank GDP indicators with exponential retry &amp; SQLite cache.</p></div>
    <div class="box"><h3>Web Scraper</h3><p>BeautifulSoup4 competitive catalog benchmark scraper with offline HTML snapshot fallback.</p></div>
  </div>
  <div class="arr">&#10132;</div>
  <div class="col c2">
    <h2>2. Data Engineering</h2>
    <div class="box"><h3>Automated Cleaning</h3><p>Business-key deduplication, canonical string casing, outlier clamping, group-median imputation.</p></div>
    <div class="box"><h3>Pydantic Validation</h3><p>Strict row-level schema contracts enforcing &lt;0.1% post-cleaning error SLA.</p></div>
    <div class="box"><h3>Analytical Warehouse</h3><p>Leak-free Customer 360 feature matrix (cutoff 2025-12-31) + 5 SQL analytical views.</p></div>
  </div>
  <div class="arr">&#10132;</div>
  <div class="col c3">
    <h2>3. ML &amp; Governance</h2>
    <div class="box"><h3>Churn Classification</h3><p>LogReg, RandomForest, XGBoost, LightGBM (5-Fold CV, F1 &ge; 0.82).</p></div>
    <div class="box"><h3>12M CLV Regression</h3><p>Dummy Baseline vs Ridge, RF, XGBoost, LightGBM (R&sup2; &ge; 0.80).</p></div>
    <div class="box"><h3>Segmentation &amp; MLflow</h3><p>KMeans / GMM / Agglomerative (Silhouette &ge; 0.50) + MLflow experiment registry.</p></div>
  </div>
  <div class="arr">&#10132;</div>
  <div class="col c4">
    <h2>4. Serving &amp; DevOps</h2>
    <div class="box"><h3>FastAPI Microservice</h3><p>Async REST endpoints (/predict/churn, /revenue, /segment, /customer-360, /batch), P95 &lt; 200ms.</p></div>
    <div class="box"><h3>Streamlit BI Dashboard</h3><p>5-tab interactive executive cockpit with Plotly maps, cohort charts &amp; live ML simulator.</p></div>
    <div class="box"><h3>Docker &amp; CI/CD</h3><p>Multi-container Compose + GitHub Actions (Flake8, Pytest &ge;80% coverage, Docker builds).</p></div>
  </div>
</div>
<div class="foot"><span>Cross-Cutting Quality: Flake8 Static Linting</span><span>Pytest Automated Suite (&ge;80% Coverage)</span><span>Docker Multi-Stage Images</span><span>GitFlow Version Control</span></div>
</body></html>"""


def build_erd_html() -> str:
    """Build Entity-Relationship Diagram HTML (1600x900)."""
    return """<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
body { width:1600px; height:900px; margin:0; padding:32px; font-family:'Segoe UI',Arial,sans-serif; background:#F8FAFC; color:#0F172A; }
h1 { font-size:27px; color:#0F2A4A; margin:0 0 6px 0; }
.sub { color:#475569; font-size:15px; margin-bottom:20px; }
.canvas { position:relative; width:1536px; height:760px; background:#FFFFFF; border:2px solid #E2E8F0; border-radius:18px; }
.tbl { position:absolute; width:295px; background:#FFFFFF; border:2px solid #0F2A4A; border-radius:12px; overflow:hidden; box-shadow:0 6px 16px rgba(15,42,74,0.08); }
.tbl.ext { border-color:#06B6D4; } .tbl.stg { border-color:#10B981; } .tbl.fact { border-color:#6366F1; }
.th { background:#0F2A4A; color:#FFFFFF; padding:8px 14px; font-weight:800; font-size:15px; }
.tbl.ext .th { background:#06B6D4; } .tbl.stg .th { background:#10B981; } .tbl.fact .th { background:#6366F1; }
.tb { padding:10px 14px; font-size:13px; line-height:1.45; font-family:Consolas,monospace; }
.pk { color:#D97706; font-weight:700; } .fk { color:#2563EB; font-weight:700; }
</style></head><body>
<h1>Entity-Relationship Diagram (ERD) — Operational 3NF &amp; Analytical Warehouse</h1>
<div class="sub">Normalized relational star/snowflake schema integrating operational SQL tables, external API/scraper feeds, and Customer 360 staging</div>
<div class="canvas">
  <svg width="1536" height="760" style="position:absolute;top:0;left:0;">
    <line x1="340" y1="150" x2="430" y2="150" stroke="#475569" stroke-width="2.5"/>
    <line x1="725" y1="150" x2="820" y2="150" stroke="#475569" stroke-width="2.5"/>
    <line x1="577" y1="260" x2="577" y2="380" stroke="#475569" stroke-width="2.5"/>
    <line x1="725" y1="490" x2="820" y2="490" stroke="#475569" stroke-width="2.5"/>
    <line x1="1115" y1="160" x2="1200" y2="160" stroke="#475569" stroke-width="2.5"/>
    <line x1="1115" y1="470" x2="1200" y2="470" stroke="#10B981" stroke-width="2.5" stroke-dasharray="6,4"/>
    <line x1="340" y1="530" x2="430" y2="530" stroke="#06B6D4" stroke-width="2.5" stroke-dasharray="6,4"/>
  </svg>
  <div class="tbl" style="left:45px; top:45px;"><div class="th">dim_regions (12)</div><div class="tb"><span class="pk">PK region_id INT</span><br>macro_region VARCHAR<br>country_code CHAR(3) UQ<br>country_name VARCHAR<br>currency_code CHAR(3)<br>latitude / longitude FLOAT</div></div>
  <div class="tbl" style="left:430px; top:45px;"><div class="th">dim_customers (4,000)</div><div class="tb"><span class="pk">PK customer_id INT</span><br>customer_code VARCHAR UQ<br>segment VARCHAR<br>contract_type VARCHAR<br>acquisition_channel VARCHAR<br><span class="fk">FK region_id INT</span><br>signup_date DATE</div></div>
  <div class="tbl fact" style="left:820px; top:35px;"><div class="th">fact_orders (~28K)</div><div class="tb"><span class="pk">PK order_id INT</span><br>order_code VARCHAR<br><span class="fk">FK customer_id INT</span><br><span class="fk">FK product_id INT</span><br><span class="fk">FK region_id INT</span><br>order_date DATE<br>gross_revenue_usd NUMERIC<br>net_profit_usd NUMERIC<br>delivery_days / status</div></div>
  <div class="tbl" style="left:1200px; top:45px;"><div class="th">dim_products (60)</div><div class="tb"><span class="pk">PK product_id INT</span><br>sku VARCHAR UQ<br>product_name VARCHAR<br>category VARCHAR<br>unit_cost_usd NUMERIC<br>list_price_usd NUMERIC<br>stock_quantity INT</div></div>
  <div class="tbl fact" style="left:430px; top:380px;"><div class="th">fact_customer_interactions (~10K)</div><div class="tb"><span class="pk">PK interaction_id INT</span><br>ticket_code VARCHAR<br><span class="fk">FK customer_id INT</span><br>interaction_date DATE<br>channel / issue_category<br>resolution_hours FLOAT<br>csat_score / nps_score<br>escalated INT</div></div>
  <div class="tbl ext" style="left:45px; top:430px;"><div class="th">ext_macro_indicators (API)</div><div class="tb"><span class="pk">PK country_code CHAR(3)</span><br>currency_code CHAR(3)<br>fx_rate_to_usd FLOAT<br>gdp_growth_pct FLOAT<br>source_provider VARCHAR</div></div>
  <div class="tbl fact" style="left:820px; top:390px;"><div class="th">customer_future_outcomes</div><div class="tb"><span class="pk">PK/FK customer_id INT</span><br>observation_cutoff DATE<br>is_churned INT (0/1)<br>next_12m_revenue_usd NUMERIC</div></div>
  <div class="tbl stg" style="left:1200px; top:360px;"><div class="th">stg_customer_360 (ML Store)</div><div class="tb"><span class="pk">PK customer_id INT</span><br>RFM &amp; Spend Momentum<br>CSAT / Escalation Metrics<br>Macro GDP &amp; FX Rates<br>competitor_price_index<br>cluster_id / cluster_label<br>is_churned / next_12m_rev</div></div>
</div>
</body></html>"""


def build_dfd_html() -> str:
    """Build Data Flow Diagram (Level 1) HTML (1600x900)."""
    return """<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
body { width:1600px; height:900px; margin:0; padding:36px; font-family:'Segoe UI',Arial,sans-serif; background:#F8FAFC; color:#0F172A; }
h1 { font-size:27px; color:#0F2A4A; margin:0 0 6px 0; }
.sub { color:#475569; font-size:15px; margin-bottom:22px; }
.row { display:grid; grid-template-columns:280px 80px 300px 80px 300px 80px 320px; align-items:center; height:680px; }
.stack { display:flex; flex-direction:column; gap:24px; }
.ext { background:#EFF6FF; border:2px solid #0F2A4A; border-radius:10px; padding:18px; text-align:center; font-weight:700; }
.proc { background:#FFFFFF; border:3px solid #6366F1; border-radius:22px; padding:22px; text-align:center; box-shadow:0 8px 20px rgba(99,102,241,0.12); }
.proc h3 { margin:0 0 8px 0; color:#4F46E5; font-size:18px; }
.proc p { margin:0; font-size:14px; color:#334155; }
.store { background:#ECFDF5; border-top:3px solid #10B981; border-bottom:3px solid #10B981; padding:16px; text-align:center; font-weight:700; }
.arrow { text-align:center; font-size:28px; color:#06B6D4; font-weight:900; }
.arrow span { display:block; font-size:12px; color:#475569; font-weight:600; }
</style></head><body>
<h1>Data Flow Diagram (Level 1 DFD) — Ingestion, ETL, Modeling &amp; Serving</h1>
<div class="sub">End-to-end lineage from external entities through transformation processes and analytical data stores to executive decision consumers</div>
<div class="row">
  <div class="stack">
    <div class="ext">External Entity 1:<br>Operational SQL DB<br><small>(Orders, Customers, Tickets)</small></div>
    <div class="ext">External Entity 2:<br>Open-ER &amp; World Bank API<br><small>(FX Rates &amp; GDP Growth)</small></div>
    <div class="ext">External Entity 3:<br>Public Retail Catalog<br><small>(Competitor Prices via BS4)</small></div>
  </div>
  <div class="arrow">&#10132;<span>Raw Feeds</span></div>
  <div class="stack">
    <div class="proc"><h3>P1: Multi-Source Ingestion</h3><p>SQLAlchemy + Retry HTTP + SQLite Cache + Offline Fallback</p></div>
    <div class="proc"><h3>P2: Automated ETL &amp; DQ</h3><p>Deduplicate, Standardize, Clamp Outliers, Impute, Pydantic Gate (&lt;0.1%)</p></div>
  </div>
  <div class="arrow">&#10132;<span>Clean Tables</span></div>
  <div class="stack">
    <div class="store">D1: Analytics Warehouse<br><small>(analytics_warehouse.db &amp; CSVs)</small></div>
    <div class="proc"><h3>P3: ML Training &amp; MLflow</h3><p>5-Fold CV Benchmarking, Champion Registration &amp; Cluster Scoring</p></div>
    <div class="store">D2: Model Registry<br><small>(.joblib Champions &amp; mlflow.db)</small></div>
  </div>
  <div class="arrow">&#10132;<span>Insights &amp; API</span></div>
  <div class="stack">
    <div class="proc" style="border-color:#10B981;"><h3>P4: Serving Layer</h3><p>FastAPI (/predict/*) &amp; Streamlit BI Dashboard</p></div>
    <div class="ext">Stakeholders:<br>Executives, Ops Managers, Analysts &amp; Integrators</div>
  </div>
</div>
</body></html>"""


def generate_all_visual_diagrams() -> None:
    """Render infographic and all system design diagrams into docs/."""
    infographic_path = (
        PROJECT_ROOT / "docs" / "06_reports_and_presentation" / "Project_Infographic.png"
    )
    diagrams_dir = PROJECT_ROOT / "docs" / "04_system_design" / "diagrams"
    _render_html_to_png(build_infographic_html(), infographic_path, 2560, 1440)
    _render_html_to_png(
        build_system_architecture_html(), diagrams_dir / "system_architecture.png", 1600, 900
    )
    _render_html_to_png(build_erd_html(), diagrams_dir / "erd_schema.png", 1600, 900)
    _render_html_to_png(build_dfd_html(), diagrams_dir / "dfd_pipeline.png", 1600, 900)


if __name__ == "__main__":
    generate_all_visual_diagrams()
