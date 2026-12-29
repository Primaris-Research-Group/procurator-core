---
title: About this guide
product: core
release: 0.58.8
status: reference
audience: engineer
---
# Engineering guide

How PROCURATOR is built, kept safe, tested and released: for operators, contributors and the coding agents that work on it (`AGENTS.md` points here).

| Chapter | What it covers |
|---|---|
| [1. Architecture](01-architecture.md) | The parts and the path of a request, an approval and a browser step; where state lives |
| [2. Security model](02-security-model.md) | Trust boundaries, the one approval path, untrusted text, the vault, failing closed, principles, the release gates |
| [3. Computers and the household](03-machines.md) | Browser workers, the relay, routing, the page watch, several computers, one server per person |
| [4. Add-ons and layers](04-add-ons-and-layers.md) | How PROCURATOR-X plugs into core: the manifest, the layer interface, `install-x.sh` |
| [5. Testing](05-testing.md) | Every suite, the browser battery, the lab, the ship gates |
| [6. Releasing](06-releasing.md) | Versions, the two repositories, the gates a release passes, the developer site |
| [7. Code map](07-code-map.md) | Where each part lives |
| [8. Approvals and risk classes](08-approvals-and-risk-classes.md) | The six risk classes, approval lines and their windows, button classes, limits enforced in code |
| [9. Browsing and the vault](09-browsing-and-the-vault.md) | Lanes, site policy, reading and acting on a page, sign-ins with the vault |
| [10. Agents and background work](10-agents-and-background-work.md) | Tasks, the agent file, the rules around every agent, matters |
| [11. Data and retention](11-data-and-retention.md) | What is kept and for how long, what never leaves, encryption at rest, exports |
| [12. Known security gaps](12-known-security-gaps.md) | The November 2026 review's findings and their state at this release |
| [13. Remote MCP connector](13-remote-mcp-connector.md) | Connecting Claude, ChatGPT and others to your own box; OAuth; the five tools |
| [14. Dashboard API](14-dashboard-api.md) | Sessions, the endpoints, passkey-only actions, the event stream |
| [15. Custom agents](15-custom-agents.md) | The agent file field by field, the builder, the selection check |
| [16. Tools and connectors](16-tools-and-connectors.md) | The manifest, risk classes and audiences, adding a tool |
| [17. Site policy and platform kits](17-site-policy-and-platform-kits.md) | Site modes, the never-list, kits on a vendor's real runtime (Salesforce) |
| [18. Task packets](18-task-packets.md) | The packet format, its keys and step types, the validator, the Composer |
| [19. Writing a manual topic](19-writing-a-manual-topic.md) | Front matter, sections, what the manual test checks |
| [20. Benchmarks and grading](20-benchmarks-and-grading.md) | The live pilot, its method, how runs are graded |
| [21. Languages](21-languages.md) | English and Spanish: one setting, the catalogues, what is never translated, approval rules on pages in Spanish |
| [22. Two agents, shared context](22-two-agents-shared-context.md) | The next version: a second agent for engineering work, and what the conversations share. Not in this release |
| [iCloud on the owner's computers](icloud-assets.md) | The connector switched off by default: tools, pairing, proof matrix, device acceptance, roll back |

**Version 2 of this guide.** Contributing is in `CONTRIBUTING.md` and reporting a vulnerability in `SECURITY.md` at the root of the repository; the developer site shows both.

Diagrams follow the landing page's style. Statements of status use the manual's words: Proven, Partly proven, Tested, Not proven.
