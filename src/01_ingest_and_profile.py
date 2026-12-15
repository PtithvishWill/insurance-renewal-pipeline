"""
01_ingest_and_profile.py
------------------------
Stage 1 of the Insurance Renewal Data Engineering Pipeline.

Responsibilities:
1. Ingest all four worksheets from Data/Insurance_Renewal_Dataset.xlsx
   (T2_Hierarchy_Master, T3_Policy_Master, T1_Request_Log, T4_Renewal_Tracker).
   Uses openpyxl when available and falls back to a fast built-in XML/zipfile
   reader so the script runs cleanly in minimal Python environments.
2. Validate expected schemas, column data types, and record counts.
3. Stage raw ingested tables as CSVs under Data/staged/ for downstream scripts.
4. Profile every table for duplicates, missing values, format inconsistencies,
   numeric/range violations, date anomalies, and cross-table key mismatches.
5. Export detailed profiling reports to Data/data_profile_report.csv and
   Data/data_profile_summary.md.
"""

from __future__ import annotations

import datetime
import logging
import re
import zipfile
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

try:
    from lxml import etree as ET
except ImportError:  # pragma: no cover
    import xml.etree.ElementTree as ET


# ---------------------------------------------------------------------------
# Configuration & Paths
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "Data"
RAW_EXCEL_PATH = DATA_DIR / "Insurance_Renewal_Dataset.xlsx"
STAGED_DIR = DATA_DIR / "staged"
PROFILE_CSV_PATH = DATA_DIR / "data_profile_report.csv"
PROFILE_MD_PATH = DATA_DIR / "data_profile_summary.md"

