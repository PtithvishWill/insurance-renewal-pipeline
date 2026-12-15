"""
03_build_star_schema.py
-----------------------
Stage 3 of the Insurance Renewal Data Engineering Pipeline.

Responsibilities:
1. Load the cleaned master dataset Data/RENEWAL_MASTER.csv.
2. Build a normalized Star Schema (dimensions + fact tables) under
   powerbi/star_schema/ ready for Power BI Desktop import:
   - dim_rm_hierarchy.csv
   - dim_geography.csv
   - dim_product.csv
   - dim_policy_client.csv
   - dim_date.csv
   - dim_dq_rules.csv
   - fact_renewals.csv
   - fact_dq_audit.csv
3. Validate referential integrity (0 orphan foreign keys) across all tables.
4. Generate powerbi/dax_measures.dax with dynamic DAX measures for all required
   KPIs (Renewal Rate, Overdue/At-Risk, PR_RATIO & Premium Growth, RM
   Performance & Contact Coverage, and Data Quality Audit).
5. Generate powerbi/PowerBI_Setup_Guide.md documenting relationships and the
   5-page dashboard architecture.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------
# Configuration & Paths
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "Data"
MASTER_CSV_PATH = DATA_DIR / "RENEWAL_MASTER.csv"
DQ_REPORT_CSV_PATH = DATA_DIR / "data_quality_report.csv"

POWERBI_DIR = BASE_DIR / "powerbi"
STAR_SCHEMA_DIR = POWERBI_DIR / "star_schema"
DAX_PATH = POWERBI_DIR / "dax_measures.dax"
GUIDE_PATH = POWERBI_DIR / "PowerBI_Setup_Guide.md"

PRODUCT_CATEGORY_MAP: Dict[str, str] = {
    "Term Life": "Life Protection",
    "Critical Illness": "Health & Protection",
    "Health": "Health & Protection",
    "Endowment": "Life & Savings",
    "ULIP": "Investment Linked",
    "Motor": "General - Auto",
    "Home": "General - Property",
    "Travel": "General - Travel",
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("build_star_schema")


def _to_date_key(series: pd.Series) -> pd.Series:
    """Convert datetime series to integer YYYYMMDD surrogate key (nullable Int64)."""
    dt = pd.to_datetime(series, errors="coerce")
    return dt.dt.strftime("%Y%m%d").astype("float").astype("Int64")


# ---------------------------------------------------------------------------
# Dimension & Fact Builders
# ---------------------------------------------------------------------------
def build_dim_rm_hierarchy(master: pd.DataFrame) -> pd.DataFrame:
    """Build RM -> BM -> BOM -> RD organizational hierarchy dimension."""
    cols = [
        "RM_ENTRA_ID", "RELATIONSHIP_MANAGER", "BM_ENTRA_ID", "BRANCH_MANAGER",
        "BOM_ENTRA_ID", "BUSINESS_OFFICE_MANAGER", "RD_ENTRA_ID",
        "REGIONAL_DIRECTOR", "REGION", "BRANCH",
    ]
    dim = master[cols].drop_duplicates(subset=["RM_ENTRA_ID"]).sort_values("RM_ENTRA_ID").reset_index(drop=True)
    assert dim["RM_ENTRA_ID"].is_unique, "RM_ENTRA_ID must be unique in dim_rm_hierarchy"
    return dim


def build_dim_geography(master: pd.DataFrame) -> pd.DataFrame:
    """Build Geography dimension (REGION + BRANCH) with deterministic GEO_KEY."""
    dim = (
        master[["REGION", "BRANCH", "RD_ENTRA_ID", "REGIONAL_DIRECTOR"]]
        .drop_duplicates(subset=["REGION", "BRANCH"])
        .sort_values(["REGION", "BRANCH"])
        .reset_index(drop=True)
    )
    dim.insert(0, "GEO_KEY", [f"GEO_{i:03d}" for i in range(1, len(dim) + 1)])
    return dim


def build_dim_product(master: pd.DataFrame) -> pd.DataFrame:
    """Build Product dimension with PRODUCT_KEY and category grouping."""
    dim = (
        master[["PRODUCT"]]
        .drop_duplicates()
        .sort_values("PRODUCT")
        .reset_index(drop=True)
    )
    dim.insert(0, "PRODUCT_KEY", [f"PRD_{i:03d}" for i in range(1, len(dim) + 1)])
    dim["PRODUCT_CATEGORY"] = dim["PRODUCT"].map(PRODUCT_CATEGORY_MAP).fillna("Other")
    return dim


def build_dim_policy_client(master: pd.DataFrame) -> pd.DataFrame:
    """Build Policy-Level Client & Agent dimension (1 row per policy; 8,000 unique phone/policy pairs)."""
    cols = [
        "POLICY_NUMBER", "CLIENT_NAME", "CLIENT_PHONE_NUMBER",
        "CLIENT_EMAIL_ADDRESS", "AGENT_NAME", "IS_VALID_PHONE", "IS_VALID_EMAIL",
    ]
    dim = master[cols].copy().sort_values("POLICY_NUMBER").reset_index(drop=True)
    dim.insert(0, "POLICY_CLIENT_KEY", [f"PCLI_{i:05d}" for i in range(1, len(dim) + 1)])
    return dim


def build_dim_date(master: pd.DataFrame) -> pd.DataFrame:
    """Build continuous calendar dimension spanning all policy & activity dates."""
    date_cols = [
        "RENEWAL_DATE", "MODIFIED_DATE", "CLIENT_CONTACTED_DATE",
        "POLICY_COVER_TILL", "REQUESTED_TIME", "UPDATED_TIME", "LOAD_DATE",
    ]
    all_dates = pd.concat([pd.to_datetime(master[c], errors="coerce") for c in date_cols]).dropna()
    min_date = all_dates.min().normalize()
    max_date = all_dates.max().normalize()

    dates = pd.date_range(min_date, max_date, freq="D")
    dim = pd.DataFrame({"DATE": dates})
    dim.insert(0, "DATE_KEY", dim["DATE"].dt.strftime("%Y%m%d").astype(int))
    dim["YEAR"] = dim["DATE"].dt.year
    dim["QUARTER"] = dim["DATE"].dt.quarter
    dim["QUARTER_LABEL"] = "Q" + dim["QUARTER"].astype(str) + " " + dim["YEAR"].astype(str)
    dim["MONTH_NUM"] = dim["DATE"].dt.month
    dim["MONTH_NAME"] = dim["DATE"].dt.strftime("%B")
    dim["MONTH_SHORT"] = dim["DATE"].dt.strftime("%b")
    dim["YEAR_MONTH"] = dim["DATE"].dt.strftime("%Y-%m")
    dim["WEEK_OF_YEAR"] = dim["DATE"].dt.isocalendar().week.astype(int)
    dim["DAY_OF_MONTH"] = dim["DATE"].dt.day
    dim["DAY_NAME"] = dim["DATE"].dt.strftime("%A")
    dim["IS_WEEKEND"] = dim["DATE"].dt.dayofweek >= 5
    # Indian Financial Year (Apr - Mar)
    fy_start = np.where(dim["MONTH_NUM"] >= 4, dim["YEAR"], dim["YEAR"] - 1)
    dim["INDIAN_FY"] = "FY" + pd.Series(fy_start).astype(str).str[-2:] + "-" + (pd.Series(fy_start) + 1).astype(str).str[-2:]
    dim["DATE"] = dim["DATE"].dt.strftime("%Y-%m-%d")
    return dim


def build_fact_renewals(
    master: pd.DataFrame,
    dim_geo: pd.DataFrame,
    dim_product: pd.DataFrame,
    dim_policy_client: pd.DataFrame,
) -> pd.DataFrame:
    """Build central fact_renewals table with foreign keys and numeric measures."""
    fact = master.merge(dim_geo[["GEO_KEY", "REGION", "BRANCH"]], on=["REGION", "BRANCH"], how="left")
    fact = fact.merge(dim_product[["PRODUCT_KEY", "PRODUCT"]], on="PRODUCT", how="left")
    fact = fact.merge(dim_policy_client[["POLICY_CLIENT_KEY", "POLICY_NUMBER"]], on="POLICY_NUMBER", how="left")

    fact["RENEWAL_DATE_KEY"] = _to_date_key(fact["RENEWAL_DATE"])
    fact["MODIFIED_DATE_KEY"] = _to_date_key(fact["MODIFIED_DATE"])
    fact["CONTACTED_DATE_KEY"] = _to_date_key(fact["CLIENT_CONTACTED_DATE"])
    fact["POLICY_COVER_TILL_KEY"] = _to_date_key(fact["POLICY_COVER_TILL"])

    fact_cols = [
        # Primary & Foreign Keys
        "POLICY_NUMBER", "NEW_POLICY_NUMBER", "RM_ENTRA_ID", "GEO_KEY",
        "PRODUCT_KEY", "POLICY_CLIENT_KEY", "RENEWAL_DATE_KEY", "MODIFIED_DATE_KEY",
        "CONTACTED_DATE_KEY", "POLICY_COVER_TILL_KEY",
        # Status & Categorical Attributes
        "STATUS", "STATUS1", "POL_CURRENT_STATUS", "POL_POLICY_STATUS",
        "EDIT_APPROVAL", "CLIENT_CONTACTED", "REASON", "COMMENTS", "CURRENCY",
        "AGEING_BUCKET", "PREMIUM_BAND", "PR_RATIO_BAND",
        "UPDATED_STATUS", "REQ_RM_ENTRA_ID", "REQ_REGION", "REQ_BRANCH",
        # Quantitative Measures
        "PREMIUM_AT_RENEWAL", "NEW_PREMIUM", "GROSS_PREMIUM", "LAC_PREMIUM",
        "PREMIUM_DIFF", "PR_RATIO", "DAYS_TO_RENEWAL", "DAYS_OVERDUE",
        "DAYS_SINCE_CONTACTED", "REQUEST_TURNAROUND_HOURS",
        # Analytical Flags
        "IS_RENEWED", "IS_NOT_RENEWED", "IS_OVERDUE", "IS_AT_RISK",
        "HAS_ANY_DQ_ISSUE", "HAS_REMEDIATED_DQ", "HAS_UNRESOLVED_OPS_GAP",
        "DQ_TIER", "IS_FINANCIAL_KPI_VALID", "IS_CONTACTABLE", "DQ_ISSUE_COUNT",
    ]
    fact = fact[fact_cols].copy()
    return fact


def build_fact_dq_audit(master: pd.DataFrame) -> pd.DataFrame:
    """Build 1:1 Data Quality Audit fact table with all individual DQ flags."""
    dq_cols = [c for c in master.columns if c.startswith("DQ_") and c not in ("DQ_TIER", "DQ_ISSUE_COUNT", "DQ_ISSUE_SUMMARY")]
    cols = [
        "POLICY_NUMBER", "DQ_TIER", "HAS_ANY_DQ_ISSUE", "HAS_REMEDIATED_DQ",
        "HAS_UNRESOLVED_OPS_GAP", "IS_FINANCIAL_KPI_VALID", "IS_CONTACTABLE",
        "DQ_ISSUE_COUNT", "DQ_ISSUE_SUMMARY",
    ] + dq_cols
    return master[cols].copy()


def validate_referential_integrity(
    fact: pd.DataFrame,
    dim_rm: pd.DataFrame,
    dim_geo: pd.DataFrame,
    dim_prod: pd.DataFrame,
    dim_policy_client: pd.DataFrame,
    dim_date: pd.DataFrame,
) -> None:
    """Assert zero orphan foreign keys between fact_renewals and all dimensions."""
    assert fact["POLICY_NUMBER"].is_unique
    assert set(fact["RM_ENTRA_ID"]).issubset(set(dim_rm["RM_ENTRA_ID"])), "Orphan RM_ENTRA_ID"
    assert set(fact["GEO_KEY"]).issubset(set(dim_geo["GEO_KEY"])), "Orphan GEO_KEY"
    assert set(fact["PRODUCT_KEY"]).issubset(set(dim_prod["PRODUCT_KEY"])), "Orphan PRODUCT_KEY"
    assert set(fact["POLICY_CLIENT_KEY"]).issubset(set(dim_policy_client["POLICY_CLIENT_KEY"])), "Orphan POLICY_CLIENT_KEY"

    valid_dates = set(dim_date["DATE_KEY"])
    for dcol in ["RENEWAL_DATE_KEY", "MODIFIED_DATE_KEY", "CONTACTED_DATE_KEY", "POLICY_COVER_TILL_KEY"]:
        non_null = set(fact[dcol].dropna().astype(int))
        assert non_null.issubset(valid_dates), f"Orphan keys in {dcol}"
    logger.info("Referential integrity verified: 0 orphan keys across all dimensions.")


# ---------------------------------------------------------------------------
# Power BI DAX Measures & Setup Guide
# ---------------------------------------------------------------------------
DAX_MEASURES_CONTENT = """// ============================================================================
// Insurance Renewal Pipeline — Dynamic DAX Measures
// Model Fact Table: fact_renewals
// ============================================================================

