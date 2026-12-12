"""0.57.4 (plan A5): signed release files. Identical when built twice; any change after signing is refused."""
import json
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'bin'))
import release_files as R

try:
    import cryptography  # noqa: F401  (signing a release needs it; CI's plain Python may not have it)
    HAVE_CRYPTO = True
except ImportError:
    HAVE_CRYPTO = False


@unittest.skipUnless(HAVE_CRYPTO, 'the cryptography package is not installed')
class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        r = Path(self.t.name)
        self.src = r / 'src'
        (self.src / 'integrations' / 'web-plugin').mkdir(parents=True)
        (self.src / 'integrations' / 'web-plugin' / 'package.json').write_text('{"version": "0.57.4"}')
        (self.src / 'bin').mkdir()
        (self.src / 'bin' / 'install.sh').write_text('#!/bin/bash\necho hi\n')
        (self.src / 'bin' / 'install.sh').chmod(0o755)
        for junk in ('.env', 'state/x.json', '.git/HEAD', 'integrations/web/vault.sqlite3', 'personal/notes.md'):
            p = self.src / junk
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('SECRET')
        self.keys = r / 'keys'
        self.pub = R.keygen(self.keys)
        self.pem = self.keys / 'release-ed25519.pem'

    def tearDown(self):
        self.t.cleanup()

    def make(self, name):
        d = Path(self.t.name) / name
        R.build(self.src, d, '0.57.4')
        R.sign(self.pem, d)
        return d

    def test_byte_identical_and_no_private_files(self):
        a, b = self.make('a'), self.make('b')
        self.assertEqual((a / 'procurator-0.57.4.tgz').read_bytes(), (b / 'procurator-0.57.4.tgz').read_bytes())
        with tarfile.open(a / 'procurator-0.57.4.tgz') as tar:
            names = tar.getnames()
        self.assertEqual(sorted(names), ['procurator/bin/install.sh', 'procurator/integrations/web-plugin/package.json'])
        rel = json.loads((a / 'RELEASE.json').read_text())
        self.assertEqual(rel['components'], {'web': '0.57.4'})
        out = Path(self.t.name) / 'x'
        self.assertEqual(R.verify(self.pub, a, out)['version'], '0.57.4')
        self.assertTrue((out / 'bin' / 'install.sh').stat().st_mode & 0o100)

    def test_every_change_after_signing_is_refused(self):
        d = self.make('c')
        other = R.keygen(Path(self.t.name) / 'other')
        with self.assertRaisesRegex(R.ReleaseError, 'signature'):
            R.verify(other, d)
        rel = json.loads((d / 'RELEASE.json').read_text())
        rel['version'] = '9.9.9'
        (d / 'RELEASE.json').write_text(json.dumps(rel))
        with self.assertRaisesRegex(R.ReleaseError, 'signature'):
            R.verify(self.pub, d)
        d = self.make('d')
        (d / 'MANIFEST.sha256').write_text('0' * 64 + '  bin/install.sh\n')
        with self.assertRaisesRegex(R.ReleaseError, 'MANIFEST'):
            R.verify(self.pub, d)
        d = self.make('e')
        tgz = d / 'procurator-0.57.4.tgz'
        tgz.write_bytes(tgz.read_bytes()[:-8] + b'00000000')
        with self.assertRaisesRegex(R.ReleaseError, 'archive'):
            R.verify(self.pub, d)

    def test_keygen_never_overwrites(self):
        with self.assertRaises(R.ReleaseError):
            R.keygen(self.keys)


if __name__ == '__main__':
    unittest.main()


@unittest.skipUnless(HAVE_CRYPTO, 'the cryptography package is not installed')
class InstallerVerifierTest(unittest.TestCase):
    """The verifier bin/install.sh carries (it must run before any release code is trusted) agrees with release_files.verify."""

    def block(self):
        text = (Path(__file__).resolve().parent.parent / 'bin' / 'install.sh').read_text()
        start = text.index("<<'PYVERIFY'")
        return text[text.index('\n', start) + 1:text.index('\nPYVERIFY\n')]

    def test_same_answers(self):
        import subprocess
        with tempfile.TemporaryDirectory() as t:
            src = Path(t) / 'src'; (src / 'bin').mkdir(parents=True); (src / 'bin' / 'a.sh').write_text('echo a\n')
            pub = R.keygen(Path(t) / 'k'); d = Path(t) / 'd'
            R.build(src, d, '0.57.4'); R.sign(Path(t) / 'k' / 'release-ed25519.pem', d)
            run = lambda key, out: subprocess.run([sys.executable, '-c', self.block(), key, str(d), str(out)], capture_output=True, text=True)
            r = run(pub, Path(t) / 'o1')
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn('VERIFIED: PROCURATOR 0.57.4', r.stdout)
            self.assertEqual((Path(t) / 'o1' / 'bin' / 'a.sh').read_text(), 'echo a\n')
            r = run(R.keygen(Path(t) / 'k2'), Path(t) / 'o2')
            self.assertNotEqual(r.returncode, 0)
            self.assertIn('signature', r.stderr)
