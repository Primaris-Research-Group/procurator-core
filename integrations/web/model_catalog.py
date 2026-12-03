"""The AI models PROCURATOR offers (web 0.42.0): one list, web-plugin/model-catalog.json, read by the plugin (/ai, /effort,
packet work sessions) and here by the broker (Packet Composer, packet Model lines, dashboard). Adding a model is one
entry in that file; nothing here lists models by hand."""
import json
from pathlib import Path

CATALOG_FILE = Path(__file__).resolve().parent.parent / 'web-plugin' / 'model-catalog.json'


def load(path=CATALOG_FILE):
    raw = json.loads(Path(path).read_text())
    presets = {}
    for name, e in (raw.get('presets') or {}).items():
        ref = str(e.get('ref') or '')
        provider, _, model_id = ref.partition('/')
        if provider not in ('openai', 'anthropic') or not model_id:
            raise ValueError('model-catalog.json: bad entry %s' % name)
        price = e.get('price') if isinstance(e.get('price'), list) and len(e['price']) == 2 else None
        presets[name] = {'ref': ref, 'provider': provider, 'id': model_id, 'label': e.get('label') or model_id,
                         'price': tuple(float(x) for x in price) if price else None}
    if 'sonnet' not in presets:
        raise ValueError('model-catalog.json must keep the sonnet entry.')
    return presets, dict(raw.get('legacy_labels') or {})


PRESETS, LEGACY_LABELS = load()
NAMES = tuple(PRESETS)


def label_for_ref(ref):
    for p in PRESETS.values():
        if p['ref'] == ref:
            return p['label']
    return LEGACY_LABELS.get(ref)
