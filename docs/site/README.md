# The developer site

Source of `https://docs.primaris-research.org/procurator/`: install, use, troubleshoot and build with PROCURATOR.

| Path | What |
|---|---|
| `build.py` | Assembles the pages, generates the rest from the release tree, runs the checks, builds with Zensical |
| `zensical.toml` | Site settings and navigation (placeholders `@…@` are filled by `build.py`) |
| `content/` | The few site-only pages (home, what it is, known issues, runbooks, getting help, glossary, releases), the favicon and the theme CSS |
| `overrides/` | Theme overrides (the preview banner) |

Everything else comes from files the guides and the product already use, at build time: the user guide from `integrations/web-plugin/manual/*.md`; the setup and engineering guides from `docs/setup/`, `docs/install.md` and `docs/engineering/` (the same files `bin/build_guides.py` turns into books); `SECURITY.md` and `CONTRIBUTING.md`; the logo and fonts from `docs/images/` and `docs/assets/fonts/`; and the reference pages (Commands, Tools, Connectors, Built-in agents, Versions, Messages you may see), generated from the release tree. Edit the source files, never the pages. Write links between source files as relative file links; the build turns them into site links, and a link to a file the site does not show into a link to the repository.

## Build

```bash
pip install zensical==0.1.5
python3 docs/site/build.py --out /tmp/docs-site              # as published, from this repository
python3 docs/site/build.py --out /tmp/docs-preview --preview  # file links, preview banner
```

Build from this repository or an exported release tree, never from an owner's working copy. Maintainers add `--denylist <their private list>`; the build stops on any hit. CI (`.github/workflows/docs.yml`) builds every pull request that touches the docs or the manual and deploys only on a release tag.

The build fails on: a broken link or anchor (Zensical `--strict`); a page without a title or proof level; a command or tool in a topic's front matter that the inventory does not register; a tool no connector declares; anything loaded from another host; an e-mail address, phone number or IP address outside the example ranges; a denylist hit.

## Launch (with the repository going public)

1. **Pages:** Settings › Pages › Source: GitHub Actions; Custom domain `docs.primaris-research.org`; Enforce HTTPS.
2. **DNS** at the domain's provider: a `CNAME` record `docs` → `primaris-research-group.github.io.` (the organisation's Pages host). Verify the domain for the organisation in GitHub first, so no one else can claim it.
3. **The landing page's address on the apex:** on the owner's server, one redirect, no content served from the box:
   ```nginx
   location = /procurator  { return 301 https://docs.primaris-research.org/procurator/; }
   location = /procurator/ { return 301 https://docs.primaris-research.org/procurator/; }
   ```
   (Caddy: `redir /procurator* https://docs.primaris-research.org/procurator/ 301`.)
4. Remove the preview banner by building without `--preview` (CI does).

## For the maintainers' private list

The site's own address, `docs.primaris-research.org`, must be allowed by the private denylist's domain line (`(?<!docs\.)` next to `(?<!procurator\.)`), and by the export rules where an export is still used. The build already exempts the address it is published at.
