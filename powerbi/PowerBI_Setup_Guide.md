# Power BI Star Schema & Dashboard Build Guide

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
