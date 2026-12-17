// 0.57.10: /handover send (the pack as a file in this chat) and /handover brief (its handoff note as text). Broker side: test_05710_handover_send.py.
import test from 'node:test';
import assert from 'node:assert/strict';
import {parseCommand, registerHandover, handoffText, sentText} from './handover.mjs';

test('/handover send and brief arguments', () => {
  assert.deepEqual(parseCommand('send T-122'), {verb: 'send', id: 'T-122', format: 'md'});
  assert.deepEqual(parseCommand('send t122 zip'), {verb: 'send', id: 'T-122', format: 'zip'});
  assert.deepEqual(parseCommand('send T-122 markdown'), {verb: 'send', id: 'T-122', format: 'md'});
  assert.deepEqual(parseCommand('send matter:harlow-refund'), {verb: 'send', id: 'matter:harlow-refund', format: 'md'});
  assert.deepEqual(parseCommand('brief T-122'), {verb: 'brief', id: 'T-122'});
  assert.throws(() => parseCommand('send T-122 pdf'), /send ID \[zip\]/);
  assert.throws(() => parseCommand('send nothing'), /Name the pack/);
  assert.throws(() => parseCommand('nonsense words'), /\/handover send ID \[zip\] · \/handover brief ID/);
});

test('the handoff message and /handover export point to /handover send', async () => {
  assert.match(handoffText({id: 'T-122', counts: {findings: 17, trail: 19, sources: 32}, prompt: 'P', tasks: ['T-122']}), /As a file in this chat, to share into an app on your phone: \/handover send T-122/);
  const cmds = {};
  registerHandover({registerCommand: c => { cmds[c.name] = c; }}, {call: async () => ({id: 'T-122', counts: {}, prompt: 'P', tasks: ['T-122']}), ownerContext: () => {}, dw: null});
  const r = await cmds.handover.handler({args: 'export T-122'});
  assert.match(r.text, /Or as a file in this chat: \/handover send T-122/);
});

test('/handover send asks the broker for the file and says how to share it', async () => {
  const cmds = {}, calls = [];
  const call = async (action, args, owner) => {
    calls.push([action, args, owner]);
    if (action === 'handover_send') return {sent: args.id, file: args.id + '-handover-pack.' + (args.format === 'zip' ? 'zip' : 'md'), bytes: 74000, format: args.format, counts: {outside: 1}};
    if (action === 'handover_brief') return {id: args.id, text: 'T-122 · Harlow emails\n\nHandoff note:\nSettled: 12 questions.'};
    return {};
  };
  registerHandover({registerCommand: c => { cmds[c.name] = c; }}, {call, ownerContext: () => {}, dw: null});
  let r = await cmds.handover.handler({args: 'send T-122'});
  assert.deepEqual(calls.at(-1), ['handover_send', {id: 'T-122', format: 'md'}, true]);   // the owner socket
  assert.match(r.text, /^Sent T-122 as T-122-handover-pack\.md \(72 KB\), with 1 piece of outside work\./);
  assert.match(r.text, /tap the file, then Share, then ChatGPT or Claude/);
  assert.match(r.text, /\/handover send T-122 zip/);
  r = await cmds.handover.handler({args: 'send T-122 zip'});
  assert.equal(calls.at(-1)[1].format, 'zip');
  assert.match(r.text, /may not open a zip/);
  r = await cmds.handover.handler({args: 'brief T-122'});
  assert.deepEqual(calls.at(-1), ['handover_brief', {id: 'T-122'}, true]);
  assert.match(r.text, /^T-122 · Harlow emails/);
});

test('a refusal from the broker reaches the owner as it is', async () => {
  const cmds = {};
  const call = async () => { throw new Error('Telegram did not take the file (429). The dashboard has it: Handover, T-122, Download.'); };
  registerHandover({registerCommand: c => { cmds[c.name] = c; }}, {call, ownerContext: () => {}, dw: null});
  const r = await cmds.handover.handler({args: 'send T-122'});
  assert.match(r.text, /did not take the file.*Download/);
});

test('sentText with nothing brought back', () => {
  const t = sentText({sent: 'T-5', file: 'T-5-handover-pack.md', bytes: 300, format: 'md', counts: {outside: 0}});
  assert.match(t, /^Sent T-5 as T-5-handover-pack\.md \(1 KB\)\.\n/);
  assert.match(t, /sits in this Telegram chat/);
});
