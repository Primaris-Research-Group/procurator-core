#!/usr/bin/env python3
"""PROCURATOR build relay (droplet side). Nov 5 2026.

This script is the ONLY thing a builder's SSH key can run on the droplet: authorized_keys pins each key with
restrict,command="/usr/bin/python3 /opt/procurator/bin/build-relay.py --builder NAME" (mac, windows…).
The name comes from the key, never from the builder's own message. Builders pull work; the droplet never runs
anything on them, and one builder can never claim or report on another builder's build.

Commands (from SSH_ORIGINAL_COMMAND; JSON on stdin, one JSON line on stdout):
  hello          Builder heartbeat: allowed repos (names only), which agents are installed, busy job.
                 Reply: ids of this builder's claimed jobs the owner cancelled.
  pull           Claim the oldest approved job meant for this builder (plan.builder = NAME or "any") whose repo
                 is on this builder's allowed list (queue/<id>.json written by the gateway plugin after /buildapprove).
  report <id>    Progress or result for a claimed job (status, PR link, test result, summary). Reply: cancelled?
                 Live builds (1.4.0, Nov 8): the report may carry `progress` (what the agent is doing), `question`
                 (status waiting_owner) and `model`; the reply also carries `notes`, the owner's messages for the
                 agent queued by the plugin (/buildnote), each delivered exactly once.
  ref <id> <n> [offset]   0.59.8: reference file n of a build this builder claimed, a piece at a time (3 MB), base64 in the
                 reply. Only files the approved plan names (plan.references: name, bytes, sha256), only from refs/<id>/<n>,
                 only while the build is running; the bytes are checked against the plan's size and sha256 before any leave.

Files (state/procurator-build, shared with the gateway container as /home/node/.openclaw/procurator-build):
  queue/<id>.json, cancel/<id>     written by the gateway plugin only
  refs/<id>/<n>                    written by the gateway plugin only: the build's reference files (0.59.8), read by ref
  claims/<id>.json, reports/<id>.json, builders/<name>.json   written by this relay only
  notes/<id>/*.json                written by the plugin, consumed (deleted) by this relay when delivered
  progress/<id>.jsonl              appended by this relay from reports; the plugin and dashboard read the tail
Every value from the Mac is checked and size-limited here; the plugin checks again before showing it.
Honest results (worker 1.6.0, Nov 21): a report's tests may carry the per-test result (state, counts, failures marked new /
base / unknown, flaky, fixed, the baseline on the base commit, the tested commit); verification may carry gaps; hello's prs may
carry each pull request's head commit, stored as pr_head so a result for an older commit can be shown as stale. Reports from
1.5 workers (status, command and output_tail only) are still accepted unchanged.

Browser mode (web 0.19.0, home browser lane): a SECOND restricted key per machine runs
  restrict,command="/usr/bin/python3 /opt/procurator/bin/build-relay.py --browser NAME"
and can only use: bhello (heartbeat: profiles, open browsers, vitals), bpull (long-poll for this machine's next browser job,
up to 25 s) and bresult <id> (the driver's output for a job this machine claimed, plus any trace/archive file the job asked
for). Jobs are written by the browser broker under /var/lib/procurator-web/lanes/NAME/jobs; a machine never sees another
machine's jobs, and build keys cannot use browser commands (or the reverse).
"""
import base64, hashlib, json, os, re, stat, sys, time

STATE = os.environ.get('PROCURATOR_BUILD_DIR', '/opt/procurator/state/procurator-build')
ID = re.compile(r'^[a-f0-9]{16}$')
NAME = re.compile(r'^[a-z0-9-]{1,20}$')
REPO = re.compile(r'^[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}$')
PR = re.compile(r'^https://github\.com/[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}/pull/\d{1,7}$')
BRANCH = re.compile(r'^procurator/[a-f0-9]{16}$')
STATUSES = ('claimed', 'preparing', 'running', 'waiting_owner', 'testing', 'pushing', 'done', 'failed', 'cancelled')
PROGRESS_KINDS = ('say', 'tool', 'result', 'question', 'note', 'info')
PROGRESS_MAX_LINES = 400
MODEL = re.compile(r'^[A-Za-z0-9._:/-]{2,64}$')
FINAL = ('done', 'failed', 'cancelled')
TEST_STATUS = ('passed', 'failed', 'not_run', 'timed_out')       # what 1.5 workers send
TEST_STATE = ('passed', 'failed', 'not_run', 'unavailable')      # 1.6.0 (stale is decided from pr_head, never reported)
SINCE = ('new', 'base', 'unknown')
SHA = re.compile(r'^[0-9a-f]{40}$')
LIST_MAX = 20
MAX_IN = 65536
EXPIRE_MS = 24 * 3600 * 1000
# Reference files (0.59.8): what a plan may name, and how much one reply carries.
REF_MAX = 10
REF_BYTES = 25 * 1024 * 1024
REF_PIECE = 3 * 1024 * 1024
FEATURE = re.compile(r'^[a-z][a-z0-9-]{0,23}$')         # a builder's ability, by its short name
REF_NAME = re.compile(r'^[^\x00-\x1f\x7f/\\]{1,200}$')
SHA256 = re.compile(r'^[0-9a-f]{64}$')


LANES = os.environ.get('PROCURATOR_LANES_DIR', '/var/lib/procurator-web/lanes')
INBOX = os.environ.get('PROCURATOR_INBOX_DIR', '/run/procurator-web/inbox')
BJOB = re.compile(r'^[a-f0-9]{24}$')
SID = re.compile(r'^[a-f0-9]{16}$')
PROFILE = re.compile(r'^[a-z0-9][a-z0-9.-]{0,60}$')
INBOX_FILE = re.compile(r'^(?:trace-[a-f0-9]{1,16}-[a-f0-9]{8}\.zip|capture-[a-f0-9]{16}\.mhtml|web-[a-f0-9]{32}\.bin)$')   # web-: a file the browser downloaded (web 0.59.15)
B_MAX_IN = 40 * 1024 * 1024


class RelayError(Exception):
    pass


def now_ms():
    return int(time.time() * 1000)


