// 0.59.23: every tool step that fails carries a reason, says to pass it on, and is kept for /errors.
import test from 'node:test';
import assert from 'node:assert/strict';
import {withReasons, ToolErrors, reasonOf, noReason, toolLines, kept, TELL} from './toolfail.mjs';
import {registerTurnFail, TurnErrors} from './turnfail.mjs';

function rig() {
  const tools = new Map(), errors = new ToolErrors(null, {now: () => Date.UTC(2026, 11, 29, 20, 36)});
  const base = {registerTool(tool, opts) { tools.set(typeof tool === 'function' ? opts.name : tool.name, tool); }, on() { }, other: 7};
  return {api: withReasons(base, {errors, log() { }}), tools, errors};
}
const fail = text => ({content: [{type: 'text', text}], isError: true});

test('a failure with the server\'s own words keeps them, adds the line for the assistant and is kept for the owner', async () => {
  const {api, tools, errors} = rig();
  api.registerTool({name: 'web_task_step', execute: async () => fail('The page is still loading or verifying access. Read a fresh snapshot with a bounded wait.\n{"controls":[1,2,3]}')});
  const out = await tools.get('web_task_step').execute('c1', {});
  assert.equal(out.isError, true);
  assert.ok(out.content[0].text.startsWith('The page is still loading or verifying access.')); assert.ok(out.content[0].text.includes('{"controls":[1,2,3]}'));
  assert.ok(out.content[0].text.endsWith(TELL));
  assert.deepEqual(errors.list().map(r => [r.tool, r.reason, r.given]), [['web_task_step', 'The page is still loading or verifying access. Read a fresh snapshot with a bounded wait.', true]]);
});

test('a failure that came back with no words is given a reason that says so', async () => {
  for (const text of ['', 'Error', 'unknown', '{}', 'failed.', '[object Object]']) {
    const {api, tools, errors} = rig();
    api.registerTool({name: 'web_look', execute: async () => fail(text)});
    const out = await tools.get('web_look').execute('c1', {});
    assert.ok(out.content[0].text.startsWith(noReason('web_look')), text); assert.equal(errors.list()[0].given, false);
  }
  assert.equal(reasonOf('x', fail('unknown browser task')).given, true);            // words that only begin like an empty answer are a reason
});

test('a tool that throws: the same reason goes on, and it is kept', async () => {
  const {api, tools, errors} = rig();
  api.registerTool({name: 'web_open', execute: async () => { throw new Error('Not opened: the PC is offline'); }});
  api.registerTool({name: 'web_close', execute: async () => { throw new Error(''); }});
  await assert.rejects(tools.get('web_open').execute('c1', {}), /Not opened: the PC is offline/);
  await assert.rejects(tools.get('web_close').execute('c2', {}), /web_close failed and gave no reason/);
  assert.deepEqual(errors.list().map(r => r.given), [true, false]);
});

test('a step that works is returned untouched; tools registered per conversation are covered; other parts of the api pass through', async () => {
  const {api, tools, errors} = rig();
  const ok = {content: [{type: 'text', text: '{"status":"completed"}'}]};
  api.registerTool({name: 'web_snapshot', execute: async () => ok});
  assert.equal(await tools.get('web_snapshot').execute('c1', {}), ok);
  api.registerTool(ctx => ({name: 'web_browser_review', execute: async () => fail('This browser action cannot be reviewed again.')}), {name: 'web_browser_review'});
  const out = await tools.get('web_browser_review')({agentId: 'main', sessionKey: 'agent:main:main:extra'}).execute('c1', {});
  assert.ok(out.content[0].text.endsWith(TELL)); assert.equal(errors.list()[0].where, 'agent:main:main');
  api.registerTool(ctx => null, {name: 'none'}); assert.equal(tools.get('none')({}), null);
  assert.equal(api.other, 7);
});

test('what is kept is one line of at most 240 characters, sixty failures, and /errors lists them above the replies', async () => {
  assert.equal(kept('first line\nsecond line'), 'first line'); assert.equal(kept('x'.repeat(400)).length, 240);
  const errors = new ToolErrors(null, {now: () => Date.UTC(2026, 11, 29, 20, 36)});
  for (let i = 0; i < 70; i++) errors.add({tool: 'web_task_step', reason: 'reason ' + i, given: true});
  assert.equal(errors.list().length, 60);
  assert.match(toolLines(errors), /^Tool steps that failed, newest first:\n• Dec 29, 3:36 PM · web task step · reason 69\n/);
  assert.equal(toolLines(new ToolErrors()), '');
  let command;
  registerTurnFail({on() { }, registerCommand(c) { command = c; }}, {errors: new TurnErrors(), toolErrors: errors});
  const text = (await command.handler({})).text;
  assert.ok(text.startsWith('Tool steps that failed, newest first:')); assert.ok(text.includes('No reply has failed'));
});
