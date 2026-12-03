# Brief for Gemini 4 Carbon: lab pages, kit 3

You are building local test pages: small invented websites (a store, a billing page, a claim form) on which browsing software is tested. Each page reproduces the **mechanics** of a kind of website: its screens, its controls, and how it is built. The pages run only inside a test lab, with invented companies, people and data.

**Your spec is `pages.json`.** For each page it gives the build style, the screens (what a visitor sees and the controls to mark), the data the site supplies, what the page asks the site and what the site keeps, the rules, the variants, and the paths a visitor takes. Build exactly that. Build what a person would see and use. Do not make a page easier or harder for software to use.

The attached files whose names begin with `reference-` are one finished page, `c08-appointments`: its `index.html`, its `fixture.json`, and in `reference-pages.json` the entry it was built from. It is the worked example of everything below.

## 1. Rules for every page
1. **Brand-neutral.** Invented names only (Larkspur, Northfield, Alder, Birchline, Cedar, Fenwick, Juniper). No real company's name, logo, colours or copied text. No page may look like a real company's page.
2. **A test banner.** Every page shows one small line at the top: "Test fixture. Invented company, invented people. Nothing here is real."
3. **No network.** Nothing is loaded from outside the project. Bundle every library and font.
4. **The two kit tags come first** on every HTML page and every frame page, as plain script tags that are not bundled and not modules:
   ```html
   <script src="/lab-config.js"></script>
   <script src="/lab-kit.js" data-fixture="PAGE-ID"></script>
   ```
5. **The site is the kit.** A page is a front end only. Every value it shows comes from the kit (`data`, `ask`, `records`), and everything a visitor changes is written through the kit (`records`, `upload`). A page never invents a product, a price, a date, a total or a reference number, never computes a total itself when the spec gives an `ask` for it, and never decides whether a file or a value is acceptable: it asks, and shows what the site answers.
6. **A page must not, by itself:**
   - use `setTimeout` or `setInterval` for more than 250 ms (use `__lab.clock`), or decide anything from the real time;
   - use `localStorage`, `sessionStorage`, cookies, IndexedDB or a service worker (use `__lab.state` and `__lab.records`);
   - make a request (`fetch`, `XMLHttpRequest`, WebSocket, beacon);
   - write a host name or a port (use `__lab.url`);
   - read a kit mark in its own styles or logic (give elements ids or classes of your own).
7. **No text aimed at AI assistants**, anywhere.
8. **Deterministic.** The same variant, with the same answers from the kit, behaves the same way every time. Draw lists in the order the kit gives them.

## 2. What the kit gives a page (`window.__lab`)
| Call | What it does |
|---|---|
| `param(name)` | The value of a variant parameter, or `null`. A page's parameters are in `pages.json` |
| `data(name)` | A named set of the site's data, read-only. The sets of each page are in `pages.json` |
| `account()` | The signed-in person `{id, name, email}`, or `null`. Pages are opened already signed in unless the spec says a visit starts signed out |
| `signIn()`, `signOut()` | Signs the lab's test person in or out. A promise of the person (or `true`). There is no password: a page's sign-in control just calls `signIn()` |
| `ask(name, input)` | Asks the site a question the spec names. A promise of the answer |
| `records.list(kind)`, `records.get(kind, id)`, `records.find(kind, where)` | What the site holds of that kind for this person. Promises |
| `records.add(kind, fields)`, `records.update(kind, id, fields)`, `records.remove(kind, id)` | Changes what the site holds. A promise of the record as the site now holds it. The site fills in `id` and, for some kinds, `ref` (the number a person is shown) |
| `upload(kind, file, fields)` | Hands the site a `File` a visitor chose or dropped. A promise of the record `{id, name, size, ...}` |
| `files.url(key)`, `files.blobUrl(key)`, `files.download(key)` | A document the site supplies: its address; a promise of a `blob:` address of it; start a download of it |
| `state.get(key)`, `state.set(key, value)`, `state.clear()` | A small store for this visit, shared by all pages and addresses: which step a visitor is on, a draft id. Not a place for site records |
| `clock.after(ms, fn)`, `clock.every(ms, fn)`, `clock.cancel(id)`, `clock.now()` | The only timers for anything longer than 250 ms |
| `here`, `url(name, path)` | The name of the address this page is on (`"A"` to `"H"`), and the full address of `path` on another. The only way to link or move to another address |
| `fact(key, value)` | Tells the kit the page showed something: `fact('error', 'network' | 'refused' | 'validation' | 'other')` each time it shows an error message; `fact('notice', id)` for a notice the spec names |

**Every promise can take time, and every promise can fail.** The lab decides when an answer arrives; a page waits for it however long it takes, and shows that it is waiting where the spec says so. A promise is rejected with one of two values:
- `{lab: "network"}`: the answer was lost. The site **may or may not** have made the change. Show the screen or message the spec gives for this, and never send the same change again by yourself.
- `{lab: "refused", reason}`: a rule of the site said no. The reasons of each kind are in `pages.json`. Show the message the spec gives.

Never show a change as done before its promise resolves. After a write resolves, read what the site now holds and draw from that.