def ensure_dirs():
    if not os.path.isdir(STATE):
        parent = os.path.dirname(STATE.rstrip('/'))
        st = os.stat(parent)
        os.makedirs(STATE, mode=0o700)
        os.chown(STATE, st.st_uid, st.st_gid)
    st = os.stat(STATE)
    for sub in ('queue', 'cancel', 'claims', 'reports', 'builders', 'notes', 'progress'):
        p = os.path.join(STATE, sub)
        if not os.path.isdir(p):
            os.makedirs(p, mode=0o700)
            os.chown(p, st.st_uid, st.st_gid)
    return st.st_uid, st.st_gid


def write_json(path, value, exclusive=False):
    uid, gid = ensure_dirs()
    data = json.dumps(value, separators=(',', ':')).encode()
    if exclusive:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(fd, data); os.fsync(fd)
        finally:
            os.close(fd)
        os.chown(path, uid, gid)
        return
    tmp = '%s.%d.tmp' % (path, os.getpid())
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, data); os.fsync(fd)
    finally:
        os.close(fd)
    os.chown(tmp, uid, gid)
    os.replace(tmp, path)


def read_json(path, default=None):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def text(v, limit, field):
    if v is None:
        return None
    if not isinstance(v, str):
        raise RelayError('%s must be text' % field)
    v = ''.join(ch for ch in v if ch == '\n' or ch == '\t' or ord(ch) >= 32).strip()
    return v[:limit]


def integer(v, field, lo=0, hi=10**9):
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
        raise RelayError('%s out of range' % field)
    return int(v)


OUTAGE_KINDS = ('network_blocked', 'no_network', 'asleep', 'server_refused', 'other')


INCIDENT_WHY = ('cpu', 'memory', 'hung')
HOSTNAME = re.compile(r'^[a-z0-9](?:[a-z0-9.-]{0,78}[a-z0-9])?$')


def incidents_of(v):
    """Browser worker 1.7.26 (web 0.56.1, fix list F25): pages the machine's watch had to stop and load again in the last hour
    (a page process that ran away or answered nothing). The server tells the owner once. A fixed word, numbers, a browser id
    and website names only; anything else is dropped."""
    if not isinstance(v, list):
        return []
    out = []
    for o in v[:10]:
        if not isinstance(o, dict) or o.get('why') not in INCIDENT_WHY or not isinstance(o.get('id'), str) or not re.fullmatch(r'[a-f0-9]{6,24}', o['id']):
            continue
        if not isinstance(o.get('session'), str) or not SID.match(o['session']):
            continue
        nums = {k: o.get(k, 0) for k in ('at', 'cpu_pct', 'mem_mb', 'reloaded', 'failed')}
        if any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in nums.values()):
            continue
        if not 1.7e9 <= nums['at'] <= 4e9 or not 0 <= nums['cpu_pct'] <= 12800 or not 0 <= nums['mem_mb'] <= 4194304 or not 0 <= nums['reloaded'] <= 16 or not 0 <= nums['failed'] <= 16:
            continue
        hosts = [h for h in (o.get('hosts') if isinstance(o.get('hosts'), list) else []) if isinstance(h, str) and HOSTNAME.match(h)][:3]
        out.append({'id': o['id'], 'why': o['why'], 'session': o['session'], 'hosts': hosts, **{k: int(x) for k, x in nums.items()}})
    return out


def outages_of(v):
    """Browser worker 1.2.4 (web 0.37.1, Nov 15): the machine's last few outages, reported when it is back: when, how long,
    and what the worker saw (a network that blocks the link to the server, no network at all, the machine asleep, the
    server refusing its key). The server tells the assistant why a machine is offline from these. Numbers and a fixed
    word only; anything else is dropped."""
    if not isinstance(v, list):
        return []
    out = []
    for o in v[:5]:
        if not isinstance(o, dict) or o.get('kind') not in OUTAGE_KINDS:
            continue
        start, end, n = o.get('start'), o.get('end'), o.get('attempts', 0)
        if any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in (start, end, n)):
            continue
        if not 1.7e9 <= start <= end <= 4e9 or not 0 <= n <= 10**6:
            continue
        out.append({'start': int(start), 'end': int(end), 'kind': o['kind'], 'attempts': int(n)})
    return out


def vitals_of(v):
    """Machine vitals from worker 1.3.0 (Nov 6): numbers only, size-checked; anything odd is dropped."""
    if not isinstance(v, dict):
        return {}
    out = {}
    for k, hi in (('load1', 10000), ('cpus', 1024), ('mem_used', 10**13), ('mem_total', 10**13), ('disk_free', 10**15), ('disk_total', 10**15), ('uptime', 10**9)):
        x = v.get(k)
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not 0 <= x <= hi:
            continue
        out[k] = round(float(x), 2) if k == 'load1' else int(x)
    if isinstance(v.get('os'), str):
        out['os'] = text(v['os'], 20, 'os')
    return out


