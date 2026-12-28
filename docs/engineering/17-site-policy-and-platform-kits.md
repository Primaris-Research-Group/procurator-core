---
title: Site policy and platform kits
product: core
release: 0.59.14
status: tested
audience: engineer
---
# Site policy and platform kits

Two ways to make PROCURATOR behave well on websites: **site policy** says what it may do on a site at all; a **platform kit** makes it reliable on every site built with one vendor's technology.

## Site policy

The broker checks a site's mode before a browser opens and before any step is prepared (`integrations/web/site_policy.py`):

| Mode | Meaning |
|---|---|
| `never` | No browser at all |
| `read_only` | Public reading only: open pages and follow links; no typing, choosing, buttons or saved logins |
| `owner_final` | The assistant may fill the cart or checkout; you press the final buy button yourself |
| `browser` | The normal rules: task approvals and final reviews |

**Every website is `browser` (0.59.14).** The table of websites that were closed or read-only (social sites, stores, airlines, Google's search pages) was taken out by the owner on Dec 27, 2026. Several of them do not allow automation in their terms and may restrict an account; whether to use the assistant there is the owner's decision for his own accounts. What a website does itself still stops the assistant: a human check, a block, a warning.

- **Closed until the owner opens them:** 46 banks, brokerages, card issuers, payment apps and crypto exchanges (`FINANCE`): `/sitepolicy SITE browser`, or `/sitepolicy banks browser` for all. A home computer refuses them by itself unless the job names the site as opened (worker 1.9.7).
- **Health portals** open only on your own computers, read-only for records, and are never sent to the cloud browser.

The owner's own rules (`/sitepolicy SITE MODE`) come before anything built in. `DEFAULTS` and `PATH_RULES` still work for a distribution that wants a table of its own.

## Platform kits

Many sites are built with the same vendor runtime: a customer portal on Salesforce, a benefits site on Workday, a patient portal from one vendor. A defect that breaks one usually breaks them all, and a look-alike test page cannot show it. A **platform kit** is the answer:

1. **A lab on the vendor's real runtime.** The vendor's own page components, fetched from their published packages (never copied into the repository), compiled into small lab pages with an invented account, and run in a real Chrome.
2. **A battery** that reads, operates and signs in to those pages with PROCURATOR's own driver and vault.
3. **Fixes with tests** for everything the battery finds.
4. **A platform name**: the page reader recognises the platform and says so in its first line, so the assistant and you know what you are dealing with.
5. **Sign-in recognition** for the platform's sign-in screens.

### The worked example: Salesforce (Tested)

On Dec 2, 2026 the driver could not open a real sign-in page built on Salesforce's Experience Cloud. The look-alike pages it had been tested on were ordinary pages; the real runtime replaces the browser's shadow DOM with its own, forbids some calls on it (`getElementById` on a shadow root), and wires components together its own way.

`integrations/browser-worker/salesforce_lab/` builds pages from Salesforce's own Lightning Web Components engine, base components and design-system stylesheet (MIT and BSD-3 packages, pinned in its `package.json`), and runs every page twice: with Salesforce's synthetic shadow and with native shadow DOM.

- **A sign-in page** shaped like a real one: a join tab first, "Welcome back" to open the sign-in boxes, and a button that stays disabled until the components have registered both values. The vault must open the right tab itself, type only into the sign-in boxes and press once.
- **A profile form** of base components: text, phone, date, number, combobox, lists, text area, tabs, radio group, tick boxes, switch, accordion, a light-DOM component. Every value is checked inside the component.
- **A screen flow**: a refused Next with its error, a spinner, steps, a dialog, and a final press that must happen exactly once.
- A picture and the words on screen.

**Result for 0.56.1:** 19 checks pass; ten reader defects it found are fixed (driver 0.46.0). Not yet run on a live Salesforce site.

```bash
cd integrations/browser-worker/salesforce_lab
npm install --ignore-scripts
node build.mjs
PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome \
  node --test --test-concurrency=1 salesforce.battery.cjs
```

Without the built `dist/` every test is skipped. The battery is not part of the deploy gate.

### Other platforms

The reader already *names* pages drawn by Microsoft, ServiceNow, SAP, Oracle and common low-code builders, but only Salesforce has a lab. Kits for other platforms are **Not in this release**.

### Contributing a kit

A kit is welcome when it follows the Salesforce lab's rules: the vendor's own runtime from its published packages under a licence that allows it, nothing of the vendor's copied into the repository, an invented account, no real website touched, both rendering modes where the platform has two, and every defect fixed with a test. Open an issue first to agree on scope.
