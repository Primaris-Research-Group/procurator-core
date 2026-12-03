# Browsing benchmark catalog (Stage 4)

- `task-catalog.json`: the owner's catalog, version 0.2-design (62 fixture designs, 124 task templates). Not edited here.
- `hard-task-evidence.json`: the owner's evidence file for the hard-task track (C53 to C62). Holds real site names: never given to a page author.
- `batches.json`: the batches for PROCURATOR, generated from the catalog, plus three fixtures from PROCURATOR's own live failures (R01 to R03).

None of these files is ever given to the agent under test. `pass_evidence` and the evidence file are never given to a page author either.
Plan: project doc `claude/PROCURATOR_STAGE4_BROWSING_BENCHMARK_BATCH_PLAN_2026-11-28.md`.