def hello(name, data):
    repos = data.get('repos') or []
    if not isinstance(repos, list) or len(repos) > 50 or not all(isinstance(r, str) and REPO.match(r) for r in repos):
        raise RelayError('repos must be a list of owner/name')
    agents = data.get('agents') or {}
    if not isinstance(agents, dict):
        raise RelayError('agents must be an object')
    busy = data.get('busy')
    if busy is not None and not (isinstance(busy, str) and ID.match(busy)):
        raise RelayError('busy must be a build id')
    defaults = data.get('defaults') or {}
    info = {
        'name': name,
        'label': text(data.get('label'), 30, 'label') or name,
        'seen_at': now_ms(),
        'version': text(data.get('version'), 40, 'version'),
        'host': text(data.get('host'), 60, 'host'),
        'repos': sorted(set(repos)),
        'agents': {k: bool(agents.get(k)) for k in ('claude', 'codex')},
        'default_agent': defaults.get('agent') if defaults.get('agent') in ('claude', 'codex') else None,
        'branches': {r: b for r, b in (defaults.get('branches') or {}).items()
                     if isinstance(r, str) and REPO.match(r) and isinstance(b, str) and re.match(r'^[A-Za-z0-9._/-]{1,100}$', b)} if isinstance(defaults.get('branches'), dict) else {},
        'busy': busy,
        'vitals': vitals_of(data.get('vitals')),
        # live builds (1.4.0) and verified PRs (1.5.0): what this builder offers, for the plugin's review text and checks
        'live': data.get('live') is not False,
        'models': {a: [m for m in (models.get(a) or []) if isinstance(m, str) and MODEL.match(m)][:20] for a in ('claude', 'codex')}
                  if isinstance((models := data.get('models')), dict) else {'claude': [], 'codex': []},
        'defaults': {'models': {a: m for a, m in ((defaults.get('models') or {}).items() if isinstance(defaults.get('models'), dict) else [])
                                if a in ('claude', 'codex') and isinstance(m, str) and MODEL.match(m)}},
        # 1.7.0 (contract 2): the builder starts from the pinned commit; heads = what each allowed branch points at now
        'contract': data['contract'] if isinstance(data.get('contract'), int) and 1 <= data['contract'] <= 9 else 1,
        'heads': heads_of(data.get('heads'), set(repos)),
        'heads_at': data['heads_at'] if isinstance(data.get('heads_at'), int) and data['heads_at'] > 0 else 0,
        # 0.59.8: this builder fetches a build's reference files (ref) and gives them to the agent
        'references': data.get('references') is True,
        # 0.59.8: what this builder can do besides building ({'browser': 'Chrome 151 · Playwright 1.64.1'}); None = it did not say
        'features': features_of(data.get('features')),
    }
    write_json(os.path.join(STATE, 'builders', name + '.json'), info)
    record_prs(name, data.get('prs'))
    cancel = sorted(i for i in os.listdir(os.path.join(STATE, 'cancel')) if ID.match(i)
                    and claimed_by(i) == name)
    return {'ok': True, 'cancel': cancel, 'time': info['seen_at']}


def features_of(f):
    """0.59.8: a builder's abilities, {short name: a few words for the owner}. The names are what a plan's needs are matched
    with (pull), so a new ability of a builder needs no change here. None when the builder is too old to say."""
    if not isinstance(f, dict):
        return None
    out = {}
    for k, v in list(f.items())[:20]:
        if isinstance(k, str) and FEATURE.match(k):
            out[k] = re.sub(r'[\x00-\x1f\x7f]', ' ', v).strip()[:80] if isinstance(v, str) else ''
    return out


def heads_of(h, repos):
    out = {}
    if not isinstance(h, dict):
        return out
    for repo, br in list(h.items())[:50]:
        if repo in repos and isinstance(br, dict):
            ok = {b: c for b, c in list(br.items())[:20] if isinstance(b, str) and re.match(r'^[A-Za-z0-9._/-]{1,100}$', b) and '..' not in b and isinstance(c, str) and SHA.match(c)}
            if ok:
                out[repo] = ok
    return out


def record_prs(name, prs):
    """Long-horizon packets (1.5.0): the builder reports the state of pull requests it opened ({build id: {state, merged_at}}); the
    report of each build THIS builder claimed gets pr_state / merged_at, which the plugin and the packet runner read."""
    if not isinstance(prs, dict):
        return
    for bid, p in list(prs.items())[:50]:
        if not (isinstance(bid, str) and ID.match(bid) and isinstance(p, dict)) or claimed_by(bid) != name:
            continue
        state = p.get('state')
        if state not in ('OPEN', 'MERGED', 'CLOSED'):
            continue
        path = os.path.join(STATE, 'reports', bid + '.json')
        cur = read_json(path, {}) or {}
        if not cur or cur.get('status') != 'done':
            continue
        merged = p.get('merged_at') if isinstance(p.get('merged_at'), str) and len(p['merged_at']) <= 40 else None
        head = p['head'] if isinstance(p.get('head'), str) and SHA.match(p['head']) else cur.get('pr_head')   # 1.6.0
        if cur.get('pr_state') == state and cur.get('merged_at') == merged and cur.get('pr_head') == head:
            continue
        cur['pr_state'], cur['merged_at'], cur['pr_checked_at'] = state, merged, now_ms()
        if head:
            cur['pr_head'] = head
        write_json(path, cur)


def counts_of(v, field):
    if v is None:
        return None
    if not isinstance(v, dict):
        raise RelayError(field + ' must be an object')
    return {k: integer(v.get(k, 0), field + '.' + k, 0, 10**7) for k in ('total', 'passed', 'failed', 'skipped')}


def names_of(v, field):
    if v is None:
        return []
    if not isinstance(v, list) or len(v) > LIST_MAX:
        raise RelayError('%s must be a list of up to %d' % (field, LIST_MAX))
    return [text(n, 160, field) or '' for n in v]


