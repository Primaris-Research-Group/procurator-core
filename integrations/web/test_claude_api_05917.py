"""0.59.17: direct calls to Claude 5.6, against a stand-in that refuses what Anthropic's migration guides say it refuses."""
import io
import json
import unittest
import urllib.error
import urllib.request

import answer_route
import claude_api as C
import composer
import health_records
import look
import signin_agent

TOOL = {'name': 'route_request', 'description': 'x', 'input_schema': {'type': 'object', 'properties': {'mode': {'type': 'string'}}, 'required': ['mode']}}


class Api:
    """api.anthropic.com as far as these calls go. use: whether 5.6 uses the tool it is told to; closed: 5.6 is not open to this account."""

    def __init__(self, use=True, closed=False, old_forced=True, refusal=False):
        self.use, self.closed, self.old_forced, self.refusal, self.seen = use, closed, old_forced, refusal, []

    def __call__(self, req, timeout=None):
        b = json.loads(req.data); m = b['model']; self.seen.append((b, dict(req.header_items()), timeout))
        def no(code, msg):
            raise urllib.error.HTTPError(req.full_url, code, 'x', {}, io.BytesIO(json.dumps({'error': {'message': msg}}).encode()))
        tc = (b.get('tool_choice') or {}).get('type')
        if m.endswith('5-6'):
            if self.closed:
                no(400, 'data retention')
            if (b.get('thinking') or {'type': 'adaptive'})['type'] != 'adaptive':
                no(400, '"thinking.type.disabled" is not supported for this model.')
            if tc in ('any', 'tool'):
                no(400, 'tool_choice: type "tool" and "any" are not supported for this model.')
            if {'temperature', 'top_p', 'top_k'} & set(b):
                no(400, 'temperature')
            if b['messages'][-1]['role'] == 'assistant':
                no(400, 'prefill')
        elif tc == 'tool' and not self.old_forced:
            no(400, 'tool_choice')
        think = [{'type': 'thinking', 'thinking': '', 'signature': 's'}] if m.endswith('5-6') else []
        tool = b.get('tools') and (tc == 'tool' or self.use or not m.endswith('5-6'))
        content = think + ([{'type': 'tool_use', 'id': 't', 'name': b['tools'][0]['name'], 'input': {'mode': 'chat'}}] if tool else [{'type': 'text', 'text': '{"answer": "yes", "results": []}'}])
        stop = 'refusal' if self.refusal and m.endswith('5-6') else 'end_turn'
        return io.BytesIO(json.dumps({'model': m, 'content': content, 'stop_reason': stop, 'usage': {'input_tokens': 1000000, 'output_tokens': 0}}).encode())


class Shape(unittest.TestCase):
    def test_the_request_as_5_6_takes_it(self):
        body = {'model': C.SONNET, 'max_tokens': 900, 'temperature': 0, 'thinking': {'type': 'disabled'}, 'tools': [TOOL], 'system': 'Be brief.',
                'tool_choice': {'type': 'tool', 'name': 'route_request'}, 'messages': [{'role': 'user', 'content': 'x'}]}
        b = C.shape(body)
        self.assertEqual(b['thinking'], {'type': 'adaptive', 'block_binding': {'prefix_mismatch_behavior': 'drop_block'}})
        self.assertEqual(b['output_config'], {'effort': 'low'}); self.assertEqual(b['max_tokens'], 900 + C.ROOM)
        self.assertNotIn('tool_choice', b); self.assertNotIn('temperature', b)
        self.assertEqual(b['system'], 'Be brief.\n\nAnswer only by calling the tool route_request once. Write no other text.')
        self.assertEqual(body['max_tokens'], 900, 'the caller\'s own request is not changed')

    def test_another_model_gets_what_the_caller_wrote(self):
        body = {'model': 'claude-haiku-5-5', 'max_tokens': 9, 'tool_choice': {'type': 'tool', 'name': 'x'}}
        self.assertIs(C.shape(body), body)

    def test_every_new_model_has_one_behind_it_and_a_price(self):
        for m, old in C.BEFORE.items():
            self.assertIn(m, C.PRICES); self.assertIn(old, C.PRICES)
        self.assertEqual({'anthropic/' + m for m in C.BEFORE}, {e['ref'] for e in __import__('model_catalog').PRESETS.values() if e['id'] in C.BEFORE}, 'the catalogue offers the same ones')


