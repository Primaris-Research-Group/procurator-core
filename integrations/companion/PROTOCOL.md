# PROCURATOR Companion protocol, version 1

The box asks the Mac's PROCURATOR Companion to read or change Apple data (Reminders, Notes, Calendar, Contacts, Messages).
This file is the contract the Swift Companion, the browser worker and the box's `web/companion.py` all follow; the reference
Companion in `reference.py` implements it in Python for tests.

## Path of a job
1. The box (`web/companion.py`) builds a signed envelope and writes it as a lane job `{"op": "apple", "envelope": {...}}` for
   one machine, through the relay the browser worker already uses (`Lanes.submit`). Nothing new is opened on the Mac.
2. The browser worker claims it (`bpull`), and passes the envelope unchanged to the Companion over the local socket
   `~/Library/Application Support/PROCURATOR/companion.sock` (mode 0600): one JSON line in, one JSON line out. It returns the
   Companion's line unchanged as the job's result (`bresult`). The worker never reads Apple data itself and holds no grant.
3. The Companion checks the envelope (below), does the one operation, and answers with a signed envelope of its own.
4. The box checks the answer's signature and that it answers this job's id.

## Envelope (both directions)
```
{"body": "<a JSON text>", "sig": "<64 lowercase hex: HMAC-SHA256(key, UTF-8 bytes of body)>"}
```
The signature is over the exact characters of `body`, so neither side has to rebuild JSON the same way. The key is the
32-byte pairing key for this machine (made on the box; given to the Companion once at pairing; kept in the Companion's
Keychain and in `secrets/companion/<machine>.key` on the box).

### A job's body
```
{"v": 1, "kind": "job", "id": "<16 lowercase hex>", "machine": "mac", "op": "reminders.add",
 "args": {...}, "issued": <unix seconds>, "ttl": <5..120>, "approval": null | {"hash": "<64 hex>", "card": "<id>"}}
```
The Companion refuses (answer `kind` in parentheses):
- a signature that does not match (`bad_signature`), a body that is not this shape (`bad_job`);
- `machine` other than its own name (`wrong_machine`);
- `issued + ttl` in the past, or `issued` more than 30 s in the future (`expired`);
- an `id` it has already seen within the last 10 minutes (`replayed`);
- an `op` it does not know (`unknown_op`), or one whose app the owner switched off at the Mac (`app_off`);
- arguments outside the limits below (`bad_args`);
- for `messages.send`: an approval missing or not matching (`not_approved`), or a recipient not in Contacts and not on the
  owner's allow-list (`recipient_not_allowed`).

### An answer's body
```
{"v": 1, "kind": "answer", "id": "<the job's id>", "ok": true, "result": {...}}
{"v": 1, "kind": "answer", "id": "<the job's id>", "ok": false, "error": "<kind>", "detail": "<short text, no Apple data>"}
```
More errors: `permission_missing` (`detail` names the grant: `full_disk_access`, `reminders`, `calendars`, `contacts`,
`automation_notes`, `automation_messages`), `not_found`, `busy`, `failed`.

The worker answers by itself, unsigned, only `{"ok": false, "error": "unreachable"}` (no Companion on the socket) and
`{"ok": false, "error": "unsupported"}` (not a Mac). The box treats any unsigned answer other than these two as a fault.

## Operations (v1)
Text limits are in characters. Every text from the Mac is untrusted on the box (fenced like mail and calendar text).

| op | args | result |
|---|---|---|
| `status` | `{}` | `{"version", "macos", "grants": {grant: true/false}, "apps": {app: true/false}, "lab": bool}` |
| `reminders.lists` | `{}` | `{"lists": [{"id", "name", "open"}]}` (≤ 50) |
| `reminders.list` | `{"list": id, "due_within_days"?: 1..365}` | `{"items": [{"id", "title", "due", "notes", "priority"}]}` (≤ 200, open only) |
| `reminders.add` | `{"list": id, "title": ≤200, "due"?: ISO 8601, "notes"?: ≤2000}` | `{"id"}` |
| `reminders.complete` | `{"id"}` | `{"id", "done": true}` |
| `notes.search` | `{"query": ≤100, "folder"?: ≤100, "modified_since"?: ISO 8601}` | `{"notes": [{"id", "title", "folder", "modified", "snippet"}]}` (≤ 50) |
| `notes.read` | `{"id"}` | `{"id", "title", "folder", "modified", "text": ≤40000, "cut": bool}` |
| `notes.create` | `{"folder"?: ≤100, "title": ≤200, "text": ≤20000}` | `{"id"}` |
| `notes.append` | `{"id", "text": ≤5000}` | `{"id"}` (a dated paragraph is added; nothing is rewritten) |
| `calendar.events` | `{"from": ISO date, "to": ISO date}` (≤ 62 days) | `{"events": [{"id", "calendar", "title", "start", "end", "location", "notes"}]}` (≤ 300) |
| `calendar.create` | `{"calendar": id, "title": ≤200, "start", "end", "location"?: ≤200, "notes"?: ≤2000}` | `{"id"}` (no attendees) |
| `contacts.search` | `{"query": ≤100}` | `{"contacts": [{"id", "name", "phones": [], "emails": []}]}` (≤ 25) |
| `messages.recent` | `{"limit"?: 1..50}` | `{"threads": [{"id", "handle", "name", "last", "at", "from_me"}]}` |
| `messages.thread` | `{"id", "limit"?: 1..200}` | `{"messages": [{"at", "from_me", "text"}], "cut": bool}` |
| `messages.search` | `{"query": ≤100, "days"?: 1..365}` | `{"messages": [{"thread", "handle", "name", "at", "from_me", "text"}]}` (≤ 50) |
| `messages.send` | `{"to": handle, "text": ≤2000}` with `approval` | `{"sent": true, "at"}` |

`ids` are the Companion's own (EventKit identifiers, Notes ids, chat ROWIDs as text), ≤ 200 characters, opaque to the box.
A handle is a phone number in E.164 (`+13055550142`) or an email address.

### Approval of a message
`approval.hash` is `HMAC-SHA256(key, "send\n" + to + "\n" + text)` in hex, made by the box only after the owner approved the
card with exactly that recipient and text (the existing outbound review; the model never makes it). The Companion
recomputes it from `args` and sends nothing unless it matches. In v1: one recipient, no attachments, no links
(`http://`, `https://`, `www.` in the text are refused as `bad_args`), iMessage only.

## Switches
Per app: `reminders`, `notes`, `calendar`, `contacts`, `messages_read`, `messages_send`. The box checks its own copy before it
issues a job; the Companion checks the switches set at the Mac, and those win. `messages_read` and `messages_send` start off.
