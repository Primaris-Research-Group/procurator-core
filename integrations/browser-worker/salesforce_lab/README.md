# The Salesforce lab

Pages built with Salesforce's own page runtime, in a real Chrome, read and operated by PROCURATOR's driver and signed in to by
its vault. Nothing here touches a real website; the account is invented.

## Why
On Dec 2, 2026 the driver could not open a real Experience Cloud sign-in page. The look-alike Salesforce pages the vault had been
tested on since Nov 24 were ordinary pages with the browser's shadow DOM. The real runtime is different software: it replaces
shadow DOM with its own ("synthetic shadow"), forbids some calls on it, and wires its components together in its own ways. A
look-alike cannot show any of that. So this lab runs the real thing:

| What | Package (pinned in package.json) | License |
|---|---|---|
| Lightning Web Components engine, compiler and synthetic shadow | `lwc`, `@lwc/rollup-plugin` | MIT |
| Lightning base components (`lightning-input`, `lightning-combobox`, …) | `lightning-base-components` | MIT |
| Lightning Design System stylesheet | `@salesforce-ux/design-system` | BSD-3-Clause |

Nothing of these is copied into this repository: `npm install` fetches them, `node build.mjs` compiles the lab's own small
components (`src/modules/lab`) against them into `dist/` (not committed).

## Run
```
npm install --ignore-scripts
node build.mjs
PROCURATOR_PLAYWRIGHT_PATH=… PROCURATOR_TEST_CHROME=/usr/bin/google-chrome node --test --test-concurrency=1 salesforce.battery.cjs
```
Without `dist/` every test is skipped. The battery is not part of the deploy gate.

## What is run
Every page is run twice: with the **synthetic shadow** (how Lightning Experience and Experience Builder sites render) and with
the browser's **native shadow DOM** (how the same components render elsewhere, and where the platform is heading).

- **A sign-in page** shaped like the real one read on Nov 21 and Dec 3: it opens on a JOIN tab with an e-mail and password box
  of its own; "Welcome back" opens the sign-in boxes; the button stays disabled until the components have registered both
  values. Read by the driver; signed in to by the vault, which must open the right tab itself, type only into the sign-in
  boxes and press once.
- **A profile form** of base components: text, phone, date, number, list box (combobox), plain list, text area, tabs, radio
  group, tick-box group, switch, tick box, accordion, a light-DOM component. Every value is checked in the component itself.
- **A screen flow**: a refused Next with its error, a spinner, steps, a dialog, a final press that must happen once.
- A picture and the words on screen.
- Two pages written by hand from the markup of the two older engines, which are not published: a **Visualforce** form (colon
  ids, hidden view state, required blocks, error blocks, `<input type="submit">` buttons) and the **Aura** login form of an
  Experience Cloud site. These show the reader and the vault handle that markup; they are not the engines.

## What it does not show
- Lightning Experience itself, Experience Builder's own standard components (`community_*`, `dxp_*`), record forms, data
  tables, lookups, rich text and file upload: not in the lab yet.
- A site's bot check, single sign-on to another identity provider, and identity verification by Salesforce itself: no lab.
- One gate is closed in the synthetic build (`src/gateClosed.js`): the published list box otherwise calls a browser feature
  the synthetic shadow refuses.
