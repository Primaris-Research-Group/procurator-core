import test from 'node:test';
import assert from 'node:assert/strict';
import {TurnBlocks, registerTurnBlocks, turnBlocks, tagStart, TAG_END, messageText, buildId} from './turnblocks.mjs';

const NOTE = "(Context added by PROCURATOR's system for this turn, not typed by the owner.)\n";
const chat = {agentId: 'main', sessionKey: 'agent:main:main', sessionId: 's1'};
// A conversation as a gateway that keeps added context shows it to hooks: each earlier message with what was appended to it.
function convo() {
  const messages = [];
  let n = 0;
  return {messages,
    run(blocks, name, text, ctx = chat, opts) {
      const event = {prompt: 'message ' + (++n), currentUserMessageId: 'u' + n, messages: [...messages]};
      const out = blocks.once(ctx, event, name, text, opts);
      messages.push({role: 'user', content: event.prompt + (out ? '\n\n' + out : '')}, {role: 'assistant', content: [{type: 'text', text: 'reply ' + n}]});
      return out;
    }};
}

test('a block is sent once, again when it changes, and never withheld from a conversation that lost it', () => {
  const b = new TurnBlocks(), c = convo();
  const first = c.run(b, 'memory', NOTE + 'MEMORY one');
  assert.ok(first.startsWith(NOTE + 'MEMORY one\n(block memory ')); assert.ok(first.endsWith(TAG_END));
  assert.equal(c.run(b, 'memory', NOTE + 'MEMORY one'), '', 'unchanged and still in the conversation: nothing added');
  assert.equal(c.run(b, 'memory', NOTE + 'MEMORY one'), '');
  assert.equal(b.shown, true, 'the tag was seen in the conversation, so the conversation can be trusted to show a loss');
  const second = c.run(b, 'memory', NOTE + 'MEMORY two');
  assert.match(second, /MEMORY two/); assert.notEqual(tagStart('memory', NOTE + 'MEMORY one'), tagStart('memory', NOTE + 'MEMORY two'));
  assert.equal(c.run(b, 'memory', NOTE + 'MEMORY two'), '');
  // a compaction replaced the early messages with a summary: the copy is gone, so it is sent again, without any hook
  c.messages.splice(0, c.messages.length, {role: 'user', content: 'Summary of the conversation so far: the lease question.'});
  assert.match(c.run(b, 'memory', NOTE + 'MEMORY two'), /MEMORY two/, 'post-compaction loss seen in the conversation itself');
  assert.equal(c.run(b, 'memory', NOTE + 'MEMORY two'), '');
  assert.deepEqual(b.status(), {sessions: 1, shown: true, sent: 3, kept: 4});
});

test('blocks are independent, and each conversation has its own', () => {
  const b = new TurnBlocks(), c = convo(), other = convo();
  assert.match(c.run(b, 'live-status', NOTE + 'LIVE STATUS: a'), /LIVE STATUS/);
  assert.match(c.run(b, 'missions', NOTE + 'MISSIONS x'), /MISSIONS/);
  assert.equal(c.run(b, 'live-status', NOTE + 'LIVE STATUS: a'), '');
  assert.match(other.run(b, 'live-status', NOTE + 'LIVE STATUS: a', {...chat, sessionKey: 'agent:main:telegram:direct:1'}), /LIVE STATUS/, 'another conversation has not seen it');
  assert.match(c.run(b, 'missions', NOTE + 'MISSIONS y'), /MISSIONS y/);
});

test('what counts as a change is the caller\'s: the time a status was checked is not one', () => {
  const b = new TurnBlocks(), c = convo();
  const stable = t => t.replace(/\(checked [^)]*\)/, '');
  assert.match(c.run(b, 'live-status', NOTE + 'LIVE STATUS (checked 12:00 UTC):\n• Gmail: ready', chat, {stable}), /checked 12:00/);
  assert.equal(c.run(b, 'live-status', NOTE + 'LIVE STATUS (checked 12:05 UTC):\n• Gmail: ready', chat, {stable}), '');
  assert.match(c.run(b, 'live-status', NOTE + 'LIVE STATUS (checked 12:10 UTC):\n• Gmail: NOT yet', chat, {stable}), /checked 12:10 UTC\):\n• Gmail: NOT yet/, 'a changed line is sent with its own time');
});

test('the same prompt built twice gets the same answer; a rebuilt prompt never loses a block', () => {
  const b = new TurnBlocks();
  const event = {prompt: 'hello', currentUserMessageId: 'u1', messages: []};
  const one = b.once(chat, event, 'memory', NOTE + 'MEMORY one');
  assert.equal(b.once(chat, event, 'memory', NOTE + 'MEMORY one'), one, 'the first build may never have been sent');
  const next = {prompt: 'next', currentUserMessageId: 'u2', messages: []};
  assert.equal(b.once(chat, next, 'memory', NOTE + 'MEMORY one'), ''); assert.equal(b.once(chat, next, 'memory', NOTE + 'MEMORY one'), '');
  // identified by the run when the request has no identity of its own
  const run = {...chat, sessionKey: 'agent:main:run-id'};
  const a = b.once({...run, runId: 'r1'}, {prompt: 'x', messages: []}, 'memory', NOTE + 'M');
  assert.equal(b.once({...run, runId: 'r1'}, {prompt: 'x', messages: []}, 'memory', NOTE + 'M'), a);
  assert.equal(b.once({...run, runId: 'r2'}, {prompt: 'x', messages: []}, 'memory', NOTE + 'M'), '');
  assert.deepEqual(buildId({currentUserMessageId: 'u9', prompt: 'p'}, {runId: 'r'}), {exact: true, id: 'u9'});
  assert.equal(buildId({prompt: 'p'}, {}).exact, false); assert.match(buildId({prompt: 'p'}, {}).id, /^p:[0-9a-f]{16}$/); assert.equal(buildId({}, {}).id, '');
});

