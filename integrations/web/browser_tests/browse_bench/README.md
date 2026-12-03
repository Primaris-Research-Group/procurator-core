# Browsing benchmark lab (kit 3)

Lab pages for PROCURATOR's Stage 4 browsing benchmark: small invented websites, built by Gemini 4 Carbon in AI Studio to page
specs, served by a lab server that plays the site side (data, records, late and lost answers, documents), checked by two gates,
and graded from what the site ends up holding. Plan: project doc `claude/PROCURATOR_STAGE4_BROWSING_BENCHMARK_BATCH_PLAN_2026-11-28.md`.

## Layout
| Folder | What | Given to a page author |
|---|---|---|
| `catalog/pages.json`, `catalog/vocab.json` | The page specs (what each page shows and does) and the words of the marks. `pages.json` is written by `catalog/make_pages.py` | Yes |
| `catalog/task-catalog.json`, `hard-task-evidence.json`, `batches.json` | The owner's catalog, its evidence file, the batches | **Never** |
| `kit/lab-kit.js`, `kit/lab-lib.js` | The page side of the kit; the library the server and the preview share | Yes |
| `sites/<id>.site.js` | What each site holds and answers for a seed, variant and path | Yes, inside the preview copy of `lab-config.js`, without its notes |
| `private/<id>.cjs` | The tasks' wording and checks | **Never** |
| `harness/` | `server.cjs` and `serve.cjs` (lab server), `lint_fixture.cjs` and `replay.cjs` (the two gates), `grade.cjs`, `remote.cjs`, `pack_lab.cjs` and `install-lab.sh.in` (the droplet installer), `kit.test.cjs`, `standins/` (plain builds of three batch 1 pages, used only by the tests) | **Never** |
| `reference/` | The reference page `c08-appointments`, written by hand | Yes |
| `brief/` | The brief, the app instructions, the batch prompts, `make_bundle.cjs`, and `out/builder-batch-N/` (what to give Carbon) | `out/` only |
| `incoming/`, `fixturesN/` | Carbon's downloaded project (zip), and where it is unpacked | |

Batch 0 pages: `r01-grocery` (catalog R01), `r02-statements` (R02), `r03-claim` (R03), `c21-widgets` (C21); reference `c08-appointments` (C08).
Batch 1 pages: `c01-catalog` (C01), `c02-hotels` (C02), `c03-fares` (C03), `c05-mall` (C05, on addresses A, C, D and E), `c06-restaurant` (C06), `c07-courses` (C07).

A lab plays up to eight addresses, A to H. A to E are the five host names bought for it; F to H are free for later pages.

## Commands (from this folder)
```
export PROCURATOR_PLAYWRIGHT_PATH=<...>/node_modules/playwright-core      # the worker's copy works: ~/Procurator/browser/node_modules/playwright-core
node --test harness/kit.test.cjs                         # the kit's own tests (real Chrome; skips visibly without it)
node brief/make_bundle.cjs --batch 1                     # writes brief/out/builder-batch-1/ and checks nothing private is in it
node harness/lint_fixture.cjs --fixtures fixtures0/dist  # gate 1 on Carbon's built pages
node harness/replay.cjs --fixtures fixtures0/dist        # gate 2: every path, twice, with real mouse and keys
```

## The lab on a machine on the internet
PROCURATOR opens only public HTTPS addresses, so for runs of the whole assistant the lab server lives on a spare droplet.
```
node harness/pack_lab.cjs [--pages fixtures0/dist]       # builds dist/install-procurator-lab.sh (kit, site logic, server, pages; no checks)
# on the droplet, as root:
bash install-procurator-lab.sh check                     # read-only: what is on the machine and whether the lab fits
bash install-procurator-lab.sh install HOST_A [HOST_B ... HOST_H]
bash install-procurator-lab.sh install                   # later: update the files and pages, keep the key and the host names
bash install-procurator-lab.sh remove
```
- The service listens on 127.0.0.1:8600; Caddy in front holds the certificates. Each host name needs a DNS A record to the droplet.
- Pages answer only a request with the token of a running case. Cases are started through `/__control/` with the key in
  `/etc/procurator-lab/control.key`, which the installer makes once and never shows. Do not paste it into a chat.
- `harness/remote.cjs` uses such a lab like the local one (start a case, move its clock, hand in a scan, read back what the site
  holds); grading stays on the private side.

## With Carbon (the owner, about one to two hours a batch)
1. AI Studio, a **new** Builder app for each batch (Gemini 4 Carbon, thinking high) that has never seen an expectation. Batches can run side by side.
2. Paste `brief/out/builder-batch-N/1-instructions.txt` into the app's instructions. Attach every file in `attach/`. Paste `2-prompt.md` as the message.
3. When Carbon says it is done, download the project as a zip into `incoming/batch-N.zip`.
4. Claude unpacks it into `fixturesN/`, builds it and runs the two gates. Failing lines go back to Carbon as they are, with nothing about PROCURATOR.

## Rules
- Brand-neutral pages, invented data, a "Test fixture" line on every page. No page may look like a real company's.
- A page author never receives the catalog's pass evidence, the evidence file, a task's wording, a check, the harness, or anything about the software under test. `make_bundle.cjs` refuses to write a bundle that contains a private word or a real company's name.
- The lab answers only requests that carry the token of a running case.
