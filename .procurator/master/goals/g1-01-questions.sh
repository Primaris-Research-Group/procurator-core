set -eu
export PROCURATOR_NO_KEYS=1
cd integrations/web
python3 -B learning_baseline.py --synthetic --json > "${TMPDIR:-/tmp}/learning-m0-$$.json"
python3 -B - "${TMPDIR:-/tmp}/learning-m0-$$.json" <<'PY'
import collections,json,sys
r=json.load(open(sys.argv[1]))
a=r["cases"]
assert r["schema"]=="learning-baseline/1",r.get("schema")
assert len(a)==120 and len({x["id"] for x in a})==120,len(a)
kinds=collections.Counter(x["kind"] for x in a)
assert kinds=={"exact":30,"paraphrase":30,"cross_language":30,"negative":30},kinds
cross=collections.Counter((x["language"],x["source_language"]) for x in a if x["kind"]=="cross_language")
assert cross=={("en","es"):15,("es","en"):15},cross
assert all(isinstance(b,int) and 0<b<=30 for b in r["batches"]) and sum(r["batches"])==120,r["batches"]
for x in a:
    assert x["language"] in ("en","es"),x
    assert isinstance(x["hits"],list) and len(x["hits"])<=5 and all(isinstance(h,str) and 0<len(h)<=40 for h in x["hits"]),x
    assert len(set(x["hits"]))==len(x["hits"]) and isinstance(x["tags"],list),x
    assert isinstance(x["elapsed_ms"],(int,float)) and x["elapsed_ms"]>=0,x
    if x["kind"]=="negative":
        assert x["expected"] is None and x["rank"] is None,x
        assert x["reason"]==("unsupported hit" if x["hits"] else None),x
    else:
        assert isinstance(x["expected"],str) and x["expected"],x
        rank=x["hits"].index(x["expected"])+1 if x["expected"] in x["hits"] else None
        assert x["rank"]==rank,x
        assert (x["reason"] is None) if rank else x["reason"] in ("not stored","filtered out","other words"),x
tags=collections.Counter(t for x in a for t in x["tags"])
for t in ("correction","stale","same_name_project","other_owner"):
    assert tags[t]>=4,(t,tags)
PY
