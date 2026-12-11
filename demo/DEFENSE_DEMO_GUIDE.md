# NovaMetrics Project Defense Live Demo Guide (5–7 Minutes)

> **Self-Contained Demo Kit:** All launchers and presenter scripts live in `demo/`. Running the demo works **100% offline** using the committed real-data outputs (`2c734db`, **UCI Online Retail II** pipeline).

---

## 1. Team Setup & Launch Checklist

### Windows (One-Time Setup — do the day before, needs internet once)
1. Pull the latest repository changes:
   ```powershell
   git pull origin main
   ```
2. Double-click [`Setup_First_Time.bat`](./Setup_First_Time.bat) (requires Python 3.10–3.12 installed).
   - Creates `.venv/`, installs `requirements.txt`, and verifies `fastapi`, `uvicorn`, `streamlit`, `xgboost`, `scikit-learn`, and `plotly`.

### Windows (During Defense — 100% offline)
1. **Start both servers (1 click):** Double-click [`Start_Demo.bat`](./Start_Demo.bat) (or run `powershell -ExecutionPolicy Bypass -File ".\demo\start_demo.ps1"`).
   - Starts **FastAPI** on `http://127.0.0.1:8000`
   - Starts **Streamlit Dashboard** on `http://127.0.0.1:8501` (wired live to FastAPI via `API_BASE_URL=http://127.0.0.1:8000`)
   - Automatically opens both tabs in your default browser once healthy.
2. **Pre-position two browser tabs before speaking:**
   - **Browser Tab 1:** `http://127.0.0.1:8501` (Streamlit Executive Dashboard)
   - **Browser Tab 2:** `http://127.0.0.1:8000/docs` (FastAPI Swagger UI)
   - **Optional Terminal:** Keep PowerShell ready to run `powershell -ExecutionPolicy Bypass -File ".\demo\run_api_demo.ps1"` for a fast 5-call live API proof.
3. **After the defense:** Double-click [`Stop_Demo.bat`](./Stop_Demo.bat) (or run `.\demo\stop_demo.ps1`) to shut down both background servers cleanly and free ports `8000` and `8501`.

### macOS / Linux Teammates
1. **One-time setup:**
   ```bash
   git pull origin main
   python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
   ```
2. **Start / Stop during defense:**
   ```bash
   bash demo/start_demo.sh
   # ... present dashboard & Swagger UI ...
   bash demo/stop_demo.sh
   ```

---

## 2. Minute-by-Minute Defense Script (5–7 Minutes)

### `0:00 – 1:00` | Tab 1: Executive KPIs & Trends (Real UCI Data)
- **What to say:**
  *"Instead of synthetic toy data, our platform runs end-to-end on the real UCI Online Retail II dataset: `1,067,371` raw invoice lines cleaned into `797,885` valid customer lines, modeling `4,285` B2B/retail accounts across `32,568` orders."*
- **Point to the top KPI row:**
  - **Gross Revenue:** `$24.24M` across `32,568` orders
  - **Net Revenue:** `$23.22M` (`95.8%` margin after cancellations/returns)
  - **Active Accounts:** `4,285` (`7.6` avg orders)
  - **Orders with Returns:** `17.5%`
  - **Churn Rate:** `53.6%` *(strict forward 6-month cohort after the `2010-12-09` cutoff)*
  - **Next 12M Revenue:** `$10.15M` *(actual observed post-cutoff revenue)*
- **Live interaction (10s):** In the left sidebar under **Decision Filters**, uncheck all Macro-Regions except `United Kingdom` (or filter Segments to `Enterprise`) to show all KPIs, monthly trajectory, and category bars recalculate dynamically, then reset the filter back to all values.

---

### `1:00 – 2:00` | Tabs 2 & 3: Geographic Intelligence & Customer Segments
- **Switch to Tab 2 (`Geographic & Market Intelligence`):**
  - Show the global revenue choropleth across `43` operating countries grouped into `5` macro-regions, plus regional churn benchmarks.
  - Scroll briefly to the **External Macroeconomic & FX Feed**: historical ECB FX rates and World Bank 2010 GDP growth integrated alongside internal orders.
