import json
import subprocess
import sys
import unittest
from pathlib import Path
import energy_audit as energy
import token_audit as tokens
from examples.make_tokens import rows
ROOT = Path(__file__).resolve().parents[1]
def fixture(name):
    return json.loads((ROOT / "examples" / (name + ".json")).read_text(encoding="utf-8"))
class TokenTests(unittest.TestCase):
    def setUp(self):
        self.data = fixture("tokens")
    def test_rebuild(self):
        self.assertEqual(list(rows()), self.data["rows"])
    def test_mismatch_and_control(self):
        report = tokens.audit(self.data)
        self.assertEqual((report["items"], report["flagged_items"]), (3, 2))
        self.assertEqual(report["issues"][0]["shared_tokens"], 9)
        self.assertEqual(report["issues"][1]["ranges"], {"bytes": [1, 4], "merged": [1, 5]})
    def test_clean_control(self):
        self.data["rows"] = [r for r in self.data["rows"] if r["item"] == "control"]
        self.assertTrue(tokens.audit(self.data)["ok"])
    def test_prefix(self):
        self.assertEqual(tokens.boundary([4, 5], [4, 5, 9])["target_start_token"], 2)
        self.assertEqual(tokens.boundary([2], [2])["issue"], "empty_target")
        self.assertFalse(tokens.boundary([7, 9], [7])["ok"])
        self.assertTrue(tokens.boundary([], [3])["ok"])
    def test_bad_token_ids(self):
        for ids in ([-1], [True], ["2"], {}, "12"):
            with self.assertRaises(ValueError):
                tokens.boundary(ids, [1])
    def test_utf8(self):
        raw = "aλ".encode()
        self.assertEqual(tokens.span(raw, 1, 3)["source_bytes"], 3)
        with self.assertRaises(ValueError):
            tokens.span(raw, 0, 4)
        with self.assertRaises(ValueError):
            tokens.span(raw, 1, 1)
    def test_same_length_different_source(self):
        self.data["rows"][-1]["span"] = tokens.span(b"!zxy", 1, 4)
        self.assertIn("different_source", {i["issue"] for i in tokens.audit(self.data)["issues"]})
    def test_missing_run(self):
        self.data["rows"].pop()
        self.assertIn("missing_run", {i["issue"] for i in tokens.audit(self.data)["issues"]})
    def test_duplicate(self):
        self.data["rows"].append(self.data["rows"][0])
        with self.assertRaises(ValueError):
            tokens.audit(self.data)
    def test_zero_cost_remapping(self):
        self.data["rows"] = [r for r in self.data["rows"] if r["item"] == "control"]
        self.data["rows"][1].update(prompt_ids=[90], full_ids=[90, 100])
        self.assertTrue(tokens.audit(self.data)["ok"])
class EnergyTests(unittest.TestCase):
    def setUp(self):
        self.data = fixture("energy")
    def test_latest_is_not_equal(self):
        result = energy.audit(self.data)
        self.assertFalse(result["ok"])
        self.assertEqual(result["over_cap"][0]["excess_j"], 300)
        self.assertEqual((result["paired_under_cap"], result["paired_equal_spend"]), (2, 1))
        first, second = result["comparisons"]
        self.assertEqual(first["latest_under_cap"]["total_j"], [5000, 8000])
        self.assertEqual(first["highest_equal_spend"]["first_minus_second_bpb"], 0.05)
        self.assertIsNone(second["highest_equal_spend"])
    def test_decimal_equality(self):
        self.data["rows"] = self.data["rows"][-2:]
        self.data["rows"][0].update(train_j=0.1, setup_j=0.2)
        self.data["rows"][1].update(train_j=0.3)
        self.data["cap_j"] = "0.30"
        self.assertTrue(energy.audit(self.data)["ok"])
    def test_missing_method(self):
        self.data["rows"] = self.data["rows"][-1:]
        item = energy.audit(self.data)["comparisons"][0]
        self.assertEqual(item["missing_under_cap"], ["probe"])
        self.assertIsNone(item["latest_under_cap"])
    def test_no_feasible_rows(self):
        self.data["cap_j"] = 1
        report = energy.audit(self.data)
        self.assertEqual(report["paired_under_cap"], 0)
        self.assertEqual(len(report["over_cap"]), 6)
    def test_old_match_does_not_clear_latest(self):
        self.data["rows"] = [self.data["rows"][i] for i in (0, 2, 3)]
        r = energy.audit(self.data)
        self.assertFalse(r["ok"])
        self.assertEqual(r["paired_equal_spend"], 1)
    def test_input_order_independent(self):
        a = energy.audit(self.data)
        self.data["rows"].reverse()
        self.assertEqual(a["comparisons"], energy.audit(self.data)["comparisons"])
    def test_repeated_checkpoint(self):
        self.data["rows"].append(self.data["rows"][0])
        with self.assertRaises(ValueError):
            energy.audit(self.data)
    def test_invalid_measurement(self):
        for bad in (False, -1, "NaN", "inf", "1e999999", ""):
            self.data["rows"][0]["train_j"] = bad
            with self.assertRaises(ValueError):
                energy.audit(self.data)
    def test_select_by_energy_only(self):
        self.data["rows"][2]["loss_bpb"] = 0.1
        latest = energy.audit(self.data)["comparisons"][0]["latest_under_cap"]
        self.assertEqual(latest["loss_bpb"], [2.5, 2.4])
class InterfaceTests(unittest.TestCase):
    def test_exit_codes(self):
        for name, source in (("token", "tokens"), ("energy", "energy")):
            cmd = [sys.executable, "-B", str(ROOT / (name + "_audit.py"))]
            sample = str(ROOT / "examples" / (source + ".json"))
            for args, expected in [([sample], 0), ([sample, "--strict"], 1), ([str(ROOT / "LICENSE")], 2)]:
                run = subprocess.run(cmd + args, capture_output=True, text=True)
                self.assertEqual(run.returncode, expected, run.stderr)
                if expected != 2:
                    self.assertFalse(json.loads(run.stdout)["ok"])
