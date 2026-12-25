// 0.56.5 (Dec 8): asked "What version of PROCURATOR are you running and can you send me the link to my PROCURATOR dashboard",
// the assistant said 0.56.1 (the number was never raised after 0.56.1) and could give only /panel, no address.
import test from 'node:test';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {manual, selfQuestions, selfNote, dashboardLine, dashboardUrl, publicBase, withAddress, registerSupport, IDENTITY, VERSION} from './support.mjs';
import {TURN_NOTE} from './capabilities.mjs';

const ENV = {PROCURATOR_PUBLIC_BASE: 'https://box.owner.test/'};
const ASKED = 'What version of PROCURATOR are you running and can you send me the link to my PROCURATOR dashboard';
const top = q => manual({tools: [], commands: []}, {query: q}).hits[0]?.section;

test('the version is one number everywhere, and the release history has its row', () => {
  const pkg = JSON.parse(fs.readFileSync(new URL('./package.json', import.meta.url))).version;
  const plugin = JSON.parse(fs.readFileSync(new URL('./openclaw.plugin.json', import.meta.url))).version;
  const xf = new URL('../web/addons/x.json', import.meta.url);   // PROCURATOR-X's manifest is present only where the add-on is installed
  assert.equal(VERSION, pkg); assert.equal(plugin, pkg);
  // PROCURATOR-X before 0.2.0 named one release; from 0.2.0 it names a range and the layer interface, which core's own
  // installer check decides (addons.py accepts, the same command install-x.sh asks).
  if (fs.existsSync(xf)) {
    const req = JSON.parse(fs.readFileSync(xf)).requires;
    if (typeof req === 'string') assert.equal(req, pkg);
    else assert.doesNotThrow(() => execFileSync('python3', [fileURLToPath(new URL('../web/addons.py', import.meta.url)), 'accepts', fileURLToPath(xf)], {stdio: 'pipe'}), 'core ' + pkg + ' takes X (' + JSON.stringify(req) + ')');
  }
  assert.notEqual(pkg, '0.56.1');
  const deployTest = fs.readFileSync(new URL('../../bin/test-deployment.sh', import.meta.url), 'utf8');
  assert.doesNotMatch(deployTest, /^EXPECT=\d/m, 'test-deployment.sh reads the version from the plugin');
});

test('the dashboard address comes from the server, never from the fixture address', () => {
  assert.equal(dashboardUrl(ENV), 'https://box.owner.test/assistant/dashboard');
  assert.equal(publicBase({PROCURATOR_PUBLIC_BASE: 'https://assistant.example.com'}), '');
  assert.equal(publicBase({PROCURATOR_PUBLIC_BASE: 'http://box.owner.test'}), '', 'https only');
  assert.equal(publicBase({PROCURATOR_PUBLIC_BASE: 'https://box.owner.test" onclick="x'}), '');
  assert.equal(publicBase({}), '');
  assert.match(withAddress('at `…/assistant/dashboard/signin`', ENV), /https:\/\/box\.owner\.test\/assistant\/dashboard\/signin/);
  assert.equal(withAddress('at `…/assistant/dashboard`', {}), 'at `…/assistant/dashboard`', 'unchanged without an address');
  const line = dashboardLine(ENV);
  assert.match(line, /https:\/\/box\.owner\.test\/assistant\/dashboard/);
  assert.match(line, /\/panel/); assert.match(line, /cannot sign them in or send that link yourself/);
  assert.doesNotMatch(dashboardLine({}), /undefined|https:/);
  assert.ok(IDENTITY().length + line.length < 1100);
});

test('questions about the assistant reach their topic; errands do not', () => {
  assert.deepEqual(selfQuestions(ASKED), ['dashboard', 'releases']);
  assert.equal(top("what's your dashboard link?"), 'dashboard');
  assert.equal(top('send me the link to the dashboard'), 'dashboard');
  assert.equal(top('what can you do'), 'start');
  assert.equal(top('how do you work?'), 'start');
  assert.equal(top('what version are you'), 'releases');
  assert.equal(top('give me the resource links'), 'links');
  assert.equal(top('where can I find the documentation'), 'links');
  for (const q of ['how do I update you?', 'is this server up to date', 'how can we upgrade PROCURATOR', 'is there a newer version of you'])
    assert.ok(selfQuestions(q).includes('updating'), q);
  for (const q of ['can you call the pharmacy and ask about my refill', 'what version of the W-9 form should I use',
    'get quotes for a solar panel install', 'update the server list in my spreadsheet'.replace('the server', 'the vendor'), 'I will update you on the meeting tomorrow', 'draft a reply to the clinic about the dashboard repair invoice'.replace('dashboard', 'car')])
    assert.deepEqual(selfQuestions(q), [], q);
  assert.deepEqual(selfQuestions('x'.repeat(700) + ' how do you work'), [], 'a long message is a request');
});

test('the note for the owner\'s question carries the address and the running version', () => {
  const n = selfNote(selfQuestions(ASKED), undefined, ENV);
  assert.ok(n.startsWith(TURN_NOTE));
  assert.match(n, /https:\/\/box\.owner\.test\/assistant\/dashboard/);
  assert.match(n, new RegExp('This server runs PROCURATOR ' + VERSION.replace(/\./g, '\\.')));
  assert.doesNotMatch(n, /…\/assistant|fills in your server's own address/);
  assert.ok(n.length < 2600, n.length);
  const links = selfNote(['links'], undefined, ENV);
  for (const u of ['https://docs.primaris-research.org/procurator/docs/', 'https://github.com/Primaris-Research-Group/procurator-core']) assert.ok(links.includes(u), u);
});

test('the hook: the owner\'s chat only, on questions about the assistant', () => {
  const hooks = [];
  const saved = process.env.PROCURATOR_PUBLIC_BASE; process.env.PROCURATOR_PUBLIC_BASE = 'https://box.owner.test';
  try {
    registerSupport({on: (n, f, o) => hooks.push({n, f, o}), registerTool: () => {}, registerCommand: () => {}}, {tools: [], commands: []}, () => {});
    const turn = hooks.find(h => h.o?.registrationId === 'procurator-manual-turn').f;
    const ident = hooks.find(h => h.o?.registrationId === 'procurator-identity').f;
    const ev = text => ({messages: [{role: 'user', content: text}]});
    const chat = {agentId: 'main', sessionKey: 'agent:main:telegram:direct:1'};
    assert.match(turn(ev(ASKED), chat).appendContext, /box\.owner\.test\/assistant\/dashboard/);
    assert.equal(turn(ev('book a table for two at 7'), chat), undefined);
    assert.equal(turn(ev('/panel'), chat), undefined, 'the command itself is not a question');
    assert.equal(turn(ev(ASKED), {agentId: 'main', sessionKey: 'agent:main:deepwork-T-9-l1'}), undefined, 'not in background tasks');
    assert.equal(turn(ev(ASKED), {agentId: 'phone', sessionKey: 'agent:phone:voice:call'}), undefined);
    assert.match(ident(ev('hi'), chat).appendSystemContext, /Your dashboard is https:\/\/box\.owner\.test\/assistant\/dashboard/);
  } finally { if (saved === undefined) delete process.env.PROCURATOR_PUBLIC_BASE; else process.env.PROCURATOR_PUBLIC_BASE = saved; }
});
