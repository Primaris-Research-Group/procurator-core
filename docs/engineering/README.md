---
title: About this guide
product: core
release: 0.56.1
status: reference
audience: engineer
---
# Engineering guide

How PROCURATOR is built, kept safe, tested and released: for operators, contributors and the coding agents that work on it (`AGENTS.md` points here).

| Chapter | What it covers |
|---|---|
| [1. Architecture](01-architecture.md) | The parts and the path of a request, an approval and a browser step |
| [2. Security model](02-security-model.md) | Trust boundaries, the one approval path, untrusted text, the vault, the release gates |
| [3. Computers and the household](03-machines.md) | Browser workers, the relay, routing, the page watch, several computers, one server per person |
| [4. Add-ons and layers](04-add-ons-and-layers.md) | How PROCURATOR-X plugs into core: the manifest, the layer interface, `install-x.sh` |
| [5. Testing](05-testing.md) | Every suite, how to run it, and what passing means |
| [6. Releasing](06-releasing.md) | Versions, the two repositories, the gates a release passes |
| [7. Code map](07-code-map.md) | Where each part lives |

**Version 1 of this guide.** These chapters are not written yet: the remote MCP connector, the dashboard API and its event stream, task packets, custom agents, tools and connectors (adding one), site policy and platform kits, writing a manual topic, contributing. Until they are, the code comments and `docs/api-v1.md`, `docs/manifest-v2.md` and `docs/editions.md` are the references.

Diagrams follow the landing page's style. Statements of status use the manual's words: Proven, Partly proven, Tested, Not proven.
