// 0.57.0: Routines in Telegram (routines.mjs): look and tighten. Nothing here can let more run without a card.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerRoutines, listText, oneText } from './routines.mjs';

const DASH = 'https://assistant.example.com/assistant/dashboard/routines';
const ROUTINE = { id: 'r'.repeat(16), name: 'quiz-submit-your-answer', status: 'active', expired: false, paused_reason: '', version: 2, level: 2,
  what: 'press "submit your answer" on quiz.example.com (pages like /app/question-bank/quizzes/{n}/questions/{n})', presses_per_run: 40, runs_per_day: 5,
  runs_today: 1, machines: 'all', expires: 1_800_000_000, hints: ['select an answer', 'press "submit your answer"', 'press "next question"'] };
const STATE = () => ({ dashboard: DASH, settings: { enabled: true, sites: [{ domain: 'quiz.example.com', paths: ['/app/question-bank/'] }] }, routines: [structuredClone(ROUTINE)],
  offers: [{ id: 'a'.repeat(16), what: 'press "next question" on quiz.example.com', count: 4 }],
  runs: [{ id: 'b'.repeat(16), name: ROUTINE.name, started: 1_796_800_000, presses: 14, status: 'ended', end_reason: 'no press for 10 minutes' }] });

function rig(state = STATE()) {
  const cmds = {}, calls = [];
  const api = { registerCommand: c => { cmds[c.name] = c; }, registerTool: () => { throw new Error('Routines registers no tool'); } };
  const call = async (action, args, priv) => {
    calls.push({ action, args, priv });
    if (action === 'routines_state') return state;
    if (action === 'routines_change') return { applied: true };
    throw new Error('unexpected ' + action);
  };
  let owner = true;
  registerRoutines(api, call, () => { if (!owner) throw new Error('Owner only.'); });
  const run = async (name, args) => (await cmds[name].handler({ args })).text;
  return { cmds, calls, run, changes: () => calls.filter(c => c.action === 'routines_change').map(c => c.args), deny: () => { owner = false; } };
}

test('two owner commands, no tool, Telegram only', () => {
  const r = rig();
  assert.deepEqual(Object.keys(r.cmds).sort(), ['routine', 'routines']);
  for (const c of Object.values(r.cmds)) { assert.equal(c.requireAuth, true); assert.deepEqual(c.channels, ['telegram']); assert.equal(c.acceptsArgs, true); }
  const index = readFileSync(new URL('./index.mjs', import.meta.url), 'utf8');
  assert.match(index, /registerRoutines\(api,broker,ownerContext\)/);
});

