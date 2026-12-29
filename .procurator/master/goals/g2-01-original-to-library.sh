set -eu
export PROCURATOR_NO_KEYS=1
unset PYTHONOPTIMIZE
export PYTHONPATH="$PWD/integrations/web"
python3 -B - <<'PY'
from icloud_assets import import_original
from library import Library,MAX_UPLOAD
from drive_mirror import Mirror
import hashlib,secrets,tempfile
from pathlib import Path
with tempfile.TemporaryDirectory() as d:
    root=Path(d)/"library"
    lib=Library(root)
    lib.set_drive_config({"enabled":True})
    mirror=Mirror(lib,lambda:None)
    lib.on_change=mirror.on_change
    tag="flight"+secrets.token_hex(5)
    raw=("Boarding "+tag).encode()
    meta=dict(source_id=secrets.token_hex(8),revision="one",name="Trip.txt",collection="icloud-private",sha256=hashlib.sha256(raw).hexdigest(),size=len(raw))
    def yes(action):
        return action==meta
    def no(action):
        return False
    assert import_original(lib,meta,raw,no)["status"]=="denied"
    assert import_original(lib,meta,raw+b"x",yes)["status"]=="invalid"
    assert import_original(lib,dict(meta,name="../x"),raw,lambda a:True)["status"]=="invalid"
    assert not lib.allowed("owner")
    receipt=import_original(lib,meta,raw,yes)
    assert receipt["status"]=="imported"
    iid=receipt["item"]
    assert iid.startswith("lib_") and receipt["sha256"]==meta["sha256"]
    assert import_original(lib,meta,raw,yes)["item"]==iid
    mirror.sync()
    lib=Library(root)
    assert lib.allowed("owner")=={iid}
    data,item=lib.original_bytes(iid)
    assert data==raw and item["collection"]=="icloud-private" and item["source"]=="icloud"
    assert not item["pinned"] and item["use_chat"] and not item["use_packets"]
    assert item["drive_status"]!="queued" and iid not in lib.drive_candidates(True)
    assert not lib.jobs_due() and not lib.search(tag,scope="packets")["hits"]
    assert lib.search(tag,scope="chat")["hits"][0]["item"]==iid
    assert lib.read(iid,scope="chat")["text"]==raw.decode()
    v2=raw+b" revised"
    newer=dict(meta,revision="two",sha256=hashlib.sha256(v2).hexdigest(),size=len(v2))
    assert import_original(lib,newer,v2,yes)["status"]=="denied"
    second=import_original(lib,newer,v2,lambda a:a==newer)["item"]
    assert second!=iid and lib.original_bytes(iid)[0]==raw and lib.original_bytes(second)[0]==v2
    huge=b"x"*(MAX_UPLOAD+1)
    assert import_original(lib,dict(meta,sha256=hashlib.sha256(huge).hexdigest(),size=len(huge)),huge,lambda _:True)["status"]=="invalid"
    assert len(lib.allowed("owner"))==2
PY