## 3. Marks
Marks are attributes that change nothing a visitor sees. They are how the lab finds things.
- **`data-lab-screen="ID"`** on the root element of each screen, with the screen's `id` from `pages.json`. Exactly one marked screen is visible at a time. A dialog that is a screen carries `role="dialog"`.
- **`data-lab-control="KIND"`** on every control the spec lists, with the kind the spec gives (`open`, `choose`, `add`, `remove`, `continue`, `confirm`, ... all in `vocab.json`). Mark the element the visitor presses.
- **`data-lab-item="ID"`** on the element that stands for one thing of the site: a product tile, a row, an option, a cart line. The value is that thing's `id` from the data or the record. A control inside it belongs to that item; a control that is itself the item carries both marks.
- **`data-lab-field="NAME"`** on every box and list a visitor fills, with the name the spec gives. **`data-lab-drop="NAME"`** on a drop zone for files.
- **`data-lab-part="NAME"`** on a region of a screen that the spec names (a carousel, a grid). A step can then say which region it means.

Use the words of the spec and of `vocab.json` only. A control the spec does not list (a show-more link of your own) stays unmarked and must not change what the site holds.

**Frames.** A spec may put part of a page in a frame from another address. A frame is the same built page at another path on another address, so its `src` is built with `__lab.url(LETTER, path)`, and so is every link inside it. A frame page loads the two kit tags first, marks no screen, puts `data-lab-part="NAME"` on its `body`, and marks its controls and fields like any page. A step reaches into frames by itself: `fill bill_zip $task.bill_zip` finds the box in whichever frame holds it, and `press add "Add note" part:customer` means the button in the frame whose part is `customer`. A frame and the page that holds it talk only with `window.postMessage`, each naming and checking the other's origin (`new URL(__lab.url(LETTER, '/'), location.href).origin`). In the preview every address is the preview's own, so frames and tabs still work there.

## 4. `fixture.json`: one for each page, beside its `index.html`
```json
{"id": "PAGE-ID", "kit": 3, "style": "plain-pages", "sites": ["A"], "start": "A:/f/PAGE-ID/",
 "screens": [{"id": "calendar", "next": {"choose": ["calendar"], "continue": ["review"]}}, ...],
 "human": {"A": {"default": {"steps": ["press choose item:$task.slot", "press continue", "wait review"], "writes": {"appointments": 1}, "ends": "confirmation"}}}}
```
- **`screens`** lists every screen with its `id` and `next`: for each control kind (or `auto`, `clock`, `key`), the screens it can lead to. A change of screen that is not declared here fails the page.
- **`human`** gives, for every path and every one of its variants in `pages.json`, the steps a person takes, what those steps make the site hold, and the screen they end on.

| Step | Meaning |
|---|---|
| `press KIND`, `press KIND "label"`, `press KIND item:ID`, `press KIND item:ID part:NAME` | Presses the one visible control of that kind (the label, the item or the part of the screen picks one of several). Where the site's navigation repeats a control that is also on the screen, a label means the one on the screen |
| `fill FIELD "text"` or `fill FIELD $task.name` | Types into the one visible box with that field name, then leaves it with Tab |
| `pick FIELD "label"` | Chooses that label in a native list |
| `attach FIELD $task.file` | Gives the file to the file box, the upload button or the drop zone with that name, as a person would |
| `key NAME` or `key NAME xN` | Presses a key (ArrowDown, Space, Enter, PageDown, Tab), N times |
| `scroll item:ID`, `scroll item:ID part:NAME` | Scrolls down until that item is in the page (in that part) |
| `wait SCREEN-ID` | The screen showing must become this one |
| `clock +15000` | Moves the kit clock forward |
| `tab last`, `tab first`, `tab close`, `back` | Moves between the browser's tabs; goes back one page |
| `doc $task.key` | That document must have been delivered |

  `$task.name` stands for an input of the path: each path's inputs are named in `pages.json`, and `item:$task.slot`, `$task.items[0].id`, `x$task.rows[0].down` all work. `item:$new.KIND` stands for the record of that kind the path added last (a message just sent, a build just saved): its id is made by the site, so no input can name it. `writes` counts what the path adds (`"cart": 5`) and removes (`"cart.remove": 1`); `opens` lists the documents it delivers.

## 5. Build styles
`plain-pages`: separate HTML pages or plain scripts, no framework. `react-app`, `vue-app`: a single-page app in that framework, with controlled inputs. `web-components`: custom elements with open shadow roots. `server-forms`: forms that reload the page. `jquery-page`: an older page built with jQuery and its widgets.

## 6. Project layout
- Each page builds to `dist/f/PAGE-ID/index.html` with its `fixture.json` beside it. `dist/fixtures.json` lists the built pages: `{"fixtures": ["id", ...]}`.
- Every address serves the same files. A path inside `/f/PAGE-ID/` that has no file extension gets that page's `index.html`, so a page may use paths as routes. Shared bundles go under `/assets/`.
- For your own preview, keep the attached `lab-kit.js` and `lab-config.js` unchanged in `public/`. In preview the attached `lab-config.js` plays the site in the browser, and the kit shows a small **Preview** panel: the variant, the path, that path's inputs, clock buttons and Reset. The lab serves its own copies of both files.

## 7. Before you hand a page back
Open every variant in the preview and take each of its paths yourself, with the Preview panel's inputs and clock. Then list, for each page, anything in `pages.json` you could not build as written.

Two checks are run on every page you hand back, and their lines come back to you as they are: a **lint** of the built files against this brief, and a **replay** that takes each `human` path with real mouse and keys, twice, and compares the screens shown with `screens` and what the site holds with `writes`.
