# PROCURATOR dashboard API v1 (0.28.0)

Base: `https://<box>/assistant/dashboard/api/v1/`. The unversioned `/api/` paths answer the same for one release.
Auth: the dashboard session cookie (`procurator_session`), issued by a Telegram link (`/panel`, 30 days) or the Telegram Mini App
(`POST auth/telegram`, 12 hours). Writes need `Content-Type: application/json`, the `X-Procurator-CSRF` header and a same-site Origin.

**There is no approval endpoint.** Sends, posts, calls, bookings, purchases, home access actions and Live reveals are approved only
with Telegram commands. The API returns the pending line and a link back to the chat.

| Method | Path | Returns |
| --- | --- | --- |
| POST | `auth/telegram` `{init_data}` | `{ok, go}` + session cookie. Telegram launch data checked with the bot token; owner's primary channel id; `auth_date` ≤ 5 min |
| GET | `overview` | model, today's usage, budget, packets, builders |
| GET | `devices` | `{devices:[{id, kind, name, provider, room, capabilities, safety_tier, status, last_seen}], counts, untrusted_fields}` |
| GET | `events?since=ID` | `{events:[{id, ts, source, task_id, packet_id, kind, summary, labels, lane}]}`; with `Accept: text/event-stream` a 25-second SSE stream, resume with `Last-Event-ID` |
| GET | `live` | `{watched, frames, recent, approvals, chat}` |
| GET | `live/<task>/frame` | `image/jpeg` (ETag; 304 when unchanged), JSON `{placeholder}` for hidden pages, 204 when no frame. Reading marks the session as watching |
| POST | `live/<task>/reveal` | asks for `/livereveal CODE` in Telegram; nothing is revealed until then |
| GET | `library?collection=` | `{items, collections}` |
| GET | `library/<id>?part=N` | `{item: {text, next_offset, …}}` |
| POST | `library/upload?name=&collection=&use_chat=&use_packets=&pinned=` | body = file bytes (≤ 25 MB) → `{item}` |
| POST | `library/note` `{text, title, collection, pinned}` | `{item}` |
| POST | `library/<id>/update` `{collection, use_chat, use_packets, pinned, title}` | `{item}` |
| POST | `library/<id>/delete` | `{deleted}` |
| GET | `packets`, `packets/<slug>`, `builds`, `usage`, `machines`, `activity`, `settings`, `compose` | as in 0.24–0.27 |
| POST | `oauth/begin` `{provider}` | `{go}` to the provider's sign-in; the callback is `/assistant/dashboard/oauth/callback` |
| POST | `oauth/disconnect` `{grant}` | tokens deleted |

Activity summaries name tools and sites only: never mail bodies, transcripts, page text, typed values or labeled (health,
presence, camera) values. Live frames exist only in memory, only while someone watches, with password, card and one-time-code
fields masked; banks, payment sites and health portals show a placeholder.

## Builds and passkeys (0.44.0, Nov 21 2026)

Reading needs any signed-in session. Every build mutation needs a session signed in with an enrolled passkey, the CSRF header
and this site's Origin, and carries a `request_id` (8–64 of `A-Za-z0-9_-`): a repeated request returns the first receipt; the
same id with a different body is refused. The dashboard files the action; the gateway plugin (the only writer of the build
store) carries it out and answers within a few seconds (`{"pending": true}` otherwise; read it back with
`GET builds/actions/<request_id>`). A conflict (changed plan, moved starting commit, newer question, status changed) is a 400
whose error says so.

| Method | Path | Body / answer |
| --- | --- | --- |
| GET | `builds?page=N` | 25 per page, newest first: `{builds, total, page, per_page}`. Without `page`: the newest 60, as before. |
| GET | `builds/<id>` | one build by id (every retained build, up to 200) |
| GET | `builds/<id>/log` | `{id, status, progress, log_tail}` |
| POST | `builds/prepare` | `{packet, request_id}` → `{id, status, review, go}`: the saved coding packet becomes a build awaiting approval |
| POST | `builds/<id>/approve/begin` | `{hash, base_commit}` → WebAuthn request options bound to this build, plan digest and commit |
| POST | `builds/<id>/approve` | `{request_id, ceremony, credential_id, response, hash, base_commit}` → `{status: "queued"}` |
| POST | `builds/<id>/answers` | `{request_id, question_id, text}`: `question_id` is the open question's id from `GET builds/<id>` |
| POST | `builds/<id>/notes` | `{request_id, text}` |
| POST | `builds/<id>/cancel` | `{request_id, expected_status?}` |
| GET | `passkeys` | enrolled passkeys (label, dates), recovery codes left, how this session signed in |
| POST | `passkeys/revoke` | `{id}` (passkey or recovery session): also signs out the sessions it signed in |
| POST | `passkeys/codes` | new recovery codes (passkey session); the old ones stop working |

