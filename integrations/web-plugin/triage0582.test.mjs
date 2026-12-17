// 0.58.2 (Dec 16): fixes from the triage of the owner's job-site, onboarding, profile picture and contracting-site afternoon
// (the Dec 16 triage notes), plugin side.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {TASK_TEXT, SITE_RULES, OWNER_HANDS} from './tasks.mjs';
import {WORKER_TEXT, MAIN_AFTER_WORKER} from './webextras.mjs';
import {waitNotice} from './deepwork.mjs';

test('M2: web_task_prepare offers upload_files, so a photo the owner sent is approved with the task', () => {
  const src = fs.readFileSync(new URL('./tasks.mjs', import.meta.url), 'utf8');
  assert.match(src, /prepare\[3\]\.properties\.upload_files=\{type:'array',maxItems:5/);
  assert.match(src, /stage each with web_upload_stage first/);
});

test('M4, M6, M7: the exact site, no invented values or removals, and the owner\'s hands from where he is', () => {
  assert.match(SITE_RULES, /a jobs site at ai\.jobs\.example\.com/);
  assert.match(SITE_RULES, /no placeholder month or date/);
  assert.match(SITE_RULES, /Removing an entry that was already there is his decision/);
  assert.match(OWNER_HANDS, /\/webtakeover BROWSER_ID/);
  assert.ok(TASK_TEXT('abc').includes(SITE_RULES) && TASK_TEXT('abc').includes(OWNER_HANDS));
  assert.ok(WORKER_TEXT('abc', 'Haiku').includes(SITE_RULES));
  assert.ok(MAIN_AFTER_WORKER('abc', 'Haiku', 'r').includes(OWNER_HANDS));
});

test('H1: the wait notice names the browser task that keeps the owner\'s browser, not "your chat"', () => {
  const locks = {browsers: [{session_id: 's1', machine: 'PC', holder: null, web_task: {id: '649c1f3e129747a1', title: 'Project Atlas onboarding', status: 'needs_attention', since: '4:10 PM'}}]};
  const n = waitNotice({id: 'T-128'}, {resource: 'browser', machine: 'pc'}, locks);
  assert.match(n, /^Task T-128 is waiting for the PC browser: browser task 649c1f3e129747a1 "Project Atlas onboarding" keeps it and waits for you since 4:10 PM\. Finish it, or \/webstop 649c1f3e129747a1, and T-128 continues by itself\./);
  assert.doesNotMatch(n, /your chat/);
  const plain = waitNotice({id: 'T-128'}, {resource: 'browser', machine: 'pc'}, {browsers: [{session_id: 's1', machine: 'PC', holder: null}]});
  assert.match(plain, /your chat \(or a browser you opened\) is using it/);
});

test('H2: /webcontinue of a task another errand paused, owned by a background task, does not start a chat continuation', () => {
  const src = fs.readFileSync(new URL('./tasks.mjs', import.meta.url), 'utf8');
  assert.match(src, /if\(name==='webcontinue'&&task\?\.resumed_elsewhere\)return \{text:`Browser task \$\{id\} is active again\./);
});
