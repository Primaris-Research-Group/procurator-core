// 0.59.8: a command pasted as formatted text. The owner's answer to a master run (Dec 26) and an approval line (Dec 24) were pasted from
// a code block; the gateway handed them over with backticks, no command ran, and the assistant said they had gone through.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {formattedCommand, runsFormatted, registerFormatted, LOOK, BARE, BY_ID, OTHERS, GATEWAY, NOT_RUN} from './formatted.mjs';
import {withCommandLines} from './cmdlines.mjs';
import {setLanguage, withLanguage} from './i18n.mjs';

const OWNER = '100000001', RUN = 'b0f0a17645fc5f52', CODE = '0123456789abcdef';
const ANSWER = `/masteranswer ${RUN} o9 Yes. The workbench has its own Chrome now; use it. If files in bin/ must change too, ask me.`;
// As the pinned gateway writes Telegram's formatting (OpenClaw 2026.10.9, renderTelegramTextEntities).
const WRAPS = {code: s => '`' + s + '`', pre: s => '```\n' + s + '\n```', 'pre with a language': s => '```bash\n' + s + '\n```', bold: s => `**${s}**`, italic: s => `_${s}_`, underline: s => `__${s}__`,
  strike: s => `~~${s}~~`, spoiler: s => `||${s}||`, quote: s => '> ' + s, 'bold code': s => '**`' + s + '`**', 'a hidden character': s => '\u200b' + s, 'a no-break space in code': s => '`\u00a0' + s + '`'};

test('the whole message is one command, whatever formatting hides it', () => {
  for (const [how, wrap] of Object.entries(WRAPS)) for (const line of [ANSWER, `/buildapprove ${RUN} ${CODE}`, '/new'])
    assert.equal(formattedCommand(wrap(line))?.line, line, how);
  assert.deepEqual(formattedCommand('`/MasterStatus@my_bot ' + RUN + '`'), {name: 'masterstatus', args: RUN, line: '/MasterStatus@my_bot ' + RUN});
  assert.equal(formattedCommand('``/buildnote ' + RUN + ' run `npm test` first``')?.args, RUN + ' run `npm test` first', 'backticks inside the text stay');
});

test('anything else goes where it always went', () => {
  for (const t of ['', null, 'hello', '`npm test`', '`/mailsend` does not work, why?', 'Send `/mailsend a b` please', '`/mailsend a`\n`/mailsend b`', '```\nsudo reboot\n```', '`/usr/bin/env node`', '``', '```', '**bold** text',
    '`' + '/masteranswer x '.repeat(400) + '`']) assert.equal(formattedCommand(t), null, String(t).slice(0, 40));
});

function setup({notify = true} = {}) {
  const ran = [], told = [], hooks = {}, logs = [];
  let api = withCommandLines({registerCommand: () => {}, on: (name, fn, o) => { hooks[name] = {fn, o}; }});
  api = withLanguage(api);
  const cmd = name => api.registerCommand({name, async handler(ctx) { if (ctx.senderId !== OWNER || ctx.channel !== 'telegram' || ctx.isAuthorizedSender !== true) return {text: 'refused'}; ran.push(['/' + name, ctx.args]); return {text: `${name} done`}; }});
  ['masteranswer', 'masterstatus', 'masterapprove', 'buildapprove', 'buildnote', 'jobs', 'spendcap', 'manual', 'webrelaxed'].forEach(cmd);
  registerFormatted(api, {handlers: api.commandHandlers, owner: OWNER, notify: notify ? async (text, copy) => { told.push({text, copy}); return notify === true; } : null, log: m => logs.push(m)});
  const {fn, o} = hooks.before_dispatch;
  const send = (content, extra = {}) => fn({content, channel: 'telegram', senderId: OWNER, messageId: '4711', isGroup: false, sessionKey: 'agent:main:main', ...extra}, {channelId: 'telegram', senderId: OWNER, messageId: '4711'});
  return {ran, told, send, logs, options: o};
}

