"""Control 19: least-privilege workflows and no deployment credentials in the repository."""
import re, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECRET = re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|(?<![A-Za-z0-9_])(?:AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{30,}"
                    r"|github_pat_[A-Za-z0-9_]{40,}|sk-(?:proj-|ant-)?[A-Za-z0-9_-]{24,}|AIza[0-9A-Za-z_-]{35}|xox[baprs]-[A-Za-z0-9-]{10,}"
                    r"|re_[A-Za-z0-9]{24,})")


class Workflows(unittest.TestCase):
    def setUp(self):
        self.files = sorted((ROOT / ".github" / "workflows").glob("*.yml"))

    def test_every_workflow_declares_minimal_permissions(self):
        self.assertTrue(self.files)
        for f in self.files:
            text = f.read_text(encoding="utf-8")
            top = text.split("\njobs:")[0]
            self.assertRegex(top, r"\npermissions:", f.name + " must declare permissions")
            self.assertNotIn("write-all", text, f.name)
            self.assertNotIn("pull_request_target", text, f.name)
            for scope in re.findall(r"^\s+([a-z-]+):\s*write\b", text, re.M):
                self.assertEqual(scope, "contents", f.name + ": only the feed job may write, and only repository contents")

    def test_actions_are_pinned_and_secrets_never_printed(self):
        for f in self.files:
            text = f.read_text(encoding="utf-8")
            for use in re.findall(r"uses:\s*([^\s]+)", text):
                self.assertRegex(use, r"^[\w.-]+/[\w.-]+@(?:v\d+(?:\.\d+)*|[0-9a-f]{40})$", f.name)
            self.assertNotRegex(text, r"echo[^\n]*secrets\.", f.name)


class NoCredentials(unittest.TestCase):
    def test_repository_holds_no_keys_or_tokens(self):
        hits = []
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts or \
                    path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".ico", ".pyc"}:
                continue
            if path.stat().st_size > 3_000_000:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for m in SECRET.finditer(text):
                hits.append(f"{path.relative_to(ROOT)}: {m.group(0)[:12]}…")
        self.assertEqual(hits, [])

    def test_patterns_catch_examples(self):
        self.assertTrue(SECRET.search("token ghp_" + "a" * 36))
        self.assertTrue(SECRET.search("AKIA" + "ABCDEFGHIJKLMNOP"))
        self.assertFalse(SECRET.search("NCT01234567 and PMID 31784464"))


if __name__ == "__main__":
    unittest.main()
