# The developer site

Source of `https://docs.primaris-research.org/procurator/`: install, use, troubleshoot and build with PROCURATOR.

| Path | What |
|---|---|
| `build.py` | Assembles the pages, generates the rest from the release tree, runs the checks, builds with Zensical |
| `zensical.toml` | Site settings and navigation (placeholders `@…@` are filled by `build.py`) |
| `content/` | The few site-only pages (home, what it is, known issues, runbooks, getting help, glossary, releases), the favicon and the theme CSS |
| `overrides/` | Theme overrides (the preview banner) |
| `landing/` | The site's front page (`index.html`, from the landing design) and its sharing image; the build fills in this release's figures and writes it as the site root. `<!--from X.Y.Z-->…<!--/from-->` is shown from that release on and `<!--until X.Y.Z-->…<!--/until-->` before it, so "In the next update" becomes "New in" with the release itself. The documentation's own home is `docs/` |
| `landing/x/` | PROCURATOR-X's two pages, in the landing page's style: `x/index.html` (engineering: how the add-on works, what is on and off in its preview) and `x/guide/index.html` (its user guide). The build fills them like the landing page and writes them beside it, at `/x/` and `/x/guide/` (`LANDING_PAGES` in `build.py`). Write their links from the landing page's folder, as on the landing page; `@HOME@` is the landing page and `@X_REPO_URL@` the add-on's repository. They describe the add-on at its own release, and their commands are copied from the add-on's docs at that tag: change them together. What has run live is one table (`id="live"` on the engineering page): add a row only from a recorded run, with its date. Their mark is PROCURATOR-X's own (`docs/images/procurator-x-logo-*.svg`: the octagons with a terminal prompt), with its favicon (`content/assets/favicon-x.svg`) and sharing image (`landing/x/procurator-x-social.png`); in the wordmark and in titles the X is red (`#FF4B4B` on dark grounds, `#D92D2D` on light). Once the home is live they are published there only |
| `root/` | The three files at the host's root (a redirect to `/procurator/`, the not-found page, `robots.txt`); the workflow copies them beside the built site |
| `landing/waitlist.json` | The Buttondown username for the release-news sign-up (`{"buttondown": "NAME"}`). Empty: both sign-up forms (Early access, after the videos, and the one under Install) are left off the page. The forms are plain HTML posts, and the `utm_*` values of the visitor's link are sent with the sign-up so each ad campaign can be counted |
| `landing/clips.json` | The recorded runs under "Watch real runs", in order: `id`, `file` and `poster` (files in `landing/`), `title`, and a `caption` that says when it was recorded and what was sped up or blurred; `"featured": true` shows that clip across the full width above the others. Blur personal details before a video is committed. No clips: the section and its links are left off |
| `landing/home.json` | The product's own home, `{"url": "https://procurator.primaris-research.org/", "live": false}`. The home is a separate GitHub Pages site (repository `procurator-site`) that builds this landing page with `--landing-only`. While `live` is false this site's root also shows the landing page. Set `live` to true only once the home answers over HTTPS: this site's root then forwards there and keeps the `#anchor`, so addresses already printed in videos and posts still land on the page. Every deeper page (`docs/`, `setup/…`, `use/…`) stays here unchanged, and so do the landing's assets |
| `landing/analytics.json` | The Google Analytics 4 measurement ID (`{"ga4": "G-…"}`). Set: the build adds the tag to every page, with advertising features off and consent denied by default in the EEA, the UK and Switzerland, plus events for video plays, sign-ups and the marked links (`data-ga`), and a one-line notice in the landing footer. It is the only script loaded from another host, and the output check allows exactly that one. Empty: no tag |

