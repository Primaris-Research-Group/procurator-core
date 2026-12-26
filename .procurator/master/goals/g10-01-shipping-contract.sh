set -eu
export PROCURATOR_NO_KEYS=1
unset PYTHONOPTIMIZE
export PYTHONPATH="$PWD/integrations/web"
python3 -B - <<'PY'
import json,subprocess,unittest
from pathlib import Path
base=Path("integrations")
manifest=json.loads((base/"web/connectors/icloud-assets.json").read_text())
tools=manifest["tools"]
expected=dict(icloud_status="read",icloud_files="read",icloud_import_preview="draft",icloud_image_analyze="read",icloud_notes_read="read",icloud_notes_preview="draft",icloud_reminders_read="read",icloud_reminders_preview="draft",icloud_contacts_view="read",icloud_find_my="draft")
assert {k:v["risk"] for k,v in tools.items()}==expected
for plugin in ("web","mail","voice"):
    policy=json.loads((base/(plugin+"-plugin")/"connector-policy.json").read_text())["tools"]
    for k,v in expected.items():
        assert policy[k]["risk"]==v and policy[k]["connector"]=="icloud-assets"
native=base/"icloud-assets"
for sub in ("windows","macos"):
    assert any(p.is_file() and p.suffix in {".cs",".ps1",".swift",".py",".applescript",".m"} and p.stat().st_size>250 for p in (native/sub).rglob("*"))
for p in [base/"web-plugin/manual/icloud-assets.md", Path("docs/engineering/icloud-assets.md")]:
    assert p.is_file() and len(p.read_text())>500
suite=unittest.defaultTestLoader.discover("tests",pattern="test_icloud_assets*.py")
assert suite.countTestCases()>=24
result=unittest.TextTestRunner().run(suite)
assert result.wasSuccessful() and not result.skipped and not result.expectedFailures
subprocess.run(["node","--test","integrations/web-plugin/icloud-assets.test.mjs","tests/icloud_lab/ui.test.cjs"],check=True,timeout=85)
PY
