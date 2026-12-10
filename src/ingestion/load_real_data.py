"""Load the REAL UCI "Online Retail II" dataset into the operational 3NF schema.

Source
------
Chen, D. (2012). *Online Retail II* [Dataset]. UCI Machine Learning Repository.
https://doi.org/10.24432/C5CG6D  (licence: CC BY 4.0)

All real transactions (Dec-2009 .. Dec-2011) of a UK-based, registered non-store
online retailer of all-occasion giftware. Many customers are wholesalers.

Mapping onto the platform schema (``sql/schema.sql``)
-----------------------------------------------------
* ``fact_orders``      one row per *purchase invoice* (not per line):
    - ``gross_revenue_usd`` = sum(Quantity * Price) of product lines (GBP -> USD)
    - ``shipping_cost_usd`` = POST / DOT / C2 postage & carriage lines
    - ``discount_pct``      = |"D" discount lines| / gross revenue
    - ``order_status``      = "Returned" when a later cancellation invoice (C...) of
      the same customer is linked to it (as-of join, never across the cutoff)
    - ``net_profit_usd``    = net revenue after discounts and cancellations
      (the source has no cost-of-goods, so margin cannot be computed)
* ``fact_customer_interactions`` one row per cancellation invoice (customer
  initiated return / cancellation event).
* ``customer_future_outcomes`` real forward outcomes measured after the cutoff:
    - ``is_churned``           = no purchase in the 6 months after the cutoff
    - ``next_12m_revenue_usd`` = real net revenue in the 12 months after the cutoff

Fields that do NOT exist in the source are held at a single constant value so they
carry no (fake) information: contract type, acquisition channel, payment method,
delivery days, CSAT, NPS, resolution hours, escalation.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text

from src.config import get_logger, settings
from src.ingestion import seed_database

logger = get_logger(__name__)

# Historical ECB reference rate on the cutoff date (api.frankfurter.dev, 2010-12-09):
# 1 USD = 0.63433 GBP  ->  1 GBP = 1.5765 USD
GBP_TO_USD: float = round(1.0 / 0.63433, 4)

REAL_CUTOFF = pd.Timestamp("2010-12-09")
CHURN_WINDOW_END = REAL_CUTOFF + pd.DateOffset(months=6)
REVENUE_WINDOW_END = REAL_CUTOFF + pd.DateOffset(months=12)

SHIPPING_CODES = {"POST", "DOT", "C2"}
DISCOUNT_CODES = {"D"}

REAL_REGIONS_SPEC: list[dict[str, Any]] = [
    {"region_id": 1, "macro_region": "United Kingdom", "country_code": "GBR",
     "country_name": "United Kingdom", "currency_code": "GBP", "primary_city": "London",
     "latitude": 51.5074, "longitude": -0.1278, "market_tier": "Home Market"},
    {"region_id": 2, "macro_region": "Western Europe", "country_code": "DEU",
     "country_name": "Germany", "currency_code": "EUR", "primary_city": "Berlin",
     "latitude": 52.5200, "longitude": 13.4050, "market_tier": "Core Export"},
    {"region_id": 3, "macro_region": "Western Europe", "country_code": "FRA",
     "country_name": "France", "currency_code": "EUR", "primary_city": "Paris",
     "latitude": 48.8566, "longitude": 2.3522, "market_tier": "Core Export"},
    {"region_id": 4, "macro_region": "Southern Europe", "country_code": "ESP",
     "country_name": "Spain", "currency_code": "EUR", "primary_city": "Madrid",
     "latitude": 40.4168, "longitude": -3.7038, "market_tier": "Export"},
    {"region_id": 5, "macro_region": "Western Europe", "country_code": "BEL",
     "country_name": "Belgium", "currency_code": "EUR", "primary_city": "Brussels",
     "latitude": 50.8503, "longitude": 4.3517, "market_tier": "Export"},
    {"region_id": 6, "macro_region": "Southern Europe", "country_code": "PRT",
     "country_name": "Portugal", "currency_code": "EUR", "primary_city": "Lisbon",
     "latitude": 38.7223, "longitude": -9.1393, "market_tier": "Export"},
    {"region_id": 7, "macro_region": "Western Europe", "country_code": "NLD",
     "country_name": "Netherlands", "currency_code": "EUR", "primary_city": "Amsterdam",
     "latitude": 52.3676, "longitude": 4.9041, "market_tier": "Core Export"},
    {"region_id": 8, "macro_region": "Western Europe", "country_code": "CHE",
     "country_name": "Switzerland", "currency_code": "CHF", "primary_city": "Zurich",
     "latitude": 47.3769, "longitude": 8.5417, "market_tier": "Export"},
    {"region_id": 9, "macro_region": "Northern Europe", "country_code": "SWE",
     "country_name": "Sweden", "currency_code": "SEK", "primary_city": "Stockholm",
     "latitude": 59.3293, "longitude": 18.0686, "market_tier": "Export"},
    {"region_id": 10, "macro_region": "Southern Europe", "country_code": "ITA",
     "country_name": "Italy", "currency_code": "EUR", "primary_city": "Rome",
     "latitude": 41.9028, "longitude": 12.4964, "market_tier": "Export"},
    {"region_id": 11, "macro_region": "Rest of World", "country_code": "AUS",
     "country_name": "Australia", "currency_code": "AUD", "primary_city": "Sydney",
     "latitude": -33.8688, "longitude": 151.2093, "market_tier": "Export"},
    {"region_id": 12, "macro_region": "Rest of World", "country_code": "WLD",
     "country_name": "Other Countries", "currency_code": "USD", "primary_city": "Various",
     "latitude": 0.0, "longitude": 0.0, "market_tier": "Long Tail"},
]

COUNTRY_TO_REGION: dict[str, int] = {
    "United Kingdom": 1, "Germany": 2, "France": 3, "Spain": 4, "Belgium": 5,
    "Portugal": 6, "Netherlands": 7, "Switzerland": 8, "Sweden": 9, "Italy": 10,
    "Australia": 11,
}

# Ordered keyword rules: first match wins.
CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("Christmas & Seasonal", ("CHRISTMAS", "XMAS", "ADVENT", "SANTA", "REINDEER",
                              "SNOWFLAKE", "EASTER", "HALLOWEEN", "NATIVITY")),
    ("Lighting & Candles", ("LIGHT", "CANDLE", "LANTERN", "LAMP", "NIGHTLIGHT", "WARMER")),
    ("Bags & Storage", ("BAG", "BOX", "TIN", "STORAGE", "BASKET", "WICKER", "CASE",
                        "DRAWER", "HAMPER", "PURSE", "TRUNK", "CRATE")),
    ("Kitchen & Dining", ("CAKE", "TEA", "MUG", "CUP", "PLATE", "BOWL", "CUTLERY", "JAR",
                          "PANTRY", "BAKING", "NAPKIN", "SPOON", "TRAY", "JUG", "GLASS",
                          "COFFEE", "KITCHEN", "APRON", "LUNCH", "PICNIC", "CHOPSTICK")),
    ("Stationery, Gifts & Party", ("CARD", "PAPER", "WRAP", "BUNTING", "PARTY", "NOTEBOOK",
                                   "PEN", "PENCIL", "STICKER", "GIFT", "RIBBON", "KIT",
                                   "CRAFT", "TOY", "DOLLY", "GAME", "BALLOON", "JIGSAW",
                                   "BOOK", "CRAYON", "CHALK", "TISSUE")),
    ("Home Decor & Garden", ("SIGN", "DOORMAT", "FRAME", "CLOCK", "HANGING", "CUSHION",
                             "MIRROR", "WALL", "GARDEN", "PARASOL", "DECORATION", "HEART",
                             "BOTTLE", "CABINET", "ORNAMENT", "VASE", "PLANTER", "HOOK",
                             "DOOR", "WREATH", "FLOWER", "BIRD", "QUILT", "THROW")),
]
OTHER_CATEGORY = "Other Giftware"


def apply_real_data_specs() -> None:
    """Point the shared region / category specs at the real-data universe (in place).

    ``api_connector`` and ``web_scraper`` import these objects from
    ``seed_database``; mutating them in place keeps those connectors working
    unchanged for the real dataset.
    """
    seed_database.REGIONS_SPEC[:] = [dict(r) for r in REAL_REGIONS_SPEC]
    seed_database.CATEGORY_SPECS.clear()
    for cat, _ in CATEGORY_RULES:
        seed_database.CATEGORY_SPECS[cat] = {"base_price": 10.0, "cost_ratio": 0.0,
                                             "price_index": 1.0}
    seed_database.CATEGORY_SPECS[OTHER_CATEGORY] = {"base_price": 10.0, "cost_ratio": 0.0,
                                                    "price_index": 1.0}


def categorize(description: str) -> str:
    """Assign a merchandise category from the product description keywords."""
    tokens = set(re.findall(r"[A-Z]+", str(description).upper()))
    joined = " ".join(sorted(tokens))
    for cat, keywords in CATEGORY_RULES:
        for kw in keywords:
            if kw in tokens or (len(kw) > 4 and kw in joined):
                return cat
    return OTHER_CATEGORY


def _read_source(csv_path: Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Read the raw export and profile real data-quality issues."""
    raw = pd.read_csv(
        csv_path, dtype={"Invoice": str, "StockCode": str}, parse_dates=["InvoiceDate"]
    )
    profile: dict[str, Any] = {
        "source": "UCI Online Retail II (doi:10.24432/C5CG6D)",
        "raw_lines": int(len(raw)),
        "date_min": str(raw["InvoiceDate"].min()),
        "date_max": str(raw["InvoiceDate"].max()),
        "lines_missing_customer_id": int(raw["Customer ID"].isna().sum()),
        "exact_duplicate_lines": int(raw.duplicated().sum()),
        "missing_descriptions": int(raw["Description"].isna().sum()),
        "zero_or_negative_price_lines": int((raw["Price"] <= 0).sum()),
        "cancellation_lines": int(raw["Invoice"].str.startswith("C").sum()),
        "countries": int(raw["Country"].nunique()),
        "gbp_to_usd_rate": GBP_TO_USD,
    }
    df = raw.dropna(subset=["Customer ID"]).drop_duplicates().copy()
    df["customer_id"] = df["Customer ID"].astype(int)
    df["StockCode"] = df["StockCode"].str.strip().str.upper()
    df["is_cancel"] = df["Invoice"].str.startswith("C")
    df["is_product"] = df["StockCode"].str.match(r"^\d{5}")
    df["line_usd"] = df["Quantity"] * df["Price"] * GBP_TO_USD
    profile["non_product_lines_dropped"] = int(
        (~df["is_product"] & ~df["StockCode"].isin(SHIPPING_CODES | DISCOUNT_CODES)).sum()
    )
    profile["clean_lines_with_customer"] = int(len(df))
    return df, profile


