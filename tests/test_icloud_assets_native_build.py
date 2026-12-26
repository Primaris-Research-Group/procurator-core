"""iCloud assets, the two native programs: the build commands in the guide are the installers' own, and the text for the pull request says
what was never built. Nothing is compiled here: CI has neither Apple's SDK nor Windows. A pass says nothing about the build itself."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NATIVE = ROOT / 'integrations' / 'icloud-assets'
GUIDE = (ROOT / 'docs' / 'engineering' / 'icloud-assets.md').read_text()


def section(title):
    return GUIDE.split('\n## %s\n' % title, 1)[1].split('\n## ', 1)[0]


def options(text, start):
    """The words of the one compiler call after `start`, without its output and sources, which differ by design."""
    line, = [x for x in text.splitlines() if start in x and '/nologo' in x or start in x and '-module-name' in x]
    return line.split(start, 1)[1]


class NativeBuild(unittest.TestCase):
    def test_the_mac_build_in_the_guide_is_the_installers(self):
        until = lambda text: options(text, 'xcrun swiftc ').split(' -o ', 1)[0]
        installer = until((NATIVE / 'macos' / 'install-reminders.sh').read_text())
        self.assertIn('-target', installer)
        self.assertEqual(until(section('Compile before merge')), installer)

    def test_the_windows_build_in_the_guide_is_the_installers(self):
        flags = lambda text: [x for x in re.findall(r'(?<!\S)/\S+', options(text, '& $csc ')) if '/out:' not in x]
        ps1 = (NATIVE / 'windows' / 'install.ps1').read_text(encoding='utf-8-sig')
        guide = section('Compile before merge')
        self.assertEqual(flags(guide), flags(ps1))
        self.assertGreater(len(flags(ps1)), 5)
        sources = re.search(r"\$src = @\(([^)]*)\)", ps1).group(1)
        self.assertEqual(re.findall(r'\b\w+\.cs\b', options(guide, '& $csc ')), re.findall(r'\b\w+\.cs\b', sources))

    def test_the_commands_only_build_and_check(self):
        code = '\n'.join(re.findall(r'```\w+\n(.*?)```', section('Compile before merge'), re.S))
        for word in ('pair', 'install', 'enable', 'serve', 'sudo', 'http'):
            self.assertNotRegex(code, r'\b%s\b' % word)
        self.assertEqual(code.count('diagnose'), 3)

    def test_the_pull_request_text_names_every_gap(self):
        text = '\n'.join(x for x in section('Say this in the pull request').splitlines() if x.startswith('>'))
        for said in ('`Reminders.swift` has never been compiled', 'never been built or run on Windows', 'Nothing has run on a Mac',
                     '(g1)', '(g4)', '(g5)', 'only against stand-ins', 'may fail at its build step', 'No real Apple account'):
            self.assertIn(said, text)


if __name__ == '__main__':
    unittest.main()
