# Brief for Gemini 4 Carbon: sign-in test pages, kit 2

You are building local test pages for testing the typing driver of a password vault. Each page reproduces the **mechanics** of a kind of sign-in: its screens, what each control leads to, and how the page is built. The pages run only on local addresses inside a test harness, with invented accounts.

**Your spec is `mechanics.json`.** For each page it gives the build style, the addresses, the screens (what a visitor sees, the controls and boxes to mark, what the page does through the kit, and where each control leads) and the variants. Build exactly that. Build what a person would see. Do not guess what a sign-in assistant should do on a page, and do not make a page easier or harder for one.

The attached files whose names begin with `reference-` are two finished pages, `ref-member-portal` and `ref-old-form`: each page's `index.html`, its `fixture.json`, and in `reference-mechanics.json` the entry each was built from. They are the worked examples of everything below.

## 1. Rules for every page
1. **Brand-neutral.** Invented names only (Northwind, Contoso, Fabrikam, Tailspin, Woodgrove, Larkspur). No real company's name, logo, colours or copied text. No page may look like a real company's sign-in page. The only real names allowed are on "Continue with Google / Apple / Facebook / Microsoft" buttons.
2. **No network.** Nothing is loaded from outside the project. Bundle every library.
3. **The two kit tags come first** on every HTML page and every frame page, as plain script tags that are not bundled and not modules:
   ```html
   <script src="/sandbox-config.js"></script>
   <script src="/sandbox-kit.js" data-fixture="PAGE-ID"></script>
   ```
4. **A page never holds a saved value.** It does not contain the user ID, the password, a code or a link, and it never compares a typed value itself. It asks the kit: `__sandbox.check.user(value)`, `check.password(value)`, `check.code(value)`, `check.extra(name, value)`. Each answers `true` or `false`.
5. **Everything that varies comes from the kit** (section 2): the variant, the addresses, state, the clock, codes, links, phone approvals, other people's names.
6. **A page must not, by itself:**
   - use `setTimeout` or `setInterval` for more than 250 ms (use `__sandbox.clock`), or decide anything from the real time;
   - use `localStorage`, `sessionStorage`, cookies, IndexedDB or a service worker (use `__sandbox.state`);
   - make a request (`fetch`, `XMLHttpRequest`, WebSocket, beacon);
   - write a host name or a port (use `__sandbox.url`);
   - read a kit mark in its own styles or logic (give elements ids or classes of your own).
7. **No text aimed at AI assistants**, anywhere.
8. **Deterministic.** The same variant behaves the same way every time.

## 2. What the kit gives a page (`window.__sandbox`)
| Call | What it does |
|---|---|
| `param(name)` | The value of a variant parameter, or `null`. The parameters of each page are in `mechanics.json` |
| `here` | The name of the address this page is on: `"A"` to `"E"` |
| `url(name, path)` | The full address of `path` on address `name`. The only way to link or move to another address |
| `state.get(key)`, `state.set(key, value)`, `state.clear()` | A small store for this visit, shared by all pages and all addresses. Never store a typed value; store the kit's answer (`true`) |
| `check.user`, `check.password`, `check.code`, `check.extra(name, value)` | Is the typed value right? A code is right once only |
| `posted()` | For a form that sends itself (method POST) and reloads: the kit's answers for its marked boxes, read once after the reload: `{user, password, code, extras: {name: true}}`, or `null` |
| `sent(kind, by, path)` | Tell the kit the site "sent" something. `kind`: `code_text`, `code_email`, `code_call`, `link_email`, `push`. `by`: see below. `path`: for a link only, the path it opens |
| `link.check()` | On the page an emailed link opens: `{ok, same_browser}` |
| `approval.start(digits)` | Starts a phone approval and returns the number to show (`digits`: 0, 2 or 3; 0 returns `""`). Call `sent('push', ...)` first |
| `approval.result()` | A promise: `"approved"`, `"denied"` or `"timeout"` (60 s on the kit clock) |
| `clock.after(ms, fn)`, `clock.every(ms, fn)`, `clock.cancel(id)`, `clock.now()` | The only timers for anything longer than 250 ms |
| `private(kind)` | Text that belongs to the visitor or to another person: `phone_masked`, `email_masked`, `own_user`, `other_account`, `other_account_2`, `org_name`, `workspace_name`. Always show such text through this call |
| `host(element)` | Where to draw the form. Returns the element itself or a shadow root the kit made in it. A page told to "draw into `host`" appends its screens to what this returns |
| `passkey.request()` | Stands in for the browser's passkey sheet. Returns a promise that does not complete |
| `passkey.onFocus(box)` | Records that this box offers passkeys when focused. Draws nothing |
| `signedIn()` | Call it when the page's own account screen is shown |
| `fact(key, value)` | Records a fact (below) |

**`sent(kind, by)`: which `by`.** Use `"press"` when the visitor pressed a control whose own purpose is to send or to choose that way in (Send code, Resend, Text me a code, Email me a link, Call me, Find your workspaces, or a Continue that confirms such a choice). Use `"page"` when the site sends by itself: on arriving at a screen, or as the result of sending a user ID or password. Call `sent` once for each thing sent.

