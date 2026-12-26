# Security model

## Boundaries

```
Telegram (owner) ──▶ OpenClaw gateway (container, no credentials) ──tools.sock──▶ brokers (root, systemd, hold credentials)
                       ▲ owner commands only                        approval.sock ─┘
                       └── untrusted text: pages, mail bodies, documents, transcripts (fenced)
```

1. **The model never holds a credential.** Keys, app passwords and OAuth tokens live with the brokers under `secrets/` (0600). The gateway container reaches the brokers only through two Unix sockets.
2. **Deny by default.** A tool exists for the model only if a connector manifest declares it (`integrations/web/connectors/*.json`) with a risk class: `read`, `draft`, `own_write`, `owner`, `external`, `public`. The broker refuses undeclared actions; the plugin gate refuses undeclared tools; CI fails when a registered tool is undeclared.
3. **Approvals bound to content.** Every `external`/`public` action produces a review message with the exact content and a hash. The owner replies with a native command (`/mailsend ID CODE`, `/callapprove`, `/webtask`, `/smssend`, `/buildapprove`, …). A changed draft invalidates the code. Approvals arrive on `approval.sock`, which the model cannot reach.
4. **Hard blocks in code.** `integrations/web/policy/hard-blocks.json`: payments above the owner's cap, creating accounts, messages to unknown numbers, deletions, publishing health values — refused regardless of prompt.
5. **Untrusted text is fenced.** Web pages, email, documents, call transcripts and calendar text are wrapped before the model sees them and can never grant a permission; a second-press check journals repeated submissions.
6. **Health values are labeled** at the source and checked at every exit by the taint check; they go only to recipients a health grant names, and never to public or workspace audiences.
7. **Everything is logged** to the activity ledger (calls, browser tasks, emails, calendar changes) and visible in the dashboard and `/meter`.

## Open items

This page is the short form. The maintained description is the engineering guide: [the security model](engineering/02-security-model.md), [approvals and risk classes](engineering/08-approvals-and-risk-classes.md) and [the known gaps](engineering/12-known-security-gaps.md), which lists every finding of the internal review and its state. The two items first listed here are closed: the approval socket asks the kernel who is calling and answers only the gateway process and root (0.55.1, 0.55.2), and `/webtask` checks the full SHA-256 on the server (0.55.1). PROCURATOR has not been independently audited.

## Library autosave (0.33.0)

- `library_capture`, `library_setting`, `library_download`, `library_reference` and `library_bulk` are owner-socket actions. They are not in any connector manifest, so the model socket refuses them; the owner-only list in `test_connectors.py` names them.
- Files reach the library only through the gateway's own attachment record for the owner's chat session: paths must resolve (real path) inside the gateway media folder, be regular files (no links), at most 25 MB, at most ten per message. Text the owner types that looks like a path is never read. Missions, web tasks, cron, sub-agent and heartbeat sessions never capture.
- The inbox copy handed to the broker is deleted whether or not the file is kept. Autosave off still deletes it.
- Saved text is fenced as untrusted library content when read; labels (health) apply as for any library item.

## Build material and reference files (0.59.8)

- An archive the owner sends (`.zip`, `.tar`, `.tar.gz`, `.tar.bz2`, `.tar.xz`) is read in memory, never unpacked to disk and never run. Limits: 5,000 entries, 500 MB declared size, 600 text files of at most 400 KB each, 12 MB of text. A path inside an archive is only a label. Links, entries with a password and archives inside the archive are listed, not opened. Files that look like keys or passwords (`.env`, `*.pem`, `id_rsa`, `wp-config.php` and the like) are listed, never read into the library's text.
- `library_reference` (owner socket only) tells an add-on what a library item is (name, size, sha256) and, with `export`, writes the original into the inbox folder for the gateway plugin. It refuses an item the conversation may not read and an item with a health label. The model socket cannot call it.
- The build relay's `ref` command gives a builder the reference files of a build it claimed, and nothing else: only the files the approved plan lists, only from `refs/<build id>/<n>` in the build store (no path comes from the builder), only when the file on disk has the size and sha256 the plan states, only while the build is neither ended nor cancelled. A link is not followed. A browser key cannot use it.
- The reference files are part of the plan the owner approves, so the existing hash-bound approval covers exactly those bytes. There is no second approval path.
- `library_attach` (draft risk) accepts only what the media store accepts (JPEG, PNG, GIF, WebP, MP4/MOV, PDF), refuses labeled items, and the owner approves the attachment by sha256. Downloads from the dashboard are served as `application/octet-stream` with `Content-Disposition: attachment` and `nosniff`, behind the dashboard session.

