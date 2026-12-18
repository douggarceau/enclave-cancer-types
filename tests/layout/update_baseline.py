"""Record a new layout baseline. Use ONLY for a change Doug Garceau explicitly authorized.

  python tests/layout/update_baseline.py --authorized-by "Doug Garceau" --change "what changed and where"

Appends the authorization to tests/layout/AUTHORIZED_CHANGES.md, then rewrites
baseline.json (static) and browser_baseline.json (rendered, needs Playwright).
"""
import argparse, json, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fingerprint  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--authorized-by", required=True)
ap.add_argument("--change", required=True)
ap.add_argument("--chrome")
ap.add_argument("--static-only", action="store_true")
a = ap.parse_args()
if a.authorized_by.strip().lower() != "doug garceau":
    sys.exit("Only Doug Garceau can authorize a layout change.")
stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
log = HERE / "AUTHORIZED_CHANGES.md"
with log.open("a", encoding="utf-8") as f:
    f.write(f"- {stamp} — authorized by {a.authorized_by}: {a.change}\n")
fingerprint.BASELINE.write_text(json.dumps({"recorded": stamp, "pages": fingerprint.fingerprint()},
                                           indent=1, sort_keys=True) + "\n", encoding="utf-8")
if not a.static_only:
    cmd = [sys.executable, str(HERE / "browser_probe.py"), "--write"] + (["--chrome=" + a.chrome] if a.chrome else [])
    subprocess.run(cmd, check=True)
print("Baseline recorded", stamp)
