// 0.47.0 engine battery (the Phase 1 gate, offline): the real runner (deepwork.mjs) on the real task store (work.py, run as
// a child process the way the broker runs it), with a scripted model. Three tasks at once; a gateway restart mid-work resumes
// all of them; two tasks that need the browser take turns through the lock; a task packet shares the pool.
// Skipped when python3 is not installed here (the server and the Mac have it).
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {spawn, spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {DeepWork, brokerStore, legOf} from './deepwork.mjs';

const WORKPY = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'web', 'work.py');
const HAVE_PY = spawnSync('python3', ['--version']).status === 0 && fs.existsSync(WORKPY);
const tick = (ms = 10) => new Promise(r => setTimeout(r, ms));

function pyStore(db) {
  const p = spawn('python3', [WORKPY, 'serve', db], {stdio: ['pipe', 'pipe', 'inherit']});
  let buf = '', id = 0; const wait = new Map();
  p.stdout.on('data', d => {
    buf += d; let i;
    while ((i = buf.indexOf('\n')) >= 0) {
      const r = JSON.parse(buf.slice(0, i)); buf = buf.slice(i + 1);
      const w = wait.get(r.id); wait.delete(r.id); if (w) r.ok ? w.res(r.result) : w.rej(new Error(r.error));
    }
  });
  const call = (action, args = {}, privileged = true) => new Promise((res, rej) => { const k = ++id; wait.set(k, {res, rej}); p.stdin.write(JSON.stringify({id: k, action, args, privileged}) + '\n'); });
  return {call, close: () => p.kill()};
}

// The model, per task title: what each work session does. hang() never answers (the session is still working).
const hang = () => new Promise(() => { });
function gatewayFor(plan, log) {
  const runs = new Map(); let dw = null;
  const gw = async (method, params) => {
    if (method === 'agent') { const r = 'r' + (runs.size + 1); runs.set(r, params); log.push(params.sessionKey); return {runId: r}; }
    if (method === 'agent.wait') { const p = runs.get(params.runId); const l = legOf(p.sessionKey); const job = dw.get(l.id); return await plan[job.title](dw, p.sessionKey, l, p.message) ?? {status: 'ok', payloads: [{text: 'DONE'}]}; }
    return {ok: true};
  };
  gw.bind = d => { dw = d; };
  return gw;
}

