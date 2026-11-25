"""Unit tests for the AST change extractor."""
import json
import tempfile
import unittest
from pathlib import Path

from stalemate.change_extractor import compare_snapshots


class ChangeExtractorTests(unittest.TestCase):
    def compare(self, before: str, after: str):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old, new = root / "before", root / "after"
            old.mkdir()
            new.mkdir()
            (old / "sample.py").write_text(before, encoding="utf-8")
            (new / "sample.py").write_text(after, encoding="utf-8")
            return compare_snapshots(old, new)

    def types(self, result):
        return {item["change_type"] for item in result["changes"]}

    def test_detects_function_class_and_parameter_changes(self):
        result = self.compare(
            "class Client:\n    pass\n\ndef fetch(url, timeout=5):\n    return url\n",
            "class Session:\n    pass\n\ndef fetch(url, retries, timeout=10):\n    return url\n",
        )
        self.assertIn("class_renamed", self.types(result))
        self.assertIn("parameter_added", self.types(result))
        self.assertIn("parameter_default_changed", self.types(result))

    def test_detects_parameter_rename_and_function_add_remove(self):
        result = self.compare(
            "def old(value):\n    return value\n\ndef removed():\n    pass\n",
            "def old(item):\n    return item\n\ndef added():\n    pass\n",
        )
        self.assertIn("parameter_renamed", self.types(result))
        self.assertIn("function_added", self.types(result))
        self.assertIn("function_removed", self.types(result))

    def test_detects_module_assignment_and_import_changes(self):
        result = self.compare(
            "import os\nTIMEOUT = 5\n",
            "import json\nTIMEOUT = 10\n",
        )
        self.assertIn("module_assignment_changed", self.types(result))
        self.assertIn("import_removed", self.types(result))
        self.assertIn("import_added", self.types(result))

    def test_handles_new_and_deleted_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old, new = root / "before", root / "after"
            (old / "pkg").mkdir(parents=True)
            (new / "pkg").mkdir(parents=True)
            (old / "pkg" / "gone.py").write_text("VALUE = 1\n", encoding="utf-8")
            (new / "pkg" / "new.py").write_text("VALUE = 2\n", encoding="utf-8")
            result = compare_snapshots(old, new)
        self.assertEqual(self.types(result), {"file_added", "file_deleted"})

    def test_reports_syntax_errors_without_crashing(self):
        result = self.compare("def valid():\n    pass\n", "def broken(:\n")
        self.assertEqual(result["changes"], [])
        self.assertEqual(result["errors"][0]["file_path"], "sample.py")
        self.assertEqual(result["errors"][0]["error_type"], "SyntaxError")

    def test_ignores_local_variable_and_docstring_only_changes(self):
        result = self.compare(
            'def run():\n    """Old note."""\n    value = 1\n    return value\n',
            'def run():\n    """New note."""\n    renamed = 1\n    return renamed\n',
        )
        self.assertEqual(result["changes"], [])

    def test_private_helper_rename_is_not_inferred_as_public_rename(self):
        result = self.compare(
            "def _old():\n    return 1\n",
            "def _new():\n    return 1\n",
        )
        self.assertEqual(self.types(result), {"function_added", "function_removed"})

    def test_output_is_json_serializable_and_deterministic(self):
        before = "B = 1\nA = 2\n"
        after = "B = 2\nA = 3\n"
        first = self.compare(before, after)
        second = self.compare(before, after)
        self.assertEqual(first, second)
        json.dumps(first)

    def test_compares_a_fetchkit_dataset_case_when_present(self):
        repo_root = Path(__file__).resolve().parents[1]
        base = repo_root / "testbed" / "base"
        case = repo_root / "testbed" / "cases" / "01_rename_timeout" / "after"
        if not base.exists() or not case.exists():
            self.skipTest("FetchKit testbed is not present in this checkout")
        result = compare_snapshots(base / "src", case / "src")
        self.assertTrue(result["changes"])
        self.assertFalse(result["errors"])


if __name__ == "__main__":
    unittest.main()
