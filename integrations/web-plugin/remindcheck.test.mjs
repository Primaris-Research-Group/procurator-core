// 0.56.1 r10c (F3, Dec 5): a reminder a reply only claimed (remindcheck.mjs), and /remind.
import test from 'node:test';
import assert from 'node:assert/strict';
import { registerRemindCheck, claimSentence, claimTime, parseRemind, turnFacts, fallbackText, WAKE_PREFIX } from './remindcheck.mjs';

const CHAT = 'agent:main:telegram:direct:1';
const NOW = Date.parse('2026-12-05T22:30:00Z');      // 5:30 PM Eastern
const DEC5 = 'Saved the Verizon details to memory. I’ll remind you here at 7:00 PM Eastern today, and I’ve set a Google Calendar notification too.';
const turn = (owner, reply, tools = []) => ({ success: true, messages: [
  { role: 'user', content: [{ type: 'text', text: 'earlier' }] }, { role: 'assistant', content: [{ type: 'text', text: 'earlier reply' }] },
  { role: 'user', content: [{ type: 'text', text: owner }] },
  ...tools.map(t => ({ role: 'assistant', content: [{ type: 'toolCall', name: t.name, arguments: t.args || {} }] })),
  ...tools.map(() => ({ role: 'user', content: [{ type: 'tool_result', content: '{}' }] })),
  { role: 'assistant', content: [{ type: 'text', text: reply }] }] });

function rig({ pending = [], wakeStatus = 'accepted' } = {}) {
  const hooks = {}, commands = {}, wakes = [], notes = [], timers = [], added = [];
  let t = NOW;
  const reminders = { list: () => pending, add: a => { added.push(a); const r = { id: 7, text: a.text, at: 0, at_local: 'Dec 5, 2026, 7:00 PM' }; return { added: true, reminder: r }; },
    cancel: id => ({ cancelled: { id, at_local: 'Dec 5, 2026, 7:00 PM' } }) };
  globalThis[Symbol.for('procurator.remindcheck')] = undefined;
  const api = { on: (name, fn) => { hooks[name] = fn; }, registerCommand: c => { commands[c.name] = c; } };
  const r = registerRemindCheck(api, { reminders, brief: { remember: () => { } }, wake: async (text, key) => { wakes.push(text); return wakeStatus; },
    notify: async text => { notes.push(text); }, now: () => t, setTimer: (f, ms) => { timers.push({ f, ms }); return null; } });
  return { hooks, commands, wakes, notes, timers, added, r, advance: ms => { t += ms; } };
}
const settle = () => new Promise(r => setTimeout(r, 5));

test('claims are found; offers, questions and negations are not', () => {
  assert.match(claimSentence(DEC5), /^I’ll remind you here at 7:00 PM/);
  for (const s of ['I have set a reminder for 7 PM.', 'Reminder #4 is set for 7:00 PM.', 'Your reminder has been created.', 'I’ll text you tomorrow at 9 with the results.', 'Te lo recordaré a las 7.'])
    assert.ok(claimSentence(s), s);
  for (const s of ['Want me to remind you at 7?', 'I can remind you later if you like.', 'I did not schedule a reminder in this turn.', 'I couldn’t set a reminder.',
    'I will message you when the task finishes.', 'Let me know if you want a reminder.', 'No te lo recordaré.', 'The reminder text is below.'])
    assert.equal(claimSentence(s), '', s);
  assert.deepEqual(claimTime('I’ll remind you here at 7:00 PM Eastern today'), { hm: '19:00', tomorrow: false });
  assert.deepEqual(claimTime('I will remind you tomorrow at 9am'), { hm: '09:00', tomorrow: true });
  assert.match(fallbackText('I’ll remind you here at 7:00 PM Eastern today'), /for 7pm, but none was.*\/remind 7pm followed by what it is about/);
});

test('the turn\'s tool calls count, including one made through tool search\'s dispatcher', () => {
  assert.equal(turnFacts(turn('remind me at 7', DEC5)).called, false);
  assert.equal(turnFacts(turn('remind me at 7', DEC5, [{ name: 'assistant_reminder', args: { action: 'add' } }])).called, true);
  assert.equal(turnFacts(turn('remind me at 7', DEC5, [{ name: 'tool_call', args: { name: 'calendar_add_reminder' } }])).called, true);
  assert.equal(turnFacts(turn('remind me at 7', DEC5)).owner, 'remind me at 7');
});

test('Dec 5: a claimed reminder with no call wakes the assistant once to set it; the owner hears only if it still is not set', async () => {
  const r = rig();
  r.hooks.agent_end(turn('set a reminder for me to follow up on this later today at 7 PM', DEC5), { agentId: 'main', sessionKey: CHAT });
  await settle();
  assert.equal(r.wakes.length, 1);
  assert.ok(r.wakes[0].startsWith(WAKE_PREFIX));
  assert.match(r.wakes[0], /no assistant_reminder or calendar_add_reminder call/);
  assert.equal(r.timers.length, 1);
  assert.equal(r.notes.length, 0);
  // The woken turn sets it: settled, and the fallback says nothing.
  r.hooks.agent_end(turn(r.wakes[0], 'Reminder #7 is set for 7:00 PM.', [{ name: 'assistant_reminder', args: { action: 'add' } }]), { agentId: 'main', sessionKey: CHAT });
  await r.timers[0].f(); await settle();
  assert.equal(r.notes.length, 0);
});

