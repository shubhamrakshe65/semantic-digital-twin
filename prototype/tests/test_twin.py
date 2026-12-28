"""
Checks that the prototype reproduces the results reported in the thesis (standard library unittest, no extra package).

    python -m unittest discover -s prototype/tests -v        (from the repository folder)

Tests 1 to 4 run the twin directly. Tests 5 and 6 read results/, so prototype/run_all.py must have been run before.
"""
import os
import sys
import tempfile
import unittest

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from sdt import config, rules, twin  # noqa: E402


def rev02(scenario):
    return pd.read_csv(os.path.join(config.SCEN, scenario, "Instrument_Index_Rev02.csv"), dtype=str).fillna("")


class TwinTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rev01 = pd.read_csv(config.INDEX_REV01, dtype=str).fillna("")
        cls.cat = pd.read_csv(config.CATALOGUE, dtype=str).fillna("").set_index("Model_ID").to_dict("index")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db = os.path.join(cls.tmp.name, "twin_test.db")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_1_revision01_selection(self):
        """Rev 01: 151 tags, every selected model passes all rules except PT-2106 (seal with threaded connection, R7)."""
        self.assertEqual(len(self.rev01), 151)
        failing = {r["Tag_No"]: rules.failed(rules.check_rules(r, self.cat[r["Selected_Model"]]))
                   for r in self.rev01.to_dict("records")}
        failing = {t: f for t, f in failing.items() if f}
        self.assertEqual(failing, {"PT-2106": ["R7"]})

    def test_2_rule_r1_detects_pressure_above_rating(self):
        """R1 fails as soon as the design pressure exceeds the maximum working pressure of the selected model."""
        tag = self.rev01[self.rev01.Tag_No == "PT-4201"].iloc[0].to_dict()
        cfg = self.cat[tag["Selected_Model"]]
        self.assertTrue(rules.check_rules(tag, cfg)["R1"][0])
        tag["Design_Pressure_Max_barg"] = str(float(cfg["MWP_bar"]) * 1.2)
        self.assertFalse(rules.check_rules(tag, cfg)["R1"][0])

    def test_3_editorial_changes_raise_no_alarm(self):
        """S11 contains only editorial changes: no tag is checked, no line is traced, exposure 0."""
        res = twin.run(self.rev01, rev02("S11"), db=self.db)
        self.assertEqual(len(res["checks"]), 0)
        self.assertGreater(len(res["editorial_tags"]), 0)
        self.assertEqual(res["exposure_eur"], 0.0)

    def test_4_scenario_s12_impact(self):
        """S12 (full mixed revision): 6 failed tags, 7 affected lines, EUR 13,930 committed, EUR 8,965 exposure, 4,480 triples."""
        res = twin.run(self.rev01, rev02("S12"), db=self.db)
        self.assertEqual(int((res["checks"].Result == "fail").sum()), 6)
        self.assertEqual(len(res["lines"]), 7)
        self.assertAlmostEqual(res["committed_eur"], 13930.0)
        self.assertAlmostEqual(res["exposure_eur"], 8965.0)
        self.assertEqual(len(res["graph"]), 4480)

    def test_5_pooled_results(self):
        """Pooled S1 to S12: precision 1.00, 30 of 31 unsuitable tags, 28 of 29 lines, EUR 32,020 vs. 33,556, 33 vs. 206 steps."""
        m = pd.read_csv(os.path.join(config.RESULTS, "metrics_per_scenario.csv")).set_index("Scenario").loc["All"]
        b = pd.read_csv(os.path.join(config.RESULTS, "baseline_comparison.csv")).set_index("Scenario").loc["All"]
        conf = pd.read_csv(os.path.join(config.RESULTS, "confusion_matrix.csv")).iloc[0]
        self.assertEqual((conf.TP, conf.FP, conf.FN, conf.TN), (30, 0, 1, 14))
        self.assertEqual((m.Detect_Precision, m.Detect_Recall, m.Check_Precision), (1.0, 1.0, 1.0))
        self.assertAlmostEqual(m.Traceability, 28 / 29)
        self.assertAlmostEqual(m.Exposure_EUR, 32020.0)
        self.assertAlmostEqual(m.Exposure_GT_EUR, 33556.0)
        self.assertEqual((int(m.Manual_Steps), int(b.B_Manual_Steps), int(b.B_False_Alarms)), (33, 206, 4))

    def test_6_further_analyses(self):
        """Section 5.7: 11 tags fail at +20 % design pressure; one stage later +72 %; rule R10 closes the one miss."""
        curve = pd.read_csv(os.path.join(config.RESULTS, "margin_curve.csv")).set_index("Increase_Pct")
        self.assertEqual(int(curve.loc[20, "Tags_Failing"]), 11)
        lc = pd.read_csv(os.path.join(config.RESULTS, "late_change.csv")).set_index("Scenario").loc["All"]
        self.assertAlmostEqual(lc.One_Stage_Later_EUR / lc.Actual_EUR - 1, 0.72, places=2)
        r10 = pd.read_csv(os.path.join(config.RESULTS, "r10_extension.csv")).set_index("Rule_Set")
        self.assertEqual((int(r10.loc["R1-R10", "FN"]), int(r10.loc["R1-R10", "FP"])), (0, 0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
