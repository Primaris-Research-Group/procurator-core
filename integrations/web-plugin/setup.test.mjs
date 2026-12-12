// 0.57.4: the Install Manager in Telegram (setup.mjs) and the manual's live setup block (support.mjs). Read-only.
import test from 'node:test';
import assert from 'node:assert/strict';
import { registerSetup, liveSetupBlock, setupText } from './setup.mjs';
import { registerSupport, manual } from './support.mjs';

function rig({ fail = false } = {}) {
  const cmds = {}, tools = {}, calls = [];
  const api = { registerCommand: c => { cmds[c.name] = c; }, registerTool: t => { tools[t.name] = t; }, on: () => {} };
  const call = async (action, args, priv) => {
    calls.push({ action, args, priv });
    if (fail) throw new Error('broker down');
    if (args?.view === 'model') return { text: '- Server: done\n- A computer (Mac or PC): todo; next: Add a computer (dashboard /machines)' };
    return { text: action === 'setup_check' ? 'PROCURATOR setup … check: ok' : 'PROCURATOR setup: 5 of 5 required …' };
  };
  let owner = true;
  const ownerContext = () => { if (!owner) throw new Error('Owner only.'); };
  return { cmds, tools, calls, api, call, ownerContext, setOwner: v => { owner = v; } };
}

test('/setup reads the list through the owner socket and links the dashboard page', async () => {
  const r = rig();
  registerSetup(r.api, r.call, r.ownerContext, () => 'https://box.example/assistant/dashboard');
  const out = await r.cmds.setup.handler({ args: '' });
  assert.match(out.text, /5 of 5 required/);
  assert.match(out.text, /https:\/\/box\.example\/assistant\/dashboard\/setup/);
  assert.deepEqual(r.calls[0], { action: 'setup_guide', args: { view: 'text' }, priv: true });
  await r.cmds.setup.handler({ args: 'check' });
  assert.equal(r.calls[1].action, 'setup_check');
  assert.match((await r.cmds.setup.handler({ args: 'please' })).text, /Use \/setup/);
});

test('/setup is owner-only and says when the list cannot be read', async () => {
  const r = rig();
  registerSetup(r.api, r.call, r.ownerContext);
  r.setOwner(false);
  assert.match((await r.cmds.setup.handler({ args: '' })).text, /could not be read: Owner only/);
  const down = rig({ fail: true });
  registerSetup(down.api, down.call, down.ownerContext);
  assert.match((await down.cmds.setup.handler({ args: '' })).text, /could not be read/);
});

test('the setup topic carries the live list; other topics do not ask the broker', async () => {
  const r = rig();
  const inv = { tools: [], commands: [] };
  registerSupport(r.api, inv, r.ownerContext, r.call);
  const tool = r.tools.procurator_manual;
  const setup = JSON.parse((await tool.execute('1', { section: 'setup' })).content[0].text);
  assert.match(setup.text, /Setup is one ordered list/);
  assert.match(setup.text, /This server's setup now \(live/);
  assert.match(setup.text, /A computer \(Mac or PC\): todo; next: Add a computer/);
  const n = r.calls.length;
  await tool.execute('2', { section: 'routines' });
  assert.equal(r.calls.length, n);
  assert.equal(manual(inv, { section: 'setup' }).section, 'setup');
});

test('a broker failure leaves the topic and points to the dashboard', async () => {
  assert.match(await liveSetupBlock(async () => { throw new Error('x'); }), /could not be read just now/);
  assert.equal(setupText({ text: 'x' }, ''), 'x');
});