test('a gateway that does not show hooks the added context: memory decides, with the hooks and the safeguards', () => {
  let t = 1000000;
  const b = new TurnBlocks({now: () => t, maxAgeMs: 3600000, maxBuilds: 3});
  let n = 0;
  const run = (text = NOTE + 'MEMORY one', ctx = chat) => b.once(ctx, {prompt: 'm' + (++n), currentUserMessageId: 'u' + n, messages: [{role: 'user', content: 'what the owner typed, nothing added'}]}, 'memory', text);
  assert.match(run(), /MEMORY one/);
  assert.equal(run(), '', 'not shown, but never seen shown either: the conversation is not evidence of a loss');
  assert.equal(b.shown, false);
  b.compacted(chat.sessionKey);
  assert.match(run(), /MEMORY one/, 'the gateway said the conversation was shortened');
  assert.equal(run(), ''); assert.equal(run(), ''); assert.equal(run(), '');
  assert.match(run(), /MEMORY one/, 'after three runs without it: sent again');
  assert.equal(run(), '');
  t += 3600001;
  assert.match(run(), /MEMORY one/, 'older than the limit: sent again');
  // a new conversation under the same key (/new, the nightly reset)
  assert.match(run(NOTE + 'MEMORY one', {...chat, sessionId: 's2'}), /MEMORY one/);
  assert.equal(run(NOTE + 'MEMORY one', {...chat, sessionId: 's2'}), '');
  b.forget(chat.sessionKey);
  assert.match(run(NOTE + 'MEMORY one', {...chat, sessionId: 's2'}), /MEMORY one/, 'a reset: nothing is remembered');
});

test('after a gateway restart a conversation that still shows the block is not sent it again', () => {
  const before = new TurnBlocks(), c = convo();
  c.run(before, 'memory', NOTE + 'MEMORY one');
  const after = new TurnBlocks();                      // the process restarted: nothing remembered
  assert.equal(c.run(after, 'memory', NOTE + 'MEMORY one'), '');
  assert.match(c.run(after, 'memory', NOTE + 'MEMORY changed'), /MEMORY changed/);
});

test('it fails towards sending: no conversation key, no text, odd messages', () => {
  const b = new TurnBlocks();
  assert.equal(b.once(chat, {}, 'memory', ''), '');
  assert.match(b.once({agentId: 'main'}, {}, 'memory', NOTE + 'M'), /^\(Context added[\s\S]*\(block memory /); assert.match(b.once({agentId: 'main'}, {}, 'memory', NOTE + 'M'), /block memory/, 'no key: every time, as before 0.52.2');
  assert.match(b.once(undefined, undefined, 'memory', NOTE + 'M'), /block memory/);
  assert.equal(messageText({content: [{type: 'text', text: 'a'}, {type: 'tool_use'}, 'b', null]}), 'a\n\nb\n'); assert.equal(messageText(null), ''); assert.equal(messageText('s'), 's'); assert.equal(messageText({text: 't'}), 't');
  const odd = {prompt: 'p', currentUserMessageId: 'o1', messages: [null, 7, {role: 'user'}, {content: {x: 1}}]};
  assert.match(b.once({...chat, sessionKey: 'k-odd'}, odd, 'memory', NOTE + 'M'), /block memory/);
  // many conversations: the oldest is forgotten, which only means a block is sent again
  const small = new TurnBlocks({maxSessions: 2});
  for (const k of ['a', 'b', 'c']) small.once({sessionKey: k}, {prompt: k, currentUserMessageId: k, messages: []}, 'memory', NOTE + 'M');
  assert.equal(small.sessions.size, 2); assert.equal(small.sessions.has('a'), false);
});

test('the gateway\'s hooks: a compaction marks the conversation, a reset forgets it; an unknown hook name takes nothing down', () => {
  const hooks = {};
  const api = {on: (name, fn) => { if (name === 'session_end') throw new Error('unknown hook'); hooks[name] = fn; }};
  const b = registerTurnBlocks(api, new TurnBlocks());
  assert.deepEqual(Object.keys(hooks).sort(), ['after_compaction', 'before_reset']);
  const ev = n => ({prompt: 'p' + n, currentUserMessageId: 'h' + n, messages: []});
  b.once(chat, ev(1), 'memory', NOTE + 'M'); assert.equal(b.once(chat, ev(2), 'memory', NOTE + 'M'), '');
  assert.equal(b.epochOf(chat.sessionKey), 0);
  hooks.after_compaction({messageCount: 4, compactedCount: 40}, {sessionKey: chat.sessionKey});
  assert.equal(b.epochOf(chat.sessionKey), 1);
  assert.match(b.once(chat, ev(3), 'memory', NOTE + 'M'), /block memory/); assert.equal(b.once(chat, ev(4), 'memory', NOTE + 'M'), '');
  hooks.before_reset({}, {sessionKey: chat.sessionKey});
  assert.match(b.once(chat, ev(5), 'memory', NOTE + 'M'), /block memory/);
  hooks.after_compaction({}, {}); hooks.after_compaction({}, {sessionKey: 'never seen'});   // nothing to do, nothing thrown
  assert.equal(turnBlocks(), turnBlocks(), 'one per process');
});
