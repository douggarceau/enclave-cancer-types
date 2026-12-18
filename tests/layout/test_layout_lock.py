"""Layout lock: fails when the locked Enclave layout changes without authorization.

Run:  python -m unittest discover -s tests/layout
The rendered check runs when Playwright is installed (always in the Layout lock workflow).
"""
import json, os, sys, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fingerprint  # noqa: E402


class StaticLayoutLock(unittest.TestCase):
    def test_locked_pages_match_baseline(self):
        baseline = json.loads(fingerprint.BASELINE.read_text(encoding="utf-8"))
        problems = fingerprint.compare(baseline["pages"], fingerprint.fingerprint(list(baseline["pages"])))
        self.assertEqual(problems, [], "Locked layout changed:\n" + "\n".join(problems)
                         + "\nOnly Doug Garceau can authorize a layout change. See CLAUDE.md.")

    def test_every_locked_page_is_in_baseline(self):
        baseline = json.loads(fingerprint.BASELINE.read_text(encoding="utf-8"))
        present = [p for p in fingerprint.LOCKED if (fingerprint.ROOT / p).is_file()]
        self.assertEqual(sorted(set(present) - set(baseline["pages"])), [])

    def test_compare_detects_changes(self):
        base = {"a.html": {"styles": "1", "regions": {"util": "x", "masthead": "y"},
                           "regionOrder": ["util", "masthead"], "mainSkeleton": "s", "staticHeadings": "h"}}
        moved = json.loads(json.dumps(base))
        moved["a.html"]["regions"]["masthead"] = "z"
        moved["a.html"]["regionOrder"] = ["masthead", "util"]
        found = fingerprint.compare(base, moved)
        self.assertIn("a.html: masthead changed", found)
        self.assertTrue(any("section order" in f for f in found))


@unittest.skipUnless(os.environ.get("ENCLAVE_LAYOUT_BROWSER") == "1", "rendered check runs in the Layout lock workflow")
class RenderedLayoutLock(unittest.TestCase):
    def test_rendered_layout_matches_baseline(self):
        import browser_probe
        args = ["--github"] if os.environ.get("GITHUB_ACTIONS") else []
        if os.environ.get("CHROME_PATH"):
            args.append("--chrome=" + os.environ["CHROME_PATH"])
        self.assertEqual(browser_probe.main(args), 0)


if __name__ == "__main__":
    unittest.main()
