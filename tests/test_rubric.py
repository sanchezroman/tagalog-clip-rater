import copy
import json
import tempfile
import unittest
from pathlib import Path

from rater.rubric import RubricError, load_rubric, rubric_hash, same_as_example, validate_rubric

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "rubric.example.json"


class RubricTests(unittest.TestCase):
    def setUp(self):
        self.example = json.loads(EXAMPLE.read_text(encoding="utf-8"))

    def test_shipped_example_loads_in_order(self):
        data = load_rubric(EXAMPLE)
        self.assertEqual(
            [c["id"] for c in data["criteria"]],
            ["naturalness", "clarity", "pronunciation", "fluency"],
        )
        self.assertEqual(
            [c["name"] for c in data["criteria"]],
            ["Naturalness", "Clarity", "Pronunciation", "Fluency"],
        )
        for criterion in data["criteria"]:
            self.assertEqual(sorted(criterion["definitions"]), ["1", "2", "3", "4", "5"])
            for text in criterion["definitions"].values():
                self.assertTrue(text.strip())

    def test_copied_rubric_matches_example(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rubric.json"
            path.write_text(EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
            data = load_rubric(path)
            self.assertTrue(same_as_example(data, self.example))

    def test_empty_definition_is_rejected(self):
        bad = copy.deepcopy(self.example)
        bad["criteria"][0]["definitions"]["2"] = "   "
        with self.assertRaises(RubricError) as cm:
            validate_rubric(bad)
        self.assertIn('definitions["2"] is empty', str(cm.exception))

    def test_too_long_definition_is_rejected(self):
        bad = copy.deepcopy(self.example)
        bad["criteria"][0]["definitions"]["5"] = "x" * 201
        with self.assertRaises(RubricError) as cm:
            validate_rubric(bad)
        self.assertIn("longer than 200 characters", str(cm.exception))

    def test_wrong_version_is_rejected(self):
        bad = copy.deepcopy(self.example)
        bad["version"] = 2
        with self.assertRaises(RubricError) as cm:
            validate_rubric(bad)
        self.assertIn("version must be 1", str(cm.exception))

    def test_criteria_count_bounds(self):
        for count in (0, 9):
            with self.subTest(count=count):
                bad = copy.deepcopy(self.example)
                base = bad["criteria"][0]
                bad["criteria"] = []
                for i in range(count):
                    item = copy.deepcopy(base)
                    item["id"] = f"c{i}"
                    bad["criteria"].append(item)
                with self.assertRaises(RubricError) as cm:
                    validate_rubric(bad)
                self.assertIn("1 to 8 items", str(cm.exception))

    def test_non_object_top_level_is_rejected(self):
        with self.assertRaises(RubricError) as cm:
            validate_rubric([])
        self.assertIn("top level must be a JSON object", str(cm.exception))

    def test_same_as_example_detects_one_wording_change(self):
        changed = copy.deepcopy(self.example)
        changed["criteria"][2]["definitions"]["4"] = "Mostly correct, with a few slips."
        self.assertFalse(same_as_example(changed, self.example))
        self.assertTrue(same_as_example(changed, copy.deepcopy(changed)))

    def test_missing_definition_names_path(self):
        bad = copy.deepcopy(self.example)
        del bad["criteria"][1]["definitions"]["3"]
        with self.assertRaises(RubricError) as cm:
            validate_rubric(bad)
        message = str(cm.exception)
        self.assertIn("criterion 1 (clarity)", message)
        self.assertIn('definitions["3"]', message)

    def test_missing_definitions_object(self):
        bad = copy.deepcopy(self.example)
        del bad["criteria"][0]["definitions"]
        with self.assertRaises(RubricError) as cm:
            validate_rubric(bad)
        self.assertIn("criterion 0 (naturalness)", str(cm.exception))
        self.assertIn("definitions must be an object", str(cm.exception))

    def test_empty_name(self):
        bad = copy.deepcopy(self.example)
        bad["criteria"][0]["name"] = "   "
        with self.assertRaises(RubricError) as cm:
            validate_rubric(bad)
        self.assertIn("name must be a non-empty string", str(cm.exception))

    def test_duplicate_id(self):
        bad = copy.deepcopy(self.example)
        bad["criteria"][1]["id"] = "naturalness"
        with self.assertRaises(RubricError) as cm:
            validate_rubric(bad)
        self.assertIn("duplicate id", str(cm.exception))

    def test_bad_id_regex(self):
        bad = copy.deepcopy(self.example)
        bad["criteria"][0]["id"] = "Naturalness!"
        with self.assertRaises(RubricError) as cm:
            validate_rubric(bad)
        self.assertIn("id must match", str(cm.exception))

    def test_extra_definition_key_is_rejected(self):
        bad = copy.deepcopy(self.example)
        bad["criteria"][0]["definitions"]["6"] = "extra"
        with self.assertRaises(RubricError) as cm:
            validate_rubric(bad)
        self.assertIn("unexpected key", str(cm.exception))

    def test_extra_unknown_keys_are_ignored(self):
        ok = copy.deepcopy(self.example)
        ok["note"] = "anything"
        ok["criteria"][0]["color"] = "blue"
        self.assertIs(validate_rubric(ok), ok)

    def test_bad_json_raises_rubric_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rubric.json"
            path.write_text("{not json", encoding="utf-8")
            with self.assertRaises(RubricError) as cm:
                load_rubric(path)
            self.assertIn("not valid JSON", str(cm.exception))

    def test_missing_file_raises_rubric_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RubricError) as cm:
                load_rubric(Path(tmp) / "nope.json")
            self.assertIn("cannot read rubric file", str(cm.exception))

    def test_hash_stable_and_sensitive_to_wording(self):
        crit = self.example["criteria"][0]
        first = rubric_hash(crit)
        self.assertEqual(first, rubric_hash(copy.deepcopy(crit)))
        changed = copy.deepcopy(crit)
        changed["definitions"]["4"] = "Different wording."
        self.assertNotEqual(first, rubric_hash(changed))


if __name__ == "__main__":
    unittest.main()