// --- 1. Policy Volume & Renewal Performance --------------------------------
Total Policies =
COUNTROWS(fact_renewals)

Renewed Policies =
CALCULATE(
    COUNTROWS(fact_renewals),
    fact_renewals[STATUS] = "RENEWED"
)

Not Renewed Policies =
CALCULATE(
    COUNTROWS(fact_renewals),
    fact_renewals[STATUS] = "NOT RENEWED"
)

Pending Client Policies =
CALCULATE(
    COUNTROWS(fact_renewals),
    fact_renewals[STATUS] = "PENDING CLIENT"
)

In Progress Policies =
CALCULATE(
    COUNTROWS(fact_renewals),
    fact_renewals[STATUS] = "IN PROGRESS"
)

Escalated Policies =
CALCULATE(
    COUNTROWS(fact_renewals),
    fact_renewals[STATUS] = "ESCALATED"
)

Renewal Rate % =
DIVIDE([Renewed Policies], [Total Policies], 0)

Non-Renewal Rate % =
DIVIDE([Not Renewed Policies], [Total Policies], 0)

// --- 2. Overdue & At-Risk Policies -----------------------------------------
Overdue Policies =
CALCULATE(
    COUNTROWS(fact_renewals),
    fact_renewals[IS_OVERDUE] = TRUE()
)