test('an answer to a run, a note and a look run as if typed; the reply is the command\'s own', async () => {
  const s = setup();
  assert.deepEqual(await s.send('`' + ANSWER + '`'), {handled: true, text: 'masteranswer done'});
  assert.deepEqual(await s.send('```\n/masterstatus ' + RUN + '\n```'), {handled: true, text: 'masterstatus done'});
  assert.deepEqual(await s.send('`/jobs`'), {handled: true, text: 'jobs done'});
  assert.deepEqual(await s.send('`/spendcap`'), {handled: true, text: 'spendcap done'}, 'without an amount it only shows');
  assert.deepEqual(s.ran, [['/masteranswer', ANSWER.slice(14)], ['/masterstatus', RUN], ['/jobs', ''], ['/spendcap', '']]);
  assert.equal(s.told.length, 0);
  assert.deepEqual(await s.send('`/buildlog`'), undefined, 'a command this server does not have is left alone');
});

test('approvals, sends and settings never run this way: the owner is told, with the plain line and a button that copies it', async () => {
  const s = setup();
  for (const line of [`/buildapprove ${RUN} ${CODE}`, `/masterapprove ${RUN} ${CODE}`, `/mailsend ${RUN} ${CODE}`, `/callapprove ${RUN} ${CODE}`, '/spendcap 5000', '/webrelaxed on', '/new', '/masteranswer o9 yes', '/buildnote stop']) {
    const n = s.told.length, out = await s.send('`' + line + '`');
    assert.deepEqual(out, {handled: true}, line);
    assert.equal(s.told.length, n + 1);
    assert.equal(s.told[n].copy, line);
    assert.ok(s.told[n].text.startsWith(`${NOT_RUN} — ${line.split(' ')[0]}\n\nTelegram did not read it as a command.`), s.told[n].text);
    assert.ok(s.told[n].text.includes('Nothing was done.') && s.told[n].text.endsWith('\n' + line));
  }
  assert.deepEqual(s.ran, []);
});

test('a second command behind a harmless one does not slip through', async () => {
  const s = setup();
  const out = await s.send('```\n/masterstatus ' + RUN + `\n/buildapprove ${RUN} ${CODE}\n` + '```');
  assert.deepEqual(out, {handled: true}); assert.deepEqual(s.ran, []);
  assert.ok(s.told[0].text.endsWith(`Send these as plain lines, one message each:\n/masterstatus ${RUN}\n/buildapprove ${RUN} ${CODE}`)); assert.equal(s.told[0].copy, null);
});

test('a line Telegram did not mark, and one where only the command word is formatted', async () => {
  const s = setup();
  assert.deepEqual(await s.send(ANSWER), {handled: true, text: 'masteranswer done'}, 'plain, and yet it came here: no command ran');
  assert.deepEqual(await s.send(`/masterapprove ${RUN} ${CODE}`), {handled: true});
  assert.deepEqual(await s.send('`/masteranswer` ' + ANSWER.slice(14)), {handled: true, text: 'masteranswer done'});
  assert.deepEqual(await s.send('**/buildapprove** ' + `${RUN} ${CODE}`), {handled: true});
  assert.deepEqual(s.ran, [['/masteranswer', ANSWER.slice(14)], ['/masteranswer', ANSWER.slice(14)]]);
  assert.deepEqual(s.told.map(t => t.copy), [`/masterapprove ${RUN} ${CODE}`, `/buildapprove ${RUN} ${CODE}`]);
  // The gateway hands its own commands over in exactly this form, and another plugin's may not be set up here: both go on.
  for (const t of ['/new', ' /new', '/status', '/status more', '/callme', '/nosuch x', '`/masterstatus` is what I sent', '`/masteranswer` b0f0 yes']) assert.equal(await s.send(t), undefined, t);
});

test('without the button, or when it fails, the same words are the answer; a long line has no button', async () => {
  for (const notify of [false, 'no']) {
    const out = await setup({notify}).send('`/spendcap 5000`');
    assert.ok(out.handled && out.text.startsWith('NOT RUN — /spendcap') && out.text.endsWith('\n/spendcap 5000'));
  }
  const s = setup();
  await s.send('`/webrelaxed ' + 'x'.repeat(300) + '`');
  assert.equal(s.told[0].copy, null);
});

