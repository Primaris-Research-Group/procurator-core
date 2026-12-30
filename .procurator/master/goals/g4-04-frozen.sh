set -eu
export PROCURATOR_NO_KEYS=1
python3 -B - <<'PY'
import json,re,subprocess,sys
from pathlib import Path
r=json.loads(subprocess.run([sys.executable,"-B","integrations/web/learning_baseline.py","--synthetic","--json"],capture_output=True,text=True,check=True,timeout=240).stdout)
f=json.loads(Path("docs/learning/M0-baseline.json").read_text())
assert re.fullmatch(r"[0-9a-f]{40}",f["source_sha"])
for x in (r,f):
    x.pop("source_sha")
    for c in x["cases"]: c.pop("elapsed_ms")
assert r==f,"the frozen report is not what the runner gives"
guide=Path("docs/learning/M0.md").read_text()
for kind in ("exact","paraphrase","cross_language","negative"):
    rows=[x for x in r["cases"] if x["kind"]==kind]
    n=sum(not x["hits"] for x in rows) if kind=="negative" else sum(bool(x["rank"]) for x in rows)
    assert re.search(r"(?m)^\|\s*`?%s`?\s*\|\s*%d/30\s*\|"%(kind,n),guide),"M0.md needs the table row: | %s | %d/30 |"%(kind,n)
for word in ("rollback","limits","repeat"):
    assert re.search(r"(?im)^#+ .*%s"%word,guide),"M0.md needs a section on "+word
PY
cd integrations/web
python3 -B - <<'PY'
import unittest
def go(names,least):
    s=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromNames(names))
    assert s.wasSuccessful() and s.testsRun>=least and not s.expectedFailures,(names,s.testsRun)
    return s
assert not go(["test_learning_m0"],8).skipped
go(["test_memory_index","test_memory_bench","test_playbooks","test_recall"],20)
PY