At-Risk Policies =
CALCULATE(
    COUNTROWS(fact_renewals),
    fact_renewals[IS_AT_RISK] = TRUE()
)

At-Risk Rate % =
DIVIDE([At-Risk Policies], [Total Policies], 0)

At-Risk Premium =
CALCULATE(
    SUM(fact_renewals[NEW_PREMIUM]),
    fact_renewals[IS_AT_RISK] = TRUE()
)

At-Risk Premium (Lakhs) =
DIVIDE([At-Risk Premium], 100000, 0)

Avg Days Overdue =
CALCULATE(
    AVERAGE(fact_renewals[DAYS_OVERDUE]),
    fact_renewals[DAYS_OVERDUE] > 0
)

// --- 3. Premium Value & Growth (PR_RATIO) ----------------------------------
Total Premium at Renewal =
SUM(fact_renewals[PREMIUM_AT_RENEWAL])

Total New Premium =
SUM(fact_renewals[NEW_PREMIUM])

Total Gross Premium =
SUM(fact_renewals[GROSS_PREMIUM])

Total New Premium (Lakhs) =
SUM(fact_renewals[LAC_PREMIUM])

Renewed Premium =
CALCULATE(
    SUM(fact_renewals[NEW_PREMIUM]),
    fact_renewals[STATUS] = "RENEWED"
)

