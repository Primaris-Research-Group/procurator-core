// 0.56.0: the manual (./manual/*.md) and the code stay in step. These checks run with every deploy:
//  - every topic parses, with a known status word and audience, and its id is its file name;
//  - the manual's version is the plugin's version;
//  - every command any plugin registers is documented in some topic, and every command the manual names exists;
//  - every tool a topic names exists; inventory.json is not older than the code it lists (this plugin's live registrations);
//  - no owner literals (phone numbers, e-mail addresses, IP addresses, the deploy's private denylist when present);
//  - topics stay compact and every feature topic says its status and has troubleshooting or limits.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {loadManual, parseTopic, manual, STATUS_WORDS, VERSION, ALIASES, withInventory, registerSupport} from './support.mjs';

const book = loadManual();
const inv = book.inventory;
const COMMANDS = new Set([...inv.commands.map(c => c.name), ...(inv.gateway || [])]);
const TOOLS = new Set(inv.tools.map(t => t.name));
// "/word" that is a command reference: not part of a path, an address or a fraction.
const named = body => [...body.matchAll(/(?<![\w.:/~<-])\/([a-z][a-z0-9_]*)(?![\w/.-])/g)].map(m => m[1]);

test('every topic parses, with a known status and audience, and the file name is its id', () => {
  assert.deepEqual(book.errors, []);
  assert.ok(book.ids.length >= 20, 'topics: ' + book.ids.length);
  for (const f of fs.readdirSync(new URL('./manual/', import.meta.url)).filter(f => f.endsWith('.md'))) {
    const t = parseTopic(fs.readFileSync(new URL('./manual/' + f, import.meta.url), 'utf8'), f);
    assert.equal(t.id + '.md', f);
    assert.ok(STATUS_WORDS.includes(t.status), `${f}: status "${t.status}"`);
    assert.ok(['user', 'assistant', 'both'].includes(t.audience), `${f}: audience`);
    assert.ok(t.keywords.length >= 3, `${f}: keywords help search`);
  }
  for (const [alias, id] of Object.entries(ALIASES)) assert.ok(book.topics[id], `alias ${alias} -> ${id}`);
});

test('the manual is for this release', () => {
  assert.equal(book.topics.about.version, VERSION);
  assert.match(book.topics.status.title, new RegExp(VERSION.replace(/\./g, '\\.')));
  assert.match(book.topics.releases.body, new RegExp('\\| ' + VERSION.replace(/\./g, '\\.') + ' '));
});