EXPECTED_SHEETS: Dict[str, List[str]] = {
    "T2_Hierarchy_Master": [
        "RELATIONSHIP_MANAGER", "RM_ENTRA_ID", "BRANCH_MANAGER", "BM_ENTRA_ID",
        "BUSINESS_OFFICE_MANAGER", "BOM_ENTRA_ID", "REGIONAL_DIRECTOR",
        "RD_ENTRA_ID", "REGION", "BRANCH",
    ],
    "T3_Policy_Master": [
        "POLICY_NUMBER", "RENEWAL_DATE", "STATUS1", "POL_CURRENT_STATUS",
        "POL_POLICY_STATUS", "PREMIUM_AT_RENEWAL", "LOAD_DATE", "DAYS_TO_RENEWAL",
    ],
    "T1_Request_Log": [
        "POLICY_NUMBER", "REGION", "BRANCH", "RM_NAME", "RM_ENTRA_ID",
        "REQUESTED_TIME", "COMMENTS", "UPDATED_TIME", "UPDATED_STATUS",
    ],
    "T4_Renewal_Tracker": [
        "NEW_POLICY_NUMBER", "POLICY_NUMBER", "RM_ENTRA_ID", "NEW_PREMIUM",
        "STATUS1", "PREMIUM_AT_RENEWAL", "PREMIUM", "LAC_PREMIUM", "PR_RATIO",
        "RELATIONSHIP_MANAGER", "BRANCH_MANAGER", "BM_ENTRA_ID",
        "BUSINESS_OFFICE_MANAGER", "BOM_ENTRA_ID", "REGIONAL_DIRECTOR",
        "RD_ENTRA_ID", "REGION", "BRANCH", "PRODUCT", "CURRENCY",
        "CLIENT_NAME", "CLIENT_PHONE_NUMBER", "CLIENT_EMAIL_ADDRESS",
        "RENEWAL_DATE", "GROSS_PREMIUM", "POLICY_COVER_TILL", "EDIT_APPROVAL",
        "CLIENT_CONTACTED", "CLIENT_CONTACTED_DATE", "STATUS", "REASON",
        "COMMENTS", "MODIFIED_DATE", "MS_ENTRA_ID", "RM_NAME", "AGENT_NAME",
        "PREMIUM_DIFF", "DAYS_SINCE_CONTACTED",
    ],
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("ingest_and_profile")


# ---------------------------------------------------------------------------
# Fast Excel Workbook Reader (openpyxl with stdlib/lxml XML fallback)
# ---------------------------------------------------------------------------
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
EXCEL_EPOCH = datetime.datetime(1899, 12, 30)

COL_MAP: Dict[str, int] = {}
for _i in range(26):
    COL_MAP[chr(65 + _i)] = _i
for _i in range(26):
    for _j in range(26):
        COL_MAP[chr(65 + _i) + chr(65 + _j)] = (_i + 1) * 26 + _j


def _read_xlsx_via_xml(path: Path) -> Dict[str, pd.DataFrame]:
    """Parse an .xlsx archive directly from OOXML without requiring openpyxl."""
    with zipfile.ZipFile(path, "r") as zf:
        shared_strings: List[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_root:
                shared_strings.append("".join(si.itertext()))

        date_xf_indices = set()
        if "xl/styles.xml" in zf.namelist():
            s_root = ET.fromstring(zf.read("xl/styles.xml"))
            custom_fmts: Dict[int, str] = {}
            num_fmts = s_root.find(f"{NS}numFmts")
            if num_fmts is not None:
                for nf in num_fmts:
                    custom_fmts[int(nf.attrib["numFmtId"])] = nf.attrib.get("formatCode", "")
            std_date_ids = set(range(14, 23)) | {45, 46, 47}
            cell_xfs = s_root.find(f"{NS}cellXfs")
            if cell_xfs is not None:
                for idx, xf in enumerate(cell_xfs):
                    nfid = int(xf.attrib.get("numFmtId", 0))
                    fmt_code = custom_fmts.get(nfid, "").lower()
                    is_date = nfid in std_date_ids or (
                        any(tok in fmt_code for tok in ("yy", "dd", "mm", "hh"))
                        and "general" not in fmt_code
                    )
                    if is_date:
                        date_xf_indices.add(idx)

        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rel_map = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels_root}

        sheets: Dict[str, pd.DataFrame] = {}
        for sheet_el in wb_root.findall(f".//{NS}sheet"):
            name = sheet_el.attrib["name"]
            rid = sheet_el.attrib[f"{REL_NS}id"]
            target = rel_map[rid].lstrip("/")
            if not target.startswith("xl/"):
                target = f"xl/{target}"

            ws_root = ET.fromstring(zf.read(target))
            sheet_data = ws_root.find(f"{NS}sheetData")
            rows_data: List[Dict[int, object]] = []
            max_col = 0

            for row_el in sheet_data:
                row_dict: Dict[int, object] = {}
                for c_el in row_el:
                    ref = c_el.attrib.get("r", "")
                    k = 0
                    while k < len(ref) and ref[k].isalpha():
                        k += 1
                    c_idx = COL_MAP[ref[:k]] if k else len(row_dict)
                    if c_idx + 1 > max_col:
                        max_col = c_idx + 1

                    ctype = c_el.attrib.get("t", "")
                    style_idx = int(c_el.attrib["s"]) if "s" in c_el.attrib else -1
                    val: object = None

                    if ctype == "s":
                        v = c_el.find(f"{NS}v")
                        if v is not None and v.text is not None:
                            val = shared_strings[int(v.text)]
                    elif ctype == "inlineStr":
                        is_el = c_el.find(f"{NS}is")
                        if is_el is not None:
                            val = "".join(is_el.itertext())
                    elif ctype in ("str", "e"):
                        v = c_el.find(f"{NS}v")
                        if v is not None:
                            val = v.text
                    elif ctype == "b":
                        v = c_el.find(f"{NS}v")
                        if v is not None and v.text is not None:
                            val = bool(int(v.text))
                    else:
                        v = c_el.find(f"{NS}v")
                        if v is not None and v.text is not None:
                            raw = v.text
                            try:
                                num = float(raw) if ("." in raw or "e" in raw.lower()) else int(raw)
                                if style_idx in date_xf_indices and 1 < num < 100000:
                                    dt = EXCEL_EPOCH + datetime.timedelta(days=float(num))
                                    # Round sub-second Excel floating-point drift (e.g. .999999)
                                    if dt.microsecond >= 999000:
                                        dt = (dt + datetime.timedelta(milliseconds=500)).replace(microsecond=0)
                                    elif dt.microsecond <= 1000:
                                        dt = dt.replace(microsecond=0)
                                    val = dt
                                else:
                                    val = num
                            except ValueError:
                                val = raw
                    row_dict[c_idx] = val
                rows_data.append(row_dict)

            if not rows_data:
                sheets[name] = pd.DataFrame()
                continue
            headers = [rows_data[0].get(i, f"col_{i}") for i in range(max_col)]
            records = [[r.get(i, None) for i in range(max_col)] for r in rows_data[1:]]
            sheets[name] = pd.DataFrame(records, columns=headers)
    return sheets


def load_workbook_sheets(path: Path) -> Dict[str, pd.DataFrame]:
    """Load all worksheets from the Excel file using openpyxl if present, else XML reader."""
    if not path.exists():
        raise FileNotFoundError(f"Input dataset not found: {path}")

    try:
        import openpyxl  # noqa: F401
        logger.info("Reading workbook with openpyxl engine: %s", path.name)
        xl = pd.ExcelFile(path, engine="openpyxl")
        return {sheet: xl.parse(sheet) for sheet in xl.sheet_names}
    except ImportError:
        logger.info("openpyxl not installed; using built-in OOXML reader: %s", path.name)
        return _read_xlsx_via_xml(path)


# ---------------------------------------------------------------------------
# Schema Validation & Profiling
# ---------------------------------------------------------------------------
def validate_schema(sheets: Dict[str, pd.DataFrame]) -> None:
    """Verify all expected sheets and required columns are present."""
    missing_sheets = set(EXPECTED_SHEETS) - set(sheets)
    if missing_sheets:
        raise ValueError(f"Missing expected sheets: {sorted(missing_sheets)}")

    for sheet_name, expected_cols in EXPECTED_SHEETS.items():
        df = sheets[sheet_name]
        missing_cols = [c for c in expected_cols if c not in df.columns]
        extra_cols = [c for c in df.columns if c not in expected_cols]
        if missing_cols:
            raise ValueError(f"[{sheet_name}] Missing columns: {missing_cols}")
        logger.info(
            "Schema OK | %-20s | rows=%5d | cols=%2d | extra=%s",
            sheet_name, len(df), len(df.columns), extra_cols or "none",
        )


def _add_finding(
    findings: List[Dict[str, object]],
    table: str,
    column: str,
    category: str,
    issue: str,
    count: int,
    total_rows: int,
    severity: str = "Medium",
) -> None:
    """Append a structured data-quality finding if count > 0."""
    if count <= 0:
        return
    findings.append({
        "table_name": table,
        "column_name": column,
        "issue_category": category,
        "issue_description": issue,
        "affected_rows": int(count),
        "total_rows": int(total_rows),
        "affected_pct": round((count / total_rows) * 100, 2) if total_rows else 0.0,
        "severity": severity,
    })


def profile_tables(sheets: Dict[str, pd.DataFrame]) -> Tuple[pd.DataFrame, Dict[str, object]]:
    """Run column-level and business-rule profiling across all four tables."""
    findings: List[Dict[str, object]] = []
    summary_stats: Dict[str, object] = {}

    t1 = sheets["T1_Request_Log"]
    t2 = sheets["T2_Hierarchy_Master"]
    t3 = sheets["T3_Policy_Master"]
    t4 = sheets["T4_Renewal_Tracker"]

    # 1. Generic duplicate & null profiling for all tables
    for name, df in sheets.items():
        n = len(df)
        exact_dups = int(df.duplicated().sum())
        _add_finding(findings, name, "ALL", "Duplicates", "Exact duplicate rows", exact_dups, n, "High")

        pk_col = "RM_ENTRA_ID" if name == "T2_Hierarchy_Master" else "POLICY_NUMBER"
        pk_dups = int(df.duplicated(subset=[pk_col]).sum())
        near_dups = pk_dups - exact_dups
        _add_finding(findings, name, pk_col, "Duplicates", f"Near-duplicate {pk_col} (conflicting fields)", near_dups, n, "High")

        for col in df.columns:
            null_cnt = int(df[col].isna().sum())
            # NEW_POLICY_NUMBER (only populated on RENEWED) and REASON (only on NOT RENEWED) are expected conditional nulls
            if name == "T4_Renewal_Tracker" and col in ("NEW_POLICY_NUMBER", "REASON", "CLIENT_CONTACTED_DATE", "DAYS_SINCE_CONTACTED"):
                continue
            _add_finding(findings, name, col, "Missing Values", f"Null / missing values in {col}", null_cnt, n, "Medium")

        summary_stats[name] = {
            "rows": n,
            "cols": len(df.columns),
            "exact_dups": exact_dups,
            "pk_dups": pk_dups,
            "unique_pk": int(df[pk_col].nunique(dropna=True)),
        }

    # 2. T2_Hierarchy_Master specific checks
    n2 = len(t2)
    bad_rm_id = int(t2["RM_ENTRA_ID"].dropna().astype(str).str.match(r"^RMRM\d+$").sum())
    _add_finding(findings, "T2_Hierarchy_Master", "RM_ENTRA_ID", "Format / ID", "Malformed RM_ENTRA_ID with 'RMRM' double prefix", bad_rm_id, n2, "High")
    bad_reg_case = int((t2["REGION"].dropna().astype(str) != t2["REGION"].dropna().astype(str).str.title()).sum())
    _add_finding(findings, "T2_Hierarchy_Master", "REGION", "Standardization", "Inconsistent REGION casing (lowercase)", bad_reg_case, n2, "Low")

    # 3. T3_Policy_Master specific checks
    n3 = len(t3)
    neg_prem_t3 = int((t3["PREMIUM_AT_RENEWAL"] < 0).sum())
    _add_finding(findings, "T3_Policy_Master", "PREMIUM_AT_RENEWAL", "Value Range", "Negative PREMIUM_AT_RENEWAL", neg_prem_t3, n3, "High")

    std_status1 = {"RENEWED", "OVERDUE", "DUE", "UPCOMING"}
    bad_status1_t3 = int((~t3["STATUS1"].dropna().astype(str).isin(std_status1)).sum())
    _add_finding(findings, "T3_Policy_Master", "STATUS1", "Standardization", "Non-standard STATUS1 casing/spacing (Upcoming/Over Due/due)", bad_status1_t3, n3, "Low")

    bad_load_date = int((pd.to_datetime(t3["LOAD_DATE"]) != pd.Timestamp("2026-04-15")).sum())
    _add_finding(findings, "T3_Policy_Master", "LOAD_DATE", "Date Anomaly", "Anomalous future LOAD_DATE (2026-12-31 vs 2026-04-15)", bad_load_date, n3, "Medium")

    # 4. T1_Request_Log specific checks
    n1 = len(t1)
    upd_before_req = int((pd.to_datetime(t1["UPDATED_TIME"]) < pd.to_datetime(t1["REQUESTED_TIME"])).sum())
    _add_finding(findings, "T1_Request_Log", "UPDATED_TIME", "Date Anomaly", "UPDATED_TIME earlier than REQUESTED_TIME", upd_before_req, n1, "High")

    unk_status = int((t1["UPDATED_STATUS"] == "UNKNOWN").sum())
    _add_finding(findings, "T1_Request_Log", "UPDATED_STATUS", "Validity", "UPDATED_STATUS recorded as 'UNKNOWN'", unk_status, n1, "Low")

    # 5. T4_Renewal_Tracker specific checks
    n4 = len(t4)
    neg_new_prem = int((t4["NEW_PREMIUM"] < 0).sum())
    _add_finding(findings, "T4_Renewal_Tracker", "NEW_PREMIUM", "Value Range", "Negative NEW_PREMIUM (conflicts with PREMIUM)", neg_new_prem, n4, "High")

    bad_pr = int(((t4["PR_RATIO"] < 0) | (t4["PR_RATIO"] > 5)).sum())
    _add_finding(findings, "T4_Renewal_Tracker", "PR_RATIO", "Value Range", "PR_RATIO outside valid range [0, 5]", bad_pr, n4, "High")

    bad_curr = int((~t4["CURRENCY"].dropna().astype(str).isin({"INR", "USD"})).sum())
    _add_finding(findings, "T4_Renewal_Tracker", "CURRENCY", "Standardization", "Non-standard CURRENCY codes ('Rs', 'usd')", bad_curr, n4, "Low")

    short_phone = int((t4["CLIENT_PHONE_NUMBER"].dropna().astype(str).str.len() < 10).sum())
    _add_finding(findings, "T4_Renewal_Tracker", "CLIENT_PHONE_NUMBER", "Validity", "Invalid short CLIENT_PHONE_NUMBER (< 10 digits)", short_phone, n4, "Medium")

    email_regex = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    invalid_email = int((~t4["CLIENT_EMAIL_ADDRESS"].dropna().astype(str).str.match(email_regex)).sum())
    _add_finding(findings, "T4_Renewal_Tracker", "CLIENT_EMAIL_ADDRESS", "Validity", "Malformed CLIENT_EMAIL_ADDRESS format", invalid_email, n4, "Medium")

    renewed_no_new_pol = int(((t4["STATUS"] == "RENEWED") & t4["NEW_POLICY_NUMBER"].isna()).sum())
    _add_finding(findings, "T4_Renewal_Tracker", "NEW_POLICY_NUMBER", "Business Rule", "STATUS='RENEWED' missing NEW_POLICY_NUMBER", renewed_no_new_pol, n4, "Medium")

    # 6. Cross-table consistency checks (on deduplicated unique POLICY_NUMBER)
    t1_u = t1.drop_duplicates("POLICY_NUMBER")
    t3_u = t3.drop_duplicates("POLICY_NUMBER")
    t4_u = t4.drop_duplicates("POLICY_NUMBER")

    m34 = t3_u.merge(t4_u, on="POLICY_NUMBER", suffixes=("_t3", "_t4"))
    prem_mismatch_34 = int(
        (m34["PREMIUM_AT_RENEWAL_t3"].notna() & ((m34["PREMIUM_AT_RENEWAL_t3"] - m34["PREMIUM_AT_RENEWAL_t4"]).abs() > 0.05)).sum()
    )
    _add_finding(findings, "T3 vs T4", "PREMIUM_AT_RENEWAL", "Cross-Table", "PREMIUM_AT_RENEWAL differs between Policy Master and Tracker", prem_mismatch_34, len(m34), "High")

    m14 = t1_u.merge(t4_u, on="POLICY_NUMBER", suffixes=("_t1", "_t4"))
    rm_mismatch_14 = int((m14["RM_ENTRA_ID_t1"] != m14["RM_ENTRA_ID_t4"]).sum())
    _add_finding(findings, "T1 vs T4", "RM_ENTRA_ID", "Cross-Table", "Request Log RM_ENTRA_ID differs from Renewal Tracker owner RM", rm_mismatch_14, len(m14), "Info")

    report_df = pd.DataFrame(findings)
    if not report_df.empty:
        report_df = report_df.sort_values(["severity", "affected_rows"], ascending=[True, False]).reset_index(drop=True)
    return report_df, summary_stats


def write_markdown_summary(report_df: pd.DataFrame, summary_stats: Dict[str, object], out_path: Path) -> None:
    """Write a human-readable Markdown summary of the ingested tables and data quality profile."""
    lines = [
        "# Insurance Renewal Dataset — Ingestion & Profiling Report",
        "",
        "## 1. Table Ingestion Summary",
        "",
        "| Table | Raw Rows | Columns | Exact Dupes | PK Dupes | Unique PKs |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for tbl, st in summary_stats.items():
        lines.append(
            f"| `{tbl}` | {st['rows']:,} | {st['cols']} | {st['exact_dups']:,} | {st['pk_dups']:,} | {st['unique_pk']:,} |"
        )

    lines.extend([
        "",
        "## 2. Profiled Data Quality Issues",
        "",
        "| Severity | Table | Column | Category | Issue Description | Affected Rows | % |",
        "|---|---|---|---|---|---:|---:|",
    ])
    for _, r in report_df.iterrows():
        lines.append(
            f"| {r['severity']} | `{r['table_name']}` | `{r['column_name']}` | {r['issue_category']} | "
            f"{r['issue_description']} | {r['affected_rows']:,} | {r['affected_pct']:.2f}% |"
        )
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    logger.info("Starting Stage 1: Ingestion & Profiling")
    STAGED_DIR.mkdir(parents=True, exist_ok=True)

    sheets = load_workbook_sheets(RAW_EXCEL_PATH)
    validate_schema(sheets)

    for name, df in sheets.items():
        staged_file = STAGED_DIR / f"{name}.csv"
        df.to_csv(staged_file, index=False)
        logger.info("Staged %-20s -> %s (%d rows)", name, staged_file.relative_to(BASE_DIR), len(df))

    report_df, summary_stats = profile_tables(sheets)
    report_df.to_csv(PROFILE_CSV_PATH, index=False)
    write_markdown_summary(report_df, summary_stats, PROFILE_MD_PATH)

    logger.info("Profile report saved -> %s (%d findings)", PROFILE_CSV_PATH.relative_to(BASE_DIR), len(report_df))
    logger.info("Profile summary saved -> %s", PROFILE_MD_PATH.relative_to(BASE_DIR))
    print("\n=== TOP PROFILED ISSUES ===")
    print(report_df.to_string(index=False))


if __name__ == "__main__":
    main()
