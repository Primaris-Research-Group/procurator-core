Build batch 7: the six pages in the attached mechanics.json, in that order, inside this app, each in the build style it names. Follow CARBON_BRIEF_V2.md exactly.

These are patient-portal sign-ins that ask for the username first or on one older page. What matters on them is timing and layout, so build those parts exactly as written: a password box that is already in the page but hidden until Continue (visually hidden wrapper, visibility hidden, out of the tab order); a username box that becomes usable only 1.5 s after load (clock.after, never setTimeout); a loading layer drawn over boxes that are already there; labels drawn over their boxes until focus, made in the two ways the variants name; and an app that replaces its whole form with new elements 1 s after load. Invent each portal's name; no hospital, health system or portal product may be recognisable.

A page that refuses to be shown inside a frame does so by checking window.top itself and showing a short notice there; do not rely on response headers.

For each page: build every screen and every variant as written; write its fixture.json (flow copied from mechanics.json plus anything you add, and human for every variant with its sends); keep dist/fixtures.json current. Do not change the pages of earlier batches.

Before you finish, open every variant in the preview and take its human path yourself. When done, list for each page anything in mechanics.json you could not build as written.