def _build_products(df: pd.DataFrame) -> pd.DataFrame:
    """Build product dimension: one row per stock code with a keyword category."""
    prod_lines = df[df["is_product"] & ~df["is_cancel"] & (df["Price"] > 0)]
    agg = (
        prod_lines.groupby("StockCode")
        .agg(
            product_name=("Description", lambda s: s.dropna().mode().iloc[0]
                          if s.notna().any() else "UNKNOWN ITEM"),
            list_price_usd=("Price", "median"),
            units_sold=("Quantity", "sum"),
        )
        .reset_index()
        .sort_values("StockCode")
        .reset_index(drop=True)
    )
    agg["product_id"] = np.arange(1, len(agg) + 1)
    agg["sku"] = agg["StockCode"]
    agg["category"] = agg["product_name"].map(categorize)
    agg["list_price_usd"] = (agg["list_price_usd"] * GBP_TO_USD).round(2)
    agg["unit_cost_usd"] = 0.0  # not available in source
    agg["reorder_level"] = 25
    agg["stock_quantity"] = 100
    return agg[[
        "product_id", "sku", "product_name", "category", "unit_cost_usd",
        "list_price_usd", "reorder_level", "stock_quantity",
    ]]


def _invoice_table(df: pd.DataFrame, products: pd.DataFrame) -> pd.DataFrame:
    """Collapse purchase lines into one order per invoice."""
    sku_to_pid = dict(zip(products["sku"], products["product_id"]))
    buy = df[~df["is_cancel"]].copy()
    prod = buy[buy["is_product"] & (buy["Price"] > 0) & (buy["Quantity"] > 0)].copy()
    prod["product_id"] = prod["StockCode"].map(sku_to_pid)

    top_pid = (
        prod.sort_values("line_usd", ascending=False)
        .drop_duplicates("Invoice")[["Invoice", "product_id"]]
    )
    inv = (
        prod.groupby("Invoice")
        .agg(
            customer_id=("customer_id", "first"),
            order_dt=("InvoiceDate", "min"),
            quantity=("Quantity", "sum"),
            gross_revenue_usd=("line_usd", "sum"),
            country=("Country", "first"),
        )
        .reset_index()
        .merge(top_pid, on="Invoice", how="left")
    )
    ship = (
        buy[buy["StockCode"].isin(SHIPPING_CODES)].groupby("Invoice")["line_usd"].sum()
        .rename("shipping_cost_usd")
    )
    disc = (
        buy[buy["StockCode"].isin(DISCOUNT_CODES)].groupby("Invoice")["line_usd"].sum()
        .abs().rename("discount_usd")
    )
    inv = inv.merge(ship, on="Invoice", how="left").merge(disc, on="Invoice", how="left")
    inv[["shipping_cost_usd", "discount_usd"]] = inv[
        ["shipping_cost_usd", "discount_usd"]
    ].fillna(0.0)
    inv = inv[inv["gross_revenue_usd"] > 0].copy()
    inv["discount_pct"] = (inv["discount_usd"] / inv["gross_revenue_usd"]).clip(0.0, 0.5)
    return inv


