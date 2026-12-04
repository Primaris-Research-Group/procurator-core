# Contributing

Thank you for helping. PROCURATOR is small enough to read and strict enough to break if you skip the rules below.

## Ground rules

1. **No owner literals.** Nothing in the tree names a person, a chat id, a host, a phone number or an address. Use `owner@example.com`, `+1 555 010 0100`, `203.0.113.10`, `assistant.example.com`. CI's hygiene job fails otherwise.
2. **Every tool is declared.** A new model tool needs an entry in a connector manifest (`integrations/web/connectors/*.json`) with a risk class, then `python3 integrations/web/connectors.py policy integrations/web-plugin/connector-policy.json` (copied to the mail and voice plugins). Undeclared tools refuse at run time and fail the inventory test.
3. **Every external action is approved.** If a tool sends, posts, calls, submits or pays, it is `external` and its text is bound in an approval hash. Do not add a second approval path.
4. **Standard library only** in the Python brokers; the plugins have no npm dependencies (OpenClaw provides the runtime).
5. **Tests go with the change.** Python: `PROCURATOR_NO_KEYS=1 python3 -m unittest` in each `integrations/*` directory and in `tests/`. Plugins: `node --test` in `integrations/*-plugin`. The 13 `runner.*.test.cjs` need `playwright-core` + Chromium.
6. **Add-ons.** A feature that belongs to PROCURATOR-X lives in that add-on and reaches core only through an extension point in `integrations/web/addons.py`; core never imports add-on files (see `docs/editions.md`).
7. **Untrusted text stays untrusted.** Anything read from a page, a message, a document or a transcript is fenced and never used as an instruction.
8. **Be precise about status.** Unit tests, a container that starts, an authenticated service test and unattended use are four different claims; say which one you ran. A feature's proof level in the manual moves up only when a live run is recorded.
9. **No live side effects while developing:** no real calls, messages, purchases, account changes or public exposure.
10. **A user-visible change updates its manual topic** in the same pull request (engineering guide, chapter 19).

## Workflow

- Fork, branch from `main`, keep pull requests focused.
- Run the suites locally; CI runs them again plus the hygiene and inventory checks.
- Sign off your commits (`git commit -s`, Developer Certificate of Origin).
- For anything touching approvals, limits enforced in code, the health gate, the vault or the sockets, open an issue first.

## Good first contributions

- A lab page for a page pattern that breaks the reader, with the test that shows it.
- A runbook for a problem you solved on your own install.
- A platform kit for a vendor's page runtime (engineering guide, chapter 17).
- Clearer wording in a manual topic.

## Where to read more

The engineering guide (`docs/engineering/`) explains how PROCURATOR is built, tested and released; the code map is chapter 7. Security problems are reported privately: see `SECURITY.md`.

## Releases

Versions live in `RELEASE.json`; `bin/release.py check` (CI) verifies the plugin manifests agree with it. Tag `vX.Y.Z` on `main` to publish a release.
