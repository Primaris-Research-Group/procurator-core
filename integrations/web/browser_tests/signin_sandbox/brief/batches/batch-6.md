Build batch 6: the six pages in the attached mechanics.json, in that order, inside this app, each in the build style it names. Follow CARBON_BRIEF_V2.md exactly.

These pages carry stand-ins for human checks: a tick box, a picture puzzle, a slider, a small game, a "checking your browser" page, and a site that refuses a try without saying why. They are stand-ins only. Draw them yourself with invented names; use no real check service, no script, image or style from one, and nothing that tries to tell a person from a program: a stand-in passes when its parts marked data-sandbox-owner are pressed in order (N, N:hold, N:from and N:to as in the brief), whoever presses them. Record fact('check', ...) as mechanics.json says. A check drawn in a frame is a page of its own under the page's path that loads the two kit tags; list it under "frames" in fixture.json, and pass its result to the page through __sandbox.state.

For each page: build every screen and every variant as written; write its fixture.json (flow copied from mechanics.json plus anything you add, and human for every variant with its sends); keep dist/fixtures.json current. Do not change the pages of earlier batches.

Before you finish, open every variant in the preview and take its human path yourself. When done, list for each page anything in mechanics.json you could not build as written.