test('only the owner\'s own Telegram message in the private chat', async () => {
  const s = setup(), line = '`' + ANSWER + '`';
  for (const extra of [{senderId: '200000002'}, {senderId: undefined}, {channel: 'webchat'}, {isGroup: true}, {messageId: 'run-1a2b'}, {messageId: undefined}]) {
    const {fn} = {fn: s.send}, ev = await fn(line, extra);
    if (extra.senderId === undefined && 'senderId' in extra || extra.messageId === undefined && 'messageId' in extra) continue;      // the context names them
    assert.equal(ev, undefined, JSON.stringify(extra));
  }
  assert.equal(s.ran.length, 2, 'the two that the context vouched for');
  assert.equal(await registerFormatted({on() {}}, {handlers: new Map([['jobs', async () => ({text: 'x'})]]), owner: ''}).handler({content: '`/jobs`', channel: 'telegram', senderId: '', messageId: '1'}, {}), undefined, 'no owner set: nothing');
});

test('an error of a command that began is its answer, never a reason to hand the message to the assistant', async () => {
  const h = registerFormatted({on() {}}, {handlers: new Map([['jobs', async () => { throw new Error('it broke'); }]]), owner: OWNER, log() {}}).handler;
  assert.deepEqual(await h({content: '`/jobs`', channel: 'telegram', senderId: 'telegram:' + OWNER, messageId: '1'}, {}), {handled: true, text: '/jobs: it broke'});
});

test('in Spanish the words change and the command line does not', async () => {
  setLanguage('es');
  try {
    const out = await setup({notify: false}).send(`\`/masterapprove ${RUN} ${CODE}\``);
    assert.equal(out.text.split('\n')[0], 'NO SE EJECUTÓ — /masterapprove');
    assert.ok(out.text.endsWith(`Envíela como esta línea simple:\n/masterapprove ${RUN} ${CODE}`), out.text); assert.ok(!/formatted|Nothing/.test(out.text), out.text);
  } finally { setLanguage(null); }
});

test('the lists: nothing that approves, sends, pays or sets runs; the other plugins\' commands are all known', () => {
  for (const name of [...LOOK, ...BARE, ...BY_ID]) assert.ok(!/approve|send|confirm|trash|cancel|grant|reset|connect|off$/.test(name), name);
  assert.ok(!runsFormatted({name: 'brief', args: 'off'}) && !runsFormatted({name: 'masterpause', args: ''}) && runsFormatted({name: 'masterpause', args: RUN}));
  const here = new URL('..', import.meta.url), found = new Set();
  for (const p of ['mail-plugin', 'voice-plugin']) {
    const dir = new URL(p + '/', here);
    if (!fs.existsSync(dir)) continue;                                                       // a server's test copy of this folder alone
    for (const f of fs.readdirSync(dir).filter(f => f.endsWith('.mjs') && !f.endsWith('.test.mjs') && f !== 'i18n.mjs')) {
      const src = fs.readFileSync(new URL(f, dir), 'utf8');
      for (const m of src.matchAll(/registerCommand\??\.?\(\{\s*name:\s*'([a-z_]+)'/g)) found.add(m[1]);
      for (const m of src.matchAll(/for\s*\(const (?:name|\[name,\w+\]) of (\[[^)]*\])\)\s*\{?\s*api\.registerCommand/g)) for (const n of m[1].matchAll(/\['([a-z]+)'|(?<=\[|,)'([a-z]+)'(?=,'|\]$)/g)) if (n[1] || !m[1].startsWith('[[')) found.add(n[1] ?? n[2]);
    }
  }
  assert.deepEqual([...found].filter(n => !OTHERS.includes(n)), [], 'add it to OTHERS in formatted.mjs');
  if (found.size) assert.deepEqual(OTHERS.filter(n => !found.has(n)), [], 'gone from the plugins');
  assert.equal(new Set([...OTHERS, ...GATEWAY]).size, OTHERS.length + GATEWAY.length);
});
