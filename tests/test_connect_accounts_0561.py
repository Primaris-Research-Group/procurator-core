"""0.56.1: replacing the Anthropic key ends cleanly when the restart is slow, and says how to record the key's expiry date."""
import contextlib
import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'integrations' / 'web'))
import setup_core as core

spec = importlib.util.spec_from_file_location('connect_accounts', ROOT / 'bin' / 'connect-accounts.py')
ca = importlib.util.module_from_spec(spec); spec.loader.exec_module(ca)
KEY = 'sk-ant-' + 'a' * 40


class ReplacingTheKey(unittest.TestCase):
    def run_it(self, start):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        root = Path(tmp.name); (root / '.env').write_text('ANTHROPIC_API_KEY=old\nOTHER=1\n')
        box = core.Box(root)
        out = io.StringIO()

        class Terminal:
            def isatty(self): return True
        with patch.object(core.Box, 'start_gateway', start), patch.object(core, 'Box', lambda *a, **k: box), \
             patch.object(ca, 'ask', lambda prompt, check: KEY), patch.object(sys, 'stdin', Terminal()), \
             patch('os.geteuid', return_value=0), patch('os.umask', return_value=0o022), contextlib.redirect_stdout(out):
            code = ca.main(['--anthropic-only'])
        return code, out.getvalue(), (root / '.env').read_text()

    def test_a_slow_restart_is_not_a_traceback_and_the_key_is_saved(self):
        def slow(self): raise core.SetupError('A setup step did not finish on the server (docker compose up).')
        code, said, env = self.run_it(slow)
        self.assertEqual(code, 0)
        self.assertIn('The key is saved, but the restart was not confirmed', said); self.assertIn('docker compose ps openclaw-gateway', said)
        self.assertIn('ANTHROPIC_API_KEY=' + KEY, env); self.assertIn('OTHER=1', env)
        self.assertIn('/keyexpiry anthropic YYYY-MM-DD', said); self.assertNotIn(KEY, said)

    def test_the_usual_case_says_done_and_gives_the_expiry_hint(self):
        code, said, env = self.run_it(lambda self: None)
        self.assertEqual(code, 0); self.assertIn('Done. The new key is in use.', said); self.assertIn('/keyexpiry anthropic', said)
        self.assertNotIn(KEY, said)


if __name__ == '__main__':
    unittest.main()
