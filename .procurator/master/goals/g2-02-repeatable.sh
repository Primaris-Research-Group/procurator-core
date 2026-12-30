set -eu
export PROCURATOR_NO_KEYS=1
python3 -B - <<'PY'
import hashlib,json,os,subprocess,sys,tempfile
from pathlib import Path
web=Path("integrations/web").resolve()
sh=lambda *a:subprocess.run(a,capture_output=True,text=True,check=True).stdout.strip()
before=sh("git","status","--porcelain","--untracked-files=all")
def run(seed,tz,home,code=None):
    env=dict(os.environ,PYTHONHASHSEED=seed,TZ=tz,HOME=home)
    cmd=["-c",code] if code else [str(web/"learning_baseline.py"),"--synthetic","--json"]
    p=subprocess.run([sys.executable,"-B",*cmd],cwd=web,env=env,capture_output=True,text=True,timeout=240)
    assert p.returncode==0,p.stderr[-1500:]
    return json.loads(p.stdout)
def same(r):
    r=json.loads(json.dumps(r))
    for x in r["cases"]: x.pop("elapsed_ms")
    return r
with tempfile.TemporaryDirectory() as t:
    one,two=run("1","UTC",t),run("2","America/New_York",t)
    assert same(one)==same(two),"two runs differ"
    assert not [p for p in Path(t).rglob("*") if p.is_file()],"the runner wrote into the home folder"
    assert one["source_sha"]==sh("git","rev-parse","HEAD")
    assert len(one["fixture_digest"])==64 and one["options"]["top"]==5
    want={n:hashlib.sha256((web/n).read_bytes()).hexdigest() for n in ("memory.py","memory_index.py","memory_bench.py")}
    assert one["code_digest"]==want,one["code_digest"]
    head="import json,memory_index as MI,memory_bench as MB\n"
    tail="\nimport learning_baseline as L\nr=L.run_synthetic();r['calls']=n\nprint(json.dumps(r))"
    count=head+"n={'search':0,'bench':0}\ns,b=MI.MemoryIndex.search,MB.RecallBench.run\ndef search(*a,**k):\n    n['search']+=1;return s(*a,**k)\ndef bench(*a,**k):\n    n['bench']+=1;return b(*a,**k)\nMI.MemoryIndex.search,MB.RecallBench.run=search,bench"+tail
    c=run("3","UTC",t,count)
    calls=c.pop("calls")
    assert calls["search"]>=120 and calls["bench"]>=3,calls
    assert same(c)==same(one),"run_synthetic() and the command give different reports"
    blind=run("4","UTC",t,head+"n=0\nMI.MemoryIndex.search=lambda *a,**k:{'hits':[]}"+tail)
    assert not any(x["hits"] or x["rank"] for x in blind["cases"]),"hits that the production search did not give"
assert sh("git","status","--porcelain","--untracked-files=all")==before,"the runner changed the checkout"
PY
