// The iCloud connector as the gateway loads it: this plugin's own index.mjs, registered with its real gate, scope and language wrappers,
// against a stand-in broker on two real sockets. Only the plugin SDK is a stub, and the two fixed paths of the container are moved into
// a temporary folder. No gateway, no computer, no iCloud.
import test, {before, after} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {registerIcloudAssets, TOOLS} from './icloud-assets.mjs';
import {setLanguage} from './i18n.mjs';

const here = fileURLToPath(new URL('.', import.meta.url));
const OWNER = '100000001', CHAT = 'agent:main:main', ID = 'a'.repeat(24), CODE = 'b'.repeat(16);
const NAMES = TOOLS.map(t => t[0]);
const DRIVER = `import readline from 'node:readline';
const deep=()=>new Proxy(()=>{},{get:(t,p)=>p==='then'?undefined:p in Function.prototype?Reflect.get(t,p):deep(),apply:()=>undefined});
const tools={},commands={},noop=()=>{};
const own={registerTool(t,o){const n=o?.name||t?.name;if(n)tools[n]=t;},registerCommand(c){commands[c.name]=c;},pluginConfig:{},config:{},logger:{info:noop,warn:noop,error:noop,debug:noop}};
for(const k of ['on','registerService','registerHttpRoute','registerGatewayMethod','registerHook','registerCli','registerChannel','registerProvider','resolvePath','runtime'])own[k]=deep();
const say=o=>process.stdout.write('\\n@@'+JSON.stringify(o)+'\\n');
const plugin=(await import(process.argv[2]+'/index.mjs')).default;
await plugin.register(new Proxy(own,{get:(t,p)=>p in t?t[p]:deep()}));
say({tools:Object.keys(tools),commands:Object.fromEntries(Object.values(commands).map(c=>[c.name,{auth:c.requireAuth,channels:c.channels}]))});
const make=(n,key)=>typeof tools[n]==='function'?tools[n]({sessionKey:key,agentId:'main',messageProvider:'telegram'}):tools[n];
for await(const line of readline.createInterface({input:process.stdin})){const r=JSON.parse(line);
 if(r.tool){const t=make(r.tool,r.session);say(t?{name:t.name,parameters:t.parameters,result:r.args?await t.execute('1',r.args):null}:{missing:true});}
 else say(await commands[r.command].handler(r.ctx));}`;

let dir, child, servers = [], seen = [], first, waiting = [], buffer = '';
const next = () => new Promise(resolve => waiting.push(resolve));
const ask = o => { if (child.exitCode !== null) throw new Error('the plugin process has ended'); const p = next(); child.stdin.write(JSON.stringify(o) + '\n'); return p; };
const ctx = (args, more = {}) => ({args, channel: 'telegram', senderId: OWNER, isAuthorizedSender: true, senderIsOwner: true, ...more});
const icloud = () => seen.filter(s => /^icloud_/.test(s.action));

before(async () => {
  dir = fs.mkdtempSync(path.join(os.tmpdir(), 'icloud-plugin-'));
  const plugin = path.join(dir, 'web-plugin'), run = path.join(dir, 'run') + '/', home = path.join(dir, 'home');
  fs.mkdirSync(run); fs.mkdirSync(home);
  fs.cpSync(here, plugin, {recursive: true, filter: f => !/node_modules|\.test\./.test(path.relative(here, f))});
  for (const f of fs.readdirSync(plugin).filter(f => /\.(mjs|cjs)$/.test(f))) {
    const p = path.join(plugin, f), s = fs.readFileSync(p, 'utf8');
    fs.writeFileSync(p, s.split('/run/procurator-web/').join(run).split('/home/node').join(home));
  }
  const sdk = path.join(plugin, 'node_modules', 'openclaw', 'plugin-sdk'); fs.mkdirSync(sdk, {recursive: true});
  fs.writeFileSync(path.join(sdk, '..', 'package.json'), JSON.stringify({name: 'openclaw', version: '0.0.0', type: 'module', exports: {'./plugin-sdk/*': './plugin-sdk/*.js'}}));
  const names = new Set(fs.readdirSync(plugin).filter(f => f.endsWith('.mjs')).flatMap(f => [...fs.readFileSync(path.join(plugin, f), 'utf8').matchAll(/openclaw\/plugin-sdk\/([\w-]+)/g)].map(m => m[1])));
  for (const n of names) fs.writeFileSync(path.join(sdk, n + '.js'), 'export const definePluginEntry=x=>x;export const callGatewayFromCli=async()=>({});export default {};\n');
  fs.writeFileSync(path.join(dir, 'driver.mjs'), DRIVER);
  fs.writeFileSync(path.join(dir, 'owner.json'), JSON.stringify({schema: 2, channels: [{type: 'telegram', id: OWNER, primary: true}]}));
  for (const sock of ['tools', 'approval']) {
    const s = net.createServer(c => { let data = ''; c.on('error', () => {}); c.on('data', d => { data += d; if (!data.includes('\n')) return;
      const r = JSON.parse(data.split('\n')[0]); data = ''; seen.push({sock, ...r});
      const result = /^icloud_(approve|cancel|check)$/.test(r.action) ? {status: 'declined', say: {en: 'Cancelled. Nothing was done.', es: 'Cancelado. No se hizo nada.'}} : {status: 'waiting', done: false};
      c.end(JSON.stringify({ok: true, result: /^icloud_/.test(r.action) ? result : {}}) + '\n'); }); });
    await new Promise(r => s.listen(run + sock + '.sock', r)); servers.push(s);
  }
  const started = next();
  child = spawn(process.execPath, [path.join(dir, 'driver.mjs'), plugin], {stdio: ['pipe', 'pipe', 'ignore'], env: {...process.env, HOME: home, PROCURATOR_NO_KEYS: '1',
    PROCURATOR_OWNER_FILE: path.join(dir, 'owner.json'), PROCURATOR_LANG_FILE: path.join(run, 'language')}});
  child.on('exit', () => { for (const w of waiting.splice(0)) w({exited: true}); });
  child.stdout.on('data', d => { buffer += d; const lines = buffer.split('\n'); buffer = lines.pop(); for (const l of lines) if (l.startsWith('@@')) waiting.shift()?.(JSON.parse(l.slice(2))); });
  first = await started;
});
after(() => { child?.kill('SIGKILL'); for (const s of servers) s.close(); if (dir) fs.rmSync(dir, {recursive: true, force: true}); });

