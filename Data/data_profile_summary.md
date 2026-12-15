# Insurance Renewal Dataset — Ingestion & Profiling Report

## 1. Table Ingestion Summary

| Table | Raw Rows | Columns | Exact Dupes | PK Dupes | Unique PKs |
|---|---:|---:|---:|---:|---:|
| `T2_Hierarchy_Master` | 85 | 10 | 3 | 4 | 81 |
| `T3_Policy_Master` | 8,030 | 8 | 29 | 30 | 8,000 |
| `T1_Request_Log` | 8,050 | 9 | 49 | 50 | 8,000 |
| `T4_Renewal_Tracker` | 8,040 | 38 | 37 | 40 | 8,000 |

## 2. Profiled Data Quality Issues

| Severity | Table | Column | Category | Issue Description | Affected Rows | % |
|---|---|---|---|---|---:|---:|
| High | `T1_Request_Log` | `ALL` | Duplicates | Exact duplicate rows | 49 | 0.61% |
| High | `T4_Renewal_Tracker` | `ALL` | Duplicates | Exact duplicate rows | 37 | 0.46% |
| High | `T1_Request_Log` | `UPDATED_TIME` | Date Anomaly | UPDATED_TIME earlier than REQUESTED_TIME | 30 | 0.37% |
| High | `T3_Policy_Master` | `ALL` | Duplicates | Exact duplicate rows | 29 | 0.36% |
| High | `T4_Renewal_Tracker` | `NEW_PREMIUM` | Value Range | Negative NEW_PREMIUM (conflicts with PREMIUM) | 25 | 0.31% |
| High | `T3_Policy_Master` | `PREMIUM_AT_RENEWAL` | Value Range | Negative PREMIUM_AT_RENEWAL | 19 | 0.24% |
| High | `T3 vs T4` | `PREMIUM_AT_RENEWAL` | Cross-Table | PREMIUM_AT_RENEWAL differs between Policy Master and Tracker | 18 | 0.22% |
| High | `T4_Renewal_Tracker` | `PR_RATIO` | Value Range | PR_RATIO outside valid range [0, 5] | 15 | 0.19% |
| High | `T2_Hierarchy_Master` | `RM_ENTRA_ID` | Format / ID | Malformed RM_ENTRA_ID with 'RMRM' double prefix | 4 | 4.71% |
| High | `T2_Hierarchy_Master` | `ALL` | Duplicates | Exact duplicate rows | 3 | 3.53% |
| High | `T4_Renewal_Tracker` | `POLICY_NUMBER` | Duplicates | Near-duplicate POLICY_NUMBER (conflicting fields) | 3 | 0.04% |
| High | `T2_Hierarchy_Master` | `RM_ENTRA_ID` | Duplicates | Near-duplicate RM_ENTRA_ID (conflicting fields) | 1 | 1.18% |
| High | `T3_Policy_Master` | `POLICY_NUMBER` | Duplicates | Near-duplicate POLICY_NUMBER (conflicting fields) | 1 | 0.01% |
| High | `T1_Request_Log` | `POLICY_NUMBER` | Duplicates | Near-duplicate POLICY_NUMBER (conflicting fields) | 1 | 0.01% |
| Info | `T1 vs T4` | `RM_ENTRA_ID` | Cross-Table | Request Log RM_ENTRA_ID differs from Renewal Tracker owner RM | 7,899 | 98.74% |
| Low | `T3_Policy_Master` | `STATUS1` | Standardization | Non-standard STATUS1 casing/spacing (Upcoming/Over Due/due) | 48 | 0.60% |
| Low | `T4_Renewal_Tracker` | `CURRENCY` | Standardization | Non-standard CURRENCY codes ('Rs', 'usd') | 30 | 0.37% |
| Low | `T1_Request_Log` | `UPDATED_STATUS` | Validity | UPDATED_STATUS recorded as 'UNKNOWN' | 20 | 0.25% |
| Low | `T2_Hierarchy_Master` | `REGION` | Standardization | Inconsistent REGION casing (lowercase) | 5 | 5.88% |
| Medium | `T4_Renewal_Tracker` | `COMMENTS` | Missing Values | Null / missing values in COMMENTS | 894 | 11.12% |
| Medium | `T1_Request_Log` | `COMMENTS` | Missing Values | Null / missing values in COMMENTS | 859 | 10.67% |
| Medium | `T3_Policy_Master` | `PREMIUM_AT_RENEWAL` | Missing Values | Null / missing values in PREMIUM_AT_RENEWAL | 150 | 1.87% |
| Medium | `T4_Renewal_Tracker` | `CLIENT_NAME` | Missing Values | Null / missing values in CLIENT_NAME | 100 | 1.24% |
| Medium | `T3_Policy_Master` | `RENEWAL_DATE` | Missing Values | Null / missing values in RENEWAL_DATE | 80 | 1.00% |
| Medium | `T4_Renewal_Tracker` | `CLIENT_EMAIL_ADDRESS` | Missing Values | Null / missing values in CLIENT_EMAIL_ADDRESS | 80 | 1.00% |
| Medium | `T1_Request_Log` | `RM_NAME` | Missing Values | Null / missing values in RM_NAME | 61 | 0.76% |
| Medium | `T4_Renewal_Tracker` | `EDIT_APPROVAL` | Missing Values | Null / missing values in EDIT_APPROVAL | 61 | 0.76% |
| Medium | `T4_Renewal_Tracker` | `CLIENT_EMAIL_ADDRESS` | Validity | Malformed CLIENT_EMAIL_ADDRESS format | 50 | 0.62% |
| Medium | `T4_Renewal_Tracker` | `CLIENT_PHONE_NUMBER` | Validity | Invalid short CLIENT_PHONE_NUMBER (< 10 digits) | 40 | 0.50% |
| Medium | `T4_Renewal_Tracker` | `NEW_POLICY_NUMBER` | Business Rule | STATUS='RENEWED' missing NEW_POLICY_NUMBER | 30 | 0.37% |
| Medium | `T3_Policy_Master` | `LOAD_DATE` | Date Anomaly | Anomalous future LOAD_DATE (2026-12-31 vs 2026-04-15) | 15 | 0.19% |
| Medium | `T1_Request_Log` | `UPDATED_STATUS` | Missing Values | Null / missing values in UPDATED_STATUS | 10 | 0.12% |
| Medium | `T2_Hierarchy_Master` | `REGION` | Missing Values | Null / missing values in REGION | 5 | 5.88% |
| Medium | `T2_Hierarchy_Master` | `BRANCH` | Missing Values | Null / missing values in BRANCH | 5 | 5.88% |