# Changelog

All notable changes to PROCURATOR. The project was built as one owner's assistant from October 2026 and opened as a public tree at 0.30.0; earlier entries are condensed from the internal release notes.

## Unreleased — voice 0.8.4 — 2026-11-10 — the assistant can read every call it made

- **Listen-in calls are readable.** A listen-in call rings the owner's cell, so the provider's record is addressed to that cell, but the call reader compared it with the destination. Every listen-in call failed the check: `phone_read_call`, `/calltranscript`, `/callreport`, the summary-recovery sweep and the activity log all said the record was unavailable and the report status read "unknown", while the provider's own report (which skips that check) still reached Telegram. The reader now matches the number actually dialed (`dialed`, saved at placement) on listen-in calls; every other identity check is unchanged.
- **Calls are kept for later analysis.** Each verified ended call is archived on the server (speech lines and the provider's report summary; no audio) under `procurator-voice/call-archive/`, so it stays readable after it ages out of the provider store's recent-events window. The archive is used only when the live store has no record; a live record that fails the identity check is still refused. Archives are deleted after 365 days.
- **Finding the right call.** `phone_read_call` takes the call reference, the provider's call ID or nothing for the latest call. New read-only `phone_list_calls` lists recent calls. The assistant's prompt now lists the last three calls of the week (reference, time, number, task; never transcript text). `/calltranscript` and `/callreport` work bare (latest call) or with a call ID.

## 0.34.0 — 2026-11-09 — a Drive folder you drop files into, saving what the assistant writes, encryption at rest (library, part 3)

- **Drive inbox.** `/library drive inbox set FOLDER_LINK` copies the files in one Drive folder into the library (source Drive, collection `drive`) and keeps checking every five minutes: ten files a check, changed files again, Google Docs/Sheets/Slides as text/CSV, no sub-folders, 25 MB cap. `new` leaves the files already there out. It reads Drive with the read-only tool the document reader already uses, so no new Google permission and nothing written to Drive; it refuses the mirror's own folder so the mirror and the inbox can never feed each other. `/library drive inbox status|pull|pause|resume|off`, and a card on the Library tab.
- **Save what the assistant writes.** `/library outputs on` (off by default) adds the model tool `library_save_output`: a report, plan or draft the assistant wrote is saved to the `assistant` collection, marked as its own writing, never pinned, never used by packets, 10 a day, with card and key shapes scrubbed. Ordinary chat only. You get a line and an Activity entry for each save.
- **Encryption at rest.** `/library encrypt on` seals every stored original with AES-256-GCM under a key in a separate file; existing files are converted, `off` converts back, `rotate` makes a new key. Fails closed (no package, no key, wrong key, tampered file). Does not cover the search text. **Back the key up** (`libcrypt.py export`). Needs `python3-cryptography` (added to the installer; existing servers: `sudo apt-get install -y python3-cryptography`).
- Originals are now read through the library (`original_bytes`) by the Drive mirror, downloads, attachments and picture descriptions, so all of them work with encrypted files.
- Tests: `test_library_inbox.py`, `test_library_outputs.py`, `test_library_encrypt.py`, `library-drive-inbox.test.mjs`, `library-outputs.test.mjs`, and dashboard cases. New owner actions `library_inbox`, `library_encrypt`; new model tool `library_save_output` (connector `library` 0.3.0; the policy files are regenerated).
- Not verified against a live box: the exact `gog drive ls --parent` output (the parser accepts the usual shapes and falls back to `drive search`); run `/library drive inbox set` and `/library drive inbox pull` once and check `status`.

## 0.33.2 — 2026-11-09 — pictures you can search, a Drive copy, email attachments (library, part 2)

- **Pictures are described so you can find them.** A picture you send (JPEG, PNG, GIF, WebP) is described once by the vision model in about 80 words, with any visible text transcribed, and becomes searchable like a document ("the whiteboard from Tuesday", "the receipt with the 42 USD total"). The description is scrubbed of card, key, password and Social Security numbers, is checked for health values like any text, and never says who a person is. The original is stored unchanged. Limit: 100 pictures and $0.50 a day; over the limit a picture keeps its name and date and is described the next day; a failed try is repeated later (three tries). `/library caption on|off`, also on the dashboard.
- **Optional copy in your Google Drive.** `/library drive on [ACCOUNT]` copies each original into a "PROCURATOR Library" folder in your own Drive, one subfolder per collection, using the Google sign-in you already connected (the narrow `drive.file` scope: PROCURATOR sees only what it created, so files you drag in by hand are not visible to it). The server stays the source of truth. An upload that may have reached Google without an answer is checked by the file's hash before any retry, so there is never a second copy; failures back off (1 min, 5, 30, 2 h) and give up after six tries with at most one Telegram line a day; a Google sign-in that needs renewing pauses the mirror and keeps the queue. Deleting a library item moves its Drive copy to the Drive trash (never a permanent delete); changing its collection moves it. Health-labeled files stay on the server unless you say `/library drive health on`; camera and presence files never leave. `/library drive status|sync|pause|resume|off` (turning it off leaves existing Drive copies alone). The Library tab shows the state, a Drive status per file, and "Copy existing files now".
- **Email attachments the assistant opens can be kept too.** `/library save attachments on` (off by default): an attachment opened with `gmail_attachment_read` is also saved to the library, collection `email`, source Email, without a Telegram line; the assistant is told it was saved so it can say so. Files that cannot be read as text are kept as originals.
- Tests: `test_library_captions.py`, `test_drive_mirror.py` (fake Google Drive), more broker, dashboard and plugin tests.
- The `/meter` page does not show caption cost yet; the Library tab and `/library` show today's caption count and spend.

## 0.33.0 — 2026-11-09 — the library saves what you send

- **Every file you send the assistant in Telegram is saved to your library automatically**, the way ChatGPT keeps uploads. Documents, saved emails (.eml, with their attachments as parts), PDFs, text, CSV and chat exports are indexed and searchable; pictures, spreadsheets and other binaries are kept as originals without text (`kept without text`); voice notes and video are not saved. One copy per file: sending it again only notes that it arrived again. A locked email (rights-protected or S/MIME) is kept and says so.
- **One Telegram line per message** says what was saved (`📚 Saved to your library: …`, `· 1 already there`, `· locked, kept without text`) and any file that could not be saved, with the reason (too large, not enough disk, unsupported type). `/library quiet on` hides the saved line; refusals always show.
- **Owner controls.** `/library auto on|off`, `/library recent [N]`, `/library quiet on|off`, `/library collection NAME` (where autosaved files go; default `uploads`). The dashboard Library tab shows the same switches, filters by source (Telegram, Dashboard, Drive, Email), shows the status of each file and how often it was sent again, downloads the original, and deletes or moves several files at once.
- **The assistant can find and reuse what you sent.** New read tools `library_recent` ("the file I sent earlier") and richer `library_list` filters (source, kind, since, paging). New draft tool `library_attach` copies a saved picture, MP4/MOV or PDF into the media store and returns a media ref for `mail_create_draft` attachments or `social_post_draft`; you approve the exact file by its hash as before. Other file types and health-labeled files cannot be attached from chat. The assistant cannot save, change or delete library items.
- **Safety.** `library_capture` and the settings and bulk actions exist only on the owner socket; the model socket refuses them. The inbox copy is always deleted. Only files the gateway saved for the owner's own chat are read (media folder only, no links, 25 MB, ten per message); missions, web tasks and other sessions never trigger a save. A disk guard stops saves when the volume is nearly full.
- Corrected the capability card and support text, which still said attachments in sent email were not available (mail drafts have taken media refs since 0.27.0).

## 0.32.4 — 2026-11-09 — sign-in links that work, readable send receipts

- **Dashboard sign-in links survive previews.** Opening `/login/<token>` used to spend the link, so Telegram's link preview, in-app browser prefetch or Safari preloading could use it before the owner tapped ("expired or was already used" on a fresh link). Opening it now shows a Sign in button; only that same-site POST spends the link and sets the cookie.
- **Private site sign-in links always drive a cloud browser.** After `/weblane SITE cloud`, the browser still open for the site could be the PC's; the sign-in link reused it and the page showed "no web live view". Sign-in links now skip a PC browser and start a fresh cloud sign-in (`site_connect` opens with `browser: cloud`), and the owner's `/weblane SITE cloud` rule now wins over an earlier sign-in at the PC when a saved login opens.
- **`/mailsend` confirmation is written for a person.** It used to paste the raw receipt (the iCloud relay's JSON, Gmail's message id) into Telegram. It now lists the subject, recipients, your own copy, any refused addresses and the time the server accepted it, with the draft id as a reference.

## 0.32.3 — 2026-11-09 — files sent in Telegram are read in full

- **Documents the owner sends in Telegram are read whole.** The gateway only showed the model a preview of a sent file (a saved email came through as raw encoded MIME) and the messaging tool profile has no file tools, so the assistant could not open three emails sent as .eml files. New read-only tools: `owner_file_read` reads a sent file by its path or by part of its name, with the same extraction as Drive and Gmail (saved emails decoded with their forwarded messages, Word and text attachments, PDF including scans by OCR, Word, text/CSV), in pages with a sha256; `owner_files_recent` lists the files on the server, so the assistant checks before saying a file did not arrive. A hook steers messages that carry or mention files to the tool.
- **Saved emails:** PDFs attached to an .eml are read inline (text layer); Microsoft rights-protected (message.rpmsg / Office 365 encrypted) and S/MIME or PGP emails now say plainly that the content is locked to the recipient and what the owner can send instead; an old-format .doc/.xls/.ppt gets its own note.

## 0.32.2 — 2026-11-09 — ChatGPT chats read whole, in order

- **Chats are read once, whole, and paged from that copy.** `read_chat` used to reopen the chat for every page; ChatGPT loads long chats lazily, so each page came from a different rendering and the agent saw overlapping or missing turns ("the reader returned overlapping portions"). The reader now takes the conversation from the same data the ChatGPT page loads for itself (no extra requests, nothing typed), keeps every turn of the current branch in order with its date, and the server keeps that copy for an hour: every page has the same sha256 and follows on exactly. `refresh: true` re-reads a chat the owner has added to. When the conversation data is unavailable, the page is scrolled until the turn count stops changing, and an incomplete read is flagged instead of presented as whole.
- **Transcripts start with a header**: title, started, last activity, number of turns, and the **files attached in the chat** (by name; their contents are not in the transcript, so the agent looks for them in project files, email or Drive instead of guessing).

## 0.32.1 — 2026-11-09 — saved emails are readable

- **Saved emails (.eml) in Drive or attachments are decoded.** They were read as plain text, so a base64 or quoted-printable body came through unreadable. The document reader now parses them: headers, the body (plain text, or HTML converted), forwarded/attached emails in full, Word and text attachments inline, other attachments listed. Outlook `.msg` files get a clear note (forward the email or save it as .eml).

## 0.32.0 — 2026-11-09 — verified pull requests, the spec interview, long-horizon builds (PROCURATOR-X)

- **Every PR arrives verified.** The coding agent writes one executable check per acceptance item (`.procurator/checks/NN-*.sh`); the builder runs them and the repo's tests, then a **second agent reviews the diff read-only** (`review: auto` = the other installed agent; `claude`, `codex` or `off`; `review_model`) and answers approve / request changes with issues. Anything that fails goes back to the implementer (`verify_rounds`, default 2) before the pull request opens. The PR body carries a Verification section: acceptance table, tests, the review and, when the repo has a `preview` command configured on the builder, **screenshots** of the changed app captured with headless Chrome into `.procurator/evidence/`. BUILD READY, `build_status` and the dashboard show the same.
- **The spec interview.** Coding packets in the Packet Composer follow a five-question interview (repo and change; paths and what not to touch; checkable acceptance items; model, reviewer and time limit; what the agent must know) and render a **BUILD.md**; vague acceptance items are flagged. Saving writes the file to the build store and `/buildfrom SLUG` sends the BUILD REVIEW. Template: `config/BUILD.example.md`.
- **Long-horizon builds.** Builders poll the pull requests they opened (`gh pr view`, every 5 minutes for three weeks) and report merges; a packet step can wait with `awaiting merge:<build id>` and becomes eligible when the owner merges, so a feature can be delivered as a chain of reviewed PRs over days. Telegram says when a build's PR was merged or closed.
- Builder worker 1.5.0 (`checks`, `review`, `verify_rounds`, `check_timeout_s`, `tools.chrome`, per-repo `preview`), relay 1.5.0 (`verification`, `pr_state`, `merged_at`, builder `models`/`live`).

## 0.31.0 — 2026-11-09 — live builds (PROCURATOR-X)

- **BUILD.md packets.** `build_prepare` accepts the owner's Markdown packet (`markdown=`): front matter for repo, base, agent, model, builder, paths and time limit; `# title`, `## Goal`, `## Acceptance` bullets. Template in `config/BUILD.example.md`; guide in `docs/builds.md`.
- **Model choice.** A packet names the model; the builder passes it to `claude --model` or `codex -m`, and can restrict and default it (`models`, `default_models` in its config).
- **Follow it live.** The builder streams what the agent says, edits and runs (Claude Code stream-json; Codex `--json`); the relay keeps `progress/<id>.jsonl`; Telegram gets a digest every two minutes, `/buildlog ID` the last twenty entries, the dashboard build page a live log.
- **Steer and answer.** `/buildnote ID text` reaches the agent within seconds as "OWNER: …". When the agent needs a decision it replies `QUESTION: …`, the build goes to *waiting_owner*, the owner gets a **BUILD QUESTION** message at once, and their note resumes it; waiting time does not count against the limit; after the builder's `wait_minutes` the agent is told to use its judgement and finish.
- Builder worker 1.4.0, relay 1.4.0 (`notes/`, `progress/`, status `waiting_owner`, status-change timeline). Standard edition unchanged.

## 0.30.0 — 2026-11-08 — first public source

- **Editions.** PROCURATOR (standard) and PROCURATOR-X (adds the coding orchestrator) from one tree: `"edition": "x"` on connector manifests, `install.sh --edition`, `PROCURATOR_EDITION` honoured by the brokers and the plugin gate; x-only tools refuse on a standard box and are absent from its capability card.
- **De-personalized runtime.** Owner id from `PROCURATOR_OWNER_ID` / `config/owner.json` (no literals), mail accounts from the Accounts store, public base URL from `PROCURATOR_PUBLIC_BASE`, host from `PROCURATOR_HOST`; service, socket and state names `procurator-*`; install dir `/opt/procurator`.
- Repository files: LICENSE (Apache-2.0), NOTICE, SECURITY, CONTRIBUTING, CODE_OF_CONDUCT, RELEASE.json, config examples, CI (tests, derived files, hygiene), website (`site/`).
- **Lay-person install (Tier 1).** The installer adds HTTPS (Caddy; a free `<ip>.sslip.io` name when there is no domain) and prints a one-time **browser setup link**: model key, Telegram bot, and tap-to-pair (`t.me/<bot>?start=<one-time code>`; whoever presses Start becomes the owner — `config/owner.json`, `PROCURATOR_OWNER_ID` and a Telegram allow-list are written, no pairing code). Privileged steps run in a root one-shot unit (`procurator-setup.path`) so the web broker stays sandboxed. `connect-accounts.py` does the same in the terminal. New **Setup** tab; numbered app-password walk-throughs and clearer errors on **Accounts**; Apple app passwords accepted with or without dashes.
- **Welcome interview.** After setup, the bot asks what to call the owner, their pronouns (he/him, she/her, they/them), city, work, what they want help with and their main email; every turn then carries the owner's name and pronouns. Built-in prompts now say "the owner"/"their". `/welcome` redoes it.
- **Gateway configuration on fresh installs** (`bin/configure-gateway.py`): plugins loaded with hooks allowed, every declared tool allow-listed (experimental modules off), agent defaults, DuckDuckGo search, daily reset, unused bundled skills off. Telegram setup also sets owner-only commands, no link previews and table-friendly formatting.
- Export tooling: `bin/export_release.py` (allow-list, renames, reviewed rewrites, overlay, denylist gate).

## 0.29.0 — 2026-11-08 — Apple and Google accounts
- Dashboard **Accounts** tab: one email + app password per account, verified live (IMAP, SMTP, CalDAV, CardDAV); secrets 0600; service chips.
- `icloud_dav.py` (stdlib CalDAV/CardDAV); tools `accounts_list`, `calendar_apple_events`, `contacts_apple_search`, `calendar_apple_create_event`.
- Google OAuth provider with sensitive scopes only; `bin/set-oauth-client.sh`; `bin/install.sh` box bootstrap.

## 0.28.0 — contracts library live · 0.27.0 — public posts and contracts · 0.26.0 — wellness coach · 0.25.0 — connector gate and health module
- Deny-by-default connector manifests (risk classes, policy file, plugin gate), hard-block policy file, health grants and taint checks, coach and nutrition estimates (pending clinician review), public posting with audiences, contracts library.

## 0.24.x — Packet Composer · 0.23.0 — health module · 0.22.0 — health portal and mock EHR
- Composer: guided chat that writes task packets; per-step approvals; Composer bench.
- Health logistics: visits, refills, portal paperwork under explicit grants; synthetic EHR and pharmacy for tests.

## 0.20.x – 0.21.x — browsing beyond the plan
- Task-level approvals for web errands (`/webtask`), no-double-submit guard, live frames and takeover, compat battery, home-PC browser lane, whole-document reading, support and memory tools.

## 0.16 – 0.19 — browsing build plan phases
- Cloud browser lane, site rules, saved logins the owner performs, form filling, booking limits, page-vision checks, bench and regression suites.

## 0.9 – 0.15 — foundations
- Telegram owner channel, mail broker (Gmail, iCloud), voice (Twilio + realtime), task packets (missions), dashboard and orchestrator, approvals bound to content hashes, activity ledger, usage meter and model switching.