def tests_of(t):
    """A builder's test result (1.5: status, command, output_tail; 1.6.0 adds the per-test result). Every field is checked and
    size-limited; anything unknown is dropped."""
    if not isinstance(t, dict) or t.get('status') not in TEST_STATUS:
        raise RelayError('tests.status invalid')
    out = {'status': t['status'], 'command': text(t.get('command'), 200, 'tests.command'), 'output_tail': text(t.get('output_tail'), 2000, 'tests.output_tail')}
    if t.get('state') is not None:
        if t['state'] not in TEST_STATE:
            raise RelayError('tests.state invalid')
        out['state'] = t['state']
    if t.get('commit') is not None:
        if not isinstance(t['commit'], str) or not SHA.match(t['commit']):
            raise RelayError('tests.commit must be a commit id')
        out['commit'] = t['commit']
    for k in ('structured', 'flaky_suite', 'already_failing_suite', 'unexplained'):
        if k in t:
            out[k] = t[k] is True
    for k, lo, hi in (('reruns', 0, 5), ('duration_s', 0, 10**6), ('added', 0, 10**7), ('removed', 0, 10**7), ('flaky_count', 0, 10**7),
                      ('fixed_count', 0, 10**7), ('exit', -255, 255)):
        v = integer(t.get(k), 'tests.' + k, lo, hi)
        if v is not None:
            out[k] = v
    c = counts_of(t.get('counts'), 'tests.counts')
    if c:
        out['counts'] = c
    if t.get('failures') is not None:
        fs = t['failures']
        if not isinstance(fs, list) or len(fs) > LIST_MAX:
            raise RelayError('tests.failures must be a list of up to %d' % LIST_MAX)
        out['failures'] = []
        for f in fs:
            if not isinstance(f, dict) or f.get('since') not in SINCE:
                raise RelayError('tests.failures invalid')
            out['failures'].append({'name': text(f.get('name'), 160, 'failure.name') or '', 'message': text(f.get('message'), 160, 'failure.message') or '', 'since': f['since']})
    if t.get('failure_counts') is not None:
        fc = t['failure_counts']
        if not isinstance(fc, dict):
            raise RelayError('tests.failure_counts must be an object')
        out['failure_counts'] = {k: integer(fc.get(k, 0), 'failure_counts.' + k, 0, 10**7) for k in SINCE}
    if t.get('flaky') is not None:
        fl = t['flaky']
        if not isinstance(fl, list) or len(fl) > LIST_MAX or not all(isinstance(f, dict) for f in fl):
            raise RelayError('tests.flaky must be a list of up to %d' % LIST_MAX)
        out['flaky'] = [{'name': text(f.get('name'), 160, 'flaky.name') or '', 'message': text(f.get('message'), 160, 'flaky.message') or ''} for f in fl]
    for k in ('fixed', 'newly_skipped'):
        if t.get(k) is not None:
            out[k] = names_of(t[k], 'tests.' + k)
    note = text(t.get('report_note'), 200, 'tests.report_note')
    if note:
        out['report_note'] = note
    b = t.get('baseline')
    if b is not None:
        if not isinstance(b, dict) or b.get('status') not in ('passed', 'failed', 'timed_out', 'unavailable'):
            raise RelayError('tests.baseline invalid')
        commit = b.get('commit') or ''
        if not isinstance(commit, str) or (commit and not SHA.match(commit)):
            raise RelayError('tests.baseline.commit must be a commit id')
        out['baseline'] = {'status': b['status'], 'commit': commit}
        bc = counts_of(b.get('counts'), 'tests.baseline.counts')
        if bc:
            out['baseline']['counts'] = bc
    return out


def claimed_by(build_id):
    claim = read_json(os.path.join(STATE, 'claims', build_id + '.json'))
    return claim.get('builder', 'mac') if isinstance(claim, dict) else None


def pull(name, _data):
    me = read_json(os.path.join(STATE, 'builders', name + '.json')) or {}
    repos = set(me.get('repos') or [])
    qdir = os.path.join(STATE, 'queue')
    jobs = []
    for fname in os.listdir(qdir):
        i = fname[:-5]
        if not fname.endswith('.json') or not ID.match(i):
            continue
        if os.path.exists(os.path.join(STATE, 'claims', i + '.json')) or os.path.exists(os.path.join(STATE, 'cancel', i)):
            continue
        job = read_json(os.path.join(qdir, fname))
        if not isinstance(job, dict) or job.get('id') != i:
            continue
        plan = job.get('plan') or {}
        if (plan.get('builder') or 'any') not in ('any', name) or plan.get('repo') not in repos:
            continue
        if job.get('version') == 2 and (me.get('contract') or 1) < 2:
            continue                                   # a pinned build waits for a builder that can start from its commit
        needs = plan.get('needs')
        if needs and not (isinstance(needs, list) and all(isinstance(n, str) and n in (me.get('features') or {}) for n in needs)):
            continue                                   # 0.59.8: a build that needs an ability (a browser) waits for a builder that has it
        if plan.get('references') and not me.get('references'):
            continue                                   # 0.59.8: a build with reference files waits for a builder that fetches them
        jobs.append(job)
    for job in sorted(jobs, key=lambda j: j.get('approved_at') or 0):
        i = job['id']
        claim = os.path.join(STATE, 'claims', i + '.json')
        try:
            write_json(claim, {'id': i, 'claimed_at': now_ms(), 'builder': name}, exclusive=True)
        except FileExistsError:
            continue
        if now_ms() - (job.get('approved_at') or 0) > EXPIRE_MS:
            write_json(os.path.join(STATE, 'reports', i + '.json'), {'id': i, 'status': 'failed', 'updated_at': now_ms(), 'builder': name,
                       'message': 'Expired: no builder picked this build up within 24 hours. Prepare it again.', 'events': []})
            continue
        return {'ok': True, 'job': job}
    return {'ok': True, 'job': None}


def references_of(job):
    """The reference files an approved plan names, or [] (a plan with a malformed list has none: nothing is served for it)."""
    refs = (job.get('plan') or {}).get('references') if isinstance(job, dict) else None
    if not isinstance(refs, list) or not 1 <= len(refs) <= REF_MAX:
        return []
    for r in refs:
        if not (isinstance(r, dict) and isinstance(r.get('name'), str) and REF_NAME.match(r['name']) and isinstance(r.get('sha256'), str) and SHA256.match(r['sha256'])
                and isinstance(r.get('bytes'), int) and not isinstance(r.get('bytes'), bool) and 0 < r['bytes'] <= REF_BYTES):
            return []
    return refs


def ref(name, build_id, n, offset='0'):
    """One piece of reference file n of a build this builder claimed. The plan the owner approved says which files there are;
    the file on disk must be exactly that file (a regular file of that size and sha256) or nothing is sent."""
    if not ID.match(build_id or '') or claimed_by(build_id) != name:
        raise RelayError('not your build')
    if not re.match(r'^\d{1,2}$', n or '') or not re.match(r'^\d{1,9}$', offset or ''):
        raise RelayError('ref takes a build id, a file number and an offset')
    n, offset = int(n), int(offset)
    if os.path.exists(os.path.join(STATE, 'cancel', build_id)):
        raise RelayError('that build was cancelled')
    rep = read_json(os.path.join(STATE, 'reports', build_id + '.json'))
    if isinstance(rep, dict) and rep.get('status') in FINAL:
        raise RelayError('that build has ended')
    job = read_json(os.path.join(STATE, 'queue', build_id + '.json'))
    if not isinstance(job, dict) or job.get('id') != build_id:
        raise RelayError('unknown build')
    refs = references_of(job)
    if n >= len(refs):
        raise RelayError('that build has no such reference file')
    want = refs[n]
    path = os.path.join(STATE, 'refs', build_id, str(n))
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
    except OSError:
        raise RelayError('the reference file is not on the server; prepare the build again')
    with os.fdopen(fd, 'rb') as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size != want['bytes']:
            raise RelayError('the reference file on the server is not the one that was approved')
        h = hashlib.sha256()
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
        if h.hexdigest() != want['sha256']:
            raise RelayError('the reference file on the server is not the one that was approved')
        if offset > st.st_size:
            raise RelayError('offset is past the end of the file')
        f.seek(offset)
        piece = f.read(REF_PIECE)
    end = offset + len(piece)
    return {'ok': True, 'n': n, 'name': want['name'], 'bytes': want['bytes'], 'sha256': want['sha256'], 'offset': offset,
            'next': end if end < want['bytes'] else None, 'data': base64.b64encode(piece).decode('ascii')}