test('engine battery: three tasks at once, a restart resumes all three, browser turns through the lock, packets share the pool', {skip: !HAVE_PY && 'python3 not installed'}, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'engine-battery-'));
  const py = pyStore(path.join(dir, 'work.sqlite3'));
  try {
    // ---- process 1: three tasks start at once; each saves a finding, then the gateway dies under them.
    const log1 = [];
    const before = async (dw, key, l) => { await dw.note(key, {heading: 'Found before the restart', text: 'Checkpoint of ' + l.id}); return hang(); };
    const gw1 = gatewayFor({'Mail sweep': before, 'Drive review': before, 'Portal errand': async (dw, key, l) => {
      // This one takes the browser: the broker checks the lock, opens browser b1 on the Mac, and binds it to the task.
      assert.equal(await py.call('_before_open', {work: {holder: l.id}}), null);
      await py.call('_sessions', [{id: 'b1', status: 'open', provider_id: 'home:mac:b1', created: 0}]);
      await py.call('_bind', {work: {holder: l.id, title: 'Portal errand'}, session_id: 'b1'});
      return before(dw, key, l);
    }}, log1);
    const a = new DeepWork(dir, {store: brokerStore(py.call), gateway: gw1, notify: async () => { }, maxActive: 4});
    gw1.bind(a);
    assert.equal(await a.load(), true);
    a.start({title: 'Mail sweep', request: 'Sweep iCloud and Outlook for the Hale thread'});
    a.start({title: 'Drive review', request: 'Review the leave counsel folder in Drive'});
    a.start({title: 'Portal errand', request: 'Download the Leaveco claim letter from the portal'});
    for (let i = 0; i < 100 && a.tasks().filter(j => j.notes.length).length < 3; i++) await tick();
    assert.equal(a.active.size, 3, 'three tasks work at the same time ' + JSON.stringify(a.tasks().map(j => [j.id, j.status, j.legs.map(l => l.outcome), j.notes.length])));
    assert.deepEqual(a.tasks().map(j => j.status), ['running', 'running', 'running']);
    await a.flushAll();
    const held = await py.call('work_locks');
    assert.equal(held.browser.holder, 'T-3'); assert.equal(held.browser.machine, 'Mac');

    // ---- a fourth task wants the browser while T-3 holds it: RESOURCE BUSY, so it parks itself.
    // ---- process 2 (after the restart): the store is read again; everything that was running resumes from its notes.
    const sent = [], log2 = [];
    let releaseT3;
    const t3Done = new Promise(r => { releaseT3 = r; });
    const gw2 = gatewayFor({
      'Mail sweep': async (dw, key, l, msg) => { assert.match(msg, /Checkpoint of T-1/); await dw.finish(key, {status: 'done', result: 'Hale thread: nine messages across both inboxes, with ids.'}); },
      'Drive review': async (dw, key, l, msg) => { assert.match(msg, /Checkpoint of T-2/); await dw.finish(key, {status: 'done', result: 'leave counsel folder: eleven files reviewed, summary attached.'}); },
      'Portal errand': async (dw, key, l, msg) => { assert.match(msg, /Checkpoint of T-3/); await t3Done; await dw.finish(key, {status: 'done', result: 'Leaveco claim letter downloaded to Drive, link included.'}); },
      'Second portal': async (dw, key, l, msg) => {
        if (!/YOU WAITED FOR THE BROWSER/.test(msg)) {
          await assert.rejects(py.call('_before_open', {work: {holder: l.id}}), /RESOURCE BUSY: the Mac browser \(browser b1\) is in use by background task T-3 "Portal errand"/);
          await assert.rejects(py.call('_before_close', {work: {holder: l.id}, session_id: 'b1'}), /belongs to background task T-3/);
          await dw.note(key, {heading: 'Browser busy', text: 'T-3 has it.'});
          await dw.wait(key, {resource: 'browser', reason: 'download the second letter'});
          return;
        }
        assert.equal(await py.call('_before_open', {work: {holder: l.id}}), null, 'free now');
        await dw.finish(key, {status: 'done', result: 'Second letter downloaded after waiting for the browser.'});
      },
    }, log2);
    const b = new DeepWork(dir, {store: brokerStore(py.call), gateway: gw2, notify: async m => { sent.push(m); }, maxActive: 4});
    gw2.bind(b);
    assert.equal(await b.load(), true);
    assert.deepEqual(b.tasks().map(j => j.status), ['running', 'running', 'running'], 'nothing was lost in the restart');
    b.start({title: 'Second portal', request: 'Download the second Leaveco letter from the portal'});
    for (let i = 0; i < 200 && !(sent.length >= 2 && b.get('T-4')?.waiting); i++) await tick();
    assert.ok(b.get('T-4').waiting, 'the fourth task parked itself while T-3 had the browser');
    for (const id of ['T-1', 'T-2', 'T-3']) assert.match(b.get(id).legs[0].outcome, /lost \(the gateway restarted\)/);
    assert.ok(log2.includes('agent:main:deepwork-1-l2') && log2.includes('agent:main:deepwork-2-l2') && log2.includes('agent:main:deepwork-3-l2'), 'all three resumed in a new session');
    assert.equal(await b.checkParked(), 0, 'the browser is still held');

    // ---- T-3 finishes: its browser is given back (the store reports it; the broker closes it), and T-4 wakes and gets it.
    releaseT3();
    for (let i = 0; i < 200 && b.get('T-3').status !== 'done'; i++) await tick();
    await b.flushAll(); await tick(30);
    await py.call('_sessions', []);                       // the broker closed b1 (work_release with close)
    assert.equal((await py.call('work_resource_free', {resource: 'browser'})).free, true);
    assert.equal(await b.checkParked(), 1);
    for (let i = 0; i < 200 && b.get('T-4').status !== 'done'; i++) await tick();
    for (let i = 0; i < 200 && (b.active.size || sent.length < 4); i++) await tick();
    assert.deepEqual(b.tasks().map(j => [j.id, j.status]), [['T-4', 'done'], ['T-3', 'done'], ['T-2', 'done'], ['T-1', 'done']]);
    assert.equal(sent.length, 4); assert.ok(sent.every(m => /^Background task T-\d done:/.test(m)));

    // ---- a task packet's work session takes a slot from the same pool and keeps one record in the store.
    const leg = b.packetBegin('bg', 'opus');
    let end; b.hold('packet:bg', new Promise(r => { end = r; }));
    assert.equal(b.freeSlots(), 3);
    end(); await tick(); b.packetEnd('bg', leg, 'ok'); await b.flushAll();
    const rec = (await py.call('work_load')).tasks.find(t => t.kind === 'packet');
    assert.equal(rec.mission, 'bg'); assert.equal(rec.status, 'scheduled'); assert.equal(rec.legs[0].outcome, 'ok');

    // ---- the model-facing socket cannot write the store.
    await assert.rejects(py.call('work_put', {task: rec}, false), /written by the plugin only/);
  } finally { py.close(); }
});