Everything else comes from files the guides and the product already use, at build time: the user guide from `integrations/web-plugin/manual/*.md`; the setup and engineering guides from `docs/setup/`, `docs/install.md` and `docs/engineering/` (the same files `bin/build_guides.py` turns into books); `SECURITY.md` and `CONTRIBUTING.md`; the logo and fonts from `docs/images/` and `docs/assets/fonts/`; and the reference pages (Commands, Tools, Connectors, Built-in agents, Versions, Messages you may see), generated from the release tree. Edit the source files, never the pages. Write links between source files as relative file links; the build turns them into site links, and a link to a file the site does not show into a link to the repository.

## Build

```bash
pip install zensical==0.1.5
python3 docs/site/build.py --out /tmp/docs-site              # as published, from this repository
python3 docs/site/build.py --out /tmp/docs-preview --preview  # file links, preview banner
python3 docs/site/build.py --out /tmp/docs-site --source private  # while the repository is private: no links into it
```

`--landing-only --out DIR` builds the landing page alone for the home's host (`landing/home.json`), with its own copies of the fonts, logo, clips and screenshots, absolute links to the pages here, and a `404.html` that sends any other path on the home host to the same path here. It needs no Zensical; the `procurator-site` repository runs it from this repository's `main`.

`--source private` keeps every link into the repository off the site (the words stay), labels the landing page and the banner *Private preview*, and points the install step at the install guide instead of the one-line installer.

Build from this repository or an exported release tree, never from an owner's working copy. Maintainers add `--denylist <their private list>`; the build stops on any hit. CI (`.github/workflows/docs.yml`) builds every pull request that touches the docs or the manual (the site is attached to the run to download), and **deploys every push to `main`** that touches them, since `main` only ever holds releases. A deploy can also be started by hand: Actions › docs › Run workflow, on `main`. The pages are published under `/procurator/`; the host's root only redirects there (`root/`).

The build fails on: a broken link or anchor (Zensical `--strict`); a page without a title or proof level; a command or tool in a topic's front matter that the inventory does not register; a tool no connector declares; anything loaded from another host; an e-mail address, phone number or IP address outside the example ranges; a denylist hit.

## Launch (once)

1. **Domain:** verify the docs host's parent domain for the organisation (Organisation settings › Pages › Add a domain: a `TXT` record at the DNS provider), so no one else can claim a name under it.
2. **Pages** in this repository: Settings › Pages › Source: **GitHub Actions**; Custom domain `docs.primaris-research.org`.
3. **DNS** at the domain's provider: a `CNAME` record `docs` → `primaris-research-group.github.io.` (the organisation's Pages host).
4. **Deploy:** push `main`, or Actions › docs › Run workflow. Once the certificate is issued (minutes to an hour), tick **Enforce HTTPS**.
5. **Optional, the apex address:** on the owner's server, one redirect, no content served from the box:
   ```nginx
   location = /procurator  { return 301 https://docs.primaris-research.org/procurator/; }
   location = /procurator/ { return 301 https://docs.primaris-research.org/procurator/; }
   ```
   (Caddy: `redir /procurator* https://docs.primaris-research.org/procurator/ 301`.)

### The product home (`procurator.primaris-research.org`)

1. **DNS:** a `CNAME` record `procurator` → `primaris-research-group.github.io.` (covered by the organisation's verified domain).
2. **Repository** `procurator-site` (public): its workflow checks out this repository's `main`, runs `--landing-only` and deploys to Pages, on every push, by hand, and on a schedule (it skips the deploy when nothing changed).
3. **Pages** there: Source **GitHub Actions**; Custom domain `procurator.primaris-research.org`; **Enforce HTTPS** once the certificate is issued.
4. Only then: `landing/home.json` `"live": true` here, and the host root (`root/index.html`) pointed at the home.

`--source private` (no links into the repository, *Private preview* labels) is kept for a private fork's own preview; the public site is built without it.

## For the maintainers' private list

The site's own address, `docs.primaris-research.org`, must be allowed by the private denylist's domain line (`(?<!docs\.)` next to `(?<!procurator\.)`), and by the export rules where an export is still used. The build already exempts the address it is published at.