Without a session (Origin must be this site, JSON only): `POST passkey/signin/begin`, `passkey/signin/finish`,
`passkey/enroll/begin` (`{token}` from `sudo procurator passkey-link` on the server or the setup page's last step, or a passkey/recovery session), `passkey/enroll/finish`,
`passkey/recover` (`{code}` → a 15-minute session that can only add a passkey). Only ES256 and RS256 passkeys are accepted;
user verification is required. The session cookie is `__Host-procurator` (Path=/, Secure, HttpOnly, SameSite=Strict).

## Sign-in vault (0.45.0, Nov 21 2026)

Design and threat model: `build-plans/vault/remote-sign-in-vault.md`. The server stores and relays SEALED data only; every
body below that carries a login, a password or a code carries it sealed for one home machine (made in the browser by the
Vault page: ECDH P-256 with a one-time key, HKDF-SHA-256, AES-256-GCM, the purpose as associated data). Reading needs any
session; every POST needs a passkey session, CSRF and this site's Origin.

| Method | Path | Body / answer |
| --- | --- | --- |
| GET | `vault` | `{machines, logins, waiting}`: machines with their vault state (`paired`, `not_paired`, `passkeys_changed`, and `waiting.code` while one waits to pair) |
| GET | `vault/requests/<id>` | one sign-in request: site, label, machine, the address it will be typed on, the reason the assistant gave, state |
| POST | `vault/pair/begin` | `{machine}` → WebAuthn options whose challenge is the hash of the pairing request (machine, pairing code) |
| POST | `vault/pair/finish` | `{machine, ceremony, credential_id, response}`: records the machine and leaves the approval for it to verify |
| POST | `vault/machines/remove` | `{machine}`: deletes its sealed copies |
| POST | `vault/entries` | `{id, site, label, login_url, origins, mode: stored|ask, sealed: {machine: blob}}`: https addresses only, at most three |
| POST | `vault/entries/remove` | `{id}` |
| POST | `vault/requests/<id>/approve/begin` | `{once?}` (the password sealed for this request, in ask mode) → WebAuthn options; the challenge is the hash of the exact request |
| POST | `vault/requests/<id>/approve` | `{ceremony, credential_id, response}` → `{state: signed_in|needs_code|failed|refused, message}` after the machine has acted |
| POST | `vault/requests/<id>/code` | `{sealed}`: a one-time code sealed for this request |
| POST | `vault/requests/<id>/decline` | releases the browser on the machine |

Request states: `preparing`, `waiting_owner`, `filling`, `needs_code`, then one of `signed_in`, `failed`, `refused`, `expired`,
`declined`. Limits: 3 minutes to approve; 3 failed sign-ins lock a login until it is saved again; 6 requests per login per hour;
one open request per machine. The assistant's two tools (`web_vault_logins`, `web_vault_signin`) reach the broker actions
`signin_vault_logins` and `signin_vault_request`, which take a site name and return a status word.

## Task-log export (0.56.1, Dec 3 2026)

Reading needs any signed-in session (a Telegram link, the Mini App or a passkey), as every other read and download does; a
recovery-code session is sent to add a passkey first. Nothing is written by these GETs. Module: `integrations/web/dashboard_export.py`.

| Method | Path | Returns |
| --- | --- | --- |
| GET | `export/tasks?from=YYYY-MM-DD&to=YYYY-MM-DD&sources=a,b` | `{rows, total, cut, range_cut, from, to, sources, by_source, columns, max_rows, max_days, notes, summary}`: what the file would hold |
| GET | `/assistant/dashboard/export/tasks.csv?…` (same query) | `text/csv` (UTF-8 with a byte-order mark), `Content-Disposition: attachment` |
| GET | `/assistant/dashboard/export/tasks.xlsx?…` | an Excel workbook: sheet "Task logs" and sheet "About" (range, caps, what is left out) |

`from` and `to` are Eastern days, both included (default: the last 30 days). A range over 400 days keeps its last 400; a file
holds at most 20,000 rows (the newest). Both downloads carry `X-Procurator-Export-Rows` and `X-Procurator-Export-Cut` (1 when a
limit cut the file). `sources` (comma-separated; the downloads also take it repeated, as the page's form sends it): `main`, `task`, `helper`, `verifier`, `browser`, `packet`,
`activity`, `usage`; none or `all` means every source; `none` alone means nothing (a 400). Columns: `time_eastern, source,
row_type, task_id, parent_id, agent, model, status, title, tokens, cost_usd, cost_estimated, duration_min, outcome, note`.
Credentials are redacted, health words withheld (ids, times, status, model and cost stay), and no email body, page text, task
result or report is read. A cell starting with `= + - @`, tab or carriage return starts with an apostrophe.
