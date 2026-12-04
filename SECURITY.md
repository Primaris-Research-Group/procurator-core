# Security

## Reporting a vulnerability

Please report security problems **privately**, through GitHub: **[Report a vulnerability](https://github.com/Primaris-Research-Group/procurator-core/security/advisories/new)** (Security tab › Report a vulnerability). Only the maintainers see the report. Do not open a public issue, post in Discussions, or describe the problem anywhere public before a fix is out.

We aim to acknowledge a report within **3 days** and to ship a fix or mitigation within **30**.

## Supported versions

| Version | Supported |
|---|---|
| The latest release (0.56.x) | Yes |
| Earlier versions | No: working copies from before the first public release |

## In scope

Anything that lets something happen without the owner, for example:

- an outward action (send, call, submit, book, buy, post) without a matching approval, or with an approval for different content;
- a credential, token or vault secret reaching the model, the chat, a log, a screenshot or memory;
- any process other than the gateway admitted on a broker's owner socket (`approval.sock`);
- text from a page, email, document, transcript or another agent changing a permission, an approval or a limit;
- a health value leaving to an audience no grant names;
- the dashboard, the setup page or the remote MCP connector accepting a request it should refuse (sessions, CSRF, Origin, OAuth, passkeys);
- a site on the never-list being opened, or a password, code, card or ID box being typed into or sent by the assistant.

## Out of scope

- Problems that need root on the server or physical access to the owner's unlocked computer.
- The known gaps already listed in the engineering guide, chapter 12 (new ways to exploit them are welcome).
- Rate limits and denial of service against your own install.
- Third-party services PROCURATOR talks to: report those to their owners.

## What helps

The release (`/manual status` shows it), the component and file, the steps to reproduce on a test install with invented accounts, and what you expected instead. Please test only against accounts and servers that are yours.

## The model, in short

PROCURATOR acts on the owner's behalf with the owner's credentials, so the boundary that matters is what the model can cause without the owner:

- The model reaches the brokers only through `tools.sock`; credentials live with the brokers and never reach the model or the gateway container.
- Every tool is declared in a connector manifest with a risk class; undeclared tools and broker actions are refused (deny by default).
- `external` and `public` actions run only after the owner's approval, bound to the full SHA-256 of the exact content, arriving on `approval.sock`, where the broker admits only the gateway process.
- Web pages, mail, documents and transcripts are fenced as untrusted text and can never grant a permission.
- Vault logins are sealed for one computer and typed there after a passkey approval of that exact sign-in; the model never sees a password.
- Health values are labeled at the source and checked at every exit.

The full model is in `docs/engineering/02-security-model.md`; the known gaps and their state in `docs/engineering/12-known-security-gaps.md`. **PROCURATOR has not been independently audited.**
