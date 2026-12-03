import {test} from 'node:test';
import assert from 'node:assert/strict';
import {withToolScope, toolAllowed, WORKER_TOOLS} from './toolscope.mjs';
import {WORKER_TEXT} from './webextras.mjs';

function plugin() {
  const reg = [];
  const api = withToolScope({registerTool: (f, o) => reg.push([f, o]), registerCommand: () => 'cmd', other: 7});
  api.registerTool({name: 'phone_prepare_call', description: 'x'}, {optional: true});
  api.registerTool({name: 'web_browser_snapshot', description: 'x'}, {optional: true});
  api.registerTool(ctx => ctx.agentId === 'main' ? {name: 'web_task_step', description: 'x'} : undefined, {optional: true, name: 'web_task_step'});
  api.registerTool(ctx => ({name: 'web_browser_review', description: 'x'}), {optional: true, name: 'web_browser_review'});
  const tools = ctx => reg.map(([f]) => f(ctx)).filter(Boolean).map(t => t.name);
  return {api, reg, tools};
}

test('the browser-task worker gets the tools its instructions name; every other session gets all of them', () => {
  const p = plugin();
  assert.deepEqual(p.tools({agentId: 'main', sessionKey: 'agent:main:webtask-4ced7b33feb240af'}), ['web_browser_snapshot', 'web_task_step']);
  const all = ['phone_prepare_call', 'web_browser_snapshot', 'web_task_step', 'web_browser_review'];
  for (const sessionKey of ['agent:main:main', 'agent:main:telegram:1', 'agent:main:mission-abc', 'agent:main:deepwork-1-l1', 'agent:main:cron:x'])
    assert.deepEqual(p.tools({agentId: 'main', sessionKey}), all, sessionKey);
  assert.deepEqual(p.tools({agentId: 'phone', sessionKey: 'agent:phone:call-1'}), ['phone_prepare_call', 'web_browser_snapshot', 'web_browser_review'], 'a tool\'s own rule still applies');
});

test('it fails open: no session to look at, or no name, registers the tool as before', () => {
  const p = plugin();
  assert.equal(p.tools({agentId: 'main'}).length, 4); assert.equal(p.tools({}).length, 3);
  assert.equal(toolAllowed(undefined, 'x'), true); assert.equal(toolAllowed({sessionKey: 7}, 'x'), true); assert.equal(toolAllowed({sessionKey: 'agent:main:webtask-1'}, ''), true);
  const raw = [];
  const api = withToolScope({registerTool: (f, o) => raw.push([f, o])});
  const anonymous = ctx => ({name: 'late_name'});
  api.registerTool(anonymous, {optional: true});
  assert.equal(raw[0][0], anonymous, 'a factory with no name given is passed through untouched');
  assert.deepEqual(p.reg[0][1], {optional: true, name: 'phone_prepare_call'}, 'a plain tool is registered under its own name');
  assert.equal(p.api.other, 7); assert.equal(p.api.registerCommand(), 'cmd');
});

test('every tool the worker is told to use is one it has', () => {
  const named = [...new Set(WORKER_TEXT('t1', 'haiku').match(/\bweb_[a-z_]+\b/g))];
  assert.ok(named.length >= 5, named.join(','));
  for (const n of named) assert.ok(WORKER_TOOLS.has(n), n + ' is in the worker\'s instructions but not in its tools');
  for (const n of ['web_browser_review', 'web_browser_open', 'web_browser_close', 'web_task_complete', 'web_send_signin_link', 'web_upload_stage', 'outlook_mail', 'mail_manage', 'phone_prepare_call'])
    assert.ok(!WORKER_TOOLS.has(n), n);
});
