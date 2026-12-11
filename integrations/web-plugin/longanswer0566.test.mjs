// 0.56.6 (Dec 9, T-94): a task's answer may be 40,000 characters, but the sessions that work on it again were given less of it:
// the verifier's fix round and the open-items round 15,000, the verifier itself 24,000. T-94's answer was 17,841 characters when
// it was delivered after two fix rounds; four of the twelve issues the verifier still listed were in the part past 15,000.
import test from 'node:test';
import assert from 'node:assert/strict';
import {fixText, RESULT_MAX_CHARS} from './deepwork.mjs';
import {gapText} from './quality.mjs';
import {verifierText} from './agents.mjs';

const TAIL = 'This is the last line of the answer.';
const answer = n => 'The draft. '.repeat(Math.ceil(n / 11)).slice(0, n - TAIL.length) + TAIL;

test('an answer may be 40,000 characters', () => { assert.equal(RESULT_MAX_CHARS, 40000); });

test('the fix round gets the whole previous answer, the end included', () => {
  for (const n of [17841, 40000]) {
    const draft = answer(n), text = fixText({fix_rounds: 1, result: null, draft_result: draft});
    assert.ok(text.includes('<<<\n' + draft + '\n>>>'), n + ' characters');
    assert.ok(text.includes(TAIL));
  }
  assert.equal(fixText({fix_rounds: 0, draft_result: 'x'}), '');
  assert.equal(fixText({fix_rounds: 1, result: 'finished', draft_result: 'x'}), '');
});

test('the open-items round gets the whole previous answer', () => {
  const draft = answer(17841), text = gapText({gap_pending: true, draft_result: draft, gap_items: ['one open item']});
  assert.ok(text.includes('<<<\n' + draft + '\n>>>'));
});

test('the verifier reads the whole answer', () => {
  const draft = answer(40000);
  const text = verifierText({id: 'T-1', title: 'A long draft', result: draft, notes: []}, {name: 'Document analyst', verifier: {}}, {label: 'A model'});
  assert.ok(text.includes('<<<ANSWER\n' + draft + '\nANSWER>>>'));
});
