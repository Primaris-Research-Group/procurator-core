set -eu
export PROCURATOR_NO_KEYS=1
cd integrations/web
python3 -B - <<'PY'
import json,subprocess,sys,tempfile
from memory import Memory,Playbooks
row=lambda label:{"kind":"click","label":label,"tag":"button","ctype":None,"cls":"routine","page_sig":"[]","value_key":None}
A,B=[row("Billing"),row("March"),row("Download")],[row("Documents"),row("Export")]
goal="download invoice portal"
def fresh():
    d=tempfile.mkdtemp();m=Memory(d+"/m.sqlite3");return m,Playbooks(m)
m,p=fresh()
for i in range(3): m.record("shop.example",goal,A,0,"T-%d"%i)
assert m.invalidate("shop.example","March","label gone")==3
counts=p.learn("shop.example",goal,A) is not None
m,p=fresh()
for i in range(3): m.record("shop.example",goal,A,0,"T-%d"%i)
pid=p.learn("shop.example",goal,A)
for i in range(5): p.note(pid,False)
assert p.find("shop.example",goal)["demoted"]==1
m.record("shop.example",goal,B,0,"T-9");p.learn("shop.example",goal,B)
now=p.find("shop.example",goal)
want={"invalidated_trajectories_count":counts,"demotion_survives_relearning":bool(now["demoted"]),"latest_trace_replaces_path":[s["label"] for s in now["steps"]]==["Documents","Export"]}
r=json.loads(subprocess.run([sys.executable,"-B","learning_baseline.py","--synthetic","--json"],capture_output=True,text=True,check=True,timeout=240).stdout)
got={k:r["characterization"][k] for k in want}
assert got==want,(got,want)
if counts:
    code="import json,memory\nlearn=memory.Playbooks.learn\ndef careful(self,site,intent,rows,now=None):\n    with self.m.db() as db:\n        n=db.execute('SELECT count(*) FROM trajectories WHERE site=? AND valid=1',(site,)).fetchone()[0]\n    return learn(self,site,intent,rows,now) if n>=3 else None\nmemory.Playbooks.learn=careful\nimport learning_baseline as L\nprint(json.dumps(L.run_synthetic()))"
    fixed=json.loads(subprocess.run([sys.executable,"-B","-c",code],capture_output=True,text=True,check=True,timeout=240).stdout)
    assert fixed["characterization"]["invalidated_trajectories_count"] is False,"the answer does not come from the production Playbooks"
PY
