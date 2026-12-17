// 0.57.5 (Dec 12): Haiku 5.5 is a /ai choice (it was agents-only), with its price, a Sonnet backup and its three effort levels.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {PRESETS, patchFor, loadCatalog} from './models.mjs';
import {agentModels} from './agents.mjs';
import {estimateCost, priceOf} from './usage.mjs';

test('0.57.5: /ai haiku exists, costs a tenth of Terra, falls back to Terra (0.58.2; was Sonnet), offers low/medium/high', () => {
  const h = PRESETS.haiku;
  assert.equal(h.ref, 'anthropic/claude-haiku-5-5');
  assert.deepEqual(h.price, [0.1, 0.5]);
  assert.deepEqual(PRESETS.terra.price, [1, 5]);
  assert.equal(h.fallback, 'openai/gpt-6.1-terra');   // 0.58.2: another provider, so an Anthropic outage does not stop the chat
  assert.deepEqual(h.efforts, ['low', 'medium', 'high']);
  assert.match(h.note, /\$0\.10 in \/ \$0\.50 out/);
  assert.match(h.note, /over 100K tokens/);
  const patch = patchFor('haiku', {}, PRESETS, {});
  assert.equal(patch.agents.entries.main.model.primary, 'anthropic/claude-haiku-5-5');
  assert.deepEqual(patch.agents.entries.main.model.fallbacks, ['openai/gpt-6.1-terra']);
  assert.equal(patch.agents.defaults.models['anthropic/claude-haiku-5-5'].params.anthropicCompactThreshold, 80000);   // stays under the 100K price step
  assert.deepEqual(patchFor('haiku', {}, PRESETS, {OPENAI_API_KEY: 'x'}).agents.entries.main.model.fallbacks, ['openai/gpt-6.1-terra']);   // 0.58.2: already another provider
});

test('0.57.5: Terra stays a /ai choice; agents still see Haiku and the Gemini models', () => {
  assert.equal(PRESETS.terra.ref, 'openai/gpt-6.1-terra');
  const m = agentModels(PRESETS);
  for (const k of ['haiku', 'terra', 'argon', 'gflash', 'sonnet']) assert.ok(m[k], k);
  assert.equal(m.haiku.ref, 'anthropic/claude-haiku-5-5');
  assert.equal(Object.keys(loadCatalog().presets).filter(k => k === 'haiku').length, 1);
});

test('0.57.5: the meter prices Haiku by prompt size (5x over 100K tokens per call)', () => {
  assert.deepEqual(priceOf('claude-haiku-5-5'), [0.1, 0.5]);
  const short = estimateCost({calls: 1, input: 50000, cacheRead: 0, cacheWrite: 0, output: 1000, cost: 0}, 'anthropic/claude-haiku-5-5');
  assert.equal(short.toFixed(4), '0.0055');
  const long = estimateCost({calls: 1, input: 150000, cacheRead: 0, cacheWrite: 0, output: 1000, cost: 0}, 'anthropic/claude-haiku-5-5');
  assert.equal(long.toFixed(4), '0.0775');
  const twoCalls = estimateCost({calls: 2, input: 150000, cacheRead: 0, cacheWrite: 0, output: 0, cost: 0}, 'anthropic/claude-haiku-5-5');
  assert.equal(twoCalls.toFixed(4), '0.0150');          // two 75K calls are each under the step
});
