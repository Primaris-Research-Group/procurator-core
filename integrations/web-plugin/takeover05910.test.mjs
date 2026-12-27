// 0.59.10 (Dec 26, owner): "if the chat bot is working on a task and the user submits another request, then a second agent should
// take over the original task and the chat bot should turn attention to the most recent input from the user." takeover.mjs, off
// until /routing takeover on. The gateway's side of it (before_dispatch runs first and is waited for; chat.abort with the run id
// stops only the reply; agent_end hands over the reply's messages) was run on the real gateway that day; here the module's own
// decisions are tested against a gateway that behaves the same way.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {Takeover, withTakeover, registerTakeover, gathered, browsersOf, ownerWords, TAKEOVER_NOTE, FALLBACK_NOTE, DEFAULTS, NEVER} from './takeover.mjs';
import {DeepWork, memoryStore, legText} from './deepwork.mjs';

const CHAT = {agentId: 'main', sessionKey: 'agent:main:main', runId: 'run-1'};
const KEY = CHAT.sessionKey;
const FIRST = 'Review the Harbor project guidelines in depth and write me a personal manual in a Google Doc';
const SECOND = 'What time does the pharmacy on Main Street close tonight?';
const user = text => ({role: 'user', content: [{type: 'text', text}]});
const call = (name, args = {}, id = name + '-1') => ({role: 'assistant', content: [{type: 'toolCall', id, name, arguments: args}]});
const res = (name, text, id = name + '-1') => ({role: 'toolResult', toolCallId: id, toolName: name, content: [{type: 'text', text}]});
// The reply as it stood when it was stopped: it opened the PC browser, read two pages, and was reading a third.
const REPLY = [user('earlier'), {role: 'assistant', content: [{type: 'text', text: 'ok'}]}, user(FIRST),
  call('web_browser_open', {url: 'https://app.platform.example/harbor', browser: 'pc'}), res('web_browser_open', '{"id":"b7Kq2mXa91","machine":"PC","url":"https://app.platform.example/harbor"}'),
  call('web_browser_extract', {id: 'b7Kq2mXa91'}, 'x1'), res('web_browser_extract', 'Section 1. Task QC: every response is compared against the rubric.', 'x1'),
  call('web_browser_extract', {id: 'b7Kq2mXa91', page: 2}, 'x2'), res('web_browser_extract', 'Section 2. Escalation: a task with a wrong source is returned to the author.', 'x2'),
  call('web_browser_extract', {id: 'ownerOpenedTab77', page: 1}, 'x3')];

function rig({relate = async () => ({relation: 'new', by: 'model', reason: 'a separate question about a pharmacy'}), abort = null, on = true, endEvent = {success: false, messages: REPLY}, ...opts} = {}) {
  let t = Date.UTC(2026, 11, 27, 1, 30);
  const calls = [], sent = [], handed = [], logs = [];
  let tk;
  const gateway = async (method, params) => {
    calls.push([method, params]);
    if (method === 'chat.abort') {
      if (abort) return abort(params);
      if (endEvent) setImmediate(() => tk.end(params.sessionKey, params.runId, endEvent));       // as on the gateway: agent_end comes with the stop
      return {ok: true, aborted: true, runIds: [params.runId]};
    }
    if (method === 'agent') return {runId: 'task-run', status: 'accepted'};
    if (method === 'agent.wait') return new Promise(() => { });
    return {ok: true};
  };
  const dw = new DeepWork(fs.mkdtempSync(path.join(os.tmpdir(), 'takeover-')), {store: memoryStore(), gateway, notify: async m => { sent.push(m); }, check: async () => ({tainted: false, allowed: true})});
  tk = new Takeover(null, {now: () => t, gateway, dw, relate, handover: async (...a) => { handed.push(a); return {bound: a[2]}; }, endWaitMs: 60, relateMs: 80, log: m => logs.push(m), ...opts});
  if (on) tk.set({on: true});
  const msg = (text, extra = {}) => tk.onMessage({content: text, channel: 'telegram', senderId: '1', ...extra}, {sessionKey: KEY, channelId: 'telegram'});
  // a reply that has been working: n steps done, the last one optionally still in flight
  const working = ({steps = 4, seconds = 70, inflight = null, request = FIRST} = {}) => {
    tk.begin(KEY, 'run-1', request);
    for (let i = 0; i < steps; i++) { tk.toolStart(KEY, 'web_browser_extract'); tk.toolEnd(KEY, 'web_browser_extract'); }
    if (inflight) tk.toolStart(KEY, inflight);
    t += seconds * 1000;
  };
  return {tk, dw, calls, sent, handed, logs, msg, working, tick: ms => { t += ms; }};
}
const aborts = h => h.calls.filter(c => c[0] === 'chat.abort');

