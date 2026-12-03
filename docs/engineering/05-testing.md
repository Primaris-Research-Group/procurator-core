---
title: Testing
product: core
release: 0.56.1
status: reference
audience: engineer
---
# Testing

Every change ships with its tests, and a defect fixed gets a test that fails without the fix.

## The suites
| Suite | Run it with | At 0.56.1 (core) |
|---|---|---|
| Web broker and dashboard | `cd integrations/web && PROCURATOR_NO_KEYS=1 python3 testrun.py` | 1,744 pass (7 skipped) |
| Web plugin and browser driver | `cd integrations/web-plugin && node --test` | 642 pass, 0 fail, 4 to do |
| Browser worker and vault machine | `cd integrations/browser-worker && python3 -m unittest` | 141 pass |
| Mail broker | `cd integrations/mail && PROCURATOR_NO_KEYS=1 python3 -m unittest` | 135 pass |
| Mail and voice plugins | `node --test` in each | 8 and 72 pass |
| Voice (HTTP) | `cd integrations/voice-http && python3 -m unittest` | 17 pass |
| iCloud relay | `cd integrations/icloud-relay && python3 -m unittest` | pass |
| Repository checks | `python3 -m unittest discover -s tests` | 69 pass |

`testrun.py` runs the web modules four at a time and lists any module that fails.

## What the browser tests need
- **Google Chrome**, and its path in `PROCURATOR_TEST_CHROME` (the workers drive real Chrome; a few tests depend on it).
- **playwright-core** (the version the gateway image ships), and its path in `PROCURATOR_PLAYWRIGHT_PATH`.
- A display for headed tests on Linux: `xvfb-run -a node --test`.
- `PROCURATOR_NO_KEYS=1` keeps every test off real model keys.

## What passing means
- **Unit and lab tests** prove the code against our own pages and fixtures.
- **The deploy test** (`bin/test-deployment.sh`, on a deployed box) proves services, sockets, gates and versions on a real server.
- **Live runs** on real sites are what *Proven* means in the manual. Passing suites do not make a feature proven.

## Continuous integration
`.github/workflows/tests.yml` runs every suite on each push (the edition follows the files: PROCURATOR-X's suites run where its files are present), checks that derived files are fresh (the connector policy, the installers, `RELEASE.json`), and checks shell syntax. `.github/workflows/hygiene.yml` runs the secret scan and the literal scan.