test('/routines lists the switch, the websites, each routine, offers and where changes are made', async () => {
  const r = rig();
  const t = await r.run('routines', '');
  for (const part of ['Routines: ON', 'quiz.example.com', '• quiz-submit-your-answer — active', 'no card · up to 40 presses a run · 1 of 5 runs today',
    'Offers waiting:', DASH + '/offer/' + 'a'.repeat(16), '/routine offer ' + 'a'.repeat(16) + ' no', '/routine NAME pause', '/routines off', 'needs your passkey'])
    assert.ok(t.includes(part), part + '\n' + t);
  assert.ok(t.length < 3500);
  const off = listText({ ...STATE(), settings: { enabled: false, sites: [] }, routines: [], offers: [] });
  assert.match(off, /Routines: OFF \(every step that needs a card gets one/);
  assert.match(off, /none yet/);
  assert.match(off, /No routine yet/);
  const s = STATE(); s.routines[0].status = 'paused'; s.routines[0].paused_reason = 'you declined a card'; s.routines[0].level = 1;
  assert.match(listText(s), /— paused \(you declined a card\)[\s\S]*one card starts each run/);
  s.routines[0].status = 'active'; s.routines[0].expired = true;
  assert.match(listText(s), /— expired/);
});

test('/routine NAME shows one routine with its route and last runs', async () => {
  const r = rig();
  const t = await r.run('routine', 'Quiz-Submit-Your-Answer');
  for (const part of ['quiz-submit-your-answer — active · version 2', 'No card · up to 40 presses a run · 5 runs a day · machines: all', 'Route it learned: select an answer → press "submit your answer"',
    '14 presses without a card · no press for 10 minutes', DASH + '/run/' + 'b'.repeat(16), '/routine quiz-submit-your-answer pause'])
    assert.ok(t.includes(part), part + '\n' + t);
  assert.match(await r.run('routine', 'nope'), /No routine is called "nope"/);
  assert.match(oneText({ ...ROUTINE, hints: [], machines: ['pc'] }, { ...STATE(), runs: [] }), /machines: pc[\s\S]*No run yet\./);
});

test('tightening works from Telegram, always without the passkey flag', async () => {
  const r = rig();
  assert.match(await r.run('routines', 'off'), /Routines is off\. Every step that needs a card gets one/);
  assert.match(await r.run('routine', 'quiz-submit-your-answer pause'), /is paused\. Its step gets a card again/);
  assert.match(await r.run('routine', 'quiz-submit-your-answer off'), /is paused/);
  assert.match(await r.run('routine', 'quiz-submit-your-answer delete'), /is deleted/);
  assert.match(await r.run('routine', 'offer ' + 'a'.repeat(16) + ' no'), /Declined\. That step keeps its cards/);
  assert.deepEqual(r.changes().map(a => a.change), [{ kind: 'settings', set: { enabled: false } }, { kind: 'pause', id: ROUTINE.id }, { kind: 'pause', id: ROUTINE.id },
    { kind: 'delete', id: ROUTINE.id }, { kind: 'offer_decline', offer: 'a'.repeat(16) }]);
  for (const a of r.changes()) { assert.equal(a.passkey, false); assert.equal(a.by, 'owner (Telegram)'); }
  assert.ok(r.calls.every(c => c.priv === true));
});

test('anything that loosens is answered with the dashboard link and changes nothing', async () => {
  const r = rig({ ...STATE(), settings: { enabled: false, sites: [] } });
  assert.match(await r.run('routines', 'on'), new RegExp('needs your passkey: ' + DASH.replace(/[.]/g, '\\.')));
  assert.match(await r.run('routine', 'quiz-submit-your-answer resume'), /needs your passkey/);
  assert.match(await r.run('routine', 'quiz-submit-your-answer on'), /needs your passkey/);
  assert.match(await r.run('routine', 'offer ' + 'a'.repeat(16) + ' yes'), /saved on the dashboard, with your passkey/);
  assert.match(await r.run('routine', 'offer'), /saved on the dashboard/);
  assert.equal(r.changes().length, 0);
  const src = readFileSync(new URL('./routines.mjs', import.meta.url), 'utf8');
  assert.doesNotMatch(src, /passkey:\s*true/);
  assert.doesNotMatch(src, /kind:\s*'(grant|resume|site_add|routine)'/);
  assert.equal(src.match(/routines_change/g).length, 1, 'one place sends a change');
});

test('odd input gets the usage line; a refusal from the broker is shown; a stranger is refused', async () => {
  const r = rig();
  for (const [cmd, args] of [['routines', 'everything'], ['routine', ''], ['routine', '../x pause'], ['routine', 'quiz-submit-your-answer pause now'], ['routine', 'quiz-submit-your-answer level 2']])
    assert.match(await r.run(cmd, args), /^Use \/routines \(list\)/, cmd + ' ' + args);
  assert.equal(r.changes().length, 0);
  const cmds = {};
  registerRoutines({ registerCommand: c => { cmds[c.name] = c; } }, async () => { throw new Error('This lets more run without a card, so it needs your passkey'); }, () => {});
  assert.match((await cmds.routines.handler({ args: 'off' })).text, /needs your passkey/);
  r.deny();
  assert.equal(await r.run('routines', ''), 'Owner only.');
  assert.equal(await r.run('routine', 'quiz-submit-your-answer pause'), 'Owner only.');
});
