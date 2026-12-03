// 0.38.5 (Nov 18). A .eml in the ChatGPT Library could not be read: ChatGPT shows "Preview not available" for
// saved emails, and the reader's capture path dropped them twice over — message/rfc822 was not in the response
// patterns, and kindOf sniffs magic bytes, which a plain RFC 5322 message does not have. The server has decoded
// .eml since 0.32.3, so only the allow-lists were missing it. If these fail, a saved email has gone unreadable
// again; the sniffer must stay strict enough to reject HTML and JSON, so do not loosen it to make a case pass.
const { test } = require('node:test');
const assert = require('node:assert/strict');
require('./driver-test-env.cjs');
const { kindOf } = require('./runner.cjs');

const eml = Buffer.from(
  'From: Someone <a@example.org>\r\n' +
  'To: The owner <b@example.org>\r\n' +
  'Subject: RE: a saved email\r\n' +
  'Date: Thu, 13 Nov 2026 10:27:00 -0500\r\n' +
  'Message-ID: <abc@example.org>\r\n' +
  'MIME-Version: 1.0\r\n' +
  'Content-Type: text/plain; charset="utf-8"\r\n' +
  'Content-Transfer-Encoding: base64\r\n\r\n' +
  Buffer.from('the body, base64 so plain text reads as "encoded"').toString('base64') + '\r\n');

test('a saved email is recognised as an original worth capturing', () => {
  assert.equal(kindOf(eml), 'eml');
});

test('headers in any order, with no Message-ID, still count', () => {
  const b = Buffer.from('Subject: s\r\nDate: Thu, 13 Nov 2026 10:27:00 -0500\r\nFrom: a@b.c\r\nTo: d@e.f\r\nContent-Type: text/plain\r\n\r\nbody text here\r\n');
  assert.equal(kindOf(b), 'eml');
});

test('the magic-byte kinds are unchanged', () => {
  assert.equal(kindOf(Buffer.from('%PDF-1.7 and enough trailing bytes to pass the length guard')), 'pdf');
});

test('ordinary web responses are not mistaken for saved emails', () => {
  for (const [what, body] of [
    ['html', '<!doctype html><html><head><title>Not an email</title></head><body>hello world and more</body></html>'],
    ['json', JSON.stringify({ from: 'a', date: 'b', subject: 'c', to: 'd', received: 'e' })],
    ['prose', 'From the desk of someone. Subject to change. To be read later. Date unknown.'],
    ['fragment', 'From: a\n'],
  ]) assert.equal(kindOf(Buffer.from(body)), null, what + ' must not sniff as eml');
});