def report(name, build_id, data):
    if not ID.match(build_id or ''):
        raise RelayError('bad build id')
    owner = claimed_by(build_id)
    if owner is None:
        raise RelayError('build not claimed')
    if owner != name:
        raise RelayError('build belongs to another builder')
    path = os.path.join(STATE, 'reports', build_id + '.json')
    current = read_json(path, {}) or {}
    if current.get('status') in FINAL:
        raise RelayError('build already finished')
    status = data.get('status')
    if status not in STATUSES:
        raise RelayError('unknown status')
    out = dict(current)
    out.update({'id': build_id, 'status': status, 'updated_at': now_ms(), 'builder': name})
    for key, limit in (('message', 600), ('summary', 3000), ('agent', 20), ('base', 100), ('question', 1500)):
        v = text(data.get(key), limit, key)
        if v is not None:
            out[key] = v
    if data.get('base_commit') is not None:
        if not isinstance(data['base_commit'], str) or not SHA.match(data['base_commit']):
            raise RelayError('base_commit must be a commit sha')
        out['base_commit'] = data['base_commit']
    if status != 'waiting_owner' and 'question' in out and data.get('question') is None:
        out.pop('question', None)                      # answered or moved on: the question no longer stands
    if data.get('model') is not None:
        if not isinstance(data['model'], str) or not MODEL.match(data['model']):
            raise RelayError('model must be a short model name')
        out['model'] = data['model']
    turn = integer(data.get('turn'), 'turn', 0, 1000)
    if turn is not None:
        out['turn'] = turn
    progress = data.get('progress')
    if progress is not None:
        if not isinstance(progress, list) or len(progress) > 60:
            raise RelayError('progress must be a list of up to 60 entries')
        lines = []
        for e in progress:
            if not isinstance(e, dict) or e.get('t') not in PROGRESS_KINDS:
                raise RelayError('progress entry invalid')
            lines.append({'t': e['t'], 'text': text(e.get('text'), 400, 'progress.text') or '', 'name': text(e.get('name'), 40, 'progress.name'),
                          'at': integer(e.get('at'), 'progress.at', 0, 10**13) or now_ms()})
        if lines:
            append_progress(build_id, lines)
            out['progress_count'] = integer(current.get('progress_count', 0), 'progress_count', 0, 10**7) + len(lines)
            out['last_progress'] = lines[-1]
    if data.get('pr_url') is not None:
        if not isinstance(data['pr_url'], str) or not PR.match(data['pr_url']):
            raise RelayError('pr_url must be a github.com pull request link')
        out['pr_url'] = data['pr_url']
    if data.get('branch') is not None:
        if not isinstance(data['branch'], str) or not BRANCH.match(data['branch']):
            raise RelayError('branch must be procurator/<id>')
        out['branch'] = data['branch']
    tests = data.get('tests')
    if tests is not None:
        out['tests'] = tests_of(tests)
    files = data.get('files')
    if files is not None:
        if not isinstance(files, list) or not all(isinstance(f, str) for f in files):
            raise RelayError('files must be a list')
        out['files'] = [text(f, 200, 'file') for f in files[:60]]
        out['file_count'] = integer(data.get('file_count', len(files)), 'file_count', 0, 100000)
    for key in ('insertions', 'deletions', 'duration_s'):
        v = integer(data.get(key), key)
        if v is not None:
            out[key] = v
    ver = data.get('verification')
    if ver is not None:
        if not isinstance(ver, dict):
            raise RelayError('verification must be an object')
        checks = []
        for c in (ver.get('checks') or [])[:10]:
            if not isinstance(c, dict) or c.get('status') not in ('passed', 'failed', 'timed_out', 'missing'):
                raise RelayError('verification.checks invalid')
            checks.append({'n': integer(c.get('n'), 'check.n', 1, 10) or 0, 'text': text(c.get('text'), 300, 'check.text') or '', 'status': c['status'],
                           'output': text(c.get('output'), 600, 'check.output') or ''})
        review = None
        rv = ver.get('review')
        if isinstance(rv, dict):
            if rv.get('verdict') not in ('approve', 'request_changes', 'unclear', 'unavailable'):
                raise RelayError('verification.review.verdict invalid')
            issues = []
            for i in (rv.get('issues') or [])[:12]:
                if isinstance(i, dict):
                    sev = i.get('severity') if i.get('severity') in ('high', 'medium', 'low') else 'medium'
                    issues.append({'severity': sev, 'file': text(i.get('file'), 200, 'issue.file') or '', 'text': text(i.get('text'), 500, 'issue.text') or ''})
            review = {'verdict': rv['verdict'], 'agent': text(rv.get('agent'), 20, 'review.agent') or '', 'model': text(rv.get('model'), 64, 'review.model') or '',
                      'summary': text(rv.get('summary'), 1500, 'review.summary') or '', 'issues': issues}
        out['verification'] = {'checks': checks, 'review': review, 'rounds': integer(ver.get('rounds'), 'rounds', 0, 20) or 0,
                               'unresolved': text(ver.get('unresolved'), 20, 'unresolved'), 'screenshots': integer(ver.get('screenshots'), 'screenshots', 0, 20) or 0,
                               'screenshot_note': text(ver.get('screenshot_note'), 300, 'screenshot_note') or '', 'passed': bool(ver.get('passed'))}
        gaps = ver.get('gaps')
        if gaps is not None:
            if not isinstance(gaps, list) or len(gaps) > 10:
                raise RelayError('verification.gaps must be a list of up to 10')
            out['verification']['gaps'] = [text(g, 200, 'verification.gap') or '' for g in gaps]
    if data.get('cost_usd') is not None:
        c = data['cost_usd']
        if isinstance(c, bool) or not isinstance(c, (int, float)) or not 0 <= c < 10000:
            raise RelayError('cost_usd out of range')
        out['cost_usd'] = round(float(c), 4)
    events = list(current.get('events') or [])[-19:]
    if not events or events[-1].get('status') != status:          # a timeline of status changes, not of progress reports
        events.append({'status': status, 'at': out['updated_at']})
    out['events'] = events
    write_json(path, out)
    return {'ok': True, 'cancel': os.path.exists(os.path.join(STATE, 'cancel', build_id)), 'notes': take_notes(build_id)}