class Post(unittest.TestCase):
    def call(self, api, **more):
        self.log = []
        return C.post('k', {'model': C.SONNET, 'max_tokens': 500, 'tools': [TOOL], 'tool_choice': {'type': 'tool', 'name': 'route_request'},
                            'messages': [{'role': 'user', 'content': 'x'}], **more}, 30, opener=api, log=self.log.append)

    def test_5_6_answers(self):
        api = Api(); out = self.call(api)
        self.assertEqual(out['model'], C.SONNET); self.assertEqual(len(api.seen), 1); self.assertEqual(self.log, [])
        self.assertEqual(api.seen[0][1]['Anthropic-beta'], C.BINDING)

    def test_refused_not_used_or_declined_goes_to_the_model_before_it(self):
        for api, why in ((Api(closed=True), 'data retention'), (Api(use=False), 'did not use the tool'), (Api(refusal=True), 'refused')):
            out = self.call(api)
            self.assertEqual(out['model'], 'claude-sonnet-5-5'); self.assertIn(why, self.log[0])
            b = api.seen[-1][0]; self.assertEqual(b['tool_choice']['type'], 'tool'); self.assertEqual(b['max_tokens'], 500); self.assertNotIn('thinking', b)
            self.assertNotIn('Anthropic-beta', api.seen[-1][1])

    def test_an_old_model_that_takes_no_forced_tool_is_told_in_words(self):
        api = Api(closed=True, old_forced=False); out = self.call(api)
        self.assertEqual(out['content'][0]['name'], 'route_request'); self.assertEqual(len(api.seen), 3); self.assertNotIn('tool_choice', api.seen[-1][0])

    def test_a_busy_provider_is_the_callers_to_handle(self):
        def busy(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 529, 'x', {}, io.BytesIO(b'{}'))
        with self.assertRaises(urllib.error.HTTPError):
            self.call(busy)


class Callers(unittest.TestCase):
    """Each place that names Sonnet or Opus, through its own function."""

    def setUp(self):
        self.api = Api(); self.was = urllib.request.urlopen; urllib.request.urlopen = self.api

    def tearDown(self):
        urllib.request.urlopen = self.was

    def models(self):
        return [b['model'] for b, _, _ in self.api.seen]

    def test_a_forced_tool_call(self):
        self.assertEqual(answer_route.tool_call('k', C.SONNET, TOOL, 'text'), {'mode': 'chat'})
        self.assertEqual(self.models(), [C.SONNET])

    def test_looking_at_a_page_and_a_document(self):
        d, usd = look.vision_call('k', look.LOOK_MODEL, 'aGk=', [], 'What is this?')
        self.assertEqual((d['answer'], usd), ('yes', 2.0))
        look.document_call('k', look.LOOK_MODEL, [('aGk=', 'image/jpeg')])
        self.assertEqual(self.models(), [C.SONNET] * 2)

    def test_lab_results_and_a_sign_in_page(self):
        d, usd = health_records.call_lab_model('k', 'Labs', 'portal.example', 'page')
        self.assertEqual((d['results'], usd), ([], 2.0))
        signin_agent.anthropic_call('k', signin_agent.SECOND, 'x')
        self.assertEqual(self.models(), [C.SONNET] * 2)

    def test_a_conversation_whose_instructions_change(self):
        chat = composer.AnthropicChat(composer.anthropic_call, 'k', C.SONNET, 'one', [{'role': 'user', 'content': 'hello'}])
        s = chat.step(); self.assertEqual(s['calls'][0][1], composer.TOOLS[0]['name'])
        chat.results([('t', 'done')]); chat.step(system='two')
        b = self.api.seen[-1][0]
        self.assertEqual(b['messages'][1]['content'][0]['type'], 'thinking', 'its thinking goes back as it came')
        self.assertEqual(b['thinking']['block_binding'], {'prefix_mismatch_behavior': 'drop_block'}); self.assertEqual(b['output_config'], {'effort': 'medium'})


if __name__ == '__main__':
    unittest.main()