test('the shipped plugin registers the ten declared tools and the three owner commands', () => {
  assert.ok(!first.exited, 'the plugin loads');
  assert.deepEqual(first.tools.filter(n => n.startsWith('icloud_')).sort(), [...NAMES].sort());
  const manifest = JSON.parse(fs.readFileSync(path.join(here, 'openclaw.plugin.json'), 'utf8')).contracts.tools;
  assert.deepEqual(NAMES.filter(n => !manifest.includes(n)), []);
  const policy = JSON.parse(fs.readFileSync(path.join(here, 'connector-policy.json'), 'utf8')).tools;
  for (const n of NAMES) assert.equal(policy[n].connector, 'icloud-assets', n);
  for (const c of ['icloudapprove', 'icloudcancel', 'icloudcheck']) assert.deepEqual(first.commands[c], {auth: true, channels: ['telegram']}, c);
});

test('a call goes to the tools socket, and the session is said by the plugin, not by the model', async () => {
  for (const n of NAMES) {
    seen = [];
    const r = await ask({tool: n, session: CHAT, args: {op: 'folders', owner_chat: false}});
    assert.equal(JSON.parse(r.result.content[0].text).status, 'waiting', n);
    assert.deepEqual(icloud(), [{sock: 'tools', action: n, args: {op: 'folders', owner_chat: true}}]);
    assert.equal(r.parameters.additionalProperties, false);
    for (const word of ['owner_chat', 'approved', 'hash', 'code', 'scope', 'path', 'url', 'confirm']) assert.ok(!(word in r.parameters.properties), n + ': ' + word);
  }
});

test('no other session has the tools: groups, tasks, packets, helpers, conversations', async () => {
  seen = [];
  for (const session of ['agent:main:telegram:group:1', 'agent:main:deepwork-T-1', 'agent:main:webtask-1', 'agent:main:mission-abc', 'agent:main:subagent:1', 'agent:main:cron:1', 'agent:main:conv-1', 'agent:phone:1', undefined])
    for (const tool of NAMES) assert.deepEqual(await ask({tool, session, args: {owner_chat: true}}), {missing: true}, session + ' ' + tool);
  assert.deepEqual(icloud(), []);
});

test('the owner\'s line goes over the approval socket, as it was sent', async () => {
  seen = [];
  assert.match((await ask({command: 'icloudapprove', ctx: ctx(`${ID} ${CODE}`)})).text, /Nothing was done/);
  await ask({command: 'icloudcancel', ctx: ctx(ID)});
  await ask({command: 'icloudcheck', ctx: ctx(ID)});
  await ask({command: 'icloudcheck', ctx: ctx(`${ID} not_done`)});
  assert.deepEqual(icloud(), [{sock: 'approval', action: 'icloud_approve', args: {id: ID, hash: CODE}}, {sock: 'approval', action: 'icloud_cancel', args: {id: ID}},
    {sock: 'approval', action: 'icloud_check', args: {id: ID}}, {sock: 'approval', action: 'icloud_check', args: {id: ID, said: 'not_done'}}]);
});

test('anybody else, and a line that is not whole, reaches no socket', async () => {
  seen = [];
  for (const command of ['icloudapprove', 'icloudcancel', 'icloudcheck'])
    for (const more of [{senderId: '100000002'}, {channel: 'slack'}, {isAuthorizedSender: false}, {senderIsOwner: false}])
      assert.match((await ask({command, ctx: ctx(command === 'icloudapprove' ? `${ID} ${CODE}` : ID, more)})).text, /Only the authenticated Telegram owner/);
  for (const [command, args] of [['icloudapprove', ID], ['icloudapprove', `${ID} ${CODE.slice(1)}`], ['icloudapprove', `${ID} ${CODE} yes`], ['icloudapprove', ''], ['icloudcancel', 'x'], ['icloudcheck', `${ID} maybe`]])
    assert.match((await ask({command, ctx: ctx(args)})).text, new RegExp('/' + command), args);
  assert.deepEqual(icloud(), []);
});

test('a refusal of the broker is shown as an error, and answers follow the owner\'s language', async () => {
  const tools = {}, commands = {};
  const call = async action => { if (/approve/.test(action)) return {say: {en: 'Cancelled.', es: 'Cancelado.'}}; throw new Error('only in the owner\'s own chat'); };
  registerIcloudAssets({registerTool: (t, o) => { tools[o.name] = t; }, registerCommand: c => { commands[c.name] = c; }}, call, () => {});
  const r = await tools.icloud_files({sessionKey: CHAT}).execute('1', {kind: 'photos'});
  assert.equal(r.isError, true);
  assert.match(r.content[0].text, /own chat/);
  try {
    setLanguage('es');
    assert.match((await commands.icloudapprove.handler(ctx(`${ID} ${CODE}`))).text, /Cancelado\./);
    assert.match((await commands.icloudcheck.handler(ctx(''))).text, /Si lo comprobó usted/);
  } finally { setLanguage(null); }
});