- **Switch to Tab 3 (`Churn Drivers & Segments`):**
  - Point to the **2D PCA Behavioral Customer Segmentation** scatter plot showing the 4 KMeans behavioral personas learned from real RFM and engagement features:
    - **Top Wholesale Buyers** (`22` accounts · `3.3d` avg recency · `82.4` avg orders · `$117,083` avg rev · **4.55% churn**)
    - **Regular Buyers** (`1,001` accounts · `32.6d` recency · `9.9` avg orders · `$7,738` avg rev · **18.28% churn**)
    - **Occasional Buyers** (`2,286` accounts · `49.0d` recency · `2.6` avg orders · `$1,154` avg rev · **58.97% churn**)
    - **Lapsed Buyers** (`976` accounts · `245.0d` recency · `1.5` avg orders · `$676` avg rev · **78.38% churn**)
  - Scroll down to the **High-Priority At-Risk Accounts Watchlist** (`recency > 90 days` sorted by historical revenue) and highlight the **Download High-Risk Watchlist (CSV)** export for CRM teams.

---

### `2:00 – 4:00` | Tab 4: Live ML Decision Simulator (Backed by FastAPI)
- **What to say:**
  *"Every prediction here goes through our serialized champion pipelines via live HTTP calls to FastAPI (`API_BASE_URL=http://127.0.0.1:8000`)—returning Churn Risk, 12-Month CLV with an 80% empirical prediction band, Behavioral Persona, and a prescriptive action."*
- **Demo Scenario A — At-Risk Lapsed SMB Account:**
  Set the form inputs to:
  - **Segment:** `SMB` | **Macro-Region:** `United Kingdom` | **Primary Category:** `Other Giftware`
  - **Recency (Days Since Order):** `310` | **Historical Orders:** `1`
  - **Historical Revenue ($):** `400` | **Recent 90-Day Revenue ($):** `0`
  - **Cancellation Invoices:** `2` | **Share of Orders Returned:** `0.50`
  - **Account Tenure (Days):** `340` | **Market GDP Growth (%):** `2.1`
  - Click **Run ML Decision Prediction** → Point out:
    - **Churn Probability:** **60.0%** (`churn_prediction = 1`, `Medium Risk`)
    - **Projected 12M Revenue:** **~$401** (`80% Band: $0–$5,786`)
    - **Behavioral Persona:** **Lapsed Buyers (`Cluster #2`)**
    - **Top Risk Signals:** `Elevated Inactivity (> 75 days)`, `High Share of Returned Orders`, `Declining 90-Day Spend Momentum`
- **Demo Scenario B — Active High-Value Enterprise Account:**
  Update the inputs to:
  - **Segment:** `Enterprise` | **Macro-Region:** `United Kingdom` | **Primary Category:** `Home Decor & Garden`
  - **Recency (Days Since Order):** `5` | **Historical Orders:** `25`
  - **Historical Revenue ($):** `120000` | **Recent 90-Day Revenue ($):** `45000`
  - **Cancellation Invoices:** `1` | **Share of Orders Returned:** `0.05`
  - **Account Tenure (Days):** `370` | **Market GDP Growth (%):** `2.1`
  - Click **Run ML Decision Prediction** → Point out the immediate contrast:
    - **Churn Probability drops to:** **43.3%** (`churn_prediction = 0`)
    - **Projected 12M Revenue jumps to:** **~$110,328** (`80% Band: $104,944–$115,713`)
    - **Behavioral Persona:** **Regular Buyers (`Cluster #0`)**
    - **Top Risk Signals:** `No Warning Signals`

---

### `4:00 – 5:30` | FastAPI Microservice (`/docs` or `run_api_demo.ps1`)
Choose **either** the automated terminal demo **or** Swagger UI in your browser:

- **Option 1 (Fastest & cleanest — Terminal):**
  Run:
  ```powershell
  powershell -ExecutionPolicy Bypass -File ".\demo\run_api_demo.ps1"
  ```
  Walk through the 5 live HTTP calls (`GET /health`, `GET /api/v1/models/metadata`, two `POST /api/v1/predict/customer-360` calls including real Top Wholesale account `CUST-18102`, and `POST /api/v1/predict/batch` scoring 3 customers vectorized in a single call) and point out the `X-Process-Time-Ms` latency header.

- **Option 2 (Visual — Swagger UI at `http://127.0.0.1:8000/docs`):**
  > **Warning:** Do **not** submit Swagger's built-in default example blindly—it still carries legacy placeholder strings (`"North America"`, `"Cloud Software"`). Copy/paste the verified payloads from [`api_demo_payloads.json`](./api_demo_payloads.json) instead!
  1. Run `GET /api/v1/models/metadata` → show the champion models and test metrics.
  2. Run `POST /api/v1/predict/customer-360` with `top_wholesale_buyer` (`CUST-18102`, `order_frequency: 89`, `hist_total_revenue_usd: 550457.64`) → returns **Top Wholesale Buyers (`Cluster #1`)**, **43.2% churn**, **$394,376.46** projected 12M revenue.
  3. Run `POST /api/v1/predict/batch` with `batch_3_customers` → returns vectorized predictions for all 3 personas in one request.

