#!/usr/bin/env python3
"""The owner's language from the server's own console (0.58.8):  sudo procurator language [es | en]

The same setting as /language in Telegram and the Settings page: the broker's database (which wins at every start), the one-word
file every part reads, and config/owner.json. Nothing needs a restart: each part reads the file when it writes a message.
bin/install.sh --lang calls it on a box that is already set up. With no argument it prints the language now."""
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import i18n  # noqa: E402

DB = Path(os.environ.get('PROCURATOR_STATE') or '/var/lib/procurator-web') / 'browser.sqlite3'     # the web broker's own database (broker.py)


def save(code, db=None, lang_file=None, owner_file=None):
    lang = i18n.normalize(code)
    if not lang:
        raise ValueError('Language is es (Español) or en (English).')
    db, owner_file = Path(db or DB), Path(owner_file or i18n.OWNER_FILE)
    if db.exists():
        con = sqlite3.connect(db, timeout=15)
        try:
            with con:
                con.execute('CREATE TABLE IF NOT EXISTS owner_settings(key TEXT PRIMARY KEY,value TEXT)')
                con.execute("INSERT INTO owner_settings(key,value) VALUES('language',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (lang,))
        finally:
            con.close()
    if owner_file.exists():
        st = owner_file.stat()
        data = json.loads(owner_file.read_text())
        if isinstance(data, dict) and data.get('language') != lang:
            data['language'] = lang
            fd, tmp = tempfile.mkstemp(prefix='.owner-', dir=str(owner_file.parent))
            with os.fdopen(fd, 'w') as f:
                json.dump(data, f, indent=1)
                f.write('\n')
            os.chmod(tmp, st.st_mode & 0o777)
            try:
                os.chown(tmp, st.st_uid, st.st_gid)
            except OSError:
                pass
            os.replace(tmp, owner_file)
    target = Path(lang_file or i18n.LANG_FILE)
    if target.parent.is_dir():                 # absent while the web broker is stopped; it writes the file when it starts
        i18n.write_language(lang, target)
    return lang


def main(argv):
    if not argv:
        print('%s (%s)' % (i18n.language(), i18n.LANGS[i18n.language()]))
        return 0
    if os.geteuid() != 0:
        print('Run as root: sudo procurator language es')
        return 1
    try:
        lang = save(argv[0])
    except ValueError as e:
        print(e)
        return 2
    except (OSError, sqlite3.Error) as e:
        print('The language could not be saved: %s' % str(e)[:160])
        return 1
    print({'es': 'Idioma: Español. Para volver a inglés: sudo procurator language en',
           'en': 'Language: English. For Spanish: sudo procurator language es'}[lang])
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