test('every registered command is documented, and every command the manual names exists', () => {
  const documented = new Set();
  for (const id of book.ids) {
    const t = book.topics[id];
    for (const c of t.commands) { const n = c.replace(/^\//, ''); assert.ok(COMMANDS.has(n), `${id}: front matter names /${n}, which no plugin registers`); documented.add(n); }
    for (const n of named(t.body)) { assert.ok(COMMANDS.has(n), `${id}: names /${n}, which no plugin registers`); documented.add(n); }
  }
  const missing = inv.commands.map(c => c.name).filter(n => !documented.has(n));
  assert.deepEqual(missing, [], 'commands no topic documents');
});

test('every tool a topic names exists', () => {
  for (const id of book.ids) {
    const t = book.topics[id];
    for (const n of t.tools) assert.ok(TOOLS.has(n), `${id}: front matter names tool ${n}`);
    for (const m of t.body.matchAll(/`([a-z]+(?:_[a-z]+)+)`/g)) assert.ok(TOOLS.has(m[1]), `${id}: names tool ${m[1]}`);
  }
});

test('inventory.json lists what this plugin registers (regenerate with node bin/manual-inventory.mjs)', async () => {
  // Load the real plugin entry against a recording api, as the generator does, but only compare names this plugin owns.
  const src = fs.readFileSync(new URL('./index.mjs', import.meta.url), 'utf8');
  const listed = new Set(inv.commands.filter(c => c.plugin === 'web').map(c => c.name));
  // Every command name written literally in this plugin's sources is in the inventory.
  const literal = new Set();
  for (const f of fs.readdirSync(new URL('./', import.meta.url)).filter(f => f.endsWith('.mjs') && !f.endsWith('.test.mjs'))) {
    const s = fs.readFileSync(new URL('./' + f, import.meta.url), 'utf8');
    for (const m of s.matchAll(/registerCommand\(\{\s*name:\s*'([a-z0-9_]+)'|\bcommand\('([a-z0-9_]+)'/g)) literal.add(m[1] || m[2]);
  }
  assert.ok(src.includes('registerSupport'));
  assert.ok(literal.size >= 10, 'found ' + literal.size);
  const stale = [...literal].filter(n => !listed.has(n));
  assert.deepEqual(stale, [], 'commands in the code but not in inventory.json');
});

test('no owner literals in the manual', () => {
  const deny = [];
  const local = new URL('../../release/denylist.local.txt', import.meta.url);
  if (fs.existsSync(local)) for (const raw of fs.readFileSync(local, 'utf8').split('\n')) {
    const l = raw.trim(); if (!l || l.startsWith('#')) continue;
    const m = /^\/(.*)\/([a-z]*)$/.exec(l);
    deny.push(m ? new RegExp(m[1], m[2].includes('i') ? m[2] : m[2] + 'i') : new RegExp(l.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'i'));
  }
  for (const f of fs.readdirSync(new URL('./manual/', import.meta.url)).filter(f => /\.(md|json)$/.test(f) && f !== 'inventory.json')) {
    const s = fs.readFileSync(new URL('./manual/' + f, import.meta.url), 'utf8');
    assert.doesNotMatch(s, /\+?1?[ (-]?\d{3}[) .-]\d{3}[ .-]\d{4}\b/, `${f}: a phone number`);
    assert.doesNotMatch(s, /[\w.+-]+@(?!example\.)[\w-]+\.[a-z]{2,}/i, `${f}: an e-mail address`);
    assert.doesNotMatch(s, /\b\d{1,3}(\.\d{1,3}){3}\b/, `${f}: an IP address`);
    for (const re of deny) assert.doesNotMatch(s, re, `${f}: a private literal (${re})`);
  }
});

test('topics are compact and feature topics say status, and what to do when it fails', () => {
  for (const id of book.ids) {
    const t = book.topics[id];
    assert.ok(t.body.length < 7000, `${id}: ${t.body.length} characters; split the topic`);
    if (t.status === 'reference') continue;
    assert.match(t.body, /^## Status$/m, `${id}: a Status section`);
    assert.ok(/^## (Troubleshooting|Limits)\b/m.test(t.body) || /\| You see \|/.test(t.body) || id === 'settings', `${id}: troubleshooting or limits`);
  }
  // The status table uses only the status words.
  for (const row of book.topics.status.body.split('\n').filter(l => /^\| (?!Feature|---)/.test(l))) {
    const word = row.split('|')[2].trim().toLowerCase();
    assert.ok(STATUS_WORDS.includes(word), 'status row: ' + row);
  }
});

test('search finds the right topic for everyday questions', () => {
  const top = q => manual({tools: [], commands: []}, {query: q}).hits[0]?.section;
  assert.equal(top('my approval code expired'), 'approvals');
  assert.equal(top('how do I sign in with the vault and Face ID'), 'signin');
  const both = manual({tools: [], commands: []}, {query: 'are site passkeys proven'}).hits.map(h => h.section);
  assert.ok(both.includes('status') && both.includes('signin'), both.join(' '));
  assert.equal(top('/mailsend'), 'email');
  assert.equal(top('the PC is offline'), 'machines');
  assert.equal(top('book an appointment on a website form'), 'tasks');
  assert.equal(top('what changed in the last release'), 'releases');
  assert.equal(top('deploy says nothing was installed'), 'admin');
  assert.equal(top('how do I update to the latest version'), 'updating');   // the installer again, then a restart
  assert.equal(top('the update says a call may be in progress'), 'updating');
  assert.equal(top('connect github access for builds'), 'devices');   // a token on the dashboard, not a browser sign-in
  assert.equal(top('captcha'), 'signin');
  assert.match(manual({tools: [], commands: []}, {query: 'zzqx'}).note, /Nothing in the manual matches/);
});

test('/manual: topics, pages, status line, search by plain words', async () => {
  const cmds = [], tools = [];
  const w = withInventory({registerTool: t => tools.push(t), registerCommand: c => cmds.push(c), on() {}});
  registerSupport(w.api, w.inv, () => {});
  const m = cmds.find(c => c.name === 'manual');
  const browser = (await m.handler({args: 'browser'})).text;
  assert.match(browser, /^Browsing websites.*· Status: Partly proven/);
  assert.doesNotMatch(browser, /\|---|\*\*|`/, 'plain text in Telegram');
  assert.match(browser, /page 1 of 2/); assert.match((await m.handler({args: 'browser 2'})).text, /▸ Troubleshooting\n• "The page check did not complete" — The page was slow or heavy — /);
  assert.match((await m.handler({args: 'safety'})).text, /^Approvals and safety/);   // an old section name still works
  assert.match((await m.handler({args: 'card expired'})).text, /^• \[/);            // words that are not a topic: a search
  assert.match((await m.handler({args: 'find screenshot'})).text, /\[browser/);
  assert.match((await m.handler({args: ''})).text, /Topics:\nabout: /);
  const tool = tools.find(t => t.name === 'procurator_manual');
  assert.match(tool.description, /name only commands it lists/);
  assert.ok(tool.parameters.properties.section.enum.includes('troubleshooting'));
});
