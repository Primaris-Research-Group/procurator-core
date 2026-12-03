// 0.54.4: no PROCURATOR plugin may register a hook that rewrites outgoing messages. OpenClaw 2026.10.9 switches the Telegram
// preview (the live progress draft) off for every chat while one exists, and then sends answers block by block (Dec 1).
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
test('no plugin registers message_sending or reply_payload_sending', () => {
  const bad = [];
  for (const plugin of ['web-plugin', 'mail-plugin', 'voice-plugin']) {
    const dir = path.join(here, '..', plugin);
    if (!fs.existsSync(dir)) continue;
    for (const f of fs.readdirSync(dir).filter(f => /\.(mjs|cjs|js)$/.test(f) && !/\.test\./.test(f) && f !== 'sent.mjs')) {
      const src = fs.readFileSync(path.join(dir, f), 'utf8');
      if (/['"](?:message_sending|reply_payload_sending)['"]/.test(src)) bad.push(plugin + '/' + f);
    }
  }
  assert.deepEqual(bad, []);
});
