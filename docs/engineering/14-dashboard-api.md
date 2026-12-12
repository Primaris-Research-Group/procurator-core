---
title: Dashboard API
product: core
release: 0.57.5
status: partly proven
audience: engineer
---
# Dashboard API

The dashboard is a thin page over a JSON API that you can call yourself, from a script on a computer where you are signed in to the dashboard. It reads almost everything the dashboard shows and changes your own settings. **It cannot approve a send, a call, a booking or a purchase: there is no such endpoint, by design.** Those are approved in chat only.

The dashboard is **Partly proven**: its Dec 3, 2026 battery passed after the fixes in this release, and its security rows have not been run yet.

## Base address and sessions

Base: `https://<your-domain>/assistant/dashboard/api/v1/`. The unversioned `/api/` paths answer the same for one more release and then go.

| Session | How you get it | Lasts | Can do |
|---|---|---|---|
| Chat link | `/panel` in chat sends a one-time sign-in link | 30 days | Read; change settings; library and packets |
| Telegram Mini App | `POST auth/telegram` with the launch data (checked with the bot token; your account only; issued at most 5 minutes earlier) | 12 hours | Same as a chat link |
| Passkey | `passkey/signin/begin` and `passkey/signin/finish` | — | Everything above, plus vault and (PROCURATOR-X) build actions |
| Recovery code | `passkey/recover` with a code | 15 minutes | Only add a passkey |

The session cookie is `__Host-procurator` (Path=/, Secure, HttpOnly, SameSite=Strict). Every write needs `Content-Type: application/json`, the `X-Procurator-CSRF` header and an `Origin` of this site. Passkeys accepted: ES256 and RS256, with user verification required.

## Reading

