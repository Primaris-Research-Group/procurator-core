---
title: "PROCURATOR documentation"
level: reference
home: true
---
<div class="pc-hero" markdown>
<div class="pc-kicker">Developer documentation · release @RELEASE@</div>

# A local, autonomous, and auditable <em>open-source AI agent.</em>

<p class="pc-lede">PROCURATOR does the administrative work of a professional life: it works your mail, signs in to your portals, fills the forms, makes the calls and runs long research in the background. It runs on your own server and your own computers, and every action that leaves your hands waits for an approval bound to the exact content, checked outside the model. These pages cover installing it, using it, fixing it and building with it.</p>
</div>

## Where things stand

Every feature on this site carries the proof level the product's own manual gives it. **Proven** means it worked live on real accounts and real machines; **Tested** means automated tests and the browsing lab pass, but it has not run live yet. [The full table](../start/proven.md) says what the evidence is for each row.

<!-- STATUS_SUMMARY -->

## Start here

<div class="pc-grid" markdown>
<a class="pc-card" href="../start/index.md"><strong>What it is</strong><span>The parts, the editions, the licence and what it is built on.</span></a>
<a class="pc-card" href="../setup/requirements.md"><strong>Requirements and costs</strong><span>A small Ubuntu server, a model key, a chat bot, optional computers for browsing.</span></a>
<a class="pc-card" href="../setup/install.md"><strong>Install in 20 minutes</strong><span>Two lines on a new server, a setup link, then one installer for each Mac or PC. No terminal after that.</span></a>
<a class="pc-card" href="../setup/downloads.md"><strong>Download the installers</strong><span>PROCURATOR for Mac and for Windows: join with a code from your dashboard and one approval on your phone.</span></a>
<a class="pc-card" href="../setup/spanish.md"><strong>En español</strong><span>Instale y use PROCURATOR en español. How to choose the language, and what is still in English.</span></a>
<a class="pc-card" href="../setup/index.md"><strong>The setup guide</strong><span>Accounts, keys and passkeys, several computers, and a household where each person has their own assistant.</span></a>
<a class="pc-card" href="../use/index.md"><strong>Use it</strong><span>The user guide: the same pages the assistant answers "how do I…" from.</span></a>
<a class="pc-card" href="../troubleshoot/index.md"><strong>Troubleshoot</strong><span>Symptoms, messages, known issues in this release and runbooks.</span></a>
<a class="pc-card" href="../engineering/index.md"><strong>How it works</strong><span>Architecture, approvals, browsing, agents, languages and data.</span></a>
<a class="pc-card" href="../engineering/security-model.md"><strong>Security</strong><span>The trust boundaries, the known gaps and how to report a problem.</span></a>
<a class="pc-card" href="../engineering/remote-mcp-connector.md"><strong>Build with it</strong><span>The MCP connector, the dashboard API, custom agents, tools and site kits.</span></a>
<a class="pc-card" href="../engineering/contributing.md"><strong>Contribute</strong><span>The ground rules, the code map, the test suites and the release process.</span></a>
</div>

## This release in numbers

| | |
|---|---|
| Release | **@RELEASE@** (browser worker @WORKER@, driver @DRIVER@) |
| Chat commands | @COMMANDS@, every one documented in [Commands](../reference/commands.md) |
| Model tools | @TOOLS@, each declared by one of @CONNECTORS@ [connectors](../reference/connectors.md) with a risk class |
| Built-in agents | 12, listed in [Built-in agents](../reference/agents.md) |
| What it never does | Solve CAPTCHAs, open a bank or brokerage you have not opened to it, or act outside without your approval. See [Principles](../engineering/security-model.md#principles) |

!!! note "What these pages do not cover"
    PROCURATOR-X (code builds on your own machines), an add-on in its own repository with [its own pages](https://procurator.primaris-research.org/x/) and [user guide](https://procurator.primaris-research.org/x/guide/); and anything still on a development branch, such as the platform kits for patient portals, HR systems and grocery delivery. One design being built is described ahead of its release, and says so: [two agents with shared context](../engineering/two-agents-shared-context.md). Where you would look for one of them, the page says **Not in this release**. The household pages of the setup guide say **Not proven** until a member has been added by following them as written.