Total Premium Growth =
SUM(fact_renewals[PREMIUM_DIFF])

Premium Growth % =
DIVIDE([Total Premium Growth], [Total Premium at Renewal], 0)

Average PR Ratio =
AVERAGE(fact_renewals[PR_RATIO])

Weighted PR Ratio =
DIVIDE([Total New Premium], [Total Premium at Renewal], 0)

// --- 4. RM Performance & Client Contact Coverage ---------------------------
Contacted Policies =
CALCULATE(
    COUNTROWS(fact_renewals),
    fact_renewals[CLIENT_CONTACTED] = "Yes"
)

Client Contact Coverage % =
DIVIDE([Contacted Policies], [Total Policies], 0)

Contacted Renewal Rate % =
DIVIDE(
    CALCULATE(COUNTROWS(fact_renewals), fact_renewals[STATUS] = "RENEWED", fact_renewals[CLIENT_CONTACTED] = "Yes"),
    [Contacted Policies],
    0
)

Avg Days Since Contacted =
AVERAGE(fact_renewals[DAYS_SINCE_CONTACTED])

Avg Request Turnaround (Hrs) =
AVERAGE(fact_renewals[REQUEST_TURNAROUND_HOURS])

Active RMs =
DISTINCTCOUNT(fact_renewals[RM_ENTRA_ID])

