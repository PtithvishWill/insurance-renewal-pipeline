"""
Automated verification & regression test suite for the Insurance Renewal Pipeline.
Run with:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

import numpy as np
import pandas as pd


ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
DATA_DIR = ROOT_DIR / "Data"
STAR_DIR = ROOT_DIR / "powerbi" / "star_schema"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


s1 = _load_module("stage1_ingest", SRC_DIR / "01_ingest_and_profile.py")
s2 = _load_module("stage2_clean", SRC_DIR / "02_clean_and_merge.py")
s3 = _load_module("stage3_star", SRC_DIR / "03_build_star_schema.py")


class TestPipelineUnitRules(unittest.TestCase):
    """Unit tests for standardization, KPI validation, and deduplication order."""

    def test_missing_source_file_raises(self):
        with self.assertRaises(FileNotFoundError):
            s1.load_workbook_sheets(DATA_DIR / "does_not_exist.xlsx")

    def test_clean_str_preserves_nulls(self):
        raw = pd.Series([" renewed ", None, np.nan, "nan", "  ", "ESCALATED"])
        cleaned = s2._clean_str(raw, case="upper")
        self.assertEqual(cleaned.iloc[0], "RENEWED")
        self.assertTrue(pd.isna(cleaned.iloc[1]))
        self.assertTrue(pd.isna(cleaned.iloc[2]))
        self.assertTrue(pd.isna(cleaned.iloc[3]))
        self.assertTrue(pd.isna(cleaned.iloc[4]))
        self.assertEqual(cleaned.iloc[5], "ESCALATED")

    def test_dedup_normalizes_currency_before_scoring(self):
        """Ensure 'usd' and 'INR' normalize before duplicate scoring and rejected rows are logged."""
        sample = pd.DataFrame([
            {
                "NEW_POLICY_NUMBER": None, "POLICY_NUMBER": "POL999001", "RM_ENTRA_ID": "RM0001",
                "NEW_PREMIUM": 11000.0, "STATUS1": "DUE", "PREMIUM_AT_RENEWAL": 10000.0,
                "PREMIUM": 11000.0, "LAC_PREMIUM": 0.11, "PR_RATIO": 1.1,
                "RELATIONSHIP_MANAGER": "RM1", "BRANCH_MANAGER": "BM1", "BM_ENTRA_ID": "BM0001",
                "BUSINESS_OFFICE_MANAGER": "BOM1", "BOM_ENTRA_ID": "BOM0001",
                "REGIONAL_DIRECTOR": "RD1", "RD_ENTRA_ID": "RD001", "REGION": "North",
                "BRANCH": "Delhi-Main", "PRODUCT": "Term Life", "CURRENCY": "usd",
                "CLIENT_NAME": "Test User", "CLIENT_PHONE_NUMBER": "919876543210",
                "CLIENT_EMAIL_ADDRESS": "test@example.com", "RENEWAL_DATE": "2026-06-01",
                "GROSS_PREMIUM": 12980.0, "POLICY_COVER_TILL": "2027-06-01",
                "EDIT_APPROVAL": "Approved", "CLIENT_CONTACTED": "Yes",
                "CLIENT_CONTACTED_DATE": "2026-04-10", "STATUS": "IN PROGRESS",
                "REASON": None, "COMMENTS": "OK", "MODIFIED_DATE": "2026-04-15",
                "MS_ENTRA_ID": "RM0001", "RM_NAME": "RM1", "AGENT_NAME": "AGT_1",
                "PREMIUM_DIFF": 1000.0, "DAYS_SINCE_CONTACTED": 5,
            },
            {
                "NEW_POLICY_NUMBER": None, "POLICY_NUMBER": "POL999001", "RM_ENTRA_ID": "RM0001",
                "NEW_PREMIUM": -11000.0, "STATUS1": "DUE", "PREMIUM_AT_RENEWAL": 10000.0,
                "PREMIUM": 11000.0, "LAC_PREMIUM": 0.11, "PR_RATIO": 1.1,
                "RELATIONSHIP_MANAGER": "RM1", "BRANCH_MANAGER": "BM1", "BM_ENTRA_ID": "BM0001",
                "BUSINESS_OFFICE_MANAGER": "BOM1", "BOM_ENTRA_ID": "BOM0001",
                "REGIONAL_DIRECTOR": "RD1", "RD_ENTRA_ID": "RD001", "REGION": "North",
                "BRANCH": "Delhi-Main", "PRODUCT": "Term Life", "CURRENCY": "USD",
                "CLIENT_NAME": "Test User", "CLIENT_PHONE_NUMBER": "919876543210",
                "CLIENT_EMAIL_ADDRESS": "test@example.com", "RENEWAL_DATE": "2026-06-01",
                "GROSS_PREMIUM": 12980.0, "POLICY_COVER_TILL": "2027-06-01",
                "EDIT_APPROVAL": "Approved", "CLIENT_CONTACTED": "Yes",
                "CLIENT_CONTACTED_DATE": "2026-04-10", "STATUS": "IN PROGRESS",
                "REASON": None, "COMMENTS": "OK", "MODIFIED_DATE": "2026-04-14",
                "MS_ENTRA_ID": "RM0001", "RM_NAME": "RM1", "AGENT_NAME": "AGT_1",
                "PREMIUM_DIFF": 1000.0, "DAYS_SINCE_CONTACTED": 5,
            },
        ])
        audit, rejected = [], []
        cleaned = s2.clean_t4_renewal_tracker(sample, audit, rejected)
        self.assertEqual(len(cleaned), 1)
        # Winner must be the positive NEW_PREMIUM row whose currency was standardized to USD
        self.assertEqual(cleaned.iloc[0]["NEW_PREMIUM"], 11000.0)
        self.assertEqual(cleaned.iloc[0]["CURRENCY"], "USD")
        self.assertEqual(len(rejected), 1)
        self.assertEqual(len(rejected[0]), 1)

    def test_kpi_valid_rejects_unknown_or_nan_status(self):
        df = pd.DataFrame({
            "NEW_PREMIUM": [10000.0, 10000.0, 10000.0, 10000.0],
            "PREMIUM_AT_RENEWAL": [9000.0, 9000.0, 9000.0, 9000.0],
            "PR_RATIO": [1.11, 1.11, 1.11, 6.0],
            "STATUS": ["RENEWED", "NAN", "UNKNOWN", "RENEWED"],
            "STATUS1": ["RENEWED", "RENEWED", "RENEWED", "RENEWED"],
            "CURRENCY": ["INR", "INR", "INR", "INR"],
        })
        valid = (
            df["NEW_PREMIUM"].ge(0)
            & df["PREMIUM_AT_RENEWAL"].gt(0)
            & df["PR_RATIO"].between(0, 5)
            & df["STATUS"].isin(s2.VALID_RENEWAL_STATUSES)
            & df["STATUS1"].isin(s2.VALID_STATUS1_VALUES)
            & df["CURRENCY"].isin(s2.VALID_CURRENCIES)
        )
        self.assertEqual(valid.tolist(), [True, False, False, False])


class TestEndToEndPipeline(unittest.TestCase):
    """Integration, row-count, referential integrity, and idempotency tests."""

    def test_full_pipeline_sequence_and_idempotency(self):
        s1.main()
        s2.main()
        s3.main()

        master_1 = pd.read_csv(DATA_DIR / "RENEWAL_MASTER.csv", low_memory=False)
        fact_1 = pd.read_csv(STAR_DIR / "fact_renewals.csv", low_memory=False)
        dim_rm = pd.read_csv(STAR_DIR / "dim_rm_hierarchy.csv")
        dim_geo = pd.read_csv(STAR_DIR / "dim_geography.csv")
        dim_prd = pd.read_csv(STAR_DIR / "dim_product.csv")
        dim_pcli = pd.read_csv(STAR_DIR / "dim_policy_client.csv")
        dim_date = pd.read_csv(STAR_DIR / "dim_date.csv")
        rejected = pd.read_csv(DATA_DIR / "rejected_duplicates_log.csv")

        # Expected row counts & uniqueness (no join multiplication)
        self.assertEqual(len(master_1), 8000)
        self.assertTrue(master_1["POLICY_NUMBER"].is_unique)
        self.assertEqual(len(fact_1), 8000)
        self.assertEqual(len(dim_rm), 80)
        self.assertEqual(len(dim_geo), 20)
        self.assertEqual(len(dim_prd), 8)
        self.assertEqual(len(dim_pcli), 8000)
        self.assertFalse((STAR_DIR / "dim_client.csv").exists())
        self.assertGreater(len(rejected), 0)

        # Mutually exclusive & exhaustive DQ tiers sum to 8000
        tier_counts = master_1["DQ_TIER"].value_counts()
        self.assertEqual(int(tier_counts.sum()), 8000)
        self.assertEqual(
            int((~master_1["HAS_ANY_DQ_ISSUE"]).sum() + master_1["HAS_ANY_DQ_ISSUE"].sum()),
            8000,
        )

        # Strict KPI validity & business ranges
        self.assertEqual(int(master_1["IS_FINANCIAL_KPI_VALID"].sum()), 8000)
        self.assertTrue(master_1["PR_RATIO"].between(0, 5).all())
        self.assertTrue(master_1["NEW_PREMIUM"].ge(0).all())
        self.assertTrue(master_1["STATUS"].isin(s2.VALID_RENEWAL_STATUSES).all())

        # Star schema referential integrity (0 orphan FKs)
        self.assertTrue(set(fact_1["RM_ENTRA_ID"]).issubset(set(dim_rm["RM_ENTRA_ID"])))
        self.assertTrue(set(fact_1["GEO_KEY"]).issubset(set(dim_geo["GEO_KEY"])))
        self.assertTrue(set(fact_1["PRODUCT_KEY"]).issubset(set(dim_prd["PRODUCT_KEY"])))
        self.assertTrue(set(fact_1["POLICY_CLIENT_KEY"]).issubset(set(dim_pcli["POLICY_CLIENT_KEY"])))
        self.assertTrue(set(fact_1["RENEWAL_DATE_KEY"].dropna().astype(int)).issubset(set(dim_date["DATE_KEY"])))

        # Idempotency check: re-run Stage 2 & 3 and confirm identical shape & totals
        s2.main()
        s3.main()
        master_2 = pd.read_csv(DATA_DIR / "RENEWAL_MASTER.csv", low_memory=False)
        self.assertEqual(master_1.shape, master_2.shape)
        self.assertAlmostEqual(master_1["NEW_PREMIUM"].sum(), master_2["NEW_PREMIUM"].sum(), places=2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
