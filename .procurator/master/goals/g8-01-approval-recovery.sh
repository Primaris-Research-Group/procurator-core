set -eu
export PROCURATOR_NO_KEYS=1
unset PYTHONOPTIMIZE
export PYTHONPATH="$PWD/integrations/web"
python3 -B - <<'PY'
from icloud_assets import apply_once
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from pathlib import Path
import os,sys,json,subprocess,secrets,hashlib,time
def intent():
    return dict(request=secrets.token_hex(12),owner="o",machine="w1",account="a",epoch=3,
        op="notes.append",folder="f",id=secrets.token_hex(8),rev="v1",text="PRIVATE-CANARY",expires=2000)
def fp(a):
    return hashlib.sha256(json.dumps(a,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
with TemporaryDirectory() as d:
    db=str(Path(d)/"ops.sqlite")
    j=intent()
    expected=fp(j)
    calls=[]
    def allow(r,h):
        return (r,h)==(j["request"],expected)
    def do(a):
        calls.append(a.copy())
        time.sleep(0.03)
        return "local_verified"
    assert apply_once(db,j,2000,allow,do)=="denied"
    for k in j:
        bad=dict(j)
        bad[k]=j[k]+1 if type(j[k])==int else j[k]+"x"
        assert apply_once(db,bad,1000,allow,do)=="denied"
    assert not calls
    with ThreadPoolExecutor(6) as pool:
        out=list(pool.map(lambda _:apply_once(db,j,1000,allow,do),range(6)))
    assert calls==[j] and "sync_pending" in out and set(out)<={"sync_pending","busy","unknown"}
    assert apply_once(db,j,1001,allow,do)=="sync_pending"
    assert apply_once(db,dict(j,text="other"),1001,lambda *_:True,do)=="denied"
    def lost(a):
        calls.append(a.copy())
        raise TimeoutError("PRIVATE-CANARY")
    another=intent()
    assert apply_once(db,another,1002,lambda *_:True,lost)=="unknown"
    assert apply_once(db,another,1003,lambda *_:True,do)=="unknown"
    crash=intent()
    code="""import sys,json,os
from icloud_assets import apply_once
def die(a):
    os._exit(42)
apply_once(sys.argv[1],json.loads(sys.argv[2]),1004,lambda *_:True,die)
"""
    p=subprocess.run([sys.executable,"-B","-c",code,db,json.dumps(crash)],timeout=10)
    assert p.returncode==42
    assert apply_once(db,crash,1005,lambda *_:True,do)=="unknown"
    assert calls==[j,another]
    for f in Path(d).iterdir():
        if f.is_file():assert b"PRIVATE-CANARY" not in f.read_bytes()
PY
