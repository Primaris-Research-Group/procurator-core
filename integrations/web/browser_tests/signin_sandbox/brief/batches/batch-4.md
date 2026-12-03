Build batch 4: the six pages in the attached mechanics.json, in that order, inside this app, each in the build style it names. Follow CARBON_BRIEF_V2.md exactly.

These pages sign people in with codes, emailed links and QR codes. Everything that is sent comes from the kit: call __sandbox.sent at the moment the page sends, take codes with check.code, and for an emailed link pass the path the link opens as the third argument of sent; on the page the link opens, ask link.check(). A QR code is a drawing only: it encodes nothing and nothing scans it.

For each page: build every screen and every variant as written; write its fixture.json (flow copied from mechanics.json plus anything you add, and human for every variant with its sends); keep dist/fixtures.json current. Do not change the pages of earlier batches.

Before you finish, open every variant in the preview and take its human path yourself, with the Preview phone panel as the phone. When done, list for each page anything in mechanics.json you could not build as written.