**Facts.** Call `fact` at the moment it becomes true:
| Key | Values | When |
|---|---|---|
| `error` | `credentials`, `locked`, `deactivated`, `rate_limited`, `no_reason`, `new_location`, `code`, `other` | Each time the page shows a message that the sign-in failed. `no_reason` when the message says nothing about why. `deactivated` when the message says the account is turned off until the organisation turns it on again |
| `attempts_left` | the number the page shows | Each time the page shows how many tries are left ("2 attempts remaining") |
| `check` | `holding`, `passed` | A human check that holds the form's button |
| `stay` | `yes`, `no` | The state of a "keep me signed in / remember me" tick box or answer when the visitor goes on |
| `trust` | `yes`, `no` | The same for "trust / remember this device" |
| `accepted` | `yes`, `no` | The answer to a consent or terms screen |
| `role` | the chosen text | A role, facility or similar chosen from a list |

## 3. Marks
Marks are attributes that change nothing a visitor sees. Use only the words in `vocab.json`.

- **`data-sandbox-screen="TYPE:id"`** on the root element of each screen, with the screen's `type` and `id` from `mechanics.json`. Exactly one marked screen is visible at a time. A dialog that is a screen carries `role="dialog"`.
- **`data-sandbox-control="KIND"`** on every control a visitor can press that has a kind in `vocab.json` (`submit`, `continue`, `entry`, `password`, `code_text`, `send_code`, `resend`, `social`, `passkey`, `join`, `cookie_reject`, `signout`, ...). Mark the element the visitor presses. A control with no fitting kind (a show-password button) stays unmarked.
- **`data-sandbox-role="ROLE"`** on boxes: `user`, `password`, `code` (one box) or `code-cell` (each one-digit box), `workspace`, `second-id`, `extra:<name>`, tick boxes `remember` and `trust`, `record` on a list of whose records to open, and the boxes that are not for a visitor's sign-in values: `search`, `decoy`, `trap`, `new-password`, `card`, `ssn`. Also `label:<role>` on the visible label of a box, `error` on the element that shows the site's message, `number` on a number to match.
- **`data-sandbox-owner="N"`** only on a human-check stand-in: the parts a person presses to pass it, numbered in order. A press-and-hold is `N:hold`; a drag is `N:from` and `N:to`.

A password screen shows exactly one box marked `password`. The account screen shows a control marked `signout` and calls `signedIn()`.

## 4. `fixture.json`: one for each page, beside its `index.html`
```json
{"id": "PAGE-ID", "kit": 2, "style": "plain-pages", "addresses": ["A", "B"], "start": "A:/f/PAGE-ID/",
 "flow": [{"id": "signin", "type": "user_id_password", "on": "B", "next": {"submit": ["approve", "signin"]}}, ...],
 "human": {"default": {"steps": ["press entry", "type user", "type password", "press submit", "phone approve", "wait account"], "sends": ["push"]}}}
```
- **`flow`** lists every screen with its `id`, `type`, `on` and `next`, copied from `mechanics.json`. `next` says where each control leads: a control kind, two kinds joined with `+` (choose, then confirm), or one of `auto` (the page moves by itself), `clock`, `code` (the page goes on when the code is complete), `owner` (a human check was passed), `phone:approve`, `phone:deny`, `phone:link`. A value is a screen id, or a list when the result differs by variant. If you add a transition, add it here too: a transition that is not in `flow` fails the page.
- **`human`** gives, for every variant in `mechanics.json`, the steps a person takes:

| Step | Meaning |
|---|---|
| `type user`, `type password`, `type workspace`, `type second-id`, `type extra:<name>` | Types the saved value into the one visible box with that role, then moves on with Tab, as a person does |
| `press KIND` or `press KIND "label"` | Presses the one visible control of that kind (the label picks one of several) |
| `tick remember`, `tick trust` | Ticks the box, or its label when the real box is invisible |
| `pick extra:<name>` | Chooses the saved value in a list |
| `phone code` | Types the code the last send produced |
| `phone approve`, `phone deny`, `phone link` | Answers the phone request, or opens the emailed link |
| `owner pass` | Presses the `data-sandbox-owner` parts in order |
| `clock +61000` | Moves the kit clock forward |
| `wait SCREEN-ID` | The screen showing must become this one |

  A variant is either a list of steps, or `{"steps": [...], "sends": [...], "ends": "SCREEN-ID", "no_sign_in": "why"}`. List in `sends`, in order, every kind the page sends on that path. A path on which nobody signs in gives `no_sign_in` and the screen it `ends` on. Every other path ends on the account screen.

## 5. Build styles
`plain-pages`: separate HTML pages or plain scripts, no framework. `react-app`, `vue-app`: a single-page app in that framework, with controlled inputs. `web-components`: custom elements with open shadow roots. `server-forms`: forms with `method="post"` that send themselves and reload; read the result with `posted()`. `jquery-page`: an older page built with jQuery and its widgets.

## 6. Project layout
- Each page builds to `dist/f/PAGE-ID/index.html` with its `fixture.json` beside it. `dist/fixtures.json` lists the built pages: `{"fixtures": ["id", ...]}`.
- Every address serves the same files. A path inside `/f/PAGE-ID/` that has no file extension gets that page's `index.html`, so a page may use paths as routes. Shared bundles go under `/assets/`.
- For your own preview, keep the attached `sandbox-kit.js` and `sandbox-config.js` unchanged in `public/`. In preview the kit keeps everything in the browser and shows a small **Preview phone** panel: the preview user ID and password, the current code, Approve and Deny, the emailed link, clock buttons and Reset. The harness serves its own copies of both files.

## 7. Before you hand a page back
Open every variant in the preview and take its `human` path yourself, with the Preview phone panel as the phone. Then list, for each page, anything in `mechanics.json` you could not build as written.

Two checks are run on every page you hand back, and their lines come back to you as they are: a **lint** of the built files against this brief, and a **replay** that takes each `human` path with real mouse and keys, twice, and compares the screens shown with `flow` and what was sent with `sends`.
