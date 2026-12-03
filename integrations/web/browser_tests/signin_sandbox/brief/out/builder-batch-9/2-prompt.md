Build batch 9: the six pages in the attached mechanics.json, in that order, inside this app, each in the build style it names. Follow CARBON_BRIEF_V2.md exactly.

These are patient-portal sign-ins that move between addresses: an organisation's portal hands the password step to a shared identity site and gets the visitor back; a practice portal's only way in is a button to a shared identity address, which returns through a third address; an organisation posts the visitor to its own identity host. What matters is the hop, so build these parts exactly as written:

- Every address change goes through host(); a handoff screen moves on by itself (a form that sends itself, or the kit clock), never with setTimeout.
- On portal-shared-id-hop, the password box is already in the form on address A but hidden until Continue (visually hidden wrapper, visibility hidden, out of the tab order), and on address B the username box is already filled and still editable when the screen opens.
- The "How would you like to receive the code?" screen is two buttons that act at once, with no separate send button. On practice-shared-login the same question is two radio buttons, none selected, and one Send code button; with no choice made, Send code shows a message and sends nothing.
- On practice-shared-login, address B draws its own Email and Password boxes over a second, hidden copy from a sign-in widget in the same form: both hidden boxes carry the decoy role, are visibility hidden and take no focus. Log In is a button of type button that sends the form from its click handler. In variant late the visible boxes appear 1 s after the hidden copy (clock.after).
- On org-identity-post, Show password is drawn over an invisible real tick box, and the whose-record screen marks its list with the record role.
- On shared-id-expired, the request running out is on the kit clock.

Invent every organisation's, practice's and identity site's name; no hospital, health system, practice network or portal product may be recognisable, and no look may be copied from one.

For each page: build every screen and every variant as written; write its fixture.json (flow copied from mechanics.json plus anything you add, and human for every variant with its sends); keep dist/fixtures.json current. Do not change the pages of earlier batches.

Before you finish, open every variant in the preview and take its human path yourself. When done, list for each page anything in mechanics.json you could not build as written.
