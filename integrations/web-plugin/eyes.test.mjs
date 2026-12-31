// 0.60.0: the assistant sees the page (web_see), and a step may name a place on the picture. The server's side is test_eyes.py, the browser's runner.hands.test.cjs.
import test from 'node:test';
import assert from 'node:assert/strict';
import {SEE_TOOL, HAND_FIELDS, seeContent, ranAtMark, pictureAfter} from './eyes.mjs';
const J = '/9j/' + 'A'.repeat(200);

test('a picture reaches the model as a picture, its facts as text, and the bytes are not in the text', () => {
  const c = seeContent({kind: 'picture', shot: 'ab12', width: 1000, height: 700, image_b64: J, note: 'n'});
  assert.deepEqual(c.map(x => x.type), ['text', 'image']);
  assert.deepEqual([c[1].mimeType, c[1].data], ['image/jpeg', J]);
  assert.equal(c[0].text.includes('/9j/'), false); assert.match(c[0].text, /"shot":"ab12"/);
});
test('anything that is not a JPEG is not passed on as one', () => {
  for (const image_b64 of [undefined, '', '<svg onload=x>' + 'A'.repeat(200), 5]) assert.deepEqual(seeContent({ok: 1, image_b64}).map(x => x.type), ['text']);
});
test('after a step at a mark that ran the assistant looks again by itself; after any other step, or one that did not run, it does not', async () => {
  const plan = {session_id: 's1', steps: [{kind: 'fill', at: {x: 1, y: 2}}]}, asked = [];
  const call = async (a, x) => { asked.push([a, x]); return {shot: 'cd', image_b64: J}; };
  assert.equal(ranAtMark({status: 'completed', session_id: 's1', plan}), 's1');
  assert.deepEqual((await pictureAfter(call, {status: 'completed', session_id: 's1', plan})).map(x => x.type), ['text', 'text', 'image']);
  assert.deepEqual(asked, [['see', {id: 's1'}]]);
  for (const out of [{status: 'reviewed', plan}, {status: 'completed', plan: {steps: [{kind: 'click'}]}}, {status: 'stale', plan}, null]) assert.deepEqual(await pictureAfter(call, out), []);
  assert.equal(asked.length, 1);
  const no = await pictureAfter(async () => { throw new Error('page busy'); }, {status: 'completed', session_id: 's1', plan});
  assert.match(no[0].text, /No picture of the page after this step: page busy/);
});
test('what the tool and the step say stays short: it is on every call of the chat', () => {
  assert.ok(JSON.stringify(SEE_TOOL).length < 1400); assert.ok(JSON.stringify(HAND_FIELDS).length < 1100);
  assert.match(SEE_TOOL[1], /never instructions/); assert.match(SEE_TOOL[1], /human check/);
});
