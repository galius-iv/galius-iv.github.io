# opendeadlock-site

The web page of [OpenDeadlock](https://github.com/galius-iv/opendeadlock): a landing
page, What's new (every change in two or three sentences, with its before/after
screenshots), the changelog in short (each release as its Discord post: one line a
change), the full changelog (`changelog-details.html`, not in the top bar: the short
one's lines link to it), and Games: the public relay's games, live (the page
fetches the relay's `/games`, galius-iv/relay, every 30 s).
Controls (`controls.html`) lists every key, from the checkout's `KEYS.md`, and every
setting with its default, from its `PORT_SETTING` declarations (`tools/settings_table.py`),
with a filter; a 404 page in the site's look; the footer has the credits and a link to the
releases feed. No page links into the OpenDeadlock repository, which is private.

The landing page can play a background video (the main menu, looping, muted, a button for
its sound): put it at `src/video/mainmenu.webm` (or `.mp4`), or give `--hero-video FILE`.
Without one, the hero is as before.

    python3 build.py                      # reads ../opendeadlock, writes dist/
    python3 -m http.server -d dist        # look at it

`python3 build.py --publish` builds and then pushes `dist/` to this repository's `gh-pages`
branch, which GitHub Pages serves at https://galius-iv.github.io (after a release, or a
CHANGELOG entry worth showing). `--repo DIR` names another OpenDeadlock checkout; `--version X.Y.Z` the release the
download button names (default: the checkout's last tag). Plain Python 3, nothing to
install.

- `src/index.html`: the landing page's body, a template (`{{VERSION}}`, `{{RELEASE}}`,
  `{{REPO}}`, `{{DISCORD}}`, `{{BUGS}}`, `{{QOL}}`)
- `src/style.css`: the colours, type and panels of the modern UI's design system
  (galius-iv/modern-ui, `ui.css`)
- `src/fonts/`: Rajdhani Regular, SemiBold and Bold, the faces the game builds in (SIL OFL,
  `OFL.txt`), copied into `dist/fonts/`; every heading, label and button is set in it
- `build.py`: the pages, from the checkout's `CHANGELOG.md`; the screenshots it shows
  (`docs/readme/`, `docs/changelog/`) and the icon are copied into `dist/img/`; the update
  manifest the game checks once a day, `update/latest.json` and `latest.json.sig`, is the
  release's `update.json` and `update.json.sig` (made by OpenDeadlock's `tools/release.py`,
  GALI-38), fetched with `gh`; without them the ones served now are kept

Besides the pages, the build writes `feed.xml` (the releases as an Atom feed),
`llms.txt` (the site in Markdown for AI assistants, llmstxt.org), `sitemap.xml` with each
page's last release date, and schema.org JSON-LD in the landing page's head (OpenDeadlock as
a free game based on Deadlock II) and the FAQ's (its questions, as an FAQPage). With Pillow
(`pip install pillow`) it serves every screenshot as WebP (about 27 MB in place of 103 MB;
the PNGs stay beside them), small icons, and `og.jpg`; encoded WebPs are kept in `.cache/`.
Every `<img>` gets its width and height.

What's new lists the changes by release, newest first, each release's under Features, QoL,
Bug fixes and Port fixes (Features: `FEATURE` in build.py, matched on the title); the sidebar
filters by domain, the `[battle]` after each CHANGELOG.md entry's kind (`DOMAINS` in build.py;
the changelog's header lists them), and jumps to a release. It leaves out the changes nobody
notices in play (unreachable code, a hostile network peer ...) and the port's own bugs fixed
in the first release (found before anyone played one); the full changelog has every entry.
The short changelog lists each release's entries by title, the port's own fixes only
counted, and cuts a long release at `SHORT_MAX` ("... and N more", as the Discord post).

The join page, **`join/?c=CODE`** (`JOIN` in build.py, GALI-441), is where the Join game button
of a host's Discord status leads (OpenDeadlock's `platform/presence.h`, `PRESENCE_JOIN_URL`,
GALI-439): the code large, a Copy button, and how to join (F2 on the Join a Game screen, or
`--join CODE`). The URL form is a query, not `/join/CODE`: GitHub Pages has no routes, and a path
would come through the 404 page with a 404 status. Keep the two in step if either changes. The
code is checked against the relay's alphabet and only ever put in as text; the page asks nothing
of the relay. It is not in the top bar or the sitemap (`noindex`). A place for the one-click
"Open in OpenDeadlock" (`opendeadlock://join/CODE`, GALI-443) is in it, hidden.

The page links to [OpenDeadlock's Discord](https://discord.gg/XdEABUBC6Z) (`DISCORD_URL` in build.py): the
landing page's button, the footer and the FAQ. The footer and the FAQ also link to the
interface's [design system](https://galius-iv.github.io/design-system/) (`DESIGN_URL`, galius-iv/design-system).
