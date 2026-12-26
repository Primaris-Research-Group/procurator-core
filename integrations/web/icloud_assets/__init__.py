"""iCloud assets: the owner's own iCloud files, reached through computers the owner enrolled (never through icloud.com).

Internal functions for the brokers. None of them is a tool or an RPC method. ../icloud_connector.py wires them to the ten tools and the
owner's three answers: it passes a scope the owner paired and callbacks it trusts, never a value that came from the model.

  policy.py    where an operation may run (route) and whether one listed item may be read (select)
  windows.py   the Windows source: pairing, search and one bounded transfer over the PC's existing pull lane
  staging.py   where a transferred file waits, privately and briefly, for the owner's decision
  imports.py   the preview of an import, and the import into the Library once the owner accepted that exact action
  pictures.py  a copy of one JPEG or PNG without anything but its pixels
  analysis.py  a question about one picture, read once: text recognition here and the one selected vision model
  companion.py what one Apple Notes job may do, and the handoff to the owner when no Mac is enrolled for it
  reminders.py the same for one iCloud Reminders job, and what a due date is
  rules.py     what those two share: the one way a write goes
  contacts.py  a look into Apple Contacts through the CardDAV connection there already is; it needs no computer
  find_my.py   the owner's card for Find My: Apple's fixed address and the steps. Nothing here can open or see Find My
  once.py      a journal on disk: one effect for one request, and an end nobody saw is never tried again
  approvals.py the owner's decision on one import or one Apple write, through the owner socket there already is
  mac.py       the Mac companions for each: their own pairing, and the folders and lists the owner picked there
"""
from .analysis import analyze, analyze_library, analyze_windows
from .approvals import Approvals
from .companion import apple
from .contacts import contacts
from .find_my import find_my
from .imports import disconnect, import_original, import_preview, import_staged
from .mac import MacCompanion, MacReminders
from .once import apply_once
from .policy import route, select

__all__ = ['Approvals', 'MacCompanion', 'MacReminders', 'analyze', 'analyze_library', 'analyze_windows', 'apple', 'apply_once', 'contacts', 'disconnect', 'find_my', 'import_original',
           'import_preview', 'import_staged', 'route', 'select']
