"""0.46.1 (D0): the add-on boundary. Manifests are validated, the generated plugin registry and the declared tools follow the
add-ons present, and no core file imports a file an add-on owns. A box without add-ons loads the dashboard and the broker."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import addons as ADD

HERE = Path(__file__).resolve().parent
INTEGRATIONS = HERE.parent


def manifest(**kw):
    m = {'id': 'demo', 'requires': '1.2.3', 'files': []}
    m.update(kw)
    return m


class Manifests(unittest.TestCase):
    def load(self, m, name='demo.json'):
        with tempfile.TemporaryDirectory() as d:
            Path(d, name).write_text(json.dumps(m))
            return ADD.load(d)

    def test_a_good_manifest_loads_and_none_is_an_empty_list(self):
        self.assertEqual(self.load(manifest())[0]['id'], 'demo')
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(ADD.load(d), [])
        self.assertEqual(ADD.load('/nonexistent/addons'), [])

    def test_malformed_manifests_are_refused(self):
        bad = [
            (manifest(id='Demo'), 'demo.json'),                                    # id case
            (manifest(), 'other.json'),                                            # id is not the file name
            (manifest(requires='latest'), 'demo.json'),
            (manifest(broker={'actions': {'x': 'os.system'}}), 'demo.json'),         # not module:function
            (manifest(dashboard={'api': 'demo_api'}), 'demo.json'),                 # a hook without a views class
            (manifest(dashboard={'mixin': 'm:C', 'next': ['/a|/b']}), 'demo.json'),  # alternation in a return path
            (manifest(plugin={'modules': ['../evil.mjs']}), 'demo.json'),
            (manifest(files=['/etc/passwd']), 'demo.json'),
            (manifest(files=['integrations/../../x']), 'demo.json'),
        ]
        for m, name in bad:
            with self.assertRaises(ADD.AddonError, msg=repr(m)):
                self.load(m, name)

    def test_release_ranges_and_the_layer_interface(self):
        # Dec 3 (the layer seam): an add-on names the core releases it works with and the layer interface it was written for.
        ok = manifest(requires={'core': '>=0.56.1 <0.58.0', 'layer_api': ADD.LAYER_API})
        self.assertEqual(self.load(ok)[0]['requires']['layer_api'], ADD.LAYER_API)
        for bad in ({'core': '>=0.56.1'}, {'core': 'latest', 'layer_api': 1}, {'core': '>=0.56.1', 'layer_api': '1'},
                    {'core': '>=0.56.1', 'layer_api': True}, {'core': '', 'layer_api': 1}, {'core': '~0.56', 'layer_api': 1},
                    {'core': '>=0.56.1', 'layer_api': 1, 'extra': 1}):
            with self.assertRaises(ADD.AddonError, msg=repr(bad)):
                self.load(manifest(requires=bad))
        self.assertIsNone(ADD.requirement_problem(ok, '0.56.1'))
        self.assertIsNone(ADD.requirement_problem(ok, '0.57.9'))
        self.assertIn('works with PROCURATOR >=0.56.1 <0.58.0; this box runs 0.58.0', ADD.requirement_problem(ok, '0.58.0'))
        self.assertIn('this box runs 0.56.0', ADD.requirement_problem(ok, '0.56.0'))
        self.assertIn('interface 1; this PROCURATOR has interface 2', ADD.requirement_problem(ok, '0.56.1', layer_api=2))
        exact = manifest(requires='0.56.1')                                       # the old form: exactly that release
        self.assertIsNone(ADD.requirement_problem(exact, '0.56.1'))
        self.assertIn('built for PROCURATOR 0.56.1, this box runs 0.56.2', ADD.requirement_problem(exact, '0.56.2'))
        self.assertTrue(ADD.satisfies('1.10.0', '>1.9.9')); self.assertFalse(ADD.satisfies('1.10.0', '<1.9.0'))
        self.assertFalse(ADD.satisfies('x', '>=0.0.1'))

    def test_accepts_tells_an_installer_whether_this_core_takes_the_add_on(self):
        with tempfile.TemporaryDirectory() as d:
            ver = json.loads((INTEGRATIONS / 'web-plugin' / 'package.json').read_text())['version']
            for req, code, said in (({'core': '>=' + ver, 'layer_api': ADD.LAYER_API}, 0, 'ok: demo fits PROCURATOR ' + ver),
                                    ({'core': '<' + ver, 'layer_api': ADD.LAYER_API}, 1, 'works with PROCURATOR <' + ver),
                                    ({'core': '>=' + ver, 'layer_api': ADD.LAYER_API + 1}, 1, 'layer interface')):
                Path(d, 'demo.json').write_text(json.dumps(manifest(requires=req)))
                r = subprocess.run([sys.executable, str(HERE / 'addons.py'), 'accepts', str(Path(d, 'demo.json'))], capture_output=True, text=True)
                self.assertEqual(r.returncode, code, r.stdout + r.stderr); self.assertIn(said, r.stdout)
            Path(d, 'demo.json').write_text('{not json')
            r = subprocess.run([sys.executable, str(HERE / 'addons.py'), 'accepts', str(Path(d, 'demo.json'))], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)

    def test_capabilities_an_add_on_needs_are_checked_before_anything_is_copied(self):
        """v0.4.0 MA-00: an add-on names the Core capabilities it needs; a Core without one refuses it with a message that names
        the capability and says to upgrade, through the same accepts check install-x.sh runs before copying anything."""
        import features
        ver = json.loads((INTEGRATIONS / 'web-plugin' / 'package.json').read_text())['version']
        req = {'core': '>=' + ver, 'layer_api': ADD.LAYER_API}
        have = manifest(requires=req, capabilities={'requires': ['features.v1']})
        self.assertEqual(self.load(have)[0]['capabilities'], {'requires': ['features.v1']})
        self.assertIsNone(ADD.requirement_problem(have, ver))
        lacking = manifest(requires=req, capabilities={'requires': ['features.v1', 'conversations.v9']})
        why = ADD.requirement_problem(lacking, ver)
        self.assertIn('needs PROCURATOR capability conversations.v9', why)
        self.assertIn('upgrade PROCURATOR', why)
        self.assertIsNone(ADD.requirement_problem(lacking, ver, capabilities=features.CAPABILITIES + ('conversations.v9',)))
        self.assertIsNone(ADD.requirement_problem(manifest(requires=req), ver), 'a manifest without the key needs nothing extra')
        for bad in ({'requires': 'conversations.v1'}, {'requires': ['Conversations']}, {'requires': ['conversations']},
                    {'requires': ['a.v1'], 'other': []}, {'provides': [1]}, []):
            with self.assertRaises(ADD.AddonError, msg=repr(bad)):
                self.load(manifest(requires=req, capabilities=bad))
        with tempfile.TemporaryDirectory() as d:
            Path(d, 'demo.json').write_text(json.dumps(lacking))
            r = subprocess.run([sys.executable, str(HERE / 'addons.py'), 'accepts', str(Path(d, 'demo.json'))], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn('conversations.v9', r.stdout)
            self.assertTrue(any('conversations.v9' in p for p in ADD.problems([lacking], root=d)), 'addons.py check refuses it too')

    def test_context_providers_and_role_grants_come_from_manifests_only(self):
        """v0.4.0 MA-01: an add-on registers contextual reads ("x.run_context": "module:function") and grants its own
        conversation roles (x, run) tools and providers by name. It can never widen the Core thread, and Core alone has none."""
        good = manifest(context_providers={'demo.run_context': 'json:dumps'},
                        conversation_roles={'run': {'tools': ['build_status'], 'providers': ['demo.run_context']}, 'x': {'tools': ['build_list']}})
        self.assertEqual(self.load(good)[0]['context_providers'], {'demo.run_context': 'json:dumps'})
        saved = ADD.INSTALLED
        try:
            ADD.INSTALLED = []
            self.assertIsNone(ADD.context_provider('demo.run_context'), 'Core alone registers no provider')
            self.assertEqual(ADD.conversation_grants('run'), {'tools': [], 'providers': []})
            ADD.INSTALLED = [good]
            self.assertIs(ADD.context_provider('demo.run_context'), json.dumps)
            self.assertIsNone(ADD.context_provider('demo.other'))
            self.assertEqual(ADD.conversation_grants('run'), {'tools': ['build_status'], 'providers': ['demo.run_context']})
            self.assertEqual(ADD.conversation_grants('x'), {'tools': ['build_list'], 'providers': []})
            self.assertEqual(ADD.conversation_grants('core'), {'tools': [], 'providers': []}, 'an add-on never grants the Core thread')
        finally:
            ADD.INSTALLED = saved
        for bad in ({'context_providers': {'NoDot': 'json:dumps'}}, {'context_providers': {'demo.x': 'not a ref'}},
                    {'context_providers': ['demo.x']}, {'conversation_roles': {'core': {'tools': ['web_read']}}},
                    {'conversation_roles': {'run': {'tools': ['Bad Tool']}}}, {'conversation_roles': {'run': {'tools': ['a'], 'secrets': []}}},
                    {'conversation_roles': {'run': {'providers': ['nodot']}}}, {'conversation_roles': {'run': []}}):
            with self.assertRaises(ADD.AddonError, msg=repr(bad)):
                self.load(manifest(**bad))

    def test_tabs_land_after_their_slug_and_in_their_group(self):
        groups, tabs = [('Work', ('', 'compose')), ('Records', ('library',))], [('', 'Overview'), ('compose', 'Compose'), ('library', 'Library'), ('usage', 'Usage')]
        saved = ADD.INSTALLED
        try:
            ADD.INSTALLED = [manifest(dashboard={'mixin': 'm:C', 'tabs': [{'slug': 'demo', 'label': 'Demo', 'group': 'Work', 'after': 'library'},
                                                                        {'slug': 'new', 'label': 'New', 'group': 'Other'}]})]
            g, t = ADD.with_tabs(groups, tabs)
            self.assertEqual([s for s, _ in t], ['', 'compose', 'library', 'demo', 'usage', 'new'])
            self.assertEqual(dict(g)['Work'], ('', 'compose', 'demo'))
            self.assertEqual(dict(g)['Other'], ('new',))
        finally:
            ADD.INSTALLED = saved

    def test_plugin_registry_text(self):
        self.assertTrue(ADD.plugin_registry([]).rstrip().endswith('export const ADDONS = Object.freeze([]);'))
        two = ADD.plugin_registry([manifest(plugin={'modules': ['a.mjs']}), manifest(id='b', plugin={'modules': ['b.mjs']})])
        self.assertIn("import {addon as a0} from './a.mjs';", two); self.assertIn("import {addon as a1} from './b.mjs';", two)
        self.assertIn('export const ADDONS = Object.freeze([a0, a1]);', two)

    def test_problems_name_what_is_wrong(self):
        with tempfile.TemporaryDirectory() as d:
            root, pdir, cdir = Path(d), Path(d, 'integrations', 'web-plugin'), Path(d, 'integrations', 'web', 'connectors')
            pdir.mkdir(parents=True); cdir.mkdir(parents=True)
            (pdir / 'package.json').write_text(json.dumps({'version': '1.2.3'}))
            (pdir / 'openclaw.plugin.json').write_text(json.dumps({'contracts': {'tools': ['core_tool']}}))
            (cdir / 'demo.json').write_text(json.dumps({'tools': {'demo_tool': {}}}))
            m = manifest(plugin={'modules': ['demo.mjs']}, connectors=['demo.json'],
                         files=['integrations/web-plugin/demo.mjs', 'integrations/web/connectors/demo.json'])
            saved = ADD.HERE
            try:
                ADD.HERE = root / 'integrations' / 'web'
                p = ADD.problems([m], root=root, plugin_dir=pdir)
                self.assertTrue(any('demo.mjs is missing' in x for x in p), p)
                self.assertTrue(any('demo_tool is not declared' in x for x in p), p)
                self.assertTrue(any('addons.mjs is missing' in x for x in p), p)
                (pdir / 'demo.mjs').write_text('export const addon = {};')
                (pdir / 'addons.mjs').write_text(ADD.plugin_registry([m]))
                man, changed = ADD.contracts_with_addons(pdir, [m])
                self.assertTrue(changed); (pdir / 'openclaw.plugin.json').write_text(json.dumps(man))
                self.assertEqual(ADD.problems([m], root=root, plugin_dir=pdir), [])
                self.assertEqual(man['contracts']['tools'], ['core_tool', 'demo_tool'], "core's order is kept")
                (pdir / 'package.json').write_text(json.dumps({'version': '9.9.9'}))
                self.assertTrue(any('built for PROCURATOR 1.2.3, this box runs 9.9.9' in x for x in ADD.problems([m], root=root, plugin_dir=pdir)))
            finally:
                ADD.HERE = saved

    def test_a_tree_with_only_some_parts_checks_the_parts_it_holds(self):
        # 0.47.0: the server tests a copy with only integrations/web and web-plugin; the builder files live elsewhere.
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); (root / 'integrations/web').mkdir(parents=True)
            m = {'id': 'demo', 'files': ['integrations/builder/worker.py', 'integrations/web/gone.py'], 'plugin': {}}
            p = ADD.problems([m], root=root, plugin_dir=root / 'integrations/web-plugin')
            self.assertTrue(any('integrations/web/gone.py is missing' in x for x in p), p)
            self.assertFalse(any('builder/worker.py' in x for x in p), p)

    def test_a_part_folder_with_only_core_files_is_not_checked(self):
        # 0.56.1 (Dec 3 deploy): the server's test copy has integrations/builder/build-relay.py (core) and none of X's builder files.
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); (root / 'integrations/web').mkdir(parents=True); (root / 'integrations/builder').mkdir(parents=True)
            (root / 'integrations/builder/build-relay.py').write_text('# core relay\n')
            m = {'id': 'demo', 'files': ['integrations/builder/worker.py', 'integrations/builder/bundle.py', 'integrations/web/gone.py'], 'plugin': {}}
            p = ADD.problems([m], root=root, plugin_dir=root / 'integrations/web-plugin')
            self.assertFalse(any('builder/' in x for x in p), p)
            # a part that holds some of the add-on's files is still checked in full
            (root / 'integrations/builder/worker.py').write_text('# x\n')
            p = ADD.problems([m], root=root, plugin_dir=root / 'integrations/web-plugin')
            self.assertTrue(any('builder/bundle.py is missing' in x for x in p), p)
            self.assertTrue(any('integrations/web/gone.py is missing' in x for x in p), p)

    def test_this_tree_is_consistent(self):
        self.assertEqual(ADD.problems(), [], 'run: python3 addons.py generate')


class Boundary(unittest.TestCase):
    """Core never imports what an add-on owns; the add-ons reach core only through addons.py and addons.mjs."""

    def owned(self):
        return {f for m in ADD.INSTALLED for f in m.get('files') or []}

    def test_no_core_file_imports_an_add_on_file(self):
        owned = self.owned()
        py_mods = {Path(f).stem for f in owned if f.endswith('.py')}
        js_files = {Path(f).name for f in owned if f.endswith(('.mjs', '.cjs'))}
        bad = []
        for p in INTEGRATIONS.rglob('*'):
            rel = p.relative_to(INTEGRATIONS.parent).as_posix()
            if not p.is_file() or rel in owned or '__pycache__' in rel or '/_to_delete/' in rel or p.name == 'addons.mjs':
                continue
            if p.suffix == '.py':
                src = p.read_text(errors='replace')
                for mod in py_mods:
                    if re.search(r'^\s*(?:import|from)\s+%s\b' % re.escape(mod), src, re.M) or re.search(r"import_module\(['\"]%s['\"]" % re.escape(mod), src):
                        bad.append('%s imports %s' % (rel, mod))
            elif p.suffix in ('.mjs', '.cjs', '.js'):
                src = p.read_text(errors='replace')
                for f in js_files:
                    if re.search(r"""(?:from\s+|import\(\s*|require\(\s*)['"]\./%s['"]""" % re.escape(f), src):
                        bad.append('%s imports %s' % (rel, f))
        self.assertEqual(bad, [], 'core reaches add-ons only through addons.py / addons.mjs')

    def test_a_box_without_add_ons_loads_the_dashboard_and_the_broker(self):
        with tempfile.TemporaryDirectory() as empty:
            code = ("import addons, dashboard, broker, dashboard_passkeys\n"
                    "assert addons.INSTALLED == [] and addons.dashboard_mixins() == ()\n"
                    "assert 'builds' not in dict(dashboard.TABS), dashboard.TABS\n"
                    "assert not hasattr(dashboard.Dashboard, 'build_api') and hasattr(dashboard.Dashboard, 'passkey_api')\n"
                    "assert broker.addon_action('build_actions_wait') is None\n"
                    "print('core alone OK')\n")
            env = {**os.environ, 'PROCURATOR_ADDONS_DIR': empty, 'PROCURATOR_NO_KEYS': '1', 'PROCURATOR_NO_KEYS': '1'}
            r = subprocess.run([sys.executable, '-c', code], cwd=HERE, env=env, capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn('core alone OK', r.stdout)

    @unittest.skipUnless(ADD.has('x'), 'PROCURATOR-X is not installed')
    def test_x_routes_its_actions_and_views(self):
        import dashboard
        self.assertIsNotNone(ADD.broker_action('build_actions_wait'))
        self.assertIn('builds', dict(dashboard.TABS))
        self.assertTrue(hasattr(dashboard.Dashboard, 'build_api'))
        self.assertIn('window.__procuratorPK', ADD.dashboard_js())


if __name__ == '__main__':
    unittest.main()
