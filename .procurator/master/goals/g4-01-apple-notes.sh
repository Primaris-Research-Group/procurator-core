set -eu
export PROCURATOR_NO_KEYS=1
unset PYTHONOPTIMIZE
export PYTHONPATH="$PWD/integrations/web"
python3 -B - <<'PY'
from icloud_assets import apple
from copy import deepcopy
from secrets import token_hex
scope=dict(account="acct",folders=["f"],lists=["l"],epoch=3)
seen=[]
def permit(action):
    seen.append(deepcopy(action))
    return True
def deny(action):
    return False
uid=token_hex(8)
data=[dict(id=uid,account="acct",folder="f",title="Trip",body="stay",rev="1",locked=False,shared=False),
      dict(id="bad",account="acct",folder="f",title="Trip",body="SECRET",rev="1",locked=True,shared=False),
      dict(id="x",account="acct",folder="outside",title="Trip",body="SECRET",rev="1",locked=False,shared=False)]
writes=[]
def port(op,x):
    if op=="notes.list":return deepcopy(data)
    writes.append(deepcopy(x))
    if op=="notes.append":
        assert x["id"]==uid and x["rev"]=="1"
        data[0].update(body=data[0]["body"]+x["text"],rev="2")
        return uid
    assert op=="notes.create" and x["folder"]=="f"
    data.append(dict(id="fresh",account="acct",folder="f",title=x["title"],body=x["text"],rev="1",locked=False,shared=False))
    return "fresh"
def run(j,fn=permit):
    return apple(scope,j,port,fn)
hits=run(dict(op="notes.search",query="trip"))
assert hits["ids"]==[uid] and "SECRET" not in str(hits)
assert run(dict(op="notes.read",id=uid))["text"]=="stay"
assert run(dict(op="notes.read",id=uid))["untrusted"] is True
assert run(dict(op="notes.read",id="bad"))["status"]=="denied"
assert run(dict(op="notes.read",id="x"))["status"]=="denied"
assert not seen
job=dict(op="notes.append",id=uid,rev="1",folder="f",text="\n"+token_hex(6))
assert run(job,deny)["status"]=="denied"
assert run(dict(job,rev="9"))["status"]=="stale" and not writes
assert run(job)["status"]=="verified" and seen[-1]==job
assert run(dict(op="notes.read",id=uid))["text"]=="stay"+job["text"]
assert run(job)["status"]=="stale"
new=dict(op="notes.create",folder="f",title="Plan",text="Line one")
assert run(new)["id"]=="fresh" and seen[-1]==new
assert run(dict(op="notes.read",id="fresh"))["text"]=="Line one"
assert run(dict(new,folder="outside"))["status"]=="denied"
assert run(dict(job,op="notes.delete"))["status"]=="denied" and len(writes)==2
assert apple(scope,new,None,permit)["status"]=="handoff"
PY
