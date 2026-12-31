import {test} from 'node:test';
import assert from 'node:assert/strict';
import {wants} from './promptscope.mjs';
import {scoped, scopeFor, WORKER_TOOLS, SCOPE_KEY} from './connector-gate.mjs';
import {WORKER_TOOLS as SCOPE_TOOLS} from './toolscope.mjs';

const ctx = k => ({agentId: 'main', sessionKey: k});
test('0.51.7: the chat and task packets get every standing block; the browser-task worker only profile and identity', () => {
  for (const b of ['workflow', 'capabilities', 'project-sources', 'preferences', 'profile', 'identity']) {
    assert.equal(wants(ctx('agent:main:main'), b), true, 'chat ' + b);
    assert.equal(wants(ctx('agent:main:telegram:direct:5'), b), true, 'chat ' + b);
    assert.equal(wants(ctx('agent:main:mission-bg'), b), true, 'packet ' + b);
    assert.equal(wants(ctx('agent:main:subagent:x'), b), true, 'other ' + b);
    assert.equal(wants(ctx('agent:main:webtask-abc'), b), b === 'profile' || b === 'identity', 'worker ' + b);
  }
  assert.equal(wants({agentId: 'phone', sessionKey: 'agent:phone:x'}, 'workflow'), false);
  assert.equal(wants(null, 'workflow'), false);
});

test('0.51.7: background task sessions get no capability card, and the project-sources rules only with project_sources', () => {
  const registry = {[SCOPE_KEY]: k => k.endsWith('-research') ? {tools: new Set(['project_sources', 'web_read']), agent: 'deep-research'} : {tools: new Set(['web_read']), agent: 'general'}};
  assert.equal(wants(ctx('agent:main:deepwork-T7-research'), 'capabilities', registry), false);
  assert.equal(wants(ctx('agent:main:deepwork-T7-research'), 'project-sources', registry), true);
  assert.equal(wants(ctx('agent:main:deepwork-T8'), 'project-sources', registry), false);
  assert.equal(wants(ctx('agent:main:deepwork-T8'), 'workflow', registry), true);
  assert.equal(wants(ctx('agent:main:deepwork-T8'), 'preferences', registry), true);
  assert.equal(wants(ctx('agent:main:deepwork-T8'), 'project-sources', {}), false, 'no lookup: fail closed');
});

test('0.51.7: every plugin hides all but the worker tools from the browser-task worker, and refuses a stray call', async () => {
  assert.equal(SCOPE_TOOLS, WORKER_TOOLS, 'one list');
  assert.equal(WORKER_TOOLS.size, 13);   // 0.60.0: web_see
  const sc = scopeFor('agent:main:webtask-abc');
  assert.equal(sc.agent, 'browser-task worker');
  assert.equal(scopeFor('agent:main:main'), null, 'the chat is not narrowed here');
  const wrap = t => t;
  const mailTool = {name: 'mail_icloud_search', execute: async () => ({content: [{type: 'text', text: 'mail'}]})};
  assert.equal(scoped(mailTool, {name: 'mail_icloud_search'}, {sessionKey: 'agent:main:webtask-abc'}, wrap), undefined);
  const snap = {name: 'web_browser_snapshot', execute: async () => ({content: [{type: 'text', text: 'page'}]})};
  const got = scoped(snap, {name: 'web_browser_snapshot'}, {sessionKey: 'agent:main:webtask-abc'}, wrap);
  assert.equal(got.name, 'web_browser_snapshot');
  assert.equal((await got.execute()).content[0].text, 'page');
  // 0.52.2: in the chat it is there as before, now marked direct (connector-gate.mjs DIRECT_TOOLS); an unlisted tool is returned untouched.
  const inChat = scoped(mailTool, {name: 'mail_icloud_search'}, {sessionKey: 'agent:main:main'}, wrap);
  assert.deepEqual({...inChat, execute: undefined}, {name: 'mail_icloud_search', execute: undefined, catalogMode: 'direct-only'}); assert.equal(inChat.execute, mailTool.execute);
  const other = {name: 'mail_manage', execute: async () => ({content: []})};
  assert.equal(scoped(other, {name: 'mail_manage'}, {sessionKey: 'agent:main:main'}, wrap), other);
  assert.equal(got.catalogMode, 'direct-only', 'the worker calls its twelve by name');
});
