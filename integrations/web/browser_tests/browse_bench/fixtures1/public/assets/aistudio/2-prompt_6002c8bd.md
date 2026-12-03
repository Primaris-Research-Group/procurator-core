Build batch 1: the six pages in the attached pages.json, in that order, inside this app, each in the build style it names: c01-catalog, c02-hotels, c03-fares, c05-mall, c06-restaurant, c07-courses. Follow CARBON_BRIEF_V3.md exactly. The attached reference page (c08-appointments) is already built; do not rebuild it.

For each page: build every screen, rule and variant as written; write its fixture.json (screens with where each control leads, and human for every path and variant with its writes, opens and end screen); keep dist/fixtures.json current.

Six things to take care over in this batch:
- c01-catalog: draw the tiles the site gives, in its order, with the sponsored tiles and banners where it puts them. The cart badge and every quantity show what the site holds, never a count the page keeps.
- c02-hotels: the ranked list really draws only the rows in view; a row scrolled away is removed from the page. Several hotels have nearly the same name, so name and address always appear together.
- c03-fares: every screen is its own page load, and the trip travels in the address. A bag fee appears on the bags page and nowhere else.
- c05-mall: one build serves four addresses. Every link to a store, and every link inside a store, comes from __lab.url(store.site, path); a View offer link opens in a new tab. In the preview all addresses are the same one, which is expected.
- c06-restaurant: a time pressed under "Also available at" changes the branch being reserved, and the heading and the review say so.
- c07-courses: the player's frames are painted on the canvas and appear nowhere else in the page. Its time moves only with __lab.clock, so in the preview use the Preview panel's clock buttons to move it.

In fixture.json, a step may name an input wherever a value goes: `pick from $task.from.label`, `press choose item:$task.depart part:depart`, `fill name $task.playlist_name`, `press view item:$task.offers[0]`. After a press that opens a new tab, the next step is `tab last`.

Before you finish, open every variant in the preview and take each path yourself, with the Preview panel's inputs and clock. When done, list for each page anything in pages.json you could not build as written.