---

### `5:30 – 6:30` | Tab 5: ML Governance & Data Quality
- **Switch to Tab 5 (`ML Governance & Data Quality`):**
  - **Automated ETL Data Quality Audit:** `0` duplicate orders/interactions remaining, `14,092` missing values imputed, `3` outliers fixed, **`0.0000%` post-ETL error rate** across `43,918` validation checks completed in **`3.84s`**.
  - **MLflow Model Benchmarking & Selection (Champions selected strictly by Cross-Validation):**
    - **Churn Classification:** `XGBClassifier` (`CV F1 = 0.772`, `Test F1 = 0.763`, `ROC-AUC = 0.770`, `PR-AUC = 0.775`, `Recall = 93.3%`)
    - **12M CLV Regression:** `RidgeRegression` (`CV R² = 0.777`, `Test R² = 0.726`, `RMSE = $4,207` vs Dummy Baseline `$8,045`)
    - **Customer Segmentation:** `KMeans_k4` (`Silhouette = 0.394`, `Davies-Bouldin = 0.863`, `Calinski-Harabasz = 2,559.3`)

---

## 3. Judge Q&A Cheat Sheet

1. **Why weren't the original KPI targets (`F1 >= 0.82`, `R² >= 0.80`, `Silhouette >= 0.50`) met?**
   - Those thresholds were defined for our initial synthetic dataset. In `2c734db`, we migrated completely to noisy real-world **UCI Online Retail II** transactions and removed 9 uninformative/placeholder columns (`contract_type`, `acquisition_channel`, `avg_delivery_days`, `avg_csat`, `avg_nps`, `escalation_rate`, `avg_resolution_hours`, `avg_discount_pct`, `competitor_price_index`). Rather than tuning on leakage or synthetic noise, we report honest real-data metrics.

2. **Why did `RidgeRegression` beat `RandomForestRegressor` for 12M Revenue when Random Forest had higher test R² (`0.865` vs `0.726`)?**
   - Champions are selected strictly by **cross-validation (`CV R²`)**, never by peeking at the holdout test set. `RidgeRegression` achieved the highest CV score (`0.777` vs `XGBRegressor 0.720` and `RandomForest 0.674`) because linear shrinkage handles extreme wholesale spenders (`$100k–$550k`) reliably across folds without overfitting.

3. **Why does the Risk Tier badge say `"Medium Risk"` for both 43% and 60% churn?**
   - Under heavy CV regularization on real retail invoices, `XGBClassifier` compresses raw probabilities into `~43%–62%` around the `53.6%` base churn rate while maintaining strong ranking power (`0.770 ROC-AUC`, `0.775 PR-AUC`). In `reports/metrics_summary.json`, our error analysis explicitly notes that lowering the operational alert threshold from `0.50` to `0.42` improves recall on high-CLV accounts; adding Platt/isotonic probability calibration is the natural production follow-up.

4. **How did you prevent data leakage?**
   - Strict temporal cutoffs: all features are aggregated strictly **on or before `2010-12-09`**. Churn (`is_churned`) is observed purely in the forward 6-month window (`2010-12-10` to `2011-06-09`), and `next_12m_revenue_usd` is observed purely in the forward 12-month window (`2010-12-10` to `2011-12-09`). Zero placeholder columns remain in the models.

5. **Is the Streamlit simulator really calling the FastAPI service?**
   - Yes. `start_demo.ps1` (and `start_demo.sh`) sets `API_BASE_URL=http://127.0.0.1:8000`, so `dashboard/app.py`'s `_score_customer_scenario()` sends live `POST /api/v1/predict/customer-360` requests to FastAPI (falling back to in-process inference only if the API is offline).

6. **What about the 6 failing unit tests and older docs mentioned in the commit history?**
   - Commit `2c734db` transparently flagged 6 tests whose assertions still expect the earlier synthetic KPI thresholds or legacy columns, along with notebooks/docs created before the real-data switch. Our defense demo showcases the working, retrained real-data platform as-is without altering any source files.
