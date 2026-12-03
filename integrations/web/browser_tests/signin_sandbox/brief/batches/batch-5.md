Build batch 5: the six pages in the attached mechanics.json, in that order, inside this app, each in the build style it names. Follow CARBON_BRIEF_V2.md exactly.

These pages ask for an approval on the visitor's phone, a passkey, a one-time code or a second identifier. Phone approvals come only from the kit (sent('push', ...), then approval.start and approval.result); a passkey request is __sandbox.passkey.request(), which never completes; a box that offers passkeys when focused calls __sandbox.passkey.onFocus(box). A code from an authenticator app is checked with check.code like any other.

For each page: build every screen and every variant as written; write its fixture.json (flow copied from mechanics.json plus anything you add, and human for every variant with its sends); keep dist/fixtures.json current. Do not change the pages of earlier batches.

Before you finish, open every variant in the preview and take its human path yourself, with the Preview phone panel as the phone. When done, list for each page anything in mechanics.json you could not build as written.
