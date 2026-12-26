set -eu
export PROCURATOR_NO_KEYS=1
unset PYTHONOPTIMIZE
export PYTHONPATH="$PWD/integrations/web"
python3 -B - <<'PY'
from icloud_assets import find_my
for lang in ("en","es"):
    for action in ("locate","play_sound"):
        r=find_my(action,lang)
        assert set(r)=={"status","url","instructions","action"}
        assert r["status"]=="handoff" and r["action"]==action
        assert r["url"]=="https://www.icloud.com/find"
        assert isinstance(r["instructions"],str) and len(r["instructions"])>35
assert find_my("locate","es")["instructions"]!=find_my("locate","en")["instructions"]
assert find_my("locate","en")["instructions"]!=find_my("play_sound","en")["instructions"]
for action in ("erase","track_person","poll","lock","remove_device","share","lost_mode","https://wrong.invalid","",None):
    assert find_my(action,"en")=={"status":"denied"}
PY
