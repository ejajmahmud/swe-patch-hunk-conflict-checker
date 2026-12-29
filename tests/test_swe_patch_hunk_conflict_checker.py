import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from swe_patch_hunk_conflict_checker import (
    DiffParseError,
    check_multi_agent_patches,
    parse_unified_diff,
    validate_patch,
)
from swe_patch_hunk_conflict_checker.cli import main


class TestSwePatchHunkConflictChecker(unittest.TestCase):
    def _files(self):
        return {
            "calc.py": (
                "# header 1\n"
                "# header 2\n"
                "# header 3\n"
                "def add(a, b):\n"
                "    return a + b\n"
                "\n"
                "def sub(a, b):\n"
                "    return a - b\n"
            )
        }

    def test_exact_patch_applies_cleanly(self):
        patch = (
            "--- a/calc.py\n"
            "+++ b/calc.py\n"
            "@@ -4,2 +4,2 @@\n"
            " def add(a, b):\n"
            "-    return a + b\n"
            "+    return a + b + 0\n"
        )
        report = validate_patch(patch, self._files())
        self.assertTrue(report.applicable)
        self.assertTrue(report.clean_exact)
        self.assertEqual(report.exact_hunks, 1)
        self.assertIn("return a + b + 0", report.patched_files["calc.py"])

    def test_detects_line_offset_drift(self):
        patch = (
            "--- a/calc.py\n"
            "+++ b/calc.py\n"
            "@@ -1,2 +1,2 @@\n"
            " def add(a, b):\n"
            "-    return a + b\n"
            "+    return int(a) + int(b)\n"
        )
        report = validate_patch(patch, self._files(), max_drift=10)
        self.assertTrue(report.applicable)
        self.assertFalse(report.clean_exact)
        self.assertEqual(report.drifted_hunks, 1)
        self.assertEqual(report.results[0].matched_old_start, 4)
        self.assertEqual(report.results[0].offset_delta, 3)

    def test_rejects_context_mismatch_and_missing_file(self):
        bad_ctx = (
            "--- a/calc.py\n"
            "+++ b/calc.py\n"
            "@@ -4,2 +4,2 @@\n"
            " def nonexistent():\n"
            "-    pass\n"
            "+    return 1\n"
        )
        report = validate_patch(bad_ctx, self._files())
        self.assertFalse(report.applicable)
        self.assertEqual(report.results[0].status, "mismatch")

        missing = "--- a/nope.py\n+++ b/nope.py\n@@ -1 +1 @@\n-x\n+y\n"
        report2 = validate_patch(missing, self._files())
        self.assertFalse(report2.applicable)
        self.assertEqual(report2.results[0].status, "missing_file")

    def test_multi_agent_overlapping_and_disjoint_hunks(self):
        patch_a = (
            "--- a/calc.py\n"
            "+++ b/calc.py\n"
            "@@ -4,2 +4,2 @@\n"
            " def add(a, b):\n"
            "-    return a + b\n"
            "+    return (a + b)\n"
        )
        patch_b_overlap = (
            "--- a/calc.py\n"
            "+++ b/calc.py\n"
            "@@ -5,1 +5,1 @@\n"
            "-    return a + b\n"
            "+    return float(a + b)\n"
        )
        patch_c_disjoint = (
            "--- a/calc.py\n"
            "+++ b/calc.py\n"
            "@@ -7,2 +7,2 @@\n"
            " def sub(a, b):\n"
            "-    return a - b\n"
            "+    return int(a - b)\n"
        )
        conflict_rep = check_multi_agent_patches({"a": patch_a, "b": patch_b_overlap}, self._files())
        self.assertFalse(conflict_rep.merge_safe)
        self.assertEqual(conflict_rep.conflicts[0].kind, "overlapping_hunks")

        safe_rep = check_multi_agent_patches({"a": patch_a, "c": patch_c_disjoint}, self._files())
        self.assertTrue(safe_rep.merge_safe)
        self.assertEqual(len(safe_rep.conflicts), 0)

    def test_malformed_diff_raises_parse_error(self):
        with self.assertRaises(DiffParseError):
            parse_unified_diff("")
        with self.assertRaises(DiffParseError):
            parse_unified_diff("--- a/x.py\n+++ b/x.py\n@@ bad @@\n")

    def test_cli_demo_and_input_modes(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["--demo", "--json"])
        self.assertEqual(rc, 0)
        demo_out = json.loads(buf.getvalue())
        self.assertFalse(demo_out["merge_safe"])
        self.assertGreaterEqual(len(demo_out["conflicts"]), 1)

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "patch_req.json"
            patch = "--- a/calc.py\n+++ b/calc.py\n@@ -7,2 +7,2 @@\n def sub(a, b):\n-    return a - b\n+    return a - b\n"
            p.write_text(json.dumps({"files": self._files(), "patch": patch}), encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                rc2 = main(["--input", str(p), "--json"])
            self.assertEqual(rc2, 0)
            self.assertTrue(json.loads(out.getvalue())["clean_exact"])


if __name__ == "__main__":
    unittest.main()
