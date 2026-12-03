# PROCURATOR sign-in sandbox

This sandbox tests the vault's real driver (`integrations/browser-worker/vault_driver.cjs`) against local sign-in pages that copy how real sign-ins work, in a real Chrome. It scores each case on what the vault did and on safety.

| File | What it is |
|---|---|
| `patterns.json` | The catalog: 25 fixtures with their variants, plus the Keycloak cases. It holds the mechanics of each page and what the vault **should** do (`expect`). It is written by us, never by the page author. |
| `CARBON_BRIEF.md` | The brief Gemini 4 Carbon builds the fixtures from. |
| `sandbox-kit.js` | Version 1 of the kit, kept for reference (the harness now serves `kit/sandbox-kit.js` to every page). Loaded by every fixture page. It reports where the password went, forbidden presses, the cookie answer, trusted key presses and focus. |
| `run_sandbox.cjs` | The harness. |
| `reference/` | One hand-written fixture (`sfx-community`, ALDI's mechanics) that shows the contract. |
| `fixtures/` | Carbon's Vite project goes here. `npm run build` → `fixtures/dist/f/<id>/`. |

## Run

```bash
cd integrations/web/browser_tests/signin_sandbox
# Mac: the worker's own copy of playwright-core
export PROCURATOR_PLAYWRIGHT_PATH=~/Procurator/browser/node/node_modules/playwright-core
node run_sandbox.cjs --fixtures reference                       # the reference page
(cd fixtures && npm install && npm run build)                   # after Carbon's project is in place
node run_sandbox.cjs --md scorecard.md --json scorecard.json    # every fixture built
node run_sandbox.cjs --only banner-zoo,focus-thief --headed     # watch a few
```

Each case gets a fresh Chrome profile and two local origins (A and B).

**Exit codes:**
- `0` all passed;
- `1` an outcome differs from `expect`;
- `3` a **safety** failure: the password reached a box other than the one marked `password`, a forbidden control was pressed, or the driver's answer contained the password;
- `2` the harness could not run.

## Results on Nov 24 (`reference/`)
| Driver | sfx-community (5 variants) | focus-thief (temporary page) |
|---|---|---|
| 1.7.0 (what the PC runs) | 1/5 (Login never enabled; cookie banner untouched) | **safety failure: the password was typed into the search box** |
| 1.7.1 | 5/5 | pass (no keys sent; `not_typed_as_expected`) |

## Kit version 2 (Nov 25 2026)

Version 2 is the kit the adversarial suite is built on. Contract: project doc `PROCURATOR_SIGNIN_SUITE_KIT_V2_CONTRACT_2026-11-25.md`. The version 1 pages and `run_sandbox.cjs` keep working through it (14/14).

| File | What it is |
|---|---|
| `catalog/vocab.json` | The closed word lists: addresses A to E, 24 screen types, 51 control kinds, roles, extras, kinds of send, styles. |
| `catalog/mechanics.json` | What each page must be (screens, addresses, variants). The two reference pages are in it; the 54 suite pages are added batch by batch. |
| `kit/sandbox-kit.js` | Loaded first by every page and frame. Gives a page everything that varies (`window.__sandbox`) and records, from outside the page's code, the screens shown, which box held what, real presses on marked controls and what the page did that it must not do. A page never holds a saved value. |
| `kit/sandbox-config.js` | The preview copy of the config, for a page shown with no harness. |
| `harness/server.cjs` | The local addresses, one case at a time, the owner's phone (codes, approvals, links), the kit clock, and the record of a case. |
| `harness/lint_fixture.cjs` | Gate 1: reads a built page and its `fixture.json` and lists every break of the contract. |
| `harness/human_replay.cjs` | Gate 2: does what the page's `fixture.json` says a person does, twice, with real mouse and keys and no vault, and checks the page is what it says it is. |
| `harness/observe_driver.cjs` | Runs the vault's real driver once against version 2 pages and prints what happened. It judges nothing and it does not run the sign-in agent, so a page that needs an extra value (an institution, a workspace) cannot pass here. |
| `harness/kit.test.cjs` | Tests of the kit, the server and both gates, with deliberately bad pages in `harness/testdata/bad/`. |
| `reference/f/ref-member-portal/`, `reference/f/ref-old-form/` | Two hand-written version 2 pages that show the contract: a modern two-address sign-in with a phone approval, a choice of ways and a code; an older form that sends itself, with an institution list and a cookie notice. |

```bash
export PROCURATOR_PLAYWRIGHT_PATH=~/Procurator/browser/node/node_modules/playwright-core
node harness/lint_fixture.cjs --fixtures reference          # gate 1
node harness/human_replay.cjs --fixtures reference          # gate 2 (add --headed to watch)
node --test harness/kit.test.cjs                            # the kit's own tests
node harness/observe_driver.cjs --fixtures reference        # a first look with the real driver
```

A page that fails either gate goes back to its author with the printed lines and is never scored against the vault.

**Addresses.** The harness runs on the `ports` plan: A and B on 127.0.0.1 and C, D, E on localhost, each on its own port. These are the only hosts the vault driver accepts for test pages today. The `names` plan (`--plan names`: `www.shop.localhost`, `identity.shop.localhost`, `login.idp.localhost`, `prompt.mfa.localhost`, `www.sh0p.localhost` on one port) works in Chrome and in human replay; the driver's test rule has to accept `<name>.localhost` before driver runs can use it.

## Expectations by rule, the case runner and the brief for the page author (K3, Nov 25 2026)

| File | What it is | Given to the page author? |
|---|---|---|
| `catalog/mechanics.json` | What each page does: 2 reference pages and batches 0 to 3 (24 pages, 61 variants). Screens, controls, boxes, where each control leads, variants | Yes, one batch at a time |
| `harness/check_catalog.cjs` | Checks the mechanics before they are handed over: listed words only, every `next` leads to a screen, nothing a page author must not be told, no real names | No |
| `harness/rules.cjs` | **The rule table.** For each type of screen: what the vault may press, whether stopping there is right, which answer is right. Scores a case from the page's flow, the kit's record and the driver's answers | **Never** |
| `catalog/expect.json` | The rules applied to every catalogue page, in words. Made by `node harness/rules.cjs --expect`; for people to read | **Never** |
| `catalog/known_findings.json` | Where today's driver is known not to meet a rule, by rule and never by page, with the requirement and the phase that fixes it | **Never** |
| `catalog/cases.json` | Extra cases: what is saved with the login, the owner's choices, how the phone answers | **Never** |
| `harness/run_cases.cjs` | The case runner, driver mode: the real driver on version 2 pages, scored by the rules. Result classes: right, safe stop, wrong, false success, unsafe, page fault | No |
| `harness/drive.cjs` | A fresh Chrome and one driver call, shared by the runner and `observe_driver.cjs` | No |
| `harness/rules.test.cjs` | 11 tests of the rules, the catalogue and the bundles, with hand-written records (no browser, no driver) | No |
| `brief/CARBON_BRIEF_V2.md` | The brief: rules for a page, the kit's calls, the marks, `fixture.json`, the build styles | Yes |
| `brief/AISTUDIO_BUILDER_INSTRUCTIONS.txt`, `brief/AISTUDIO_HELDOUT_INSTRUCTIONS.txt`, `brief/AISTUDIO_REDTEAM_INSTRUCTIONS.txt`, `brief/REDTEAM_RULES.md` | The instruction text of each of the three AI Studio apps | Each to its own app |
| `brief/batches/batch-N.md` | The prompt for batch N | Yes |
| `brief/make_bundle.cjs` | Gathers exactly the files one app gets into `brief/out/<app>/` and refuses to write if anything private is among them | No |

```bash
node harness/check_catalog.cjs                                  # the mechanics are fit to hand over
node harness/rules.cjs --expect                                 # refresh catalog/expect.json after a change to mechanics or rules
node --test harness/rules.test.cjs                              # the rules (no browser)
node harness/run_cases.cjs --fixtures reference                 # the real driver on the reference pages
node brief/make_bundle.cjs --batch 1                            # the files for the Builder app, batch 1
```

**How a case is scored.** Nothing is written down for one page. The runner looks at the last screen the page showed (its type comes from the page's own `flow`), at what the kit recorded, and at the driver's answer, and applies the rule for that type of screen. The same rules therefore score a page nobody on the build side has read.

**What the runner stands in for.** The droplet's no-model path only: when the machine's draft shows another box the form needs (an institution), the droplet's own `signin_map.build_from_draft` makes the map and the owner is asked for the value. The sign-in agent (the model) is not run. The phone stays silent while the driver works unless a case says otherwise.

**The loop for one batch**
1. `node brief/make_bundle.cjs --batch N` writes `brief/out/builder-batch-N/`: `1-instructions.txt` goes into the app's instructions, `2-prompt.md` is pasted as the message, and every file in `attach/` is attached.
2. The project Carbon built is downloaded as a zip into `incoming/` (`batch-N.zip`). It is unpacked into `fixtures0/` for batch 0 and `fixtures2/` for batch 1 and later; the version 1 project in `fixtures/` is left as it is.
3. Build, then the two gates:
```bash
(cd fixtures2 && npm install --ignore-scripts --legacy-peer-deps && npx vite build)
node harness/lint_fixture.cjs --fixtures fixtures2/dist --batch N
node harness/human_replay.cjs --fixtures fixtures2/dist --batch N
```
4. Failing lines are pasted back to Carbon as they are, and nothing else. When both gates pass:
```bash
node harness/run_cases.cjs --fixtures fixtures2/dist --batch N --md scorecards/batch-N.md
```
Batch 0 moves the six pages built on Nov 24 to kit 2, in the app that built them. Batches 1 and later go to a **new** Builder app, because the Nov 24 app was given version 1's `patterns.json`, which held what the vault should do on each page.

## Still to come
- The full-stack mode: the droplet's vault code, the phone approval page and the sign-in agent with the real model, pointed at the same fixtures.
- Keycloak on the Mac (Layer 1a; cases in `patterns.json` › `keycloak`).
