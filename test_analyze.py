"""
===============================================================================
ENGR 13000 Fall 2026

Program Description
    Test leak ranking, confidence intervals, report output, and input
    validation using synthetic GTOTrainer exports.

Assignment Information
    Assignment:     Individual Project 4
    File:           test_analyze.py
    Author:         Ching Hei Christopher Wai (waic)
    Team ID:        17

Collaborators and AI Assistance
    Individual project. Claude assisted with planning, documentation and front end HTML development.

ACADEMIC INTEGRITY STATEMENT
    AI assistance is disclosed above. The student is responsible for reviewing,
    testing, validating, and explaining the submitted work. The final report
    documents how AI output was used and evaluated.
===============================================================================
"""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from analyze import rank_situations, render_report, wilson_interval
from leak_input import load_decisions


class AnalyzerTest(unittest.TestCase):
    def test_wilson_endpoints(self):
        self.assertEqual(wilson_interval(0, 10)[0], 0)
        self.assertEqual(wilson_interval(10, 10)[1], 1)
        low, high = wilson_interval(5, 10)
        self.assertAlmostEqual(low, 0.2366, places=4)
        self.assertAlmostEqual(high, 0.7634, places=4)

    def test_preflop_cli_ranks_planted_leaks_by_recorded_loss(self):
        quiet = ["6max/100bb/BTN/RFI", "AKs", "great", "Raise", "Raise"]
        frequent = ["6max/100bb/BB/SB/FACINGRFI", "76s", "bad", "Raise", "Fold", 1]
        costly = ["6max/100bb/CO/RFI", "A5s", "bad", "Fold", "Raise", 3]
        sparse = ["6max/100bb/UTG/RFI", "22", "bad", "Raise", "Fold", None]
        with TemporaryDirectory() as directory:
            export = Path(directory) / "history.json"
            output = Path(directory) / "report.html"
            export.write_text(json.dumps({"log": [quiet] * 100 + [frequent] * 18 + [costly] * 12 + [sparse]}))
            command = [sys.executable, str(Path(__file__).with_name("analyze.py")),
                       str(export), "--phase", "preflop", "--output", str(output)]
            run = subprocess.run(command, text=True, capture_output=True, check=True)
            self.assertIn("2 flagged situations", run.stdout)
            self.assertLess(run.stdout.index("CO open"), run.stdout.index("SB vs BB open"))
            html = output.read_text()
            self.assertIn("Hands you misplay", html)
            self.assertEqual(html.count('role="img"'), 169)
            self.assertIn("Accuracy by position", html)
            self.assertIn("1 of 1", html)
            self.assertIn("Loss unavailable", html)
            retry = subprocess.run(command, text=True, capture_output=True)
            self.assertEqual(retry.returncode, 1)
            self.assertEqual(output.read_text(), html)

    def test_postflop_mix_and_escaping(self):
        bad = ["Flop · <script>alert(1)</script>", "flush draw", "bad", "Fold", "Call", 2, [20, 40]]
        with TemporaryDirectory() as directory:
            export = Path(directory) / "history.json"
            export.write_text(json.dumps({"plog": [bad] * 21}))
            rows = load_decisions(export, "postflop")
            html = render_report(rows, rank_situations(rows, "postflop"), "postflop")
            self.assertIn("You 0% · solver 80%", html)
            self.assertIn("Accuracy by street", html)
            self.assertIn("&lt;script&gt;", html)
            self.assertNotIn("<script>", html)
            self.assertEqual(load_decisions(export, "preflop"), [])
            invalid = bad.copy()
            invalid[5] = -1
            export.write_text(json.dumps({"plog": [invalid]}))
            with self.assertRaisesRegex(ValueError, "plog row 1"):
                load_decisions(export, "postflop")


if __name__ == "__main__":
    unittest.main()