| Method | Path | Returns |
|---|---|---|
| GET | `overview` | Model, today's usage, budget, packets, machines |
| GET | `attention` | Items waiting for you: `{items, count, blocking, archived_unanswered, at}` |
| GET | `usage?days=14` | Tokens and cost by day, model and source |
| GET | `usage.csv?days=30` | The same as CSV text |
| GET | `activity?days=7&offset=0` | One page of the activity log (up to 400 days back), with paging |
| GET | `browser-week?days=7` | Browser tasks by site: steps, approvals, takeovers, completion, cost |
| GET | `machines` | Server vitals and series, each computer with its worker version, and the worker version this release expects |
| GET | `accounts` | Connected accounts and which services are live (never a password) |
| GET | `settings` | Your settings and privacy switches |
| GET | `devices` | Home devices with status (fields from devices are marked untrusted) |
| GET | `events?since=ID` | Recent events; see [Event stream](#event-stream) |
| GET | `live` | Watched browser frames, recent events, the approval rule |
| GET | `live/<task>/frame` | `image/jpeg` of a live browser (ETag; 304 when unchanged; JSON placeholder for hidden pages; 204 with no frame). Password, card and code fields are masked; banks, payment sites and health portals show a placeholder |
| GET | `library?collection=&source=&limit=&offset=` | Library items and collections |
| GET | `library/<id>?part=N` | One item's text, paged |
| GET | `library/settings`, `library/drive`, `library/inbox`, `library/encrypt` | The status of each library feature |
| GET | `packets`, `packets/<slug>`, `templates`, `compose`, `compose/<id>` | Task packets, the six templates, Composer sessions |
| GET | `agents`, `agents/<id>` | Agents with their settings and versions |
| GET | `vault`, `vault/requests/<id>` | Computers and their vault state, saved logins (no secrets), one sign-in request |
| GET | `passkeys` | Enrolled passkeys, recovery codes left, how this session signed in |
| GET | `export/tasks?from=&to=&sources=` | What a task-log export would hold (rows, caps, columns) |

Downloads outside `api/v1`: `/assistant/dashboard/export/tasks.csv` and `tasks.xlsx` with the same query (UTF-8 CSV with a byte-order mark, or a workbook with a "Task logs" and an "About" sheet; at most 400 days and 20,000 rows; headers `X-Procurator-Export-Rows` and `X-Procurator-Export-Cut`). Sources are `main, task, helper, verifier, browser, packet, activity, usage`.

## Changing your own things

| Method | Path | Body | Does |
|---|---|---|---|
| POST | `settings` | the settings to change | Saves; answers with what changed |
| POST | `library/upload?name=&collection=&use_chat=&use_packets=&pinned=` | file bytes (up to 25 MB) | Adds a library item |
| POST | `library/note` | `{text, title, collection, pinned}` | Saves a note |
| POST | `library/<id>/update`, `library/<id>/delete`, `library/bulk` | fields, or `{items, op}` | Edits, deletes, moves |
| POST | `library/settings`, `library/drive`, `library/inbox`, `library/encrypt` | `{key, value}` or `{op}` | Library features on and off |
| POST | `memory/pin`, `memory/forget`, `memory/folders`, `memory/folders/remove`, `memory/notes/close` | as the page sends | Memory housekeeping |
| POST | `searches/forget` | | Deletes search cards |
| POST | `packets/validate`, `packets` | `{files}` | Checks or saves a packet |
| POST | `packets/<slug>/state`, `/settings`, `/answer`, `/dryrun` | | Pauses or resumes, sets limits, answers its question, asks for a read-only plan in chat |
| POST | `compose`, `compose/<id>/message`, `/preview`, `/save`, `/discard`, `/attach`, `/model` | | Drives a Composer session |
| POST | `agents/new`, `agents/import`, `agents/draft…`, `agents/<id>/settings`, `/reset`, `/restore` | | Custom agents and their settings; see [Custom agents](15-custom-agents.md) |
| POST | `tasks/<id>/agent` | | Changes a task's agent |
| POST | `accounts/…` | | Connects, checks and disconnects Apple and Google accounts |
| POST | `oauth/begin`, `oauth/disconnect` | `{provider}`, `{grant}` | Starts a provider sign-in; deletes a grant's tokens |
| POST | `connector/set`, `connector/revoke` | `{on}` or `{matter, allow}`; `{id}` | The remote MCP connector |
| POST | `devices/revoke` | | Revokes a device token |
| POST | `live/<task>/reveal` | | Asks for a `/livereveal` line in chat; nothing is revealed until you send it |

## Setup, computers, keys and the phone (0.57.4, 0.57.5)

Reading these, and `setup/check`, need any session. Every other `POST` here needs a passkey session, and the ones that grant something also need a fresh passkey assertion bound to the exact request.

| Method | Path | Does |
|---|---|---|
| GET | `setup` | The Setup guide: fifteen parts, each with its state and one next step |
| POST | `setup/check` | Runs the live test of each part (keys, HTTPS, Telegram, mail) |
| GET | `machines/joins` | Computers waiting to be added, each with its pairing code |
| POST | `machines/join` | Makes a join line: one use, 15 minutes |
| POST | `machines/joins/<id>/begin`, `/finish`, `/decline` | Approves a waiting computer with a passkey assertion bound to that join (adds its browser key and pairs its vault), or declines it |
| GET | `keys`, `facts` | Which service keys and form details are saved: names and state, never a value |
| POST | `keys/<name>`, `keys/<name>/remove` | Checks a key with its provider where that is free and saves it; removes it |
| POST | `keys/restart` | Restarts the assistant so a new model key counts (refused during a phone call) |
| POST | `facts/set`, `facts/remove` | Saves or removes one of your details for forms (`owner.phone`, `owner.address`, …) |
| GET | `phone` | The phone line's state: account, number, voice key, text messages, voicemail forwarding |
| POST | `phone/connect`, `phone/numbers` | Connects your Twilio account (checked with Twilio); lists numbers to choose or buy |
| POST | `phone/buy/begin`, `phone/buy/finish` | Buys a number: the assertion is bound to the number and its monthly price, and a change of either voids it |

Changes that need root (the gateway's environment, a computer's key, the phone line) are not made by the web broker itself. It writes a request for the root setup applier (`setup_core.py`), which accepts a fixed list of actions and validates each one.

## Passkey-only actions

These need a session signed in with an enrolled passkey, plus a fresh passkey assertion bound to the exact request:

| Method | Path | Does |
|---|---|---|
| POST | `vault/pair/begin`, `vault/pair/finish` | Pairs a computer with the vault |
| POST | `vault/entries`, `vault/entries/remove`, `vault/machines/remove` | Saves (sealed in the browser for each computer), removes |
| POST | `vault/requests/<id>/approve/begin`, `/approve` | Approves one sign-in: `{state: signed_in\|needs_code\|failed\|refused, message}` |
| POST | `vault/requests/<id>/code`, `/decline` | Sends a one-time code sealed for that request; releases the browser |
| POST | `passkeys/revoke`, `passkeys/codes` | Revokes a passkey (and the sessions it signed in); issues new recovery codes |

A vault request moves through `preparing`, `waiting_owner`, `filling`, `needs_code`, then one of `signed_in`, `failed`, `refused`, `expired`, `declined`. Limits: 3 minutes to approve; 3 failed sign-ins lock a login; 6 requests per login per hour; one open request per computer.

## Event stream

`GET events` with `Accept: text/event-stream` holds a 25-second Server-Sent Events stream. Resume with `Last-Event-ID`. Without that header, `events?since=ID` returns up to 100 events as JSON. Events are kept 7 days. With illustrative values (`ts` is in seconds since 1970):

```json
{"events": [{"id": 1842, "ts": 1796310131, "source": "browser", "task_id": "T-41",
             "packet_id": null, "kind": "step", "summary": "read page on example.com", "labels": [], "lane": "mac"}]}
```

Summaries name tools and sites only: never mail bodies, transcripts, page text, typed values or labeled (health, presence, camera) values.

## Example

```bash
# From a shell where you exported the session cookie and CSRF token from your signed-in browser:
curl -s https://assistant.example.com/assistant/dashboard/api/v1/usage?days=7 \
  -H "Cookie: __Host-procurator=$SESSION"
```

> **Planned.** This table was compiled from the router in the 0.56.1 source. A table generated from the router at build time, so it can never drift, is planned.
