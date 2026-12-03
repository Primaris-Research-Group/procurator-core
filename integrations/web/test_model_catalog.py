"""0.42.0: one model list for the plugin and the broker (web-plugin/model-catalog.json)."""
import json
import tempfile
import unittest
from pathlib import Path

import composer
import dashboard
import model_catalog
import model_settings
import packets


class CatalogTest(unittest.TestCase):
    def test_broker_offers_exactly_the_catalog(self):
        raw = json.loads(model_catalog.CATALOG_FILE.read_text())
        names = tuple(raw['presets'])
        self.assertEqual(model_catalog.NAMES, names)
        self.assertEqual(packets.MODELS, names)
        self.assertEqual(model_settings.CHOICES, names + ('main',))
        self.assertEqual(tuple(composer.MODELS), names)
        for k, e in raw['presets'].items():
            provider, _, mid = e['ref'].partition('/')
            self.assertEqual(composer.MODELS[k][:2], (provider, mid))
            self.assertEqual(composer.MODELS[k][3], e['label'])
            self.assertEqual(dashboard.MODEL_LABELS[e['ref']], e['label'])
            self.assertEqual(model_settings.REFS[k], e['ref'])

    def test_new_models_and_history(self):
        self.assertEqual(model_settings.REFS['sol'], 'openai/gpt-6.2-sol')
        self.assertEqual(composer.MODELS['astra'], ('openai', 'gpt-6.2-astra', (8.0, 40.0), 'GPT-6.2 Astra'))
        self.assertEqual(composer.MODELS['fable'][1], 'claude-fable-5-2')
        # Usage recorded under older models still has a name on the dashboard.
        self.assertEqual(dashboard.MODEL_LABELS['openai/gpt-6.1-sol'], 'GPT-6.1 Sol')
        self.assertEqual(model_catalog.label_for_ref('openai/gpt-5.6-terra'), 'GPT-5.6 Terra')

    def test_settings_accept_new_names_and_refuse_others(self):
        with tempfile.TemporaryDirectory() as d:
            s = model_settings.ModelSettings(Path(d) / 'model-settings.json')
            self.assertEqual(s.set('composer', 'astra')['composer'], 'astra')
            self.assertEqual(s.describe()['composer']['label'], 'GPT-6.2 Astra')
            with self.assertRaises(ValueError):
                s.set('packets', 'gpt-9')
        self.assertIn('fable', packets.MODELS)

    def test_a_broken_catalog_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'c.json'
            f.write_text(json.dumps({'presets': {'opus': {'ref': 'anthropic/claude-opus-5-5'}}}))
            with self.assertRaises(ValueError):
                model_catalog.load(f)
            f.write_text(json.dumps({'presets': {'sonnet': {'ref': 'anthropic/claude-sonnet-5-5'}, 'x': {'ref': 'google/gemini'}}}))
            with self.assertRaises(ValueError):
                model_catalog.load(f)

    def test_composer_and_dashboard_offer_every_model(self):
        src = Path(dashboard.__file__).read_text()
        self.assertIn("for k, p in model_catalog.PRESETS.items()", src)
        self.assertNotIn('GPT-6.1 Sol</option>', src, 'no hand-written model options left')


if __name__ == '__main__':
    unittest.main()
