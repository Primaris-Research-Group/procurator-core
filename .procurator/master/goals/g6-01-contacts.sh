set -eu
export PROCURATOR_NO_KEYS=1
unset PYTHONOPTIMIZE
export PYTHONPATH="$PWD/integrations/web"
python3 -B - <<'PY'
from accounts_tools import AppleTools
from icloud_assets import contacts
class Store:
    def for_service(self,service,provider):
        assert (service,provider)==("contacts","icloud")
        return dict(id="acct",email="owner@example.com")
    def dav(self,i,s):
        assert (i,s)==("acct","contacts")
        return self
    def addressbooks(self):
        return [{"url":"fixture"}]
    def contacts(self,url):
        return [dict(name="Alex Example",org="Company",phones=[dict(number="+1 555 010 010"+str(i))],emails=[dict(address="alex"+str(i)+"@example.com")],birthday="SECRET",note="SECRET") for i in (1,2)]
calls=[]
class Traced(AppleTools):
    def call(self,op,a,privileged=False):
        assert op=="contacts_apple_search" and not privileged
        calls.append(op)
        return super().call(op,a,privileged)
tools=Traced(Store())
r=contacts(tools,"Alex",["name","phones"])
assert r["untrusted"] is True and len(r["matches"])==2 and calls
assert all(set(c)=={"name","phones"} for c in r["matches"])
assert r["ambiguous"] is True
assert "SECRET" not in str(r) and "example.com" not in str(r)
assert contacts(tools,"0101",["emails"])["matches"]==[{"emails":[{"address":"alex1@example.com"}]}]
n=len(calls)
for query,fields in (("",["name"]),("a",["name"]),("Alex",["password"]),("Alex",["notes"])):
    assert contacts(tools,query,fields)["status"]=="invalid"
assert len(calls)==n
PY
