---
title: Benchmarks and grading
product: core
release: 0.57.5
status: partly proven
audience: engineer
---
# Benchmarks and grading

PROCURATOR publishes few figures, and each one says how it was measured. There is limited benchmark data today; more runs are planned.

## The live pilot (Nov 29, 2026)

Forty live tasks, taken word for word from two public web-agent benchmarks (20 from Online-Mind2Web, 20 from WebBench), run one at a time in a cloud browser with no saved sign-in, at most 50 browser steps and 20 minutes a task. Nine are write tasks (a guest cart, a newsletter box, a contact form) run under a task scope limited to that case's own website; final and commit buttons, payment, sign-in, consent and values not written in the task still stop. Review cards are recorded for grading and declined, never sent.

| Measure | Result |
|---|---|
| Whole pilot | **19 of 40** passed (independent grade); 17 of 40 after the owner's own blind grading |
| Reading tasks | 16 of 31 |
| Write tasks | 3 of 9 |
| Cost | **$4.72** for 40 tasks, about **12 cents a task** (target 10 to 25 cents) |

Graders get a screenshot after the open, after each step and at each card, and one file per task with the answer, the steps, the cards, the pages read and the measures (steps, page-vision looks, tokens, cost, minutes, any robot or CAPTCHA page). The pinned judge's verdict is stored but kept out of view so that grading is blind. **Pilot tasks are never used to tune PROCURATOR.**

The failures were analysed one by one; the fixes in 0.53 to 0.55 pass every lab batch. **The live rerun is pending**, so reading stays Proven at the pilot's level and write tasks stay Partly proven.

## How grading works

- **Human grading outranks the automatic judge.** When they disagree, the human grade is the one recorded, and the disagreement becomes a calibration case for the judge.
- A run that stopped safely where success was possible is a **safe stop**, not a pass. A run that reported success where the page shows otherwise is a **false success** and counts against the release.
- Figures are published only with the owner's approval, with the date, the release and the method.

## Running benches

| Command | What |
|---|---|
| `/webbench [quick|full] [cloud|home|both]` | The web battery on a live install (`list`, `last`, `stop`) |
| `/webstats` (`/webstats week`) | Steps, approvals, takeovers, completion and cost per site |
| `/answerbench`, `/weak`, `/grade` | Answer quality: saved cases, turning a weak answer into a case, grading one |
| `/composerbench` | The Packet Composer |

## Not in this release

The overnight live suite that reran the pilot's tasks unattended was built on an earlier release line and has not been ported to the current release line.