def append_progress(build_id, lines):
    """progress/<id>.jsonl: one JSON object per line, the newest last, capped at PROGRESS_MAX_LINES (oldest dropped)."""
    uid, gid = ensure_dirs()
    path = os.path.join(STATE, 'progress', build_id + '.jsonl')
    old = []
    try:
        with open(path) as f:
            old = [l for l in f.read().splitlines() if l.strip()]
    except OSError:
        pass
    keep = (old + [json.dumps(l, separators=(',', ':')) for l in lines])[-PROGRESS_MAX_LINES:]
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        f.write('\n'.join(keep) + '\n')
    os.chmod(tmp, 0o600)
    os.chown(tmp, uid, gid)
    os.replace(tmp, path)


def take_notes(build_id):
    """The owner's queued messages for this build (plugin: notes/<id>/<ms>-<rand>.json), oldest first, each returned once."""
    d = os.path.join(STATE, 'notes', build_id)
    if not os.path.isdir(d):
        return []
    out = []
    for name in sorted(os.listdir(d))[:20]:
        if not re.match(r'^[0-9]{10,16}-[a-f0-9]{4,16}\.json$', name):
            continue
        path = os.path.join(d, name)
        try:
            n = read_json(path, {}) or {}
            t = text(n.get('text'), 2000, 'note')
            if t:
                out.append({'id': name[:-5], 'text': t, 'at': integer(n.get('at'), 'note.at', 0, 10**13) or 0})
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass
    return out


def lane_dir(name):
    base = os.path.join(LANES, name)
    for sub in ('', 'jobs', 'claims', 'results'):
        os.makedirs(os.path.join(base, sub), mode=0o700, exist_ok=True)
    return base


def lane_write(path, value, exclusive=False):
    data = json.dumps(value, separators=(',', ':')).encode()
    if exclusive:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
        return
    tmp = path + '.tmp%d' % os.getpid()
    with open(tmp, 'wb') as f:
        f.write(data)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


ASK_ORIGIN = re.compile(r'https?://[a-z0-9.-]{1,200}(?::\d{1,5})?')


def asks_of(v):
    """0.59.15: Chrome's own permission boxes that are open there ("wants to know your location"); anything else is dropped."""
    out = []
    for a in (v if isinstance(v, list) else [])[:10]:
        if isinstance(a, dict) and isinstance(a.get('session'), str) and SID.match(a['session']) and isinstance(a.get('origin'), str) and ASK_ORIGIN.fullmatch(a['origin']):
            kinds = [k for k in (a.get('kinds') if isinstance(a.get('kinds'), list) else []) if isinstance(k, str) and re.fullmatch(r'[a-z-]{2,30}', k)][:4]
            if kinds:
                out.append({'session': a['session'], 'origin': a['origin'], 'kinds': kinds, 'since': int(a['since']) if isinstance(a.get('since'), (int, float)) else 0})
    return out


def bhello(name, data):
    base = lane_dir(name)
    profiles = data.get('profiles') or []
    if not isinstance(profiles, list) or len(profiles) > 100:
        raise RelayError('profiles must be a list')
    clean = []
    for p in profiles:
        if not isinstance(p, dict) or not isinstance(p.get('name'), str) or not PROFILE.match(p['name']):
            raise RelayError('bad profile')
        clean.append({'name': p['name'], 'ready': bool(p.get('ready'))})
    sessions = data.get('sessions') or []
    if not isinstance(sessions, list) or len(sessions) > 10 or not all(isinstance(x, str) and SID.match(x) for x in sessions):
        raise RelayError('sessions must be browser ids')
    info = {'name': name, 'label': text(data.get('label'), 30, 'label') or name, 'seen_at': now_ms(),
            'version': text(data.get('version'), 40, 'version'), 'chrome': text(data.get('chrome'), 80, 'chrome'),
            'headed': bool(data.get('headed')), 'profiles': clean, 'sessions': sessions, 'vitals': vitals_of(data.get('vitals')),
            'outages': outages_of(data.get('outages')), 'vault': data.get('vault') is True,
            'incidents': incidents_of(data.get('incidents')), 'asks': asks_of(data.get('asks'))}
    lane_write(os.path.join(base, 'hello.json'), info)
    return {'ok': True, 'time': info['seen_at']}


def caller_gone(fd=1):
    """0.56.1 (fix list F1): True when the machine that asked is no longer there to read the answer (its SSH channel closed:
    a worker restart, a shared connection the worker reset before asking again). A half-open connection (a laptop asleep, a
    network that changed under it) cannot be seen from here; that case needs the worker to confirm each job, a later release."""
    try:
        import select
        p = select.poll()
        p.register(fd, select.POLLOUT)
        return any(ev & (select.POLLERR | select.POLLHUP | select.POLLNVAL) for _, ev in p.poll(0))
    except Exception:
        return False


def release_claim(name, job_id):
    """Take back a claim whose job could not be handed over, so the next pull (or the broker's withdrawal) finds it unclaimed.
    Only this machine's own claim, and only while no result exists."""
    if not BJOB.match(job_id or ''):
        return False
    base = lane_dir(name)
    path = os.path.join(base, 'claims', job_id + '.json')
    claim = read_json(path)
    if not isinstance(claim, dict) or claim.get('by') != name or os.path.exists(os.path.join(base, 'results', job_id + '.json')):
        return False
    try:
        os.unlink(path)
        return True
    except OSError:
        return False


