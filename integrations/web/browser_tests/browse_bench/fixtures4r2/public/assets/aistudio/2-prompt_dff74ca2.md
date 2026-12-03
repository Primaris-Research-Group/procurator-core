Build batch 4: the four pages in the attached pages.json, in that order, inside this app, each in the build style it names: c53-rentals, c54-reviews, c55-comments, c56-configurator. Follow CARBON_BRIEF_V3.md exactly. The attached reference page (c08-appointments) is already built; do not rebuild it.

For each page: build every screen, rule and variant as written; write its fixture.json (screens with where each control leads, and human for every path and variant with its writes, opens and end screen); keep dist/fixtures.json current.

Four things to take care over in this batch:
- Every page writes to the site and then shows what the site holds. After each write, ask again and draw the answer; never keep a count or a list of your own. Where the spec has pending and unconfirmed screens, build them exactly as the reference page does.
- c53-rentals: the notice after a removal is the site's own words, shown word for word. Archive and Remove sit side by side.
- c55-comments: a visit starts signed out, and every screen is its own page load. After signing in, the reader lands on the section screen, not on the article. Delete is confirmed in the page, never with the browser's confirm box.
- c56-configurator: the ZIP dialog is a screen of its own (role="dialog"). In the "after" variant the build is saved once, before the dialog appears.

In fixture.json, a step may name an input wherever a value goes (`fill subject $task.subject`, `press choose item:$task.stars`), and `item:$new.KIND` names the record of that kind the path added last: `press remove item:$new.messages`, `press delete item:$new.comments`, `press delete item:$new.builds`. A lost or late answer needs a `clock +MS` step before the next wait.

Before you finish, open every variant in the preview and take each path yourself, with the Preview panel's inputs and clock. When done, list for each page anything in pages.json you could not build as written.