Policies per RM =
DIVIDE([Total Policies], [Active RMs], 0)

// --- 5. Data Quality & Stakeholder Trust Indicators ------------------------
KPI-Verified Policies =
CALCULATE(
    COUNTROWS(fact_renewals),
    fact_renewals[IS_FINANCIAL_KPI_VALID] = TRUE()
)

KPI-Verified Rate % =
DIVIDE([KPI-Verified Policies], [Total Policies], 0)

Natively Clean Policies =
CALCULATE(
    COUNTROWS(fact_renewals),
    fact_renewals[DQ_TIER] = "Clean (No Source Issues)"
)

Auto-Remediated Policies =
CALCULATE(
    COUNTROWS(fact_renewals),
    fact_renewals[DQ_TIER] = "Auto-Remediated (KPI-Verified)"
)

Residual Ops Gap Policies =
CALCULATE(
    COUNTROWS(fact_renewals),
    fact_renewals[DQ_TIER] = "Residual Ops Gap (KPI-Valid)"
)

Policies with Source DQ Flags =
CALCULATE(
    COUNTROWS(fact_renewals),
    fact_renewals[HAS_ANY_DQ_ISSUE] = TRUE()
)

Clean Source Rate % =
DIVIDE([Natively Clean Policies], [Total Policies], 0)

Auto-Remediated Rate % =
DIVIDE([Auto-Remediated Policies], [Total Policies], 0)

Residual Ops Gap Rate % =
DIVIDE([Residual Ops Gap Policies], [Total Policies], 0)

Valid Contact Policies =
CALCULATE(
    COUNTROWS(fact_renewals),
    fact_renewals[IS_CONTACTABLE] = TRUE()
)

Valid Contact Coverage % =
DIVIDE([Valid Contact Policies], [Total Policies], 0)

Total DQ Flag Instances =
SUM(fact_renewals[DQ_ISSUE_COUNT])

// --- 6. Currency-Segregated Premium Measures (Prevent Mixed-Currency Confusion)
INR New Premium =
CALCULATE(
    SUM(fact_renewals[NEW_PREMIUM]),
    fact_renewals[CURRENCY] = "INR"
)

USD New Premium =
CALCULATE(
    SUM(fact_renewals[NEW_PREMIUM]),
    fact_renewals[CURRENCY] = "USD"
)
"""

SETUP_GUIDE_CONTENT = """# Power BI Star Schema & Dashboard Build Guide

## 1. Star Schema Tables (`powerbi/star_schema/`)

Load all 8 CSV files into Power BI Desktop via **Get Data -> Text/CSV**:

| Table | Role | Grain / Primary Key | Rows |
|---|---|---|---:|
| `fact_renewals.csv` | Central Fact Table | 1 row per `POLICY_NUMBER` | 8,000 |
| `fact_dq_audit.csv` | DQ Flag Audit Fact | 1 row per `POLICY_NUMBER` | 8,000 |
| `dim_rm_hierarchy.csv` | Org Hierarchy Dimension | `RM_ENTRA_ID` | 80 |
| `dim_geography.csv` | Geography Dimension | `GEO_KEY` (`REGION`, `BRANCH`) | 20 |
| `dim_product.csv` | Product Dimension | `PRODUCT_KEY` | 8 |
| `dim_policy_client.csv` | Policy-Level Client & Agent Dimension (1:1 policy-contact grain; 8,000 unique phones) | `POLICY_CLIENT_KEY` | 8,000 |
| `dim_date.csv` | Calendar Dimension | `DATE_KEY` (`YYYYMMDD`) | Continuous |
| `dim_dq_rules.csv` | DQ Rule Summary Table | `rule_id` (Disconnected summary) | Audit rules |

## 2. Model Relationships (Star Schema)

