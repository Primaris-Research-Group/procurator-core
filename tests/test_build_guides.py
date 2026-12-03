"""bin/build_guides.py (Dec 3): the user, setup and engineering guides build from the manual and docs/, every page carries
its title, product and proof level, and links and images resolve."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('build_guides', ROOT / 'bin' / 'build_guides.py')
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)


class Guides(unittest.TestCase):
    def test_every_book_builds_with_no_problem(self):
        with tempfile.TemporaryDirectory() as d:
            problems = []
            for name in G.BOOKS:
                path = G.build(name, Path(d), problems)
                text = path.read_text()
                self.assertIn('PROCURATOR', text); self.assertIn('assets/guide.css', text)
                self.assertNotIn('audience: assistant', text)
            self.assertEqual(problems, [])
            self.assertTrue((Path(d) / 'assets' / 'fonts' / 'montserrat-latin-600-normal.woff2').exists())

    def test_the_user_guide_never_publishes_the_assistants_own_topic(self):
        self.assertNotIn('assistant', G.USER_TOPICS)
        on_disk = {p.stem for p in G.MANUAL.glob('*.md')} - {'assistant'}
        self.assertEqual(set(G.USER_TOPICS), on_disk, 'every published manual topic is in the user guide, once')

    def test_a_page_without_its_proof_level_or_with_a_broken_link_is_a_problem(self):
        page = {'path': ROOT / 'docs' / 'setup' / 'x.md', 'head': {'title': 'X', 'product': 'core'}, 'body': ''}
        self.assertIn('no status', ' '.join(G.page_problems(page)))
        page['head']['status'] = 'mostly fine'
        self.assertIn('is not one of', ' '.join(G.page_problems(page)))
        problems = []
        html = G.markdown('See [there](nowhere.md) and ![x](none.png).', lambda ref, img: problems.append(ref) or ref)
        self.assertEqual(sorted(problems), ['none.png', 'nowhere.md'])
        self.assertIn('<a href="nowhere.md">there</a>', html)

    def test_markdown_subset(self):
        out = G.markdown('# T\n\n| a | b |\n|---|---|\n| `x` | **b** |\n\n1. one\n2. two\n\n```\n<raw>\n```\n> note', lambda r, i: r)
        self.assertIn('<h2>T</h2>', out); self.assertIn('<table>', out); self.assertIn('<strong>b</strong>', out)
        self.assertIn('<ol><li>one</li><li>two</li></ol>', out); self.assertIn('&lt;raw&gt;', out); self.assertIn('<blockquote>', out)


if __name__ == '__main__':
    unittest.main()