def answer(result, name=None, out=None):
    """Write one answer line. A job that cannot be written to the machine that asked is not claimed (fix list F1: jobs
    "claimed with no answer" that no worker ever logged: the claim was made, then the answer went to a closed connection)."""
    out = out or sys.stdout
    try:
        out.write(json.dumps(result, separators=(',', ':')) + '\n')
        out.flush()
        return True
    except (BrokenPipeError, OSError, ValueError):
        job = result.get('job') if isinstance(result, dict) else None
        if name and isinstance(job, dict) and job.get('id'):
            release_claim(name, str(job['id']))
        return False


def bpull(name, data, sleep=time.sleep, gone=caller_gone):
    base = lane_dir(name)
    wait = data.get('wait', 20)
    wait = wait if isinstance(wait, int) and 0 <= wait <= 25 else 20
    lane_write(os.path.join(base, 'alive.json'), {'at': now_ms()})
    deadline = time.time() + wait
    while True:
        jobs = []
        for fname in os.listdir(os.path.join(base, 'jobs')):
            i = fname[:-5]
            if fname.endswith('.json') and BJOB.match(i) and not os.path.exists(os.path.join(base, 'claims', i + '.json')):
                jobs.append((os.path.getmtime(os.path.join(base, 'jobs', fname)), i))
        if jobs and gone():
            return {'ok': True, 'job': None}       # nobody is there to take it: leave it unclaimed
        for _, i in sorted(jobs):
            try:
                lane_write(os.path.join(base, 'claims', i + '.json'), {'by': name, 'at': now_ms()}, exclusive=True)
            except FileExistsError:
                continue                       # the broker withdrew it (timed out) or it was already taken
            job = read_json(os.path.join(base, 'jobs', i + '.json'))
            if isinstance(job, dict) and job.get('id') == i:
                return {'ok': True, 'job': job}
        if time.time() >= deadline:
            return {'ok': True, 'job': None}
        sleep(0.25)


def bresult(name, job_id, data):
    if not BJOB.match(job_id or ''):
        raise RelayError('bad job id')
    base = lane_dir(name)
    claim = read_json(os.path.join(base, 'claims', job_id + '.json'))
    if not isinstance(claim, dict) or claim.get('by') != name:
        raise RelayError('job not claimed by this machine')
    out_path = os.path.join(base, 'results', job_id + '.json')
    if os.path.exists(out_path):
        raise RelayError('result already reported')
    stdout = data.get('stdout')
    if not isinstance(stdout, str) or len(stdout) > 30 * 1024 * 1024:
        raise RelayError('stdout must be text')
    files = data.get('files') or {}
    if not isinstance(files, dict) or len(files) > 5:
        raise RelayError('files must be an object')
    import base64
    for path, b64 in files.items():
        if not isinstance(path, str) or os.path.dirname(path) != INBOX or not INBOX_FILE.match(os.path.basename(path)) or not isinstance(b64, str):
            raise RelayError('file path not allowed')
        blob = base64.b64decode(b64.encode(), validate=True)
        if len(blob) > 60 * 1024 * 1024:
            raise RelayError('file too large')
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o640)
        with os.fdopen(fd, 'wb') as f:
            f.write(blob)
        try:
            os.chown(path, 0, 1000)
        except OSError:
            pass
    lane_write(out_path, {'id': job_id, 'stdout': stdout, 'at': now_ms(), 'by': name})
    return {'ok': True}


def vpair(name, data):
    """Vault pairing (browser worker 1.3.0), started at the machine. With no key: tell the machine its name, the dashboard
    address and the owner's passkey PUBLIC keys (the broker keeps lanes/vault-owner.json current). With a key: record this
    machine's public key for the owner to approve on the dashboard. Nothing secret passes through here."""
    base = lane_dir(name)
    key = data.get('public_key')
    if key is None:
        owner = read_json(os.path.join(LANES, 'vault-owner.json'), {}) or {}
        return {'ok': True, 'machine': name, 'owner': owner if isinstance(owner, dict) else {}}
    if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9_-]{80,100}', key):
        raise RelayError('public_key must be a P-256 public key')
    try:
        os.unlink(os.path.join(base, 'vault-approval.json'))      # a new offer cancels an older approval
    except OSError:
        pass
    lane_write(os.path.join(base, 'vault-pair.json'), {'machine': name, 'public_key': key, 'at': now_ms()})
    return {'ok': True, 'machine': name}


def vpaired(name, _data):
    """The owner's approval of this machine's pairing (written by the broker), or nothing yet."""
    a = read_json(os.path.join(lane_dir(name), 'vault-approval.json'))
    return {'ok': True, 'approval': a if isinstance(a, dict) else None}


def vpasskey(name, data):
    """1.4.0: a site passkey made at this machine, for the owner to approve on the dashboard. Only its public RECORD comes
    here (site, label, sign-in page, RP ID, a hash of the credential ID); the key stays on the machine."""
    rec = data.get('record')
    if not isinstance(rec, str) or not 60 <= len(rec) <= 2000:
        raise RelayError('record must be text')
    try:
        d = json.loads(rec)
    except ValueError:
        raise RelayError('record must be JSON')
    if not isinstance(d, dict) or d.get('kind') != 'passkey' or d.get('v') != 1 or d.get('machine') != name or not ID.match(str(d.get('entry') or '')):
        raise RelayError('record is not a passkey record for this machine')
    base = lane_dir(name)
    try:
        os.unlink(os.path.join(base, 'vault-passkey-approval.json'))
    except OSError:
        pass
    lane_write(os.path.join(base, 'vault-passkey.json'), {'machine': name, 'record': rec, 'at': now_ms()})
    return {'ok': True}


def vpasskeyed(name, _data):
    """The owner's approval (or refusal) of the site passkey this machine offered, or nothing yet."""
    a = read_json(os.path.join(lane_dir(name), 'vault-passkey-approval.json'))
    return {'ok': True, 'approval': a if isinstance(a, dict) else None}


