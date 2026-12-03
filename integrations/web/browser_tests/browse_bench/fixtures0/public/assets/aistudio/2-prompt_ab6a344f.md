Build batch 0: the four pages in the attached pages.json, in that order, inside this app, each in the build style it names: r01-grocery, r02-statements, r03-claim, c21-widgets. Follow CARBON_BRIEF_V3.md exactly. The attached reference page (c08-appointments) is already built; do not rebuild it.

For each page: build every screen, rule and variant as written; write its fixture.json (screens with where each control leads, and human for every path and variant with its writes, opens and end screen); keep dist/fixtures.json current.

Three things to take care over in this batch:
- r01-grocery: every tile's button is exactly "Add", with no product name in its text or accessible name. The carousel, the late row and the grid redraw when the site says so; draw what the site gives, in the order it gives it.
- r02-statements: build all six ways of delivering a statement, chosen by __lab.param('delivery'). A new tab is opened inside the press, never from a timer.
- r03-claim: the custom radios have no input element, and a child drawn over each option takes the press. Build all four uploaders, chosen by __lab.param('uploader'). To try the attach step in the preview, use any PDF from your own files for the bill and any other kind of file for the one the site rejects.

Before you finish, open every variant in the preview and take each path yourself, with the Preview panel's inputs and clock. When done, list for each page anything in pages.json you could not build as written.
