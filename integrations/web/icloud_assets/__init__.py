"""iCloud assets: the owner's own iCloud files, reached through computers the owner enrolled (never through icloud.com).

Internal functions for the brokers. None of them is a tool or an RPC method: whatever wires them to one passes a scope it
checked itself and callbacks it trusts, never a value that came from the model.

  policy.py    where an operation may run (route) and whether one listed item may be read (select)
  windows.py   the Windows source: pairing, search and one bounded transfer over the PC's existing pull lane
  staging.py   where a transferred file waits, privately and briefly, for the owner's decision
  imports.py   the preview of an import, and the import into the Library once the owner accepted that exact action
  pictures.py  a copy of one JPEG or PNG without anything but its pixels
  analysis.py  a question about one picture, read once: text recognition here and the one selected vision model
  companion.py what one Apple Notes job may do, and the handoff to the owner when no Mac is enrolled for it
  mac.py       the Mac companion: its own pairing, and the notes of the folders the owner picked there
"""
from .analysis import analyze, analyze_library, analyze_windows
from .companion import apple
from .imports import disconnect, import_original, import_preview, import_staged
from .mac import MacCompanion
from .policy import route, select

__all__ = ['MacCompanion', 'analyze', 'analyze_library', 'analyze_windows', 'apple', 'disconnect', 'import_original', 'import_preview', 'import_staged',
           'route', 'select']