Configure the following relationships in Power BI **Model View**:

1. `dim_rm_hierarchy[RM_ENTRA_ID]` (1) -> (*) `fact_renewals[RM_ENTRA_ID]` (**Active**)
2. `dim_geography[GEO_KEY]` (1) -> (*) `fact_renewals[GEO_KEY]` (**Active**)
3. `dim_product[PRODUCT_KEY]` (1) -> (*) `fact_renewals[PRODUCT_KEY]` (**Active**)
4. `dim_policy_client[POLICY_CLIENT_KEY]` (1) -> (*) `fact_renewals[POLICY_CLIENT_KEY]` (**Active**, single cross-filter)
5. `dim_date[DATE_KEY]` (1) -> (*) `fact_renewals[RENEWAL_DATE_KEY]` (**Active**)
6. `dim_date[DATE_KEY]` (1) -> (*) `fact_renewals[MODIFIED_DATE_KEY]` (Inactive; use `USERELATIONSHIP` if needed)
7. `dim_date[DATE_KEY]` (1) -> (*) `fact_renewals[CONTACTED_DATE_KEY]` (Inactive)
8. `fact_renewals[POLICY_NUMBER]` (1) <-> (1) `fact_dq_audit[POLICY_NUMBER]` (**Active**)

## 3. Dashboard Layout (Build Page 1 First!)

> **Priority**: Always build and save **Page 1 (Executive Summary)** as a complete, functioning single-page dashboard first (Total Policies, Renewal Rate, At-Risk Policies, Premium Analysis, and Data Quality Distribution) before expanding to Pages 2–5.

Copy measures from `powerbi/dax_measures.dax` into a dedicated `_Measures` table in Power BI Desktop.

### Page 1: Executive Summary (Core Deliverable)
- **KPI Cards**: `Total Policies`, `Renewal Rate %`, `Renewed Premium`, `At-Risk Policies`, `At-Risk Premium (Lakhs)`, `Weighted PR Ratio`, `KPI-Verified Rate %` (100% post-remediation), `Clean Source Rate %` (89.16%).
- **Stakeholder Callout Banner**: Display `KPI-Verified Rate %` alongside `Auto-Remediated Rate %` and `Residual Ops Gap Rate %` so executives know all 8,000 financial/renewal metrics are reconciled and reliable (add a `CURRENCY` slicer set to `INR` or show `INR New Premium` vs `USD New Premium` separately).
- **Visuals**:
  - Donut / Bar chart: `Total Policies` by `STATUS` (`RENEWED`, `NOT RENEWED`, `PENDING CLIENT`, `IN PROGRESS`, `ESCALATED`).
  - Clustered Bar: `At-Risk Policies` & `At-Risk Premium` by `AGEING_BUCKET`.
  - Donut / Stacked Bar: `Total Policies` by `DQ_TIER` (Data Quality Distribution).
  - Line / Area chart: Monthly `Total New Premium` & `Renewal Rate %` by `dim_date[YEAR_MONTH]`.
  - Slicers: `REGION`, `PRODUCT`, `STATUS1`, `CURRENCY`.

### Page 2: Regional Analysis
- **Visuals**:
  - Matrix / Clustered Bar: `REGION` -> `BRANCH` hierarchy showing `Total Policies`, `Renewal Rate %`, `At-Risk Premium (Lakhs)`, `Weighted PR Ratio`.
  - Decomposition Tree or Ribbon Chart: `REGION` x `PRODUCT_CATEGORY` -> `Renewed Premium`.
  - Bar chart: `Not Renewed Policies` by `REASON` (`Switched insurer`, `Premium too high`, etc.).

### Page 3: RM Performance
- **Visuals**:
  - Hierarchy Matrix: `REGIONAL_DIRECTOR` -> `BRANCH_MANAGER` -> `RELATIONSHIP_MANAGER` with `Total Policies`, `Renewal Rate %`, `Client Contact Coverage %`, `Avg Days Since Contacted`, `Avg Request Turnaround (Hrs)`.
  - Scatter Plot: X = `Client Contact Coverage %`, Y = `Renewal Rate %`, Size = `Total New Premium`, Details = `RELATIONSHIP_MANAGER`.
  - Top/Bottom 10 RMs by `Renewal Rate %`.

