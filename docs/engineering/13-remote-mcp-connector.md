---
title: Remote MCP connector
product: core
release: 0.57.5
status: not proven
audience: engineer
---
# Remote MCP connector

PROCURATOR can act as a remote MCP server for AI apps such as Claude, ChatGPT and Gemini. An app you connect can search and read your PROCURATOR memory, save a conversation into it, and queue a task that starts only after you approve it in chat.

> **Proof level: Not proven.** Built and covered by unit tests (release 0.56.1 ships `connector_http.py` 0.51.2). A first live connection is not recorded yet.

## Connect an app

The address is `https://<your-domain>/assistant/mcp` (Streamable HTTP, JSON responses, stateless).

- **Claude:** Settings › Connectors › Add custom connector, with that URL.
- **ChatGPT:** Settings › Apps › Developer mode › Create, with the same URL and OAuth.

The app opens a consent page on your server. Approve it with your **passkey** (Face ID or Touch ID). The dashboard cookie is never used for this.

Manage connections in chat with `/connector`: list them, revoke one, `/connector off` (the endpoint answers 503 at once), and `/connector matter NAME on|off` to let apps see one matter's items.

## The tools

| Tool | What it does | Limit per connection per day |
|---|---|---|
| `search` | Searches your memory index: 8 hits of up to 300 characters | 300 |
| `fetch` | Reads one item, 8,000 characters at a time, paged | 100 |
| `save_to_procurator` | Saves a conversation into PROCURATOR's AI chat store (source "saved"), up to 60,000 characters | 20 |
| `request_task` | Queues a task. **It does not start** until you send `/mcprun ID` in chat | 20 |
| `task_status` | Checks one queued or running task | 300 |

### With Handover on (0.57.2)

Handover (off by default; Settings › Handover, passkey) adds tools for continuing PROCURATOR's research in the app and sending work back. Each connected app sees them only as far as the owner grants (`/connector grant ID all|tasks|memory|research|return`).

| Tool | What it does |
|---|---|
| `handover_list`, `handover_open`, `handover_read` | Lists the packs handed to this app, opens one, reads its parts (findings, trail, sources, report, verifier's notes) |
| `tasks_list`, `task_get` | The tasks the app may see, and one in full |
| `memory_overview` | What memory holds, without its contents |
| `research_search` | Searches the research trail and ledger the app may see |
| `handover_return` | Sends the app's work back. It is stored as outside work, labelled with the app, never acted on |

**Never available to a connected app:** anything health-labeled (checked again on every result; it fails closed), the items of a matter unless you turned that matter on, credentials, and any action that sends, calls, books or buys. Every call is logged with the tool, the time and a short note. The assistant itself cannot create, list or revoke connections; those actions are yours only.

## Authorization

OAuth 2.1 as the MCP authorization specification (revision 2025-11-25) describes:

| Piece | Behaviour |
|---|---|
| Discovery | Protected-resource metadata (RFC 9728) and authorization-server metadata (RFC 8414; OpenID-style paths too) |
| Client identity | A Client ID Metadata Document, fetched only from `claude.ai`, `claude.com`, `chatgpt.com` and `openai.com`; or Dynamic Client Registration (RFC 7591), at most 30 a day. Every client is public (no secrets) |
| Code flow | PKCE S256 required; authorization codes are single-use and live 60 seconds; the `iss` parameter is returned (RFC 9207) |
| Consent | A fresh passkey assertion bound to that exact authorization request |
| Access tokens | 1 hour |
| Refresh tokens | 30 days, rotated on every use. A rotated token used again within 60 seconds (a client retry) gets a new pair and the superseded pair is deleted; used again later, the whole connection is revoked and you are told |
| Storage | Tokens are stored as SHA-256 hashes only |
| Protocol versions | 2025-11-25, 2025-06-18, 2025-03-26 |

The server listens on loopback (`127.0.0.1:3347`) inside the web broker; the TLS proxy forwards `/assistant/mcp`, the OAuth paths and the discovery documents to it.

## Local: queue tasks over SSH

For Claude Code or another local client with SSH access to your server, `bin/procurator-mcp.py` serves `request_task` and `task_status` over stdio (the `mcp-server` connector). Tasks it queues also start only after `/mcprun ID`.

## Building against it

- Treat every result as data from the owner's private store. Do not cache it outside the app's own conversation.
- A tool call over its daily limit returns a tool error that says so; limits reset at midnight UTC. When the owner turns the connector off, every request gets `503`.
- A task you queue returns an id; poll `task_status` with it. The owner may never approve it.