test('when nothing sets it, the owner gets one plain line with the /remind command', async () => {
  const r = rig();
  r.hooks.agent_end(turn('remind me at 7pm', DEC5), { agentId: 'main', sessionKey: CHAT });
  await settle();
  r.advance(180_000); await r.timers[0].f(); await settle();
  assert.equal(r.notes.length, 1);
  assert.match(r.notes[0], /^Heads-up: an earlier reply said a reminder was set for 7pm, but none was/);
});

test('the wake\'s own reply claiming it again is not woken twice: the owner is told', async () => {
  const r = rig();
  r.hooks.agent_end(turn('[Sat 2026-12-05 17:31 EST] ' + WAKE_PREFIX + ', not a message the owner typed): ...', 'I’ll remind you at 7:00 PM.'), { agentId: 'main', sessionKey: CHAT });
  await settle();
  assert.equal(r.wakes.length, 0);
  assert.equal(r.notes.length, 1);
});

test('two claims within ten minutes: one wake, then the owner is told', async () => {
  const r = rig();
  r.hooks.agent_end(turn('remind me at 7pm', DEC5), { agentId: 'main', sessionKey: CHAT });
  await settle();
  r.advance(60_000);
  r.hooks.agent_end(turn('and at 8pm too', 'I’ll remind you at 8:00 PM as well.'), { agentId: 'main', sessionKey: CHAT });
  await settle();
  assert.equal(r.wakes.length, 1);
  assert.equal(r.notes.length, 1);
  assert.match(r.notes[0], /for 8pm/);
});

test('a refused wake tells the owner at once', async () => {
  const r = rig({ wakeStatus: 'no_chat_yet' });
  r.hooks.agent_end(turn('remind me at 7pm', DEC5), { agentId: 'main', sessionKey: CHAT });
  await settle();
  assert.equal(r.notes.length, 1);
});

test('nothing happens when the reminder exists, the turn called the tool, or it is not the owner\'s chat', async () => {
  const pending = [{ id: 3, at: Date.parse('2026-12-06T00:00:00Z'), created: new Date(NOW - 3 * 3600000).toISOString(), text: 'Verizon' }];   // 7:00 PM Eastern
  const r = rig({ pending });
  r.hooks.agent_end(turn('will you remind me?', 'Yes. I’ll remind you at 7:00 PM.'), { agentId: 'main', sessionKey: CHAT });
  r.hooks.agent_end(turn('remind me', DEC5, [{ name: 'assistant_reminder' }]), { agentId: 'main', sessionKey: CHAT });
  r.hooks.agent_end(turn('x', DEC5), { agentId: 'main', sessionKey: 'agent:main:deepwork-T-62-1' });
  r.hooks.agent_end(turn('x', DEC5), { agentId: 'phone', sessionKey: 'agent:phone:main' });
  r.hooks.agent_end(turn('what did you do today?', 'I searched your email and drafted a reply.'), { agentId: 'main', sessionKey: CHAT });
  await settle();
  assert.equal(r.wakes.length, 0); assert.equal(r.notes.length, 0);
});

test('/remind parses times, rolls a passed time to tomorrow, and lists and cancels', async () => {
  assert.deepEqual(parseRemind('7pm Follow up on Verizon', NOW), { action: 'add', at: '2026-12-05 19:00', text: 'Follow up on Verizon', rolled: false });
  assert.deepEqual(parseRemind('tomorrow 9:30am call the vet', NOW), { action: 'add', at: '2026-12-06 09:30', text: 'call the vet', rolled: false });
  assert.deepEqual(parseRemind('2026-12-08 14:00 pay the bill', NOW), { action: 'add', at: '2026-12-08 14:00', text: 'pay the bill', rolled: false });
  assert.deepEqual(parseRemind('7am stretch', NOW), { action: 'add', at: '2026-12-06 07:00', text: 'stretch', rolled: true });
  assert.deepEqual(parseRemind('in 30m stretch', NOW), { action: 'add', at: '2026-12-05T23:00:00Z', text: 'stretch' });
  assert.deepEqual(parseRemind('', NOW), { action: 'list' });
  assert.deepEqual(parseRemind('cancel #3', NOW), { action: 'cancel', id: 3 });
  for (const bad of ['7 follow up', '13pm x', '25:00 x', 'soon do it']) assert.throws(() => parseRemind(bad, NOW), bad);
  const r = rig();
  const out = await r.commands.remind.handler({ args: '7pm Follow up on Verizon' });
  assert.equal(out.text, 'Reminder #7 set for Dec 5, 2026, 7:00 PM: "Follow up on Verizon". I\'ll message you here then.');
  assert.deepEqual(r.added, [{ text: 'Follow up on Verizon', at: '2026-12-05 19:00' }]);
  assert.match((await r.commands.remind.handler({ args: 'list' })).text, /^No reminders are set/);
  assert.match((await r.commands.remind.handler({ args: 'cancel 7' })).text, /^Cancelled reminder #7/);
  assert.match((await r.commands.remind.handler({ args: 'whenever' })).text, /^Use \/remind 7pm TEXT/);
});