### Page 4: Premium Analysis
- **Visuals**:
  - KPI Cards: `Total Premium at Renewal`, `Total New Premium`, `Total Premium Growth`, `Premium Growth %`, `Weighted PR Ratio`.
  - Clustered Column: `Total Policies` and `Total New Premium` by `PR_RATIO_BAND` & `PREMIUM_BAND`.
  - Table / Bar: `PRODUCT` breakdown comparing `Total Premium at Renewal` vs `Total New Premium` and `Average PR Ratio`.

### Page 5: Data Quality Audit
- **KPI Cards**: `KPI-Verified Rate %` (100%), `Natively Clean Policies` (7,133), `Auto-Remediated Policies` (453), `Residual Ops Gap Policies` (414), `Valid Contact Coverage %`.
- **Visuals**:
  - Stacked Bar / Donut by `DQ_TIER`: `Clean (No Source Issues)` vs `Auto-Remediated (KPI-Verified)` vs `Residual Ops Gap (KPI-Valid)` — clearly separates already-fixed pipeline issues from operational caveats.
  - Bar Chart from `dim_dq_rules`: `records_affected` by `rule_id` and `table`.
  - Matrix: `REGION` / `BRANCH` vs `Residual Ops Gap Rate %` to pinpoint branches with recurring entry errors.
  - Drill-through Detail Table: `POLICY_NUMBER`, `DQ_TIER`, `RELATIONSHIP_MANAGER`, `DQ_ISSUE_SUMMARY` from `fact_dq_audit`.
"""


def main() -> None:
    logger.info("Starting Stage 3: Star Schema Construction")
    if not MASTER_CSV_PATH.exists():
        raise FileNotFoundError(f"Cleaned master file not found: {MASTER_CSV_PATH}. Run 02_clean_and_merge.py first.")

    STAR_SCHEMA_DIR.mkdir(parents=True, exist_ok=True)
    master = pd.read_csv(MASTER_CSV_PATH, low_memory=False)
    logger.info("Loaded RENEWAL_MASTER: %d rows x %d cols", len(master), len(master.columns))

    dim_rm = build_dim_rm_hierarchy(master)
    dim_geo = build_dim_geography(master)
    dim_prod = build_dim_product(master)
    dim_pcli = build_dim_policy_client(master)
    dim_date = build_dim_date(master)
    fact_renewals = build_fact_renewals(master, dim_geo, dim_prod, dim_pcli)
    fact_dq = build_fact_dq_audit(master)

    validate_referential_integrity(fact_renewals, dim_rm, dim_geo, dim_prod, dim_pcli, dim_date)

    # Remove legacy dim_client.csv if present after renaming to dim_policy_client.csv
    legacy_client = STAR_SCHEMA_DIR / "dim_client.csv"
    if legacy_client.exists():
        legacy_client.unlink()

    outputs = {
        "dim_rm_hierarchy.csv": dim_rm,
        "dim_geography.csv": dim_geo,
        "dim_product.csv": dim_prod,
        "dim_policy_client.csv": dim_pcli,
        "dim_date.csv": dim_date,
        "fact_renewals.csv": fact_renewals,
        "fact_dq_audit.csv": fact_dq,
    }
    if DQ_REPORT_CSV_PATH.exists():
        outputs["dim_dq_rules.csv"] = pd.read_csv(DQ_REPORT_CSV_PATH)

    for fname, df in outputs.items():
        out_file = STAR_SCHEMA_DIR / fname
        df.to_csv(out_file, index=False)
        logger.info("Exported %-22s -> %s (%d rows x %d cols)", fname, out_file.relative_to(BASE_DIR), len(df), len(df.columns))

    DAX_PATH.write_text(DAX_MEASURES_CONTENT.strip() + "\n", encoding="utf-8")
    GUIDE_PATH.write_text(SETUP_GUIDE_CONTENT.strip() + "\n", encoding="utf-8")
    logger.info("Exported DAX measures -> %s", DAX_PATH.relative_to(BASE_DIR))
    logger.info("Exported Power BI Guide -> %s", GUIDE_PATH.relative_to(BASE_DIR))


if __name__ == "__main__":
    main()
