# Insurance Renewal Pipeline — Data Quality Remediation Report

## Executive Summary (Stakeholder Guidance)
- **Final Master Grain**: 1 row per `POLICY_NUMBER` (**8,000** policies; 0 valid records dropped).
- **Financial & Renewal KPI Readiness**: **8,000 / 8,000 (100.00%)** policies pass strict domain allow-list checks (`STATUS`, `STATUS1`, `CURRENCY`, `NEW_PREMIUM >= 0`, `PREMIUM_AT_RENEWAL > 0`, `PR_RATIO in [0, 5]`).
- **Tier 1 — Natively Clean (No Source Issues)**: **7,133** (89.16%)
- **Tier 2 — Auto-Remediated (KPI-Verified)**: **453** (5.66%) — source sign, formatting, or cross-table gaps fully resolved in pipeline.
- **Tier 3 — Residual Ops Gap (KPI-Valid, Ops Caveat)**: **414** (5.17%) — valid financial/renewal KPIs, but non-recoverable operational fields (e.g., invalid phone/email, missing client name/edit approval/new policy ID, or anomalous request timestamp excluded from turnaround averages).

## Rule-by-Rule Audit Log

| Rule ID | Table | Column | Records Affected | % | Description | Remediation Applied |
|---|---|---|---:|---:|---|---|
| `DQ_T2_BAD_RM_ID` | `T2_Hierarchy_Master` | `RM_ENTRA_ID` | 4 | 4.71% | Double 'RMRM' prefix in RM_ENTRA_ID | Normalized 'RMRM' prefix to 'RM' before deduplication |
| `DQ_T2_REGION_CASE` | `T2_Hierarchy_Master` | `REGION` | 5 | 5.88% | Inconsistent lowercase REGION values | Standardized REGION to Title Case before deduplication |
| `DQ_T2_EXACT_DUPS` | `T2_Hierarchy_Master` | `ALL` | 5 | 5.88% | Exact duplicate hierarchy rows (post-normalization) | Removed exact duplicates and preserved in rejected_duplicates_log.csv |
| `DQ_T2_PK_NEAR_DUPS` | `T2_Hierarchy_Master` | `RM_ENTRA_ID` | 0 | 0.00% | Conflicting near-duplicate RM_ENTRA_ID records | Selected most complete record per RM_ENTRA_ID; logged rejected rows |
| `DQ_T2_MISSING_REGION` | `T2_Hierarchy_Master` | `REGION` | 4 | 5.00% | Missing REGION in hierarchy master | Imputed REGION via RD_ENTRA_ID mapping |
| `DQ_T2_MISSING_BRANCH` | `T2_Hierarchy_Master` | `BRANCH` | 4 | 5.00% | Missing BRANCH in hierarchy master | Imputed BRANCH via BM_ENTRA_ID mapping |
| `DQ_T3_EXACT_DUPS` | `T3_Policy_Master` | `ALL` | 29 | 0.36% | Exact duplicate policy snapshot rows | Removed exact duplicates and preserved in rejected_duplicates_log.csv |
| `DQ_T3_PK_NEAR_DUPS` | `T3_Policy_Master` | `POLICY_NUMBER` | 1 | 0.01% | Conflicting near-duplicate POLICY_NUMBER records | Selected valid non-negative record per POLICY_NUMBER; logged rejected rows |
| `DQ_T3_STATUS1_STD` | `T3_Policy_Master` | `STATUS1` | 48 | 0.60% | Non-standard STATUS1 casing/spacing | Standardized STATUS1 to uppercase without spaces |
| `DQ_T3_MISSING_RENEWAL_DATE` | `T3_Policy_Master` | `RENEWAL_DATE` | 80 | 1.00% | Missing RENEWAL_DATE in Policy Master | Flagged; imputed from T4_Renewal_Tracker during merge |
| `DQ_T3_NEG_PREMIUM` | `T3_Policy_Master` | `PREMIUM_AT_RENEWAL` | 18 | 0.22% | Negative PREMIUM_AT_RENEWAL values | Flagged and converted using abs(); reconciled against T4 |
| `DQ_T3_MISSING_PREMIUM` | `T3_Policy_Master` | `PREMIUM_AT_RENEWAL` | 150 | 1.88% | Missing PREMIUM_AT_RENEWAL values | Flagged; imputed from T4_Renewal_Tracker during merge |
| `DQ_T3_BAD_LOAD_DATE` | `T3_Policy_Master` | `LOAD_DATE` | 15 | 0.19% | Anomalous LOAD_DATE (2026-12-31 instead of 2026-04-15) | Preserved LOAD_DATE_RAW and standardized LOAD_DATE to 2026-04-15 |
| `DQ_T1_EXACT_DUPS` | `T1_Request_Log` | `ALL` | 49 | 0.61% | Exact duplicate request log rows | Removed exact duplicates and preserved in rejected_duplicates_log.csv |
| `DQ_T1_PK_NEAR_DUPS` | `T1_Request_Log` | `POLICY_NUMBER` | 1 | 0.01% | Conflicting near-duplicate POLICY_NUMBER records | Retained valid non-UNKNOWN / latest record per POLICY_NUMBER; logged rejected rows |
| `DQ_T1_MISSING_RM_NAME` | `T1_Request_Log` | `RM_NAME` | 60 | 0.75% | Missing RM_NAME in request log | Imputed RM_NAME via RM_ENTRA_ID -> T2_Hierarchy_Master |
| `DQ_T1_UNKNOWN_STATUS` | `T1_Request_Log` | `UPDATED_STATUS` | 29 | 0.36% | Missing or 'UNKNOWN' UPDATED_STATUS | Standardized nulls to 'UNKNOWN' and flagged |
| `DQ_T1_UPDATED_BEFORE_REQ` | `T1_Request_Log` | `UPDATED_TIME` | 30 | 0.38% | UPDATED_TIME earlier than REQUESTED_TIME | Flagged anomaly; set turnaround hours to NaN for invalid timestamps |
| `DQ_T4_EXACT_DUPS` | `T4_Renewal_Tracker` | `ALL` | 37 | 0.46% | Exact duplicate renewal tracker rows (post-normalization) | Removed exact duplicates and preserved in rejected_duplicates_log.csv |
| `DQ_T4_PK_NEAR_DUPS` | `T4_Renewal_Tracker` | `POLICY_NUMBER` | 3 | 0.04% | Conflicting near-duplicate POLICY_NUMBER records | Selected highest validity/recency record per POLICY_NUMBER; logged rejected rows |
| `DQ_T4_BAD_CURRENCY` | `T4_Renewal_Tracker` | `CURRENCY` | 30 | 0.38% | Non-standard currency codes ('Rs', 'usd') | Standardized 'Rs' -> 'INR' and 'usd' -> 'USD' prior to deduplication |
| `DQ_T4_NEG_NEW_PREMIUM` | `T4_Renewal_Tracker` | `NEW_PREMIUM` | 24 | 0.30% | Negative NEW_PREMIUM (conflicts with positive PREMIUM) | Replaced negative NEW_PREMIUM with authoritative PREMIUM |
| `DQ_T4_INVALID_PR_RATIO` | `T4_Renewal_Tracker` | `PR_RATIO` | 15 | 0.19% | PR_RATIO outside valid range [0, 5] (e.g., <0 or 99.9) | Recalculated PR_RATIO = round(NEW_PREMIUM / PREMIUM_AT_RENEWAL, 4) |
| `DQ_T4_INVALID_PHONE` | `T4_Renewal_Tracker` | `CLIENT_PHONE_NUMBER` | 39 | 0.49% | Short/incomplete phone numbers (< 10 digits) | Flagged via IS_VALID_PHONE=False (record retained) |
| `DQ_T4_INVALID_EMAIL` | `T4_Renewal_Tracker` | `CLIENT_EMAIL_ADDRESS` | 130 | 1.62% | Missing or malformed client email addresses | Flagged via IS_VALID_EMAIL=False (record retained) |
| `DQ_T4_MISSING_CLIENT_NAME` | `T4_Renewal_Tracker` | `CLIENT_NAME` | 100 | 1.25% | Missing CLIENT_NAME | Imputed 'Unknown Client' and flagged |
| `DQ_T4_MISSING_EDIT_APPROVAL` | `T4_Renewal_Tracker` | `EDIT_APPROVAL` | 60 | 0.75% | Missing EDIT_APPROVAL status | Imputed 'Unknown' and flagged |
| `DQ_T4_RENEWED_NO_NEW_POL` | `T4_Renewal_Tracker` | `NEW_POLICY_NUMBER` | 30 | 0.38% | STATUS='RENEWED' missing NEW_POLICY_NUMBER | Flagged for ops follow-up |
| `DQ_T3_T4_PREMIUM_MISMATCH` | `RENEWAL_MASTER` | `PREMIUM_AT_RENEWAL` | 0 | 0.00% | Residual PREMIUM_AT_RENEWAL mismatch between T3 and T4 after T3 sign fix | Retained T4 authoritative PREMIUM_AT_RENEWAL; flagged any residual mismatch |
| `DQ_T1_T4_RM_MISMATCH` | `RENEWAL_MASTER` | `RM_ENTRA_ID` | 7,899 | 98.74% | Request log RM_ENTRA_ID differs from Renewal Tracker assigned RM | Preserved both RM_ENTRA_ID (owner) and REQ_RM_ENTRA_ID (requestor) |
| `DQ_T3_DAYS_TO_RENEWAL_MISMATCH` | `RENEWAL_MASTER` | `DAYS_TO_RENEWAL` | 40 | 0.50% | DAYS_TO_RENEWAL diverges from (RENEWAL_DATE - 2026-04-17) by >2 days | Standardized DAYS_TO_RENEWAL_CALC = (RENEWAL_DATE - 2026-04-17) |