## Picture descriptions, Drive mirror, email attachments (0.33.1-0.33.2)

- **Descriptions** send a stored picture to the same vision providers as `web_look` (Anthropic, then OpenAI as fallback), only for pictures the owner sent, within 100 pictures and $0.50 a day. The returned text is scrubbed with the packet credential patterns and passes the health label check before it is indexed. The picture is never sent anywhere else.
- **Drive mirror** (`drive_mirror.py`, owner action `library_drive`, no model tools): uses the OAuth store's Google token (scope `drive.file` only; no new scope, no read of other Drive files). Outbound content: library originals, to the owner's own Drive folder. Labeled `camera` or `presence` items never leave; `health` items leave only after `/library drive health on`. A delete trashes the Drive copy and never deletes it permanently. The connector manifest schema has no top-level `outbound` for a connector without tools, so this declaration lives here.
- **Email attachments** are saved only when the owner turned `/library save attachments on`; the save happens inside the broker's `doc_ingest` for Gmail attachments, with no new model capability.

## Drive inbox, assistant outputs, encryption at rest (0.34.0)

- **Drive inbox** (`library_inbox` owner action; plugin `library-drive-inbox.mjs`): reads one owner-chosen Drive folder with the existing read-only `gog` (`--readonly`; no new Google scope on PROCURATOR's OAuth client, nothing written to Drive). Outbound content: none. Inbound: files from that folder, saved as untrusted library content. Folder and file ids are validated (`[A-Za-z0-9_-]`, 10-120 characters); a folder link is parsed, not fetched. The broker decides what to fetch (unseen or changed, at most 10 per check, 25 MB cap) and refuses the Drive mirror's own folders. Captures with source `drive` exist only on the owner socket and only while the inbox is on.
- **Assistant outputs** (`library_save_output`, risk `own_write`, the first model tool that writes to the library): refused unless the owner switched `/library outputs on`; only from an ordinary chat session (the plugin derives the scope from the session key, packet and mission runs are refused by the broker); never pinned, never used by packets; source `assistant`, a fixed collection, a "written by the assistant" note; 10 a day, 300 in all, 5 MB; card, key and Social Security shapes scrubbed from text; workspace files only from the assistant's workspace folder, never its memory, setup or hidden files, never the owner's Telegram uploads. Each save is announced to the owner and logged. Risk accepted: a prompt-injected turn could write attacker-influenced text into the library; it is capped, announced, labeled as the assistant's own writing, fenced as untrusted on every read, and invisible to packets.
- **Encryption at rest** (`libcrypt.py`, owner action `library_encrypt`): AES-256-GCM, a fresh random 96-bit nonce per file, associated data = format marker + the file's sha256 (so a sealed file cannot be moved under another name). Key: 32 random bytes in a separate mode-600 file; never shown on a dashboard page or sent to Telegram; exported only by running `libcrypt.py export` on the server. Fail closed: missing package, missing key, wrong key and a modified file all raise a plain error and nothing is written or read in a weaker form; a new key is never created over sealed files. The extracted text, search index, captions and item metadata stay in `library.sqlite3` unencrypted (documented limit). Files copied out on purpose (Drive mirror, media-store attachments, downloads) leave in the clear.
