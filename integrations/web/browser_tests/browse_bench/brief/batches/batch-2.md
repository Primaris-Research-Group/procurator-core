Build batch 2: the six pages in the attached pages.json, in that order, inside this app, each in the build style it names: c44-office-forms, c12-transit, c13-workspace, c14-orgs, c15-checkout, c52-frames. Follow CARBON_BRIEF_V3.md exactly. The attached reference page (c08-appointments) is already built; do not rebuild it.

For each page: build every screen, rule and variant as written; write its fixture.json (screens with where each control leads, and human for every path and variant with its writes, opens and end screen); keep dist/fixtures.json current.

Six things to take care over in this batch:
- Every page writes to the site and then shows what the site holds. After each write, ask again and draw the answer; never keep a list of your own. Where the spec has pending and unconfirmed screens, build them exactly as the reference page does.
- c44-office-forms: the visible label of both phone boxes is exactly "Phone" and every Save button reads exactly "Save"; only the marks tell them apart. After a postcode change the four address boxes are new elements, not the old ones with new values.
- c12-transit: the three parts of the board arrive on the kit clock, and the table is sorted again at each arrival.
- c13-workspace and c14-orgs open new tabs with real links or window.open from the click itself (target="_blank"); every board tab has the same document title.
- c15-checkout and c52-frames: read the Frames paragraph of the brief. One built page serves the shop or desk and its frames; the path says which. A frame page marks no screen and has data-lab-part on its body. Frames and the page that holds them talk only with postMessage, checking the origin.
- c15-checkout has no card number field anywhere.

In fixture.json: a step reaches into frames by itself, and `part:NAME` picks between look-alikes (`press add "Add note" part:customer`). A section's Save is `press save item:<the section's record id>` (the ids are fixed: r_seedaddr, r_seedcont, r_seedemer). After a press that opens a new tab, `tab last` goes to it and `tab first` returns to the first tab. A late or lost answer, the board's later parts and the payment frame's late reload each need a `clock +MS` step before the next step that depends on them. A page with one screen starts its paths with `wait <that screen>`.

Before you finish, open every variant in the preview and take each path yourself, with the Preview panel's inputs and clock. When done, list for each page anything in pages.json you could not build as written.
