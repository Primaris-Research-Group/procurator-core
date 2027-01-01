---
title: "Glossary"
level: reference
---
# Glossary

Agent
:   A JSON file that decides how a background task runs: what it takes on, which connectors at which level, which models, checks and budget. See [Custom agents](../engineering/custom-agents.md).

Approval line
:   The command you send to approve one exact action, for example `/mailsend ID CODE`. Its code is checked against the full SHA-256 of what is about to run.

Broker
:   A service on your server, outside the gateway, that holds credentials and carries out what the model asks for, within the rules. `procurator-web` and `procurator-mail` are brokers.

Card (review card)
:   The message that shows you exactly what an action will do, with a button that copies its approval line.

Cloud browser
:   An optional browser run by a provider, used only for pages that are not sensitive when your computers cannot take them; never for health portals.

Connector
:   A manifest that describes one integration and every tool it gives the model, each with a risk class. See [Connectors](connectors.md).

Gateway
:   OpenClaw, the pinned container that runs the chat channel, the sessions, the model calls and PROCURATOR's plugins.

Lane
:   Where a browser task runs: your Mac, your PC, or the cloud browser.

Lab
:   Brand-neutral test pages that copy hard page patterns, run in a real Chrome, never touching a real website.

Matter
:   A fact sheet for one ongoing affair: facts with sources, deadlines computed by the server, related tasks and calls.

Never-list
:   Sites the assistant never opens: banks, brokerages and payment apps until you open one with `/sitepolicy`, and any site you close.

Owner
:   The one person an install obeys: the chat account that paired with the one-time setup link.

Owner socket
:   The Unix socket your commands and approvals reach the brokers through. Only the gateway process is admitted.

Packet (mission)
:   Long, multi-step work written as Markdown files: a goal, a done-when checklist, steps or journals, a cadence and a budget.

Page watch
:   The worker's check that stops and reloads a page whose scripts run away (processor, memory, or no answer).

Proof level
:   How well a feature is established: **Proven** (worked live on real accounts and machines, date recorded), **Partly proven**, **Tested** (automated tests and the lab pass; not yet live), **Not proven** (built; no successful live run), **Limit** (does not work or is refused on purpose), **Reference** (a guide page).

Risk class
:   What a tool may do: `read`, `draft`, `own_write`, `external`, `public` or `owner`. See [Approvals and risk classes](../engineering/approvals-and-risk-classes.md).

Takeover
:   You take control of the browser yourself (`/webtakeover`, or at the computer), for a bot check or anything you want to do by hand.

Task
:   Background work with an id like `T-12`, run by one agent within a budget.

Tools socket
:   The Unix socket the model's tools reach the brokers through. Only declared actions are answered.

Vault
:   Logins sealed for one of your computers and typed there after you approve the exact sign-in with your passkey. The model never sees the password.

Worker
:   The program on your Mac or PC that fetches browser jobs from the server and drives Chrome with your sign-ins.
