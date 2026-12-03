from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
BASE = json.loads((HERE / "baseline.json").read_text())


class GuardTests(unittest.TestCase):
    def invoke(self, candidate):
        with TemporaryDirectory() as temp:
            p = Path(temp) / "candidate.json"
            p.write_bytes(candidate if isinstance(candidate, bytes) else json.dumps(candidate).encode())
            return subprocess.run(
                [sys.executable, str(HERE / "guard.py"), str(HERE / "baseline.json"), str(p)],
                capture_output=True, text=True, check=False,
            )

    def test_reordered_mixed_units_match(self):
        case = json.loads((HERE / "candidate-matched.json").read_text())
        result = self.invoke(case)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), json.loads((HERE / "demo-comparable.json").read_text()))
        self.assertEqual([row["delta"] for row in json.loads(result.stdout)["paths"]], ["5", "50"])

    def test_multiple_conditions_withhold_all_deltas(self):
        case = json.loads((HERE / "candidate-drift.json").read_text())
        result = self.invoke(case)
        self.assertEqual(result.returncode, 2)
        data = json.loads(result.stdout)
        self.assertEqual(data, json.loads((HERE / "demo-withheld.json").read_text()))
        self.assertEqual([x["field"] for x in data["metadata_changes"]], ["corner", "constraints_id"])
        self.assertNotIn("paths", data)

    def test_endpoint_replaced(self):
        case = deepcopy(BASE)
        case["paths"][0]["end"] = "aux_reg/D"
        result = self.invoke(case)
        self.assertEqual(result.returncode, 2)
        data = json.loads(result.stdout)
        self.assertEqual(data["missing_paths"][0]["end"], "count_reg/D")
        self.assertEqual(data["added_paths"][0]["end"], "aux_reg/D")

    def test_check_type_replaced(self):
        case = deepcopy(BASE)
        case["paths"][0]["check"] = "hold"
        result = self.invoke(case)
        self.assertEqual(result.returncode, 2)
        data = json.loads(result.stdout)
        self.assertEqual(data["missing_paths"][0]["check"], "setup")
        self.assertEqual(data["added_paths"][0]["check"], "hold")

    def test_metadata_changes(self):
        for field in ("design", "mode", "constraints_id"):
            with self.subTest(field=field):
                case = deepcopy(BASE)
                case[field] = "changed"
                result = self.invoke(case)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(json.loads(result.stdout)["metadata_changes"][0]["field"], field)

    def test_duplicate_path(self):
        case = deepcopy(BASE)
        case["paths"].append(case["paths"][0])
        result = self.invoke(case)
        self.assertEqual(result.returncode, 64)
        self.assertIn("duplicate path", result.stderr)

    def test_empty_paths(self):
        case = {**BASE, "paths": []}
        self.assertEqual(self.invoke(case).returncode, 64)

    def test_unknown_unit(self):
        result = self.invoke({**BASE, "unit": "s"})
        self.assertEqual(result.returncode, 64)
        self.assertIn("unit", result.stderr)

    def test_noncanonical_numbers(self):
        for value in ("-Infinity", "NaN", "1e-4", "2.", ".1", True, 5, " 2"):
            with self.subTest(value=value):
                case = deepcopy(BASE)
                case["paths"][0]["slack"] = value
                self.assertEqual(self.invoke(case).returncode, 64)

    def test_invalid_json_and_utf8(self):
        for raw in (b'{"a":', b'\xff', b'{"unit":"ps","unit":"ns"}', b'{"slack":NaN}'):
            with self.subTest(raw=raw):
                result = self.invoke(raw)
                self.assertEqual(result.returncode, 64)
                self.assertFalse(result.stdout)

    def test_limits(self):
        self.assertEqual(self.invoke(b" " * 1_000_001).returncode, 64)
        case = deepcopy(BASE)
        case["paths"][0]["slack"] = "-0.000000000001"
        result = self.invoke(case)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["paths"][1]["delta"], "79.999999999999")

    def test_unknown_field(self):
        self.assertEqual(self.invoke({**BASE, "note": "unexpected schema change"}).returncode, 64)


if __name__ == "__main__":
    unittest.main()
