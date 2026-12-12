<p align="center">
  <img src="docs/images/procurator-banner.png" alt="PROCURATOR: a local, autonomous, and auditable open-source AI agent" width="900">
</p>

# PROCURATOR

**Your admin, done. Nothing sent without you.**

PROCURATOR is a self-hosted autonomous administrative agent for professionals. It reads and drafts your mail, keeps your calendar, phones businesses and agencies, fills in web forms on public and signed-in sites, runs long multi-step projects from task packets, and reports to you in Telegram. Anything that leaves your hands — an email, a text, a form submission, a purchase, a phone call — comes back to your phone first as an exact receipt, bound to a hash of the content, and runs only after you tap approve.

It runs on **your own server** (a $12–24/month Ubuntu box) with **your own model keys**, on top of the open-source [OpenClaw](https://github.com/openclaw) gateway. No PROCURATOR cloud, no training on your data, no shared account.

▶ **[Watch PROCURATOR file a real claim in 74 seconds](https://docs.primaris-research.org/procurator/#watch)**

> **Status:** public preview (0.57.5). The safety kernel and its ~2,700 automated tests are mature; the installer, the home-computer workers and multi-computer setups are new and are proven on the developer's own boxes first. Health features are logistics only (appointments, refills, portal paperwork), never medical advice. Not yet independently audited — see [SECURITY.md](SECURITY.md).

## What it looks like

<p align="center">
  <img src="docs/images/procurator-in-chat.png" alt="Three phone screens in a chat app. 01: the owner sends an invoice photo and asks for a claim; PROCURATOR reads the invoice back for checking. 02: the owner approves the vault sign-in with Face ID and gives the site's verification code. 03: the browser task is done and the final Submit card waits for the owner's approval." width="900">
</p>

Illustrations with demo data in a generic chat app, modeled on a live run of Dec 3, 2026: an insurance claim filed end to end on the owner's own Mac, with the owner approving the sign-in, the declarations and the final submit.

<p align="center">
  <img src="docs/images/how-approval-works.png" alt="How approval works. Runs on its own: routine steps such as reading pages, closing pop-ups and typing the values you gave it. Waits for your card: anything final, such as sending, submitting, booking or a vault sign-in. Never, by design: solving CAPTCHAs, showing a password to the model, typing card numbers, applying for credit, browsing your bank." width="900">
</p>

<p align="center">
  <img src="docs/images/local-by-design.png" alt="Local by design. Inside your hardware: your phone, your PROCURATOR server, your Mac and Windows PC with Chrome already signed in, and more computers next. Outside, your choice: the model provider on your own key, an optional cloud browser never used for health portals, and websites reached from your home connection. Lists of what stays on your hardware and what leaves it." width="900">
</p>

<p align="center">
  <img src="docs/images/dashboard.png" alt="The dashboard, illustrated with demo data: what needs your attention, today's cost against a daily budget, browser machines and their versions, cost by source over 14 days, the twelve built-in agents, and task-log export to CSV or Excel." width="900">
</p>

## PROCURATOR and the PROCURATOR-X add-on

PROCURATOR is the assistant. PROCURATOR-X is an add-on from its own repository that adds code builds on your own Mac or PC (Claude Code or Codex): a BUILD.md becomes a verified draft pull request you approve. It is installed after PROCURATOR by its `install-x.sh`, which asks PROCURATOR whether it takes that release (each add-on names the core releases and the layer interface it works with). A box without it carries none of its code. See [docs/editions.md](docs/editions.md).

## What it does

- **Approvals, by design.** Six risk classes (`read`, `draft`, `own_write`, `owner`, `external`, `public`); every external action is a native Telegram command (`/mailsend`, `/callapprove`, `/webtask`, `/smssend`, `/buildapprove`, …) carrying a hash of the exact content. A changed draft needs a new approval. A never-list (payments beyond your cap, new accounts, anything to unknown numbers) is enforced in code, not prompts.
- **Email** (Gmail + iCloud): read, search, draft, send after approval, your Bcc on everything it sends.
- **Calendar, contacts, tasks**: Google and Apple (CalDAV/CardDAV with an app-specific password — no developer account needed).
- **Phone calls** (Twilio + realtime voice): approved calls to businesses and agencies, automated-menu navigation, listen-in where you merge into the call. Voicemail for your own cell: the calls you miss are answered and each message is sent to you ([setup](docs/setup/voicemail.md); not proven yet).
- **Web errands**: cloud browser or your own home PC, per-site rules, signed-in sites with logins you perform yourself, one approval per task, no double submits.
- **Task packets (missions)**: Markdown packets for long projects, with evidence, journals, questions and deadlines — and a Composer that writes them with you.
- **Research that builds on itself**: web, news, quotes, PubMed/Europe PMC/ClinicalTrials.gov, whole-document reading; a research trail and a per-matter ledger so a settled question is not searched again; cases, federal regulations and U.S. Code sections fetched by citation (`cite_fetch`); legal research led by a mid-tier model and checked by another provider's model ([how](integrations/web-plugin/manual/research.md)).
- **Routines** (new in 0.57): a low-stakes step you approve three times in a clean run can be saved, with your passkey, to run with one card a run or none. Never for money, messages, sign-ins, deletions, filings, health, banks, government or payroll ([how](integrations/web-plugin/manual/routines.md)).
- **Handover** (new in 0.57): hand a task, a matter's research or a day of chat research to your own Claude, ChatGPT or Codex through PROCURATOR's remote connector, and bring their work back to be checked against the sources ([how](integrations/web-plugin/manual/handover.md)).
- **Health logistics** (optional module, off by default): appointment and refill errands, portal paperwork, under explicit grants; labeled health values never leave to an unlisted recipient.
- **Dashboard**: overview, packets, usage meter, accounts, connections, live browser view, approvals practice.
- **Code builds (PROCURATOR-X)**: write a Markdown packet (or let the Composer interview you), pick the model, approve once; a builder on your own machine runs Claude Code or Codex in a fresh clone with push disabled. You watch progress in Telegram, the agent's questions wait for your answer, `/buildnote` steers it. Before the draft PR opens, the agent's own acceptance checks and the repo's tests run and **the other agent reviews the diff**; the PR carries the verification table, the review and screenshots of the running app ([docs/builds.md](https://github.com/Primaris-Research-Group/procurator-x/blob/main/docs/builds.md)).
- **Any model, visible meter**: Anthropic, OpenAI or others per task family; `/ai` switches, `/meter` shows spend.

Counted from the code (0.57.5): about **228 model tools** across **41 connector manifests**, about **134 owner commands**, **340+ test files**.

## Install

Three things, about 20 minutes, no terminal skills needed:

1. **Rent an Ubuntu 24.04 server** (e.g. a $24/month 4 GB DigitalOcean droplet; 8 GB for PROCURATOR-X).
2. **Paste two lines** into its console:
   ```bash
   curl -fsSL https://raw.githubusercontent.com/Primaris-Research-Group/procurator-core/main/bin/install.sh -o install.sh
   sudo bash install.sh --repo https://github.com/Primaris-Research-Group/procurator-core.git
   ```
   A server installed from 0.56.1 or 0.56.2 needed two fixes by hand ([docs/install.md](docs/install.md), "If something goes
   wrong"); the installer on `main` (0.57.0) needs none. PROCURATOR-X goes on afterwards with its own `install-x.sh`.
   It installs everything, turns on HTTPS (on your domain with `--domain`, or a free `<ip>.sslip.io` name), and prints a **one-time setup link**.
3. **Open the link.** Paste your Anthropic key, paste the token @BotFather gives you, then tap **Open my bot** on your phone and press **Start**. That's the pairing: no codes, no user ids. Step 4 makes your **passkey**: create it on the phone you will sign in with (the page shows a code to scan). The page then hands you to the dashboard's **Accounts** tab, where iCloud and Gmail connect with one app password each, with step-by-step guidance.

4. **Add your computers.** On the dashboard, **Machines › Add a computer** makes a join code. Download the installer, run it on the computer and paste the join line; one approval on your phone adds it:
   - Mac: [PROCURATOR-for-Mac.pkg](https://github.com/Primaris-Research-Group/procurator-core/releases/latest/download/PROCURATOR-for-Mac.pkg) (macOS 12+, Apple silicon or Intel)
   - Windows: [PROCURATOR-for-Windows.cmd](https://github.com/Primaris-Research-Group/procurator-core/releases/latest/download/PROCURATOR-for-Windows.cmd) (Windows 11, or 10 21H2+, 64-bit)

   Both are preview builds, not yet signed: macOS asks for **Open Anyway** once (System Settings › Privacy & Security), Windows for **More info › Run anyway**. See [docs/setup/downloads.md](docs/setup/downloads.md).

Prefer a terminal? `sudo python3 bin/connect-accounts.py` does the same three steps with hidden input. Full guide: [docs/install.md](docs/install.md). A Mac app that also rents the server for you is in development ([docs/roadmap.md](docs/roadmap.md)).

## Guides

All three are published at **https://docs.primaris-research.org/procurator/**, with the command and tool reference and the known issues of each release.

| Guide | For | Start at |
|---|---|---|
| **Setup guide** | Installing a server, adding your Mac and PC, several computers, a household with one server per person | [docs/setup/README.md](docs/setup/README.md) |
| **User guide** | Using the assistant: approvals, browsing, sign-ins, email, calls, tasks, the dashboard | [docs/guide/README.md](docs/guide/README.md) |
| **Engineering guide** | Architecture, security model, computers, add-ons, testing, releasing, code map | [docs/engineering/README.md](docs/engineering/README.md) |

Every page states how proven it is: Proven, Partly proven, Tested or Not proven. `python3 bin/build_guides.py` builds the three as branded HTML and PDF in `dist/guides/`.

## Layout

```
bin/            installer, operator scripts (connect-*, set-*, test-deployment)
integrations/
  web/          web broker (Python, stdlib): dashboard, browser, packets, accounts, connectors, health
  web-plugin/   OpenClaw plugin: tools and Telegram commands for the web broker
  mail/ mail-plugin/   mail broker + plugin (Gmail, iCloud)
  voice/ voice-plugin/ voice-http/   phone calls
  builder/      build relay: how your Mac and PC pull work from the box (the PROCURATOR-X builder adds its worker here)
  browser-worker/      home-PC browser lane
  apple-health/ google-output/ icloud-relay/   optional companions
compose.yaml    entry point: includes compose.upstream.yaml (OpenClaw's own file, pinned image),
                compose.private.yaml (this project's local overrides: loopback ports, memory limits, health check)
                and compose.google.yaml; compose.web/mail/voice.yaml add the broker sockets for each module
site/           the project website
docs/           setup, user and engineering guides; install, editions, API and manifest specs
```

## Safety model in five lines

1. The model never holds a credential; brokers do, as root, behind two Unix sockets (`tools.sock` for the model, `approval.sock` for owner commands).
2. Every tool is declared in a manifest with a risk class; undeclared tools refuse (deny by default).
3. Every external action is approved in Telegram with a content hash; the approval is useless for anything else.
4. Health values are labeled at the source and checked at every exit.
5. Everything is logged to an activity ledger you can read in the dashboard.

Details: [docs/security-model.md](docs/security-model.md).

## Contributing and licence

Issues and pull requests are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md). Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

Apache License 2.0 — see [LICENSE](LICENSE) and [NOTICE](NOTICE). OpenClaw is MIT-licensed (`licenses/`).

PROCURATOR is built by Primaris Research Group (PRG). Physicians interested in the research programme: see the website's recruitment section.
