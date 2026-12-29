set -eu
export PROCURATOR_NO_KEYS=1
unset PYTHONOPTIMIZE
export PYTHONPATH="$PWD/integrations/web"
python3 -B - <<'PY'
from icloud_assets import route, select
from secrets import token_hex
pin=dict(pc="pc-a",user="win-a",account="a",epoch=3,model="model-a")
live=dict(pin,online=True,enabled=True)
for op in ("drive.search","drive.read","photos.read","photos.analyze"):
    assert route(pin,live,op)=="windows"
assert route(pin,live,"library.import")=="preview"
for k in pin:
    assert route(pin,{**live,k:"mismatch"},"drive.read")=="denied"
    assert route(pin,{n:v for n,v in live.items() if n!=k},"photos.read")=="denied"
for k in ("enabled","online"):
    for v in (False,1,"true",None):
        assert route(pin,{**live,k:v},"drive.read")=="denied"
for op in ["browser.act","drive.delete","file.open","shell","account","vault","photos.share"]:
    assert route(pin,live,op)=="denied"
scope=dict(drive=["d"],photos=["p"],epoch=3)
i=token_hex(8)
row=dict(kind="drive",root="d",epoch=3,id=i,rev="1",name="bill.pdf",local=True,private=True,redirect=False)
assert select(scope,[row],i,"1")=="ready"
assert select(scope,[row,row],i,"1")=="denied"
assert select(scope,[row],"bill.pdf","1")=="denied"
assert select(scope,[row],i,"2")=="stale"
assert select(scope,[dict(row,local=False)],i,"1")=="not_local"
for mod in [dict(root="other"),dict(private=False),dict(redirect=True),dict(epoch=2),dict(kind="photos")]:
    assert select(scope,[dict(row,**mod)],i,"1")=="denied"
for k in ("id","kind","rev","root","private","redirect","epoch","local"):
    assert select(scope,[{a:b for a,b in row.items() if a!=k}],i,"1")=="denied"
photo=dict(row,root="p",kind="photos")
assert select(scope,[photo],i,"1")=="ready"
assert select(dict(scope,photos=[]),[photo],i,"1")=="denied"
PY
