"""worker 1.9.6 (Dec 25, 2026, the first install on a real Windows PC): step 2 of 4 asked "Your PROCURATOR server", although that step
only installs Chrome, Node.js and Python inside Ubuntu and throws the answer away. The person had not seen the word before and typed a
WSL command. The step asks nothing now; where the address is needed, an answer that is not one is refused and asked again.

The installers' own lines run here, on a terminal (pty), up to the point where they would touch the computer."""
import os
import pty
import re
import select
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAC, WSL, PS1 = HERE / 'install-mac.sh.in', HERE / 'install-wsl.sh.in', HERE / 'winpkg' / 'procurator-windows.ps1.in'


def head(path, host=''):
    """The installer from its first line to the line that settles HOST, and then what it settled on."""
    text = path.read_text().replace('__HOST__', host)
    end = 'case "$HOST" in *@*) ;; *) HOST="root@$HOST";; esac\n'
    assert text.count(end) == 1
    return text[:text.index(end) + len(end)] + 'echo "HOST=$HOST"\n'


def on_a_terminal(script, args=(), answers=(), env=None):
    """Runs it on a pty; types one answer at each question. Returns (what the window shows, exit code)."""
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'i.sh'
        f.write_text(script)
        pid, fd = pty.fork()
        if pid == 0:
            os.execvpe('bash', ['bash', str(f), *args], {'PATH': '/usr/bin:/bin', 'HOME': d, 'PROCURATOR_LANG': 'en', **(env or {})})
        shown, left, asked, until = b'', list(answers), 0, time.time() + 20
        while time.time() < until:
            if select.select([fd], [], [], 0.2)[0]:
                try:
                    got = os.read(fd, 4096)
                except OSError:
                    break
                if not got:
                    break
                shown += got
            n = len(re.findall(rb'203\.0\.113\.10\): ', shown))
            if n > asked and left:
                asked = n
                os.write(fd, left.pop(0).encode() + b'\n')
        _, status = os.waitpid(pid, 0)
        os.close(fd)
        return shown.decode('utf-8', 'replace').replace('\r', ''), os.waitstatus_to_exitcode(status)


class PrepareStep(unittest.TestCase):
    def test_step_two_asks_nothing(self):
        for lang in ('en', 'es'):
            shown, rc = on_a_terminal(head(WSL), ['--prepare-root'], env={'PROCURATOR_LANG': lang})
            self.assertEqual((shown.strip(), rc), ('HOST=root@not-joined.invalid', 0))

    def test_the_windows_file_gives_that_step_a_placeholder_too(self):
        calls = [l for l in PS1.read_text().split('\n') if '-e env' in l and 'bash $lin' in l]
        self.assertEqual(len(calls), 2)
        for l in calls:
            self.assertIn("'PROCURATOR_HOST=root@not-joined.invalid'", l)


class TheQuestion(unittest.TestCase):
    def test_a_command_is_not_an_address(self):
        for path in (WSL, MAC):
            with self.subTest(path.name):
                shown, rc = on_a_terminal(head(path), answers=['wsl -d Ubuntu-24.04', 'server', 'root@203.0.113.7'])
                self.assertEqual(rc, 0, shown)
                self.assertEqual(shown.count('That is not a server address'), 2, shown)
                self.assertIn('HOST=root@203.0.113.7', shown)

    def test_an_address_without_a_user_and_a_name(self):
        for typed, want in (('203.0.113.7', 'root@203.0.113.7'), ('box.example.com', 'root@box.example.com'), ('admin@box.example.com', 'admin@box.example.com')):
            shown, rc = on_a_terminal(head(WSL), answers=[typed])
            self.assertEqual(rc, 0, shown)
            self.assertIn('HOST=' + want, shown)
            self.assertNotIn('That is not', shown)

    def test_three_wrong_answers_stop_with_the_command(self):
        shown, rc = on_a_terminal(head(WSL), answers=['', 'x y', 'no'], env={'PROCURATOR_LANG': 'es'})
        self.assertEqual(rc, 2, shown)
        self.assertEqual(shown.count('Esa no es la dirección de un servidor'), 3, shown)
        self.assertIn('¿Qué servidor? Ejecútelo así:', shown)

    def test_what_is_already_known_is_not_asked(self):
        shown, rc = on_a_terminal(head(WSL, host='root@203.0.113.9'))
        self.assertEqual((shown.strip(), rc), ('HOST=root@203.0.113.9', 0))
        shown, rc = on_a_terminal(head(MAC), env={'PROCURATOR_HOST': 'root@203.0.113.8'})
        self.assertEqual((shown.strip(), rc), ('HOST=root@203.0.113.8', 0))

    def test_no_terminal_no_question(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run(['bash', '-c', head(WSL)], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20,
                               env={'PATH': '/usr/bin:/bin', 'HOME': d, 'PROCURATOR_LANG': 'en'})
        self.assertEqual(r.returncode, 2)
        self.assertIn('Which server?', r.stdout)


if __name__ == '__main__':
    unittest.main()
