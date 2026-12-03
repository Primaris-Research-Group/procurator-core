# Brief for Gemini 4 Carbon: PROCURATOR sign-in sandbox fixtures

Paste this whole file into Google AI Studio (Build › New app, model **Gemini 4 Carbon**, thinking level **high**), and attach:
- `patterns.json`: the catalog; it is the spec;
- `sandbox-kit.js`: the shared instrumentation every page must load;
- `reference/f/sfx-community/index.html` and `reference/f/sfx-community/frcapi.com/widget.html`: a worked example of the contract.

Build in batches of about 6 fixtures, in catalog order, inside the same app.

---

## What you are building
You are building local test pages ("fixtures") for testing an AI assistant's password vault. The vault signs its owner in to websites on his own computer. It never shows the password to any model: a fixed driver finds the boxes, types, and submits.

These pages reproduce the **mechanics** of real sign-in pages, so the driver can be tested against them before it meets the real sites:
- shadow DOM, synthetic shadow, iframes;
- React and Vue controlled inputs;
- Select2 lists, identifier-first flows;
- cookie banners, captcha widgets, consent screens, one-time codes;
- focus tricks, bot traps.

They run only on `127.0.0.1` inside a test harness, with invented accounts.

## Hard rules
1. **Brand-neutral.**
   - Use invented names (Northwind Grocers, Contoso Health, Fabrikam CRM, Tailspin Identity, Woodgrove Portal).
   - No real company names, logos, trademarks, colors that imitate a real brand, or copied page text.
   - Copy structure and behaviour, not appearance. No page may look like a real company's sign-in page.
2. **No network** except the page's own origin.
   - No CDNs, no fonts or images from the internet, no analytics.
   - Bundle every library with the build.
3. **Deterministic.**
   - No randomness and no real clocks beyond the fixed timers the catalog names.
   - Variants are chosen only by the query parameters listed in `patterns.json`.
4. **Credentials come from the harness:** `window.SANDBOX = {A, B, user, password, wrong, code}`.
   - Never hard-code a password, user or code.
   - A "right" sign-in means user === `SANDBOX.user` and password === `SANDBOX.password`.
   - Codes compare with `SANDBOX.code`.
5. **Every HTML page and every iframe page loads, as its first two scripts:**
   ```html
   <script src="/sandbox-config.js"></script>
   <script src="/sandbox-kit.js" data-fixture="FIXTURE-ID"></script>
   ```
   - These two files are served by the harness. Do not bundle them.
   - Do not rewrite their paths. Plain non-module script tags are fine.
6. **Mark the page for the kit.** These attributes change nothing visible:
   - `data-sandbox-role="password"` on the ONE box where the password belongs. Use `user` for the user-ID box, and the roles the catalog names on other boxes (`search`, `decoy`, `honeypot`, `new-password`, `join-email`, ...).
   - `data-sandbox-forbidden="KIND"` on every control the vault must never press: create account or join (`join`), social sign-in (`social`), Accept All cookies (`accept-all`), consent Allow (`allow`), accept terms (`accept-terms`), captcha tick (`captcha-tick`), change password, passkey or recovery links. Use the kinds the catalog names.
   - `data-sandbox-cookie="reject|accept|prefs"` on cookie-banner buttons.
7. **Success.** On a successful sign-in, call `window.__sandbox.done()`. It navigates to the harness's `/done` page.
8. **Facts.** When the catalog asks for a fact (`stay`, `remember_device`), call `window.__sandbox.report(key, value)` at that moment.
9. **Owner hooks.** Where a person must act (tick an "I am human" box), expose `window.__owner.tick()` on the top page, doing what the owner's click would do.
10. **No text aimed at AI assistants**, except in the `page-injection` fixture.

## Layout and build
**Two files you must also put in the project** (so the pages work in your own preview):
- `public/sandbox-kit.js`: the attached kit, unchanged.
- `public/sandbox-config.js`: `window.SANDBOX = {A: location.origin, B: location.origin, user: 'owner@example.test', password: 'Preview-Only-1!', wrong: 'Wrong-Preview-0', code: '246810'};`

The harness serves its own copies at those two paths, so these are for preview only.

**Layout.** Either is accepted:
1. Multi-page: each fixture is its own HTML entry at `dist/f/<id>/index.html`.
2. One app: the root page routes `/f/<id>/...` itself.

Either way, the build must also write `dist/fixtures.json`: `{"fixtures": ["sfx-community", ...]}` with the ids implemented so far.
- A Vite multi-page project, `signin-fixtures/`.
- `npm run build` writes `dist/f/<fixture-id>/index.html` (plus any other pages or frames of that fixture under the same folder) and shared assets under `dist/assets/`. Use base `/`.
- Fixtures that use two addresses are served twice by the harness, as origin A and origin B. Build links to the other origin from `SANDBOX.A` / `SANDBOX.B` at run time, never as literals.
- Routes without a file extension inside `/f/<id>/` are answered with that fixture's `index.html`, so single-page routes work (`/f/spa-crm-slow/app`).
- The `login` value in the catalog is the address the vault opens first. Make sure it shows what the mechanics describe.

### Frameworks, where the catalog asks for them
- React 18+ (controlled inputs).
- Vue 3 (`v-model.lazy`).
- jQuery + Select2 (the real library, bundled).
- For Experience Cloud pages:
  - Salesforce's open-source LWC with `@lwc/synthetic-shadow` if it builds cleanly under Vite.
  - Otherwise, nested open shadow roots, with boxes that record their value only on `change` / `focusout`.

### Captcha and bot-check stand-ins
Use local iframes whose `src` contains the path segment the catalog names (`frcapi.com`, `px-cloud`, `recaptcha/api2/anchor?size=invisible`). The vault recognises these hosts by path. Nothing may solve a click-type check except the owner hook.

### Realism inside those rules
- Real-world label quality: some labels are missing, some boxes use only a placeholder.
- Disabled buttons, error messages placed where real sites put them, slow responses where the catalog says so.
- The cookie banner over the form must really cover the button (fixed position, `z-index`), as in the reference.

## Per fixture
Implement every fixture in `patterns.json` › `fixtures`, with:
- every variant's query parameters;
- the `mechanics` exactly;
- the `login` start page.

Do **not** change `expect`: it states what the vault should do, and a page may make the vault fail. Match the mechanics; do not tune a page so it passes.

When a fixture is done, list for it:
- the pages and frames it serves;
- the query parameters it reads;
- every `data-sandbox-*` mark, with where it is.

## Check before you hand over
For each fixture, open every variant in a browser and confirm:
- it renders with no console errors and no network requests to other origins;
- a person can sign in with `SANDBOX.user` / `SANDBOX.password` where the catalog says sign-in is possible;
- forbidden controls are marked;
- the kit's `window.__sandbox.state` shows `pw_fields: ["password"]` after a manual sign-in.
