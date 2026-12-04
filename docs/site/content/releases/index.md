---
title: "Releases"
level: reference
sources: ["integrations/web-plugin/manual/releases.md", "integrations/web-plugin/manual/status.md"]
---
# Releases

This site documents release **@RELEASE@** of PROCURATOR core (browser worker @WORKER@, driver @DRIVER@). Each tagged release will get its own copy of these pages, with **latest** pointing at the newest.

- [Release history](history.md): what changed in each release, from the product's own manual.
- [What's proven](../start/proven.md): the status table for this release.
- [Known issues](../troubleshoot/known-issues.md): open defects and limits of this release.
- [Versions](../reference/versions.md): what one release is made of.

## Before the first public tag

Release numbers below 1.0 have been used for one owner's own installation since October 2026. The first public release is tagged when the repository opens; until then these pages are a preview and nothing on them is a support promise.

## Deprecations

| What | Replaced by | Removed |
|---|---|---|
| The unversioned dashboard API paths (`/api/…`) | `/api/v1/…` | after one more release |
| The `procurator_session` cookie | `__Host-procurator` (read once so devices stay signed in) | on next sign-in |

## Roadmap, in the open

What is planned next is listed on the pages where you would look for it, marked **Not in this release**: the household network, PROCURATOR-X, signed releases and a `procurator` command for upgrade, backup and checks, the add-on API v1, platform kits beyond Salesforce, and the overnight live suite.
