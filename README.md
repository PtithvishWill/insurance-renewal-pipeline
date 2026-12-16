# Insurance Renewal Pipeline — End-to-End Data Engineering Case Study

> **Project Status: Complete — End-to-End Pipeline, Star Schema, Tests & Power BI Dashboard**
>
> **Completed:**
> - Python-based ingestion and data profiling (`src/01_ingest_and_profile.py`).
> - Normalization-first data cleaning, deduplication (`rejected_duplicates_log.csv`), and cross-table reconciliation (`src/02_clean_and_merge.py`).
> - Strict allow-list KPI validation and 3-tier Data Quality framework (`Data/data_quality_report.md`).
> - Normalized 8-table Star Schema modeling and referential integrity validation (`src/03_build_star_schema.py`).
> - Automated unit, integration, and idempotency test suite (`tests/test_pipeline.py` — 5/5 passing).
> - Interactive Power BI Desktop report (`powerbi/Insurance_Renewal_Dashboard.pbix`) with **Executive Summary**, **RM performance**, and **Data Quality Audit** pages.
> - Comprehensive end-to-end project documentation PDF (`Insurance_Renewal_Pipeline_Documentation.pdf`).
>
> *This project originated as a data engineering use-case assessment and has been completed with full validation, testing, documentation, and interactive BI reporting.*

---

## Project Objective & Motive

Relationship Managers (RMs) across branches in India use a Policy Renewal Management System whose raw operational exports contain duplicates, missing values, malformed IDs, negative premiums, invalid ratios, and timestamp/format anomalies.  

The objective of this project is to build a modular, reproducible **3-stage Python data engineering pipeline** that:
1. **Ingests & profiles** all raw source tables while logging every schema and data quality anomaly.
2. **Normalizes formats first, then deduplicates with a full rejection log**, flags issues before remediation (never dropping valid non-duplicate records), reconciles cross-table discrepancies, and produces an analytics-ready master table (`Data/RENEWAL_MASTER.csv`).
3. **Models a normalized Star Schema** (`powerbi/star_schema/`) with dynamic DAX measures (`powerbi/dax_measures.dax`) and stakeholder-safe data quality tiering so business leaders are never misled by source anomalies.

---

## Repository Structure

```text
insurance-renewal-pipeline/
├── Data/
│   ├── Insurance_Renewal_Dataset.xlsx   # Synthetic 4-sheet source workbook
│   ├── staged/                          # Raw CSV snapshots per sheet (Stage 1)
│   ├── data_profile_report.csv          # 34 automated profiling findings (Stage 1)
│   ├── data_profile_summary.md          # Human-readable profiling summary
│   ├── RENEWAL_MASTER.csv               # Final cleaned master dataset (8,000 x 90)
│   ├── rejected_duplicates_log.csv      # All 125 removed exact/near-dups + reasons
│   ├── data_quality_report.csv          # Rule-by-rule remediation audit log (Stage 2)
│   └── data_quality_report.md           # Executive DQ summary & remediation table
├── powerbi/
│   ├── star_schema/                     # Normalized Fact & Dimension CSVs (Stage 3)
│   │   ├── fact_renewals.csv            # Central fact table (8,000 x 47)
│   │   ├── fact_dq_audit.csv            # 1:1 DQ flag extension table (8,000 x 28)
│   │   ├── dim_rm_hierarchy.csv         # RM -> BM -> BOM -> RD (80 x 10)
│   │   ├── dim_geography.csv            # Region & Branch (20 x 5)
│   │   ├── dim_product.csv              # Insurance products & categories (8 x 3)
│   │   ├── dim_policy_client.csv        # Policy-level client & agent grain (8,000 x 8)
│   │   ├── dim_date.csv                 # Continuous calendar dimension (546 x 14)
│   │   └── dim_dq_rules.csv             # Rule-level DQ summary for audit page
│   ├── dax_measures.dax                 # Dynamic DAX measures for Power BI
│   ├── PowerBI_Setup_Guide.md           # Star Schema relationships & dashboard guide
│   └── Insurance_Renewal_Dashboard.pbix # Completed interactive Power BI report (3 pages)
├── src/
│   ├── 01_ingest_and_profile.py         # Stage 1: Ingest, validate, stage & profile
│   ├── 02_clean_and_merge.py            # Stage 2: Normalize, dedup, flag, reconcile & merge
│   └── 03_build_star_schema.py          # Stage 3: Build Star Schema, DAX & BI guide
├── tests/
│   └── test_pipeline.py                 # Automated unit, integration & idempotency tests
├── Insurance_Renewal_Pipeline_Documentation.pdf  # Full end-to-end project documentation
├── requirements.txt                     # Python package dependencies
└── README.md
```

---

## Environment Setup, Execution & Verification

- **Tested Python Version**: `Python 3.11.5` (compatible with Python `3.10+`)
- **Install Dependencies**:

```powershell
pip install -r requirements.txt
```

*(Note: `openpyxl` is recommended; `01_ingest_and_profile.py` also includes a built-in OOXML XML fallback reader so ingestion works even without `openpyxl`.)*

