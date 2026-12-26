"""iCloud assets: the owner's own iCloud files, reached through computers the owner enrolled (never through icloud.com).

Internal functions for the brokers. None of them is a tool or an RPC method: whatever wires them to one passes a scope it
checked itself and callbacks it trusts, never a value that came from the model.

  policy.py    where an operation may run (route) and whether one listed item may be read (select)
  windows.py   the Windows source: pairing, search and one bounded transfer over the PC's existing pull lane
"""
from .policy import route, select

__all__ = ['route', 'select']