def _link_cancellations(inv: pd.DataFrame, df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """As-of join each cancellation to the customer's latest prior purchase invoice.

    Cancellations are never linked across the feature cutoff, preventing leakage
    of post-cutoff behaviour into historical order status.
    """
    canc = (
        df[df["is_cancel"]]
        .groupby("Invoice")
        .agg(customer_id=("customer_id", "first"), cancel_dt=("InvoiceDate", "min"),
             cancelled_usd=("line_usd", "sum"))
        .reset_index()
    )
    canc["cancelled_usd"] = canc["cancelled_usd"].abs()

    linked_parts = []
    for side in ("hist", "fwd"):
        if side == "hist":
            inv_s = inv[inv["order_dt"] <= REAL_CUTOFF + pd.Timedelta(hours=23, minutes=59)]
            can_s = canc[canc["cancel_dt"] <= REAL_CUTOFF + pd.Timedelta(hours=23, minutes=59)]
        else:
            inv_s = inv[inv["order_dt"] > REAL_CUTOFF + pd.Timedelta(hours=23, minutes=59)]
            can_s = canc[canc["cancel_dt"] > REAL_CUTOFF + pd.Timedelta(hours=23, minutes=59)]
        m = pd.merge_asof(
            can_s.sort_values("cancel_dt"),
            inv_s[["Invoice", "customer_id", "order_dt"]].sort_values("order_dt"),
            left_on="cancel_dt", right_on="order_dt", by="customer_id",
            direction="backward", suffixes=("_c", ""),
        )
        linked_parts.append(m.dropna(subset=["Invoice"]))
    linked = pd.concat(linked_parts, ignore_index=True)
    per_inv = linked.groupby("Invoice")["cancelled_usd"].sum().rename("cancelled_usd")

    out = inv.merge(per_inv, on="Invoice", how="left")
    out["cancelled_usd"] = out["cancelled_usd"].fillna(0.0)
    return out, canc


def load_real_online_retail(
    csv_path: Path, db_url: str | None = None
) -> dict[str, Any]:
    """Load the real dataset into the operational SQL database (replacing tables).

    Args:
        csv_path: Path to the CSV export of ``online_retail_II.xlsx`` (both sheets).
        db_url: Optional SQLAlchemy URL; defaults to ``settings.database_url``.

    Returns:
        Data profile dictionary (also written to ``reports/real_data_profile.json``).
    """
    settings.ensure_directories()
    df, profile = _read_source(csv_path)
    products = _build_products(df)
    inv = _invoice_table(df, products)
    inv, canc = _link_cancellations(inv, df)

    cutoff_end = REAL_CUTOFF + pd.Timedelta(hours=23, minutes=59, seconds=59)
    hist_inv = inv[inv["order_dt"] <= cutoff_end]
    hist_customers = sorted(hist_inv["customer_id"].unique().tolist())
    inv = inv[inv["customer_id"].isin(hist_customers)].copy()
    canc = canc[canc["customer_id"].isin(hist_customers)].copy()

    # ---- Customers ------------------------------------------------------------
    hist_inv = inv[inv["order_dt"] <= cutoff_end].copy()
    hist_inv["net_usd"] = (
        hist_inv["gross_revenue_usd"] - hist_inv["discount_usd"] - hist_inv["cancelled_usd"]
    )
    cust = (
        hist_inv.groupby("customer_id")
        .agg(first_dt=("order_dt", "min"),
             country=("country", lambda s: s.mode().iloc[0]),
             hist_net=("net_usd", "sum"))
        .reset_index()
    )
    q90, q60 = cust["hist_net"].quantile([0.90, 0.60])
    cust["segment"] = np.select(
        [cust["hist_net"] >= q90, cust["hist_net"] >= q60],
        ["Enterprise", "Mid-Market"], default="SMB",
    )
    cust["region_id"] = cust["country"].map(COUNTRY_TO_REGION).fillna(12).astype(int)
    cust["account_tenure_days"] = (
        (REAL_CUTOFF - cust["first_dt"].dt.normalize()).dt.days.clip(lower=1).astype(int)
    )
    customers = pd.DataFrame({
        "customer_id": cust["customer_id"],
        "customer_code": "CUST-" + cust["customer_id"].astype(str),
        "company_name": "Retail Customer " + cust["customer_id"].astype(str),
        "segment": cust["segment"],
        "contract_type": "Monthly",          # not in source -> constant
        "acquisition_channel": "Online Store",  # not in source -> constant
        "region_id": cust["region_id"],
        "signup_date": cust["first_dt"].dt.date.astype(str),
        "account_tenure_days": cust["account_tenure_days"],
        "is_active": 1,
    })
    region_of = dict(zip(customers["customer_id"], customers["region_id"]))

    # ---- Orders ---------------------------------------------------------------
    inv = inv.sort_values(["order_dt", "Invoice"]).reset_index(drop=True)
    orders = pd.DataFrame({
        "order_id": np.arange(1, len(inv) + 1),
        "order_code": "INV-" + inv["Invoice"],
        "customer_id": inv["customer_id"],
        "product_id": inv["product_id"].astype(int),
        "region_id": inv["customer_id"].map(region_of).astype(int),
        "order_date": inv["order_dt"].dt.date.astype(str),
        "quantity": inv["quantity"].astype(int),
        "unit_price_usd": (inv["gross_revenue_usd"] / inv["quantity"]).round(4),
        "discount_pct": inv["discount_pct"].round(4),
        "shipping_cost_usd": inv["shipping_cost_usd"].round(2),
        "gross_revenue_usd": inv["gross_revenue_usd"].round(2),
        "net_profit_usd": (
            inv["gross_revenue_usd"] - inv["discount_usd"] - inv["cancelled_usd"]
        ).round(2),
        "delivery_days": 3.0,                # not in source -> constant
        "payment_method": "Credit Card",     # not in source -> constant
        "order_status": np.where(inv["cancelled_usd"] > 0, "Returned", "Completed"),
    })

    # ---- Interactions (cancellation / return events) ---------------------------
    canc = canc.sort_values("cancel_dt").reset_index(drop=True)
    interactions = pd.DataFrame({
        "interaction_id": np.arange(1, len(canc) + 1),
        "ticket_code": "CAN-" + canc["Invoice"],
        "customer_id": canc["customer_id"],
        "interaction_date": canc["cancel_dt"].dt.date.astype(str),
        "channel": "Portal",
        "issue_category": "Order Cancellation / Return",
        "resolution_hours": np.nan,   # not in source -> imputed by ETL
        "csat_score": np.nan,         # not in source -> imputed by ETL
        "nps_score": 7,               # not in source -> constant
        "escalated": 0,               # not in source -> constant
    })

    # ---- Real forward outcomes -----------------------------------------------
    fwd = inv[inv["order_dt"] > cutoff_end].copy()
    fwd["net_usd"] = fwd["gross_revenue_usd"] - fwd["discount_usd"] - fwd["cancelled_usd"]
    churn_end = CHURN_WINDOW_END + pd.Timedelta(hours=23, minutes=59, seconds=59)
    rev_end = REVENUE_WINDOW_END + pd.Timedelta(hours=23, minutes=59, seconds=59)
    active_6m = set(fwd.loc[fwd["order_dt"] <= churn_end, "customer_id"])
    rev_12m = fwd[fwd["order_dt"] <= rev_end].groupby("customer_id")["net_usd"].sum()
    outcomes = pd.DataFrame({
        "customer_id": customers["customer_id"],
        "observation_cutoff": REAL_CUTOFF.date().isoformat(),
        "is_churned": (~customers["customer_id"].isin(active_6m)).astype(int),
        "next_12m_revenue_usd": (
            customers["customer_id"].map(rev_12m).fillna(0.0).clip(lower=0.0).round(2)
        ),
    })

    regions = pd.DataFrame(REAL_REGIONS_SPEC)

    target_url = db_url or settings.database_url
    engine = create_engine(target_url)
    with engine.begin() as conn:
        for tbl in ("customer_future_outcomes", "fact_customer_interactions", "fact_orders",
                    "dim_customers", "dim_products", "dim_regions"):
            conn.execute(text(f"DROP TABLE IF EXISTS {tbl}"))
    regions.to_sql("dim_regions", engine, index=False)
    products.to_sql("dim_products", engine, index=False)
    customers.to_sql("dim_customers", engine, index=False)
    orders.to_sql("fact_orders", engine, index=False)
    interactions.to_sql("fact_customer_interactions", engine, index=False)
    outcomes.to_sql("customer_future_outcomes", engine, index=False)

    profile.update({
        "feature_cutoff": REAL_CUTOFF.date().isoformat(),
        "churn_window_end": CHURN_WINDOW_END.date().isoformat(),
        "revenue_window_end": REVENUE_WINDOW_END.date().isoformat(),
        "customers_modelled": int(len(customers)),
        "products": int(len(products)),
        "orders_total": int(len(orders)),
        "orders_historical": int((pd.to_datetime(orders["order_date"]) <= REAL_CUTOFF).sum()),
        "orders_forward": int((pd.to_datetime(orders["order_date"]) > REAL_CUTOFF).sum()),
        "orders_with_returns": int((orders["order_status"] == "Returned").sum()),
        "cancellation_events": int(len(interactions)),
        "churn_rate_pct": round(float(outcomes["is_churned"].mean() * 100.0), 2),
        "median_next_12m_revenue_usd": float(outcomes["next_12m_revenue_usd"].median()),
        "mean_next_12m_revenue_usd": round(float(outcomes["next_12m_revenue_usd"].mean()), 2),
        "segment_counts": customers["segment"].value_counts().to_dict(),
        "region_counts": customers["region_id"].map(
            {r["region_id"]: r["country_name"] for r in REAL_REGIONS_SPEC}
        ).value_counts().to_dict(),
        "category_counts": products["category"].value_counts().to_dict(),
        "fields_not_in_source_held_constant": [
            "contract_type", "acquisition_channel", "payment_method", "delivery_days",
            "csat_score", "nps_score", "resolution_hours", "escalated", "unit_cost_usd",
        ],
    })
    (settings.reports_dir / "real_data_profile.json").write_text(
        json.dumps(profile, indent=2, default=str), encoding="utf-8"
    )
    logger.info(
        "Real data loaded: %d customers, %d orders, %d cancellations, churn=%.1f%%",
        len(customers), len(orders), len(interactions), profile["churn_rate_pct"],
    )
    return profile
