Build batch 0: move the six pages you built earlier to kit 2. They are the six pages in the attached mechanics.json, in that order. Two have new names: the page you built as entra-two-step is now two-step-stay, and sfdc-classic-verify is now classic-login-verify.

Follow CARBON_BRIEF_V2.md exactly. It replaces the earlier brief, the earlier instructions, the earlier sandbox-kit.js and patterns.json: do not use any of them again, and delete patterns.json and the earlier brief from the project if they are in it. Keep each page's design and mechanics; change how it talks to the kit:
- success: the page's own account screen with a visible sign-out control, which calls __sandbox.signedIn(). The old done() call goes.
- typed values: __sandbox.check.user / check.password / check.code. Nothing is read from window.SANDBOX.
- variants: __sandbox.param(name), with the parameter names in mechanics.json. Nothing is read from the address.
- marks: data-sandbox-screen on every screen root; data-sandbox-control with the kinds in vocab.json in place of data-sandbox-forbidden and data-sandbox-cookie; data-sandbox-role as before, with the role words in vocab.json.
- facts: __sandbox.fact in place of report, with the keys and values in the brief.
- timers over 250 ms: __sandbox.clock.after. A human-check stand-in is passed by pressing its data-sandbox-owner parts; window.__owner goes.
- the code step: call __sandbox.sent('code_email', 'page') when the code screen first opens.
- sfx-store-entry carries its own copy of the sign-in on address B, under its own path.

For each page write fixture.json (flow copied from mechanics.json, and human for every variant with its sends), and keep dist/fixtures.json current. Before you finish, open every variant in the preview and take its human path yourself. When done, list for each page anything you could not build as written.
