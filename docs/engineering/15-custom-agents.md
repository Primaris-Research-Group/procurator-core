---
title: Custom agents
product: core
release: 0.56.1
status: tested
audience: engineer
---
# Custom agents

An agent is a JSON file that decides how a background task is run: what it takes on, which tools at which level, which models, with what checks and within what budget. Twelve ship with PROCURATOR ([Built-in agents](../../integrations/web/agents/builtin/)); you can add your own. How agents fit into the work engine is in [Agents and background work](10-agents-and-background-work.md). Status: **Tested** (agents and their tuning run inside every background task; custom agents are covered by unit tests and the selection bench).

## Three ways to make one

1. **The agent builder**, on the dashboard's Agents page. Describe the agent in plain words. A guided session drafts it through structured tools only (it never writes the file as text), asks at most three questions, and shows you the whole draft. Nothing is saved until you press Save, and a saved agent starts **disabled**.
2. **Import** a JSON file on the same page.
3. **Copy a built-in** and change it.

Every custom agent passes the same checks a save does, then the **selection check** before you can enable it.

## The file (schema 1)

A shortened built-in, for shape:

```json
{
  "schema": 1,
  "id": "legal",
  "name": "Legal",
  "origin": "builtin",
  "version": 2,
  "use_for": "Legal matters: research, fact tables, timelines, deadlines and drafts …",
  "not_for": "Filing, signing or settling anything; contacting a party for the first time without the owner.",
  "rules": ["Research and drafts only.", "Never files, signs or settles."],
  "instructions": "You work for one owner. Approvals are theirs …",
  "read_first": ["the matter fact sheet (matter_get)"],
  "lead": {"model": "opus", "effort": "high"},
  "helpers": {"max": 3, "model": "sonnet", "effort": "medium", "agent": "document-analyst"},
  "verifier": {"mode": "always", "model": "other-family", "checks": "Each statement against the fact table and its source."},
  "tools": {"connectors": {"memory": "draft", "documents": "read", "gmail": "draft", "browser": "read"}, "add": [], "remove": []},
  "privacy": {"health": false, "memory": "on", "machines": "any", "branch_chats": true},
  "limits": {"budget_usd": 8.0, "max_legs": 6},
  "tuning": {"effort": ["high", "max"], "helpers": [0, 3], "budget_usd": [3, 30]},
  "select": {"kinds": ["legal"], "steps": [], "auto": true},
  "model_notes": {"anthropic": "…", "openai": "…", "google": "…"}
}
```

| Field | Meaning |
|---|---|
| `id`, `name`, `version` | A lowercase id (letters, digits, dashes); custom agents cannot take a built-in's id |
| `use_for`, `not_for`, `rules` | What it takes on, what it refuses, its short rules. Shown to you and used by selection |
| `instructions` | Your instructions to the agent's sessions. They cannot change approvals, permissions, credentials or limits in code |
| `read_first` | What the agent reads before it starts |
| `lead` | Model (a name from the model catalog) and effort |
| `helpers` | Up to `max` helpers; helpers get only the read-class tools of the lead |
| `verifier` | `mode`: `off`, `auto`, `always` or `code`; `model: other-family` runs it on a model from another provider: a GPT verifier (GPT-6.2 Sol, then Gemini Argon) for a Claude lead; for any other lead Claude Opus at high stakes and Claude Sonnet otherwise (0.56.3), each falling back to the next when the gateway refuses it. Never the lead's own model; Anthropic only on a health task. Models must be on the gateway's `agents.defaults.models` list (`bin/agent-models-config-update.py`) |
| `tools.connectors` | Connector id → highest access level (`read`, `draft`, `own_write`, …). The connector gate refuses everything else. `add` and `remove` adjust single tools |
| `tools.layer_connectors` | Connectors of an add-on (for example PROCURATOR-X's `builds` for the Coding agent): used where the add-on is installed, simply absent elsewhere, so the agent loads in core either way |
| `privacy.health` | `true` allows health connectors and data; then **every role must run on an Anthropic model**, checked at save, selection, override and each leg. Adding a health connector sets this for you |
| `limits` | Budget per task in dollars, and the most legs |
| `tuning` | The range the tuner may move effort, helpers and budget within |
| `select` | The task kinds and step words that pick it; `auto` lets selection choose it without you naming it |
| `model_notes` | One line per provider family, added to its prompt |

## The selection check

Selection runs in code, so a new agent must not steal work from another. The check runs the shipped **selection bench** (24 requests) through the real selector with your agent present, plus your own examples: requests it **should** take and requests it **should not**. It warns when your agent would take a request that belongs to a built-in, and it passes only when every "should" request picks your agent and no "should not" request does. It costs about 30 small-model calls (roughly $0.35).

## Using it

- `/agents` lists agents; `/agent NAME` shows one.
- `/agentonce NAME` uses it for your next request only; `/agentdefault MATTER NAME` makes it the default for one matter.
- `/job T-12 agent NAME` moves a running task to it.

Export an agent from the dashboard to share it. Someone importing it gets the same checks and the selection check on their own install.
