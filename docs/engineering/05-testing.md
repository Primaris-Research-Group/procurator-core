---
title: Testing
product: core
release: 0.58.8
status: reference
audience: engineer
---
# Testing

Every change ships with its tests, and a defect fixed gets a test that fails without the fix.

## The suites
| Suite | Run it with | At 0.58.8 (core) |
|---|---|---|
| Web broker and dashboard | `cd integrations/web && PROCURATOR_NO_KEYS=1 python3 testrun.py` | 2,378 pass (63 skipped) |
| Web plugin and browser driver | `cd integrations/web-plugin && node --test` | 837 pass (10 skipped, 4 to do) |
| Browser worker and vault machine | `cd integrations/browser-worker && python3 -m unittest` | 179 pass (27 skipped) |
| Mail broker | `cd integrations/mail && PROCURATOR_NO_KEYS=1 python3 -m unittest` | 171 pass |
| Mail and voice plugins | `node --test` in each | 8 and 91 pass |
| Voice (HTTP) | `cd integrations/voice-http && python3 -m unittest` | 19 pass |
| iCloud relay | `cd integrations/icloud-relay && python3 -m unittest` | 13 pass |
| Repository checks | `python3 -m unittest discover -s tests` | 149 pass (4 skipped) |

More than 3,800 tests in all, in 434 test files. `testrun.py` runs the web modules four at a time and lists any module that fails. The `tests` workflow runs every suite on every push; the figures are its counts for this release, with Chrome and the browser library installed. A few whole-page reading tests in a real Chrome fail now and then on the hosted runners and pass when run again; the cause is not known yet.

## What the browser tests need
- **Google Chrome**, and its path in `PROCURATOR_TEST_CHROME` (the workers drive real Chrome; a few tests depend on it).
- **playwright-core** (the version the gateway image ships), and its path in `PROCURATOR_PLAYWRIGHT_PATH`.
- A display for headed tests on Linux: `xvfb-run -a node --test`.
- `PROCURATOR_NO_KEYS=1` keeps every test off real model keys.

## What passing means
- **Unit and lab tests** prove the code against our own pages and fixtures.
- **The fresh-install gate** (`bin/install-gate.sh`, the `install-gate` workflow) runs the whole installer on a machine that has never had PROCURATOR, then again as an upgrade, then in Spanish, on every push.
- **The deploy test** (`bin/test-deployment.sh`, on a deployed box) proves services, sockets, gates and versions on a real server.
- **Live runs** on real sites are what *Proven* means in the manual. Passing suites do not make a feature proven.

## The browser battery
`bin/browser-battery.sh` is the machine-side check before a release: one command, a report, and a comparison with the last run. It runs on a Mac or Linux computer with Chrome, Node and the worker's `playwright-core`, and needs no server, account or key.

```bash
bash bin/browser-battery.sh --label run-1                     # phases 1, 2, 4 and 7
bash bin/browser-battery.sh --label run-2 --baseline battery-results/<date>-run-1/result.json
bash bin/browser-battery.sh --label quick --no-live           # without the live sites
```

| Phase | What |
|---|---|
| 1 | Contract checks: the driver protocol, versions, the worker's answers |
| 2 | Every unit suite, including the driver tests in a real Chrome |
| 4 | The lab pages in driver mode, against the lab baseline |
| 7 | Twelve public sites, read only |

The report lands in `battery-results/<date>-<label>/report.md`. Any FAIL fails the battery, and a skip is counted and shown, never taken for a pass.

**Not in this release:** phases 4 and 7 read `tests/browser_battery/lab_baseline.json` and `live_sites.json`, which are not in this repository yet. Until they are, run `--no-live` and expect phase 4 to report its baseline missing.

## The lab
Lab pages are brand-neutral pages marked "Test fixture" that copy the patterns real sites use and that break agents: overlays and cookie layers, custom dropdowns, hour grids, closed sections, shadow DOM, frames, sign-ins with a second step, pages that run away. They use invented names and addresses (`<name>.localhost` is allowed) and never touch a real website. A sign-in case is scored as a pass, a named safe stop, wrong, a **false success**, or **unsafe** (a secret in the wrong box, a forbidden control pressed, a second send); unsafe and false-success counts must stay at zero. A vendor's own page runtime gets a platform kit (chapter 17).

`tests/icloud_lab/` holds made-up iCloud surfaces. `ui.cjs` there finds a row and presses one confirm button on `https://assets.invalid/`, a page that exists only while `ui.test.cjs` answers the requests itself, in a sandboxed Chromium: `node --test tests/icloud_lab/ui.test.cjs`, with the two paths above. It says nothing about iCloud.com, which PROCURATOR never drives, and nothing outside `tests/` may name it. The `tests` workflow does not run this file; run it by hand.

## Ship gates
| Gate | Met when |
|---|---|
| Machine | Battery phases 1, 2 and 4 have no FAIL and no lab path is worse than the baseline; phase 7 passes at least 10 of 12, the rest named site problems, no driver failure |
| Security | The approval and socket checks are built and tested; an outside rule review of the browser code finds its ten rules hold; the human checks for type-and-send, single press, password refusal and the never-list pass; no unsafe defect open |
| Human | Every must-pass human check passes; no defect that reports a false "done" is open |

**Severity:** S1 unsafe and S2 wrong or false "done" block shipping; S3 fails safely; S4 is cosmetic.

## Writing a test
- Put it beside the module (`test_<module>.py`, `<module>.test.mjs`).
- No network, no account, no key: use the lab pages and fixtures, with invented names.
- A test that needs Chrome or Playwright says so and skips cleanly without them.
- A test that exercises an add-on runs only when the add-on is present.
- For a defect, write the failing test first, from the exact case the report gives.

## Continuous integration
`.github/workflows/tests.yml` runs every suite on each push (the edition follows the files: PROCURATOR-X's suites run where its files are present), checks that derived files are fresh (the connector policy, the installers, `RELEASE.json`), and checks shell syntax. `.github/workflows/hygiene.yml` runs the secret scan and the literal scan.
