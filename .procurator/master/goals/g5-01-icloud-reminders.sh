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
items=[dict(id="private",account="acct",list="other",title="SECRET",due=None,rev="1",completed=False,shared=False)]
writes=[]
uid=token_hex(8)
def port(op,x):
    if op=="reminders.list":return deepcopy(items)
    writes.append(deepcopy(x))
    if op=="reminders.create":
        items.append(dict(id=uid,account="acct",list=x["list"],title=x["title"],due=x["due"],rev="1",completed=False,shared=False))
    else:
        assert x["id"]==uid and x["rev"]==items[-1]["rev"]
        if op=="reminders.reschedule":items[-1]["due"]=x["due"]
        elif op=="reminders.edit":items[-1]["title"]=x["title"]
        else:
            assert op in ("reminders.complete","reminders.reopen")
            items[-1]["completed"]=op=="reminders.complete"
        items[-1]["rev"]=str(len(writes))
    return uid
def run(j,fn=permit):
    return apple(scope,j,port,fn)
q=dict(op="reminders.list",list="l")
assert run(q)["ids"]==[] and "SECRET" not in str(run(q))
j=dict(op="reminders.create",list="l",title="Call",due="2027-01-11T09:00:00-05:00",zone="America/New_York")
assert run(j,deny)["status"]=="denied"
assert run(dict(j,list="other"))["status"]=="denied"
for due in ("2027-03-14T02:30:00-05:00","2027-11-07T01:30:00","bad"):
    assert run(dict(j,due=due))["status"]=="invalid"
assert not writes
assert run(j)["status"]=="verified" and seen[-1]==j and run(q)["ids"]==[uid]
def update(op,rev,**kw):
    cmd=dict(op="reminders."+op,list="l",id=uid,rev=str(rev),**kw)
    assert run(cmd,deny)["status"]=="denied"
    assert run(cmd)["status"]=="verified" and seen[-1]==cmd
    assert run(cmd)["status"]=="stale"
update("edit",1,title="Call office")
update("reschedule",2,due="2027-07-12T09:00:00-04:00",zone="America/New_York")
update("complete",3)
assert items[-1]["completed"] is True
update("reopen",4)
assert items[-1]["completed"] is False and len(writes)==5
assert items[-1]["title"]=="Call office" and items[-1]["due"].endswith("-04:00")
assert apple(scope,j,None,permit)["status"]=="handoff"
PY