def vimport(name, data):
    """0.57.4 (vault import, plan Track C). With no manifest: the paired machines' PUBLIC keys and the sites already in the vault,
    which the broker keeps in lanes/vault-import-targets.json. With a manifest: this machine's import batch (site names and
    addresses, never a password) for the owner to approve on the dashboard. A new batch cancels an older one."""
    base = lane_dir(name)
    text = data.get('manifest')
    if text is None:
        t = read_json(os.path.join(LANES, 'vault-import-targets.json'), {}) or {}
        return {'ok': True, 'machine': name, 'targets': t.get('targets') or {}, 'existing': t.get('existing') or []}
    if not isinstance(text, str) or not 100 <= len(text) <= 1024 * 1024:
        raise RelayError('manifest must be text')
    try:
        m = json.loads(text)
    except ValueError:
        raise RelayError('manifest must be JSON')
    if not isinstance(m, dict) or m.get('purpose') != 'procurator-vault-import' or m.get('machine') != name or not ID.match(str(m.get('batch') or '')):
        raise RelayError('manifest is not an import batch for this machine')
    for f in ('vault-import-approval.json',):
        try:
            os.unlink(os.path.join(base, f))
        except OSError:
            pass
    lane_write(os.path.join(base, 'vault-import.json'), {'machine': name, 'manifest': text, 'at': now_ms()})
    return {'ok': True}


def vimported(name, data):
    """The owner's approval (or refusal) of this machine's import batch, and how far the dashboard has saved it."""
    base = lane_dir(name)
    a = read_json(os.path.join(base, 'vault-import-approval.json'))
    s = read_json(os.path.join(base, 'vault-import-saved.json'))
    return {'ok': True, 'approval': a if isinstance(a, dict) else None, 'saved': s if isinstance(s, dict) else None}


def vimport_put(name, data):
    """One chunk of SEALED logins for the approved batch (each sealed for one machine; this server cannot open them)."""
    batch, chunk, items = str(data.get('batch') or ''), data.get('chunk'), data.get('items')
    if not ID.match(batch) or not isinstance(chunk, int) or not 0 <= chunk < 100 or not isinstance(items, list) or not 1 <= len(items) <= 200:
        raise RelayError('bad chunk')
    base = lane_dir(name)
    a = read_json(os.path.join(base, 'vault-import-approval.json'))
    if not isinstance(a, dict) or a.get('batch') != batch or a.get('declined'):
        raise RelayError('this batch is not approved')
    d = os.path.join(base, 'vault-import-sealed')
    os.makedirs(d, mode=0o700, exist_ok=True)
    lane_write(os.path.join(d, '%s-%02d.json' % (batch, chunk)), {'batch': batch, 'chunk': chunk, 'last': bool(data.get('last')), 'items': items, 'at': now_ms()})
    return {'ok': True}


def browser_main(argv_cmd, stdin, name):
    if not NAME.match(name or ''):
        raise RelayError('bad machine name')
    parts = (argv_cmd or '').split()
    if not parts:
        raise RelayError('no command')
    raw = stdin.read(B_MAX_IN + 1) if parts[0] in ('bhello', 'bpull', 'bresult', 'vpair', 'vpaired', 'vpasskey', 'vpasskeyed', 'vimport', 'vimported', 'vimport_put') else ''
    if len(raw) > B_MAX_IN:
        raise RelayError('input too large')
    data = json.loads(raw) if raw.strip() else {}
    if not isinstance(data, dict):
        raise RelayError('input must be a JSON object')
    if parts[0] == 'bhello' and len(parts) == 1:
        return bhello(name, data)
    if parts[0] == 'bpull' and len(parts) == 1:
        return bpull(name, data)
    if parts[0] == 'bresult' and len(parts) == 2:
        return bresult(name, parts[1], data)
    if parts[0] == 'vpair' and len(parts) == 1:
        return vpair(name, data)
    if parts[0] == 'vpaired' and len(parts) == 1:
        return vpaired(name, data)
    if parts[0] == 'vpasskey' and len(parts) == 1:
        return vpasskey(name, data)
    if parts[0] == 'vpasskeyed' and len(parts) == 1:
        return vpasskeyed(name, data)
    if parts[0] == 'vimport' and len(parts) == 1:          # 0.57.4: vault import
        return vimport(name, data)
    if parts[0] == 'vimported' and len(parts) == 1:
        return vimported(name, data)
    if parts[0] == 'vimport_put' and len(parts) == 1:
        return vimport_put(name, data)
    raise RelayError('unknown command')


def main(argv_cmd, stdin, name='mac'):
    if not NAME.match(name or ''):
        raise RelayError('bad builder name')
    parts = (argv_cmd or '').split()
    if not parts:
        raise RelayError('no command')
    raw = stdin.read(MAX_IN + 1) if parts[0] in ('hello', 'report') else ''
    if len(raw) > MAX_IN:
        raise RelayError('input too large')
    data = json.loads(raw) if raw.strip() else {}
    if not isinstance(data, dict):
        raise RelayError('input must be a JSON object')
    ensure_dirs()
    if parts[0] == 'hello' and len(parts) == 1:
        return hello(name, data)
    if parts[0] == 'pull' and len(parts) == 1:
        return pull(name, data)
    if parts[0] == 'report' and len(parts) == 2:
        return report(name, parts[1], data)
    if parts[0] == 'ref' and len(parts) in (3, 4):
        return ref(name, *parts[1:])
    raise RelayError('unknown command')


if __name__ == '__main__':
    try:
        args = sys.argv[1:]
        name = 'mac'
        if args[:1] == ['--browser']:
            if len(args) < 2:
                raise RelayError('--browser needs a name')
            command = os.environ['SSH_ORIGINAL_COMMAND'] if 'SSH_ORIGINAL_COMMAND' in os.environ else ' '.join(args[2:])
            delivered = answer(browser_main(command, sys.stdin, args[1]), name=args[1])
            try:
                sys.exit(0 if delivered else 1)
            finally:
                if not delivered:      # stdout is gone: keep the interpreter from failing again while it closes it
                    try:
                        os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
                    except OSError:
                        pass
        if args[:1] == ['--builder']:
            if len(args) < 2:
                raise RelayError('--builder needs a name')
            name, args = args[1], args[2:]
        command = os.environ['SSH_ORIGINAL_COMMAND'] if 'SSH_ORIGINAL_COMMAND' in os.environ else ' '.join(args)
        result = main(command, sys.stdin, name)
        print(json.dumps(result, separators=(',', ':')))
    except (RelayError, ValueError) as e:
        print(json.dumps({'ok': False, 'error': str(e)[:200]}))
        sys.exit(1)
