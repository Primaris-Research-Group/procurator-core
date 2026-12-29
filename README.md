<p align="center">
  <img src="docs/images/procurator-banner.png" alt="PROCURATOR: a local, autonomous, and auditable open-source AI agent" width="900">
</p>

# PROCURATOR

**Your admin, done. Nothing sent without you.**

PROCURATOR is an open-source, self-hosted AI agent that does the administrative work of a professional life. It reads and drafts your mail, signs in to your portals, fills the forms, files the claim, phones the business and runs long research in the background, from **your own server and your own computers**, and reports to you in Telegram.

It is built on one rule: **the model can do the work, but it cannot commit you.** Anything that leaves your hands (an email, a form submission, a purchase, a phone call) comes to your phone first as an exact receipt. Your approval is bound to a hash of that content and checked by code the model cannot reach. If the content changes, the approval is void.

▶ **[Watch PROCURATOR file a real claim in 74 seconds](https://procurator.primaris-research.org/#watch)** · [Home page](https://procurator.primaris-research.org/) · [Documentation](https://docs.primaris-research.org/procurator/docs/) · [Download the installers](https://docs.primaris-research.org/procurator/setup/downloads/) · [En español](https://docs.primaris-research.org/procurator/setup/spanish/)

## Why it is different

| | |
|---|---|
| **Approval is enforced in code, not in a prompt** | Every tool the model can call is declared with a risk class; undeclared tools refuse. Anything external waits for your approval of its exact content, delivered on a channel the model cannot write to. The model cannot produce an approval, and a web page cannot talk it into one |
| **The model never holds a credential** | Passwords are sealed to each of your computers and typed there by the vault after your Face ID. Keys and tokens stay with root-owned brokers on your server. There is nothing in the model's context to steal |
| **It works where you are already signed in** | Browsing happens in Chrome on your own Mac or PC, from your home connection, with your sign-ins. No CAPTCHA solving, no disguised input, no proxies: when a site asks for a human, it hands you the page |
| **Every capability carries its evidence** | Each feature is marked Proven, Partly proven, Tested or Not proven, with the date and what ran. [The test record](https://docs.primaris-research.org/procurator/start/proven/) is published as it is, failures included |
| **Yours, end to end** | A $12–24/month Ubuntu server, your own model keys, the open-source [OpenClaw](https://github.com/openclaw) gateway. No PROCURATOR cloud, no account with us, no telemetry, no training on your data |

> **Status:** public preview (0.59.16). PROCURATOR has been in daily use on its maintainer's own accounts since November 2026. The safety kernel and its roughly 3,800 automated tests are the mature part; the installers, the no-terminal setup and the Spanish version are new and are being proven on other people's machines now. Health features are logistics only (appointments, refills, portal paperwork), never medical advice. Not yet independently audited: see [SECURITY.md](SECURITY.md).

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

PROCURATOR is the assistant. PROCURATOR-X is an add-on from [its own repository](https://github.com/Primaris-Research-Group/procurator-x) that adds code builds on your own Mac, PC or a separate workbench server (Claude Code or Codex): a BUILD.md becomes a draft pull request that says what was checked. It is installed after PROCURATOR by its `install-x.sh`, which asks PROCURATOR whether it takes that release (each add-on names the core releases and the layer interface it works with). A box without it carries none of its code. See [docs/editions.md](docs/editions.md).

**Next: two agents with shared context.** Your chat stays as it is, PROCURATOR-X becomes a second agent for engineering work, and each master run gets its own conversation. A decision you make in one is known to the others, under rules enforced on your server. It is being built in open pull requests and is **not in this release**: [the design](docs/engineering/22-two-agents-shared-context.md).

## What it does

**Your accounts and errands**

- **Email** (Gmail, iCloud, Yahoo and AOL; Outlook read in your own browser): read, search, draft, reply and forward in the same thread, and send after you approve the exact message.
- **Web errands on signed-in sites**: claims, carts, bookings, portal paperwork. It reads the page, fills the form, and stops for your card before anything final. Real runs: a pet-insurance claim filed end to end; carts built at three retailers; a patient portal read at home.
- **A vault for sign-ins**: logins sealed per computer and typed there after your Face ID; one-time codes finished with you in chat. Import your logins from Chrome, Apple Passwords, 1Password, Bitwarden and seven other managers.
- **Phone calls** (your own Twilio number): approved calls to businesses and agencies with a brief you set, phone-menu navigation, listen-in and takeover, a transcript afterwards. Voicemail for your cell: the calls you miss are answered and each message is sent to you ([setup](docs/setup/voicemail.md); not proven yet).
- **Calendar, contacts, tasks**: Google and Apple.
- **iCloud on your own computers**: iCloud Drive files and picked photos from a Windows PC, Apple Notes and Reminders from a Mac. Off until you switch it on ([how](integrations/web-plugin/manual/icloud-assets.md); tested with made-up data, no real iCloud account used yet).
- **Slack, read only**: questions about your channels, threads and direct messages. It cannot send ([how](integrations/web-plugin/manual/slack.md); tested, no live workspace used yet).

**Long work, checked**

- **Background tasks under twelve built-in agents** (General, Deep research, Legal, Correspondence, Document analyst, Browser workflow and more) or your own. A result is read by a second model, from another provider when you have connected one, before you see it.
- **Research that builds on itself**: every search and source is kept; a settled question is never searched twice; cases, federal regulations and U.S. Code sections are fetched by citation ([how](integrations/web-plugin/manual/research.md)).
- **Handover**: hand a task or a matter's research to your own Claude, ChatGPT or Codex, and bring their work back to be checked against the sources ([how](integrations/web-plugin/manual/handover.md)).
- **Task packets**: Markdown packets for multi-day projects, with evidence, journals, questions and deadlines, and a Composer that writes them with you.

**Control**

- **English or Spanish.** Chat, approval cards, setup, installers and dashboard, chosen once in the installer or with `/language es`. Websites in Spanish get the same approval cards ([how](docs/setup/spanish.md); tested, not proven yet).
- **Approvals, by design.** Six risk classes (`read`, `draft`, `own_write`, `owner`, `external`, `public`). A never-list (banks, brokerages, payment apps, credit applications, purchases above your cap) is enforced in code, not prompts.
- **Routines**: a low-stakes step you approved three times in a clean run can be saved, with your passkey, to run with one card a run or none. Never for money, messages, sign-ins, deletions, filings, health, banks, government or payroll ([how](integrations/web-plugin/manual/routines.md)).
- **A dashboard on your server**: what is waiting for you, what it is doing now, cost and tokens by day, source and model, your machines, 90 days of activity with CSV and Excel export, and a Setup page that lists every part with its next step.
- **Any model, visible meter**: Claude (Opus, Sonnet, Haiku) and GPT models per task; `/ai` switches, `/meter` shows spend, a daily budget pauses packet work.
- **Health logistics** (optional module, off by default): appointments, refills and portal paperwork under explicit grants. Health pages open only on your own computers; labeled health values never leave to an unlisted recipient.

**For builders**

- **PROCURATOR-X** (an add-on from its own repository): code builds on your own Mac or PC with Claude Code or Codex. A Markdown packet becomes a verified draft pull request that the other agent reviewed and you approve ([editions](docs/editions.md)).
- **Remote MCP connector, dashboard API, custom agents, connector manifests**: [the engineering guide](docs/engineering/README.md).

Counted from the code (0.59.16): **253 model tools** across **44 connector manifests**, **151 owner commands**, **12 built-in agents**, more than **3,800 automated tests** in **487 test files**. CI runs every suite, and a fresh install on a new machine, on every push.

## Install

About 20 minutes. You paste two lines once; everything after that is on web pages, on your phone and in an installer you double-click.

1. **Rent an Ubuntu 24.04 server** (for example a $24/month 4 GB DigitalOcean droplet; 8 GB for PROCURATOR-X). No domain needed.
2. **Paste two lines** into its console (the server's, not your own computer's Terminal):
   ```bash
   curl -fsSL https://raw.githubusercontent.com/Primaris-Research-Group/procurator-core/main/bin/install.sh -o install.sh
   sudo bash install.sh --repo https://github.com/Primaris-Research-Group/procurator-core.git
   ```
   It first asks for your language, **English or Español** (`--lang es` skips the question). Then it installs everything, turns on HTTPS (on your domain with `--domain`, or a free `<ip>.sslip.io` name), and prints a **one-time setup link**.
3. **Open the link.** Paste your Anthropic key, paste the token @BotFather gives you, then tap **Open my bot** on your phone and press **Start**. That is the pairing: no codes, no user ids. The last step makes your **passkey** on the phone you will sign in with.
4. **Add your computers.** On the dashboard, **Machines › Add a computer** makes a join code. Download the installer, run it and paste the join line; one approval on your phone adds the computer and pairs its vault:
   - Mac: [PROCURATOR-for-Mac.pkg](https://github.com/Primaris-Research-Group/procurator-core/releases/latest/download/PROCURATOR-for-Mac.pkg) (macOS 12+, Apple silicon or Intel)
   - Windows: [PROCURATOR-for-Windows.cmd](https://github.com/Primaris-Research-Group/procurator-core/releases/latest/download/PROCURATOR-for-Windows.cmd) (Windows 11, or 10 21H2+, 64-bit)

   Both follow your computer's language, English or Spanish. They are preview builds, not yet signed: macOS asks for **Open Anyway** once (System Settings › Privacy & Security), Windows for **More info › Run anyway**. See [docs/setup/downloads.md](docs/setup/downloads.md).
5. **Finish from the dashboard's Setup page.** It lists every part (email, Google, your passwords, service keys, phone, voicemail) with its one next step, and **Check everything** tests each live.

Full guide: [docs/install.md](docs/install.md). Prefer a terminal? Every step has one, listed there. What is still ahead (signed installers, an Update button): [docs/roadmap.md](docs/roadmap.md).

## Guides

All three are published at **https://docs.primaris-research.org/procurator/docs/**, with the command and tool reference, what is proven and the known issues of each release.

| Guide | For | Start at |
|---|---|---|
| **Setup guide** | Installing a server, adding your Mac and PC, several computers, a household with one server per person | [docs/setup/README.md](docs/setup/README.md) |
| **User guide** | Using the assistant: approvals, browsing, sign-ins, email, calls, tasks, the dashboard | [docs/guide/README.md](docs/guide/README.md) |
| **Engineering guide** | Architecture, security model, computers, add-ons, testing, releasing, code map | [docs/engineering/README.md](docs/engineering/README.md) |

Every page states how proven it is: Proven, Partly proven, Tested or Not proven. `python3 bin/build_guides.py` builds the three as branded HTML and PDF in `dist/guides/`.

## Layout

```
bin/            installer (also installs the `procurator` command), the terminal route for setup (connect-*, set-*), release tools
integrations/
  web/          web broker (Python, stdlib): dashboard, browser, packets, accounts, connectors, health
  web-plugin/   OpenClaw plugin: tools and Telegram commands for the web broker
  mail/ mail-plugin/   mail broker + plugin (Gmail, iCloud, Yahoo, AOL)
  voice/ voice-plugin/ voice-http/   phone calls
  builder/      build relay: how your Mac and PC pull work from the box (the PROCURATOR-X builder adds its worker here)
  browser-worker/      the browser worker for your Mac and PC, the vault's machine side, the installers
  apple-health/ google-output/ icloud-relay/ oauth-relay/   optional companions
compose.yaml    entry point: includes compose.upstream.yaml (OpenClaw's own file, pinned image),
                compose.private.yaml (this project's local overrides: loopback ports, memory limits, health check)
                and compose.google.yaml; compose.web/mail/voice.yaml add the broker sockets for each module
docs/           setup, user and engineering guides; install, editions, API and manifest specs
docs/site/      the documentation site and the landing page (procurator.primaris-research.org)
```

## Safety model in five lines

1. The model never holds a credential; brokers do, as root, behind two Unix sockets (`tools.sock` for the model, `approval.sock` for owner commands).
2. Every tool is declared in a manifest with a risk class; undeclared tools refuse (deny by default).
3. Every external action is approved in Telegram with a content hash; the approval is useless for anything else.
4. Health values are labeled at the source and checked at every exit.
5. Everything is logged to an activity ledger you can read in the dashboard.

Details: [the security model](docs/engineering/02-security-model.md), [approvals and risk classes](docs/engineering/08-approvals-and-risk-classes.md) and [the known gaps](docs/engineering/12-known-security-gaps.md), stated plainly.

## Contributing and licence

Issues and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Questions and ideas go to [Discussions](https://github.com/Primaris-Research-Group/procurator-core/discussions). Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

Apache License 2.0: see [LICENSE](LICENSE) and [NOTICE](NOTICE). OpenClaw is MIT-licensed (`licenses/`).

PROCURATOR is built by Primaris Research Group, a small team of physicians and AI/ML engineers.
