"""1.9.2: the pages the worker shows on this computer have PROCURATOR's look and still load nothing from elsewhere."""
import re
import unittest

import browser_worker as W

FILL = lambda p: p.replace('__STYLE__', W.LOCAL_STYLE).replace('__TOP__', W.LOCAL_TOP)


class Pages(unittest.TestCase):
    def test_every_page_has_the_logo_the_heading_and_one_main(self):
        for name in ('REVIEW_PAGE', 'IMPORT_PAGE2', 'PAIR_PAGE'):
            page = FILL(getattr(W, name))
            self.assertEqual(page.count('<svg class="mark" viewBox="0 0 761 761"'), 1, name)
            self.assertEqual((page.count('<main>'), page.count('</main>'), page.count('<h1>')), (1, 1, 2 if name == 'REVIEW_PAGE' else 1), name)
            self.assertLess(page.index('</main>'), page.index('<script>'), name)
            self.assertNotIn('__STYLE__', page); self.assertNotIn('__TOP__', page)

    def test_they_load_nothing_from_elsewhere(self):
        """Their policy is default-src 'none' with inline style and script: a picture, a font or a file would be refused."""
        for name in ('REVIEW_PAGE', 'IMPORT_PAGE2', 'PAIR_PAGE'):
            page = FILL(getattr(W, name))
            self.assertIsNone(re.search(r'\bsrc=|url\(|@import|https?://', page.split('<script>')[0]), name)

    def test_nothing_they_do_changed(self):
        for name, words in (('REVIEW_PAGE', ('/choose', 'id="go"', 'id="stop"', 'id="q"', 'id="all"', 'id="none"')),
                            ('IMPORT_PAGE2', ("'/use'", "'/upload'", "'/choose'", "'/delete'", '/state')), ('PAIR_PAGE', ('/state', "j.state==='waiting'"))):
            for w in words:
                self.assertIn(w, getattr(W, name), name)


if __name__ == '__main__':
    unittest.main()