- **Run the 3-Stage Pipeline Sequentially**:

```powershell
python src/01_ingest_and_profile.py
python src/02_clean_and_merge.py
python src/03_build_star_schema.py
```

- **Run Automated Test Suite** (unit rules, missing-file error handling, join non-multiplication, DQ tier exhaustiveness, referential integrity, and idempotency):

```powershell
python -m unittest discover -s tests -v
```

---

## Pipeline Summary & Key Engineering Decisions

### 1. Stage 1 — Data Ingestion & Profiling (`src/01_ingest_and_profile.py`)
- Validated schemas and ingested all 4 sheets, identifying **34 data quality findings**:
  - `T1_Request_Log`: `8,050` rows → `8,000` unique policies (`50` duplicates removed)
  - `T2_Hierarchy_Master`: `85` rows → `80` unique RMs (`5` duplicates removed)
  - `T3_Policy_Master`: `8,030` rows → `8,000` unique policies (`30` duplicates removed)
  - `T4_Renewal_Tracker`: `8,040` rows → `8,000` unique policies (`40` duplicates removed)

### 2. Stage 2 — Normalization-First Cleaning & Audit Trail (`src/02_clean_and_merge.py`)
- **Normalize before deduplicating**: Formats and types (`CURRENCY` `'Rs'`/`'usd'`, `STATUS1` spacing/casing, `RM_ENTRA_ID` `'RMRM'`, `REGION` Title Case, `NaN`-safe string cleaning without stringifying `NaN` to `'NAN'`) are normalized *before* exact and near-duplicate scoring.
- **Preserved rejection audit log**: Every removed duplicate (`125` rows total across all 4 tables) and its conflict/rejection reason is preserved in `Data/rejected_duplicates_log.csv`.
- **Strict domain allow-list KPI validation**: `IS_FINANCIAL_KPI_VALID` checks `NEW_PREMIUM >= 0`, `PREMIUM_AT_RENEWAL > 0`, `PR_RATIO` in `[0, 5]`, `STATUS` in `{"RENEWED", "NOT RENEWED", "PENDING CLIENT", "IN PROGRESS", "ESCALATED"}`, `STATUS1` in `{"RENEWED", "OVERDUE", "DUE", "UPCOMING"}`, and `CURRENCY` in `{"INR", "USD"}` (not bare `notna()`).
- **Cross-table reconciliation**:
  - `T3_Policy_Master` negative `PREMIUM_AT_RENEWAL` (`18` rows) is flagged in `DQ_T3_NEG_PREMIUM` before `abs()` correction, explaining why post-fix `DQ_T3_T4_PREMIUM_MISMATCH = 0`.
  - Both policy owner (`RM_ENTRA_ID`) and request-log actor (`REQ_RM_ENTRA_ID`) are preserved (`7,899` differences flagged in `DQ_T1_T4_RM_MISMATCH`).
  - `30` inverted timestamps (`UPDATED_TIME < REQUESTED_TIME`) are flagged (`DQ_T1_UPDATED_BEFORE_REQ`) and excluded from `REQUEST_TURNAROUND_HOURS`.

### 3. Stakeholder-Safe Data Quality Tiering (`RENEWAL_MASTER.csv`)
All **8,000** records are mutually exclusively classified (`7,133 + 453 + 414 = 8,000`):
- **Clean (No Source Issues)**: `7,133` (`89.16%`)
- **Auto-Remediated (KPI-Verified)**: `453` (`5.66%`) — source formatting/sign/missingness issues 100% resolved in pipeline.
- **Residual Ops Gap (KPI-Valid)**: `414` (`5.18%`) — financial/renewal KPIs pass strict allow-list validation; operational caveats (invalid email/phone, missing client name/edit approval/`NEW_POLICY_NUMBER`, `UNKNOWN` status, or inverted request timestamps) are isolated and flagged.
- **Financial & Renewal KPI Readiness**: `8,000 / 8,000` (`100.00%`)

### 4. Stage 3 — Star Schema & Modeling (`src/03_build_star_schema.py`)
- Normalized into 8 Star Schema tables in `powerbi/star_schema/` with `validate="one_to_one"` / `validate="many_to_one"` merge guards and **0 orphan foreign keys**.
- **Explicit grain honesty (`dim_policy_client.csv`)**: Verified that `CLIENT_PHONE_NUMBER` has `8,000` distinct values across the `8,000` policies (and each row has a policy-specific `AGENT_NAME`), so the table is explicitly named `dim_policy_client.csv` (keyed by `POLICY_CLIENT_KEY`) rather than mislabeled as a multi-policy customer master.
- **Verified Business Metrics**:
  - **Total Policies**: `8,000` (`1,558` Renewed → **Renewal Rate: `19.48%`**)
  - **At-Risk Policies (`OVERDUE` / `DUE` & not renewed)**: `3,212` (`40.15%`)
  - **Weighted `PR_RATIO`**: `1.0475` (Mean: `1.0480`, valid range `[0.8501, 1.2500]`)
  - **Client Contact Coverage**: `75.19%` (`IS_CONTACTABLE`: `100.00%`)
