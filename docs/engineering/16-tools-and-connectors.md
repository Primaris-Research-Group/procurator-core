---
title: Tools and connectors
product: core
release: 0.57.5
status: reference
audience: engineer
---
# Tools and connectors

A **connector** is one JSON manifest that describes an integration: how it signs in and every tool it gives the model, each with a risk class. PROCURATOR 0.57.5 ships 41 ([Connectors](../../integrations/web/connectors/)). The broker, the plugin gate in all three plugins, and the tests all read the same manifests, so a tool exists only if a manifest declares it.

## The manifest (version 2)

```json
{
  "manifest_version": 2,
  "id": "browser",
  "version": "1.0.0",
  "title": "Web browser (cloud and home PC)",
  "description": "Public and signed-in web tasks through the private broker; final actions need the owner's hash-bound approval.",
  "class": "general",
  "source": "core",
  "plugin": "procurator-web",
  "auth": {"type": "owner_signin"},
  "tools": {
    "web_browser_open": {"risk": "read", "note": "opens a page; nothing is submitted"},
    "web_browser_close": {"risk": "own_write"},
    "web_task_prepare": {"risk": "external", "outbound": true, "destination": "url", "audience": "person"}
  },
  "actions": {"web": ["…the broker actions this plugin may call on the tools socket…"]}
}
```

### Connector fields

`id, version, title, description, class (general|health), source (core|pack), plugin, auth {type, scopes}, tools, actions {web|mail: […]}, accounts (single|multiple), rate_limit {per_hour, per_day, cooldown_s}, events […], inbound {types, signature, headers}, min_data and fixtures (health), sha256 (pack), setup, notes`.

`actions` lists every broker action the plugin may call on the model-facing socket for this connector; the broker refuses any other (deny by default). Owner commands use the owner socket and are not listed.

### Tool fields

| Field | Values | Rule |
|---|---|---|
| `risk` | `read`, `draft`, `own_write`, `external`, `public`, `owner` | Required. Packs cannot declare `owner` tools. Meanings: [Approvals and risk classes](08-approvals-and-risk-classes.md#risk-classes) |
| `outbound` | true / false | Text may leave; checked against labels (health) before it does |
| `audience` | `public`, `workspace`, `person`, `self` | Required on outbound, external and public tools. External means person; public means public or workspace. Health connectors never reach public or workspace |
| `destination` | argument name | The recipient (email, phone, URL, browser session) |
| `account` | argument name | Required on outbound tools of a multi-account connector; bound into the approval hash |
| `media` | argument name | Media references; each file's SHA-256 is bound into the approval hash |
| `rate_limit` | `{per_hour, per_day, cooldown_s}` | Per account, enforced by the broker before the provider call |
| `effect` | `data` (default), `physical` | Physical tools also need `safety_tier` (`comfort`, `access`, `safety`) and `confirm: readback` |
| `bounds` | `{param: {min, max, enum, window}}` | Limits for standing grants |

### Policies the broker derives from these fields

- Labels (`health`, `presence`, `camera`) never reach a public or workspace audience; presence and camera reach only you.
- Public and workspace tools get the publish preview (account, visibility, media hashes, exact text) and `/postsend`.
- Physical tools: comfort actions run inside a standing home grant; access actions always need `/homeapprove` and never come from packets, schedules, the Composer, MCP requests or events; safety actions that disable, mute or remove are refused.
- Mail sent to a person copies you by default (`/mailautocc`).

## Adding a tool

1. **Write the tool** in the plugin (`integrations/*-plugin/*.mjs`) and its broker action (`integrations/web/*.py` or the mail broker). The broker action must check its own arguments: never trust the plugin.
2. **Declare it** in a connector manifest with its risk class (and `outbound`, `audience`, `destination` where they apply). Add the broker action to `actions`.
3. **Regenerate the policy** the plugins read:
   ```bash
   python3 integrations/web/connectors.py policy integrations/web-plugin/connector-policy.json
   cp integrations/web-plugin/connector-policy.json integrations/mail-plugin/connector-policy.json
   cp integrations/web-plugin/connector-policy.json integrations/voice-plugin/connector-policy.json
   ```
4. **Allow it in the gateway.** The gateway offers the model only tools on its allow-list. That list comes from `contracts.tools` in the plugin's `openclaw.plugin.json` (for the web plugin, `integrations/web-plugin/openclaw.plugin.json`); add the tool there.
5. **Give it to agents** that should have it: through the connector's access level in each agent, or `tools.add`.
6. **Test it**: the broker action, the plugin, and the inventory (`node bin/manual-inventory.mjs` regenerates `manual/inventory.json`; the manual test fails when a registered tool or command is undocumented).
7. **Document it** in the manual topic that covers it. See [Write a manual topic](19-writing-a-manual-topic.md).

If the tool sends, posts, calls, submits or pays, it is `external` or `public` and its content is bound into the approval hash. Do not add a second approval path.

## Extension packs

A manifest with `source: pack` and a `sha256` can be loaded from outside the core repository. Packs cannot declare `owner` tools or health connectors. Loading third-party packs from a registry is **Not in this release**.