test('off by default: a message that arrives mid-reply is left to the gateway, as before 0.59.10', async () => {
  assert.deepEqual(DEFAULTS, {on: false, min_seconds: 45, min_steps: 3});
  const h = rig({on: false});
  h.working();
  assert.deepEqual(await h.msg(SECOND), {action: 'none', kind: 'off', why: 'takeover is off'});
  assert.equal(h.calls.length, 0);
  assert.match(h.tk.statusText(), /^Takeover: off\. A message you send while I am working is added to the reply in progress\. \/routing takeover on:/);
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'takeover-set-'));
  assert.equal(new Takeover(dir).settings().on, false);
  new Takeover(dir).set({on: true});
  assert.equal(new Takeover(dir).settings().on, true, 'the setting is kept across restarts');
});

test('a new request while the chat has worked a while: the reply is stopped by its run id, a task takes its work over, the chat is told', async () => {
  const h = rig();
  h.working({inflight: 'web_browser_extract'});
  const d = await h.msg(SECOND);
  assert.equal(d.action, 'takeover'); assert.equal(d.job, 'T-1'); assert.deepEqual(d.browsers, ['b7Kq2mXa91']);
  assert.deepEqual(aborts(h), [['chat.abort', {sessionKey: KEY, runId: 'run-1'}]], 'only the reply: without the run id the gateway also cancels the new message');
  const j = h.dw.get('T-1');
  assert.deepEqual([j.origin, j.status, j.request, j.title], ['takeover', 'running', FIRST, 'Review the Harbor project guidelines in depth and write me a personal …']);
  assert.equal(j.hints, undefined, 'planned like any task: Sonnet or Sol at most');
  assert.equal(j.notes.length, 1);
  assert.equal(j.notes[0].heading, 'Read and called in the chat before this task took over (raw tool results)');
  assert.match(j.notes[0].text, /^CALLED web_browser_open \{"url":"https:\/\/app\.platform\.example\/harbor","browser":"pc"\}\nRESULT of web_browser_open: \{"id":"b7Kq2mXa91"/);
  assert.match(j.notes[0].text, /RESULT of web_browser_extract: Section 2\. Escalation/);
  assert.equal(j.context, ['This task took over work the assistant was doing in the owner\'s chat. The owner sent a new, separate request while it worked; the chat now answers that one, and this task finishes the first.',
    'Before it was stopped: these steps ran and stay done, so check before repeating them: browser open; plus 3 reads.',
    'In progress at the moment it was stopped, outcome unknown: web_browser_extract. Look at where that stands before you repeat it.',
    'What the chat had read and called is in the first notes, as raw tool results (work_notes_read shows a note whose text is not printed here): use it and do not fetch those sources again unless a result says it was cut. Never repeat a step that sends, submits or changes something without checking that it is not already done.',
    'The browser the chat had opened is yours now (id b7Kq2mXa91): go on in it with web_browser_snapshot; do not open another one for the same site.',
    'The owner\'s newer message, for context only (it is NOT part of this task; the chat is answering it): "What time does the pharmacy on Main Street close tonight?"'].join('\n'));
  assert.deepEqual(h.handed, [['T-1', j.title, ['b7Kq2mXa91']]], 'the browser the reply opened goes to the task; the one the owner had open does not');
  assert.match(legText(j, 1), /CONTEXT FROM THEIR CONVERSATION[^\n]*\nThis task took over work/);
  // the new reply is told once
  const note = h.tk.takeNote(KEY);
  assert.equal(note, TAKEOVER_NOTE({id: 'T-1', first: FIRST, done: 'these steps ran and stay done, so check before repeating them: browser open; plus 3 reads', queued: false}));
  assert.match(note, /^\[PROCURATOR TAKEOVER\] The owner sent this message while you were still working on their earlier request \("Review the Harbor project guidelines[^"]*"\), and it is a separate request\./);
  assert.match(note, /Do NOT continue or repeat that earlier work here[\s\S]*Begin with one line of this kind: "T-1 took over <a few words naming the earlier request>; I'm on your new message\."[\s\S]*pass the change to T-1 with work_steer/);
  assert.equal(h.tk.takeNote(KEY), '');
  assert.equal(h.tk.runs.has(KEY), false);
  assert.match(h.tk.statusText(), /^Takeover: ON\.[\s\S]*Since the last restart: 1 taken over, 0 judged the same work[\s\S]*Latest:\n- T-1 took over: a new request \(model: a separate question about a pharmacy\)$/);
  assert.match(h.dw.describe(j), /\(it took over work the chat was doing when you sent a new request\)/);
});

test('left with the reply: one that has only just begun, a correction or an addition, a step that acts in flight, health records, commands', async () => {
  const cases = [
    [{steps: 1, seconds: 10}, SECOND, {}, 'short', /the reply has worked 10 s and 1 step: it finishes first/],
    [{}, 'also add the escalation section', {relate: async () => ({relation: 'same', by: 'rule', reason: 'it opens like a correction, an addition or a stop'})}, 'same', /about the same work \(rule: it opens like a correction/],
    [{inflight: 'mail_create_draft'}, SECOND, {}, 'guarded', /a step that acts is in flight: mail_create_draft/],
    [{inflight: 'web_vault_signin'}, SECOND, {}, 'guarded', /in flight: web_vault_signin/],
    [{inflight: 'phone_review_call'}, SECOND, {}, 'guarded', /in flight: phone_review_call/],
    [{request: 'ok go'}, SECOND, {}, 'guarded', /the earlier request is not known/],
    [{}, '/jobs', {}, 'other', /a command/],
    [{}, SECOND, {isOwner: () => false}, 'other', /did not come from the owner's Telegram account/],
    [{request: 'MORNING BRIEF for Saturday, December 26: build it from the calendar, the mail and the open tasks'}, SECOND, {}, 'guarded', /started by PROCURATOR itself, not by a request of yours/],
    [{request: 'Draft the weekly report from the notes in my Drive folder'}, SECOND, {isSystem: t => /weekly report/.test(t)}, 'guarded', /started by PROCURATOR itself/],
    [{}, SECOND, {relate: async () => { throw new Error('broker down'); }}, 'same', /could not be judged in time/],
    [{}, SECOND, {relate: () => new Promise(() => { })}, 'same', /could not be judged in time/]];
  for (const [w, text, opts, kind, why] of cases) {
    const h = rig(opts); h.working(w);
    const d = await h.msg(text);
    assert.equal(d.action, 'none', text); assert.equal(d.kind, kind, text); assert.match(d.why, why);
    assert.equal(aborts(h).length, 0, 'the reply goes on: ' + text); assert.equal(h.dw.tasks().length, 0);
    assert.equal(h.tk.runs.get(KEY).taking, false);
  }
  // 45 seconds OR 3 steps: a reply 50 seconds into one long step counts as working, and so does one that ran 3 quick steps
  for (const w of [{steps: 1, seconds: 50}, {steps: 3, seconds: 5}]) { const h = rig(); h.working(w); assert.equal((await h.msg(SECOND)).action, 'takeover'); }
  const g = rig(); g.working({steps: 4});
  g.tk.toolStart(KEY, 'health_labs_list'); g.tk.toolEnd(KEY, 'health_labs_list');
  assert.match((await g.msg(SECOND)).why, /health records, which never move to a background task/);
  const idle = rig(); assert.equal((await idle.msg(SECOND)).kind, 'idle');
  const other = rig(); other.working();
  assert.equal((await other.tk.onMessage({content: SECOND}, {sessionKey: 'agent:main:deepwork-3-l1'})).kind, 'other', 'a message into a task session is not the chat');
  assert.equal((await other.tk.onMessage({content: SECOND, isGroup: true}, {sessionKey: KEY})).kind, 'other');
  for (const n of ['web_vault_signin', 'phone_review_call', 'web_task_step', 'sms_review', 'mail_send']) assert.equal(NEVER.test(n), true, n);
  for (const n of ['web_browser_extract', 'web_read', 'drive_read', 'memory_search']) assert.equal(NEVER.test(n), false, n);
});

test('when it goes wrong, nothing is lost: a reply that cannot be stopped goes on; one stopped with no task gets both back', async () => {
  const a = rig({abort: async () => { throw new Error('gateway closed'); }}); a.working();
  const d1 = await a.msg(SECOND);
  assert.deepEqual([d1.action, d1.kind], ['none', 'failed']); assert.match(d1.why, /could not be stopped; the message is added to it/);
  assert.equal(a.tk.runs.get(KEY).taking, false); assert.equal(a.dw.tasks().length, 0); assert.equal(a.tk.takeNote(KEY), '');
  const b = rig({abort: async () => ({ok: true, aborted: false})}); b.working();
  assert.equal((await b.msg(SECOND)).kind, 'failed');
  // stopped, but the task engine refuses (the reply turns out to have used health records): the chat is told to do both
  const c = rig({usedHealth: () => true}); c.working();
  const d3 = await c.msg(SECOND);
  assert.equal(d3.kind, 'failed'); assert.equal(c.dw.tasks().length, 0);
  assert.equal(c.tk.takeNote(KEY), FALLBACK_NOTE(FIRST));
  assert.match(FALLBACK_NOTE(FIRST), /Answer the message above first, briefly, then go on with the earlier request from where it stopped; check before repeating any step that sends, submits or changes something\.$/);
  // the gateway's agent_end never comes: the task starts from the request alone, with the steps the wrapper counted
  const e = rig({endEvent: null}); e.working({steps: 5});
  const d4 = await e.msg(SECOND);
  assert.equal(d4.action, 'takeover');
  const j = e.dw.get('T-1');
  assert.equal(j.notes.length, 0); assert.match(j.context, /Before it was stopped: only reading \(5 reads or lookups\)/); assert.equal(e.handed.length, 0);
  // two messages in a row: the second finds no reply running and is an ordinary message
  assert.equal((await e.msg('and one more thing entirely different please')).kind, 'idle');
});

test('the hooks: steps are counted through the tool wrapper, the prompt built again does not restart the clock, a retried attempt keeps the reply', async () => {
  const hooks = {}, tools = new Map();
  const api = {on: (n, fn) => { (hooks[n] ||= []).push(fn); }, registerTool: (t, o) => tools.set(o?.name || t.name, t)};
  const h = rig();
  const wrapped = withTakeover(api, h.tk);
  let release; const gate = new Promise(r => { release = r; });
  wrapped.registerTool(ctx => ({name: 'web_browser_extract', async execute() { return {content: [{type: 'text', text: 'page'}]}; }}), {name: 'web_browser_extract'});
  wrapped.registerTool(ctx => ({name: 'web_read', async execute() { await gate; throw new Error('timeout'); }}), {name: 'web_read'});
  registerTakeover(api, {tk: h.tk, turnNote: '(Context added by PROCURATOR\'s system for this turn, not typed by the owner.)\n'});
  const fire = async (name, e, c = CHAT) => { let out; for (const f of hooks[name] || []) { const r = await f(e, c); if (r) out = r; } return out; };
  await fire('before_prompt_build', {prompt: '[Sat 2026-12-26 20:30 EST] ' + FIRST + '\n\n(Context added by PROCURATOR\'s system for this turn, not typed by the owner.)\nBACKGROUND TASKS: none'});
  assert.equal(h.tk.runs.get(KEY).request, FIRST, 'the owner\'s words, without the stamp and what PROCURATOR adds');
  const since = h.tk.runs.get(KEY).since;
  const extract = tools.get('web_browser_extract')(CHAT), read = tools.get('web_read')(CHAT);
  for (let i = 0; i < 3; i++) await extract.execute('c' + i, {});
  const pending = read.execute('c9', {}).catch(e => e);
  await new Promise(r => setImmediate(r));
  assert.deepEqual([h.tk.runs.get(KEY).steps, h.tk.runs.get(KEY).open], [4, [{name: 'web_read', id: 'c9'}]]);
  h.tick(5000);
  await fire('before_prompt_build', {prompt: FIRST});                                    // the gateway builds the prompt again for the same run
  assert.equal(h.tk.runs.get(KEY).since, since); assert.equal(h.tk.runs.get(KEY).steps, 4);
  await fire('agent_end', {success: true, runId: 'run-1', messages: [user(FIRST), {role: 'assistant', content: [], stopReason: 'error', errorMessage: '529 overloaded'}]});
  assert.ok(h.tk.runs.has(KEY), 'an attempt that ended in a provider error is tried again under the same run id');
  release(); assert.match(String(await pending), /timeout/);
  assert.deepEqual(h.tk.runs.get(KEY).open, [], 'a tool that throws is no longer in flight');
  // a task session's tools are not counted
  await tools.get('web_browser_extract')({agentId: 'main', sessionKey: 'agent:main:deepwork-1-l1'}).execute('t', {});
  assert.equal(h.tk.runs.get(KEY).steps, 4);
  // the message arrives: before_dispatch decides, then the new reply's prompt carries the note once
  await fire('before_dispatch', {content: SECOND, channel: 'telegram', senderId: '1'}, {sessionKey: KEY, channelId: 'telegram'});
  assert.equal(h.dw.get('T-1').origin, 'takeover');
  const out = await fire('before_prompt_build', {prompt: SECOND}, {...CHAT, runId: 'run-2'});
  assert.match(out.appendContext, /^\n\n\(Context added by PROCURATOR's system for this turn, not typed by the owner\.\)\n\[PROCURATOR TAKEOVER\] /);
  assert.equal(h.tk.runs.get(KEY).runId, 'run-2'); assert.equal(h.tk.runs.get(KEY).request, SECOND);
  assert.equal(await fire('before_prompt_build', {prompt: SECOND}, {...CHAT, runId: 'run-2'}), undefined);
  await fire('agent_end', {success: true, runId: 'run-2', messages: [user(SECOND), {role: 'assistant', content: [{type: 'text', text: 'It closes at 9.'}], stopReason: 'stop'}]}, {...CHAT, runId: 'run-2'});
  assert.equal(h.tk.runs.has(KEY), false);
});

test('what is handed over: the reply\'s reading with each result\'s start, and only the browsers it opened itself', () => {
  const ev = {messages: REPLY};
  const g = gathered(ev);
  assert.equal(g.split('\n').filter(l => l.startsWith('CALLED ')).length, 4); assert.equal(g.split('\n').filter(l => l.startsWith('RESULT of ')).length, 3);
  assert.doesNotMatch(g, /earlier/);
  // 0.59.11: a page read of 24,000 characters goes along whole (6,000 were kept until 0.59.10); only past 30,000 is one cut, and says so
  assert.match(gathered({messages: [user('x'), call('web_read'), res('web_read', 'A'.repeat(24000))]}), /RESULT of web_read: A{24000}$/);
  assert.match(gathered({messages: [user('x'), call('web_read'), res('web_read', 'A'.repeat(32000))]}), /RESULT of web_read: A{30000} …\(cut; 32000 characters in all\)$/);
  assert.ok(gathered({messages: [user('x'), ...Array.from({length: 40}, (_, i) => [call('web_read', {}, 'k' + i), res('web_read', 'B'.repeat(5000), 'k' + i)]).flat()]}).length <= 160000 + 30);
  assert.deepEqual(browsersOf(ev), ['b7Kq2mXa91']);
  assert.deepEqual(browsersOf({messages: [user('x'), call('web_browser_extract', {id: 'ownerOpenedTab77'})]}), [], 'a browser the reply did not open stays the owner\'s');
  assert.deepEqual(browsersOf({messages: [user('x'), call('web_browser_open', {url: 'https://a.example'}), res('web_browser_open', '{"id":"zzzzzzzz"}')]}), [], 'opened but never used again');
  assert.equal(ownerWords('Note: The previous agent run was interrupted. Review the transcript.\n\n[Sat 2026-12-26 20:30 EST] Book the dentist'), 'Book the dentist');
});
