#!/usr/bin/env python3
"""OpenDeadlock's web page: a landing page, What's new and the full changelog.

    python3 build.py [--repo DIR] [--out DIR] [--version X.Y.Z]

Reads an OpenDeadlock checkout (--repo, default ../opendeadlock: its CHANGELOG.md,
screenshots, icon and tags) and writes DIR (default `dist/`, gitignored) from
`src/index.html` (the landing page, a template), `src/style.css` and CHANGELOG.md:

- index.html     the landing page; the download button names the last tag (`git describe`)
- whatsnew.html  every change a player notices, two or three sentences each, from the
                 entry's "After:" part, with its before/after screenshots; by release,
                 newest first
- changelog.html short, as the Discord announcement (tools/announce.py): each release,
                 its date and its changes one line each (the entries' titles), each
                 linking to its details; a long release shows its first SHORT_MAX
- changelog-details.html  CHANGELOG.md in full, grouped by release (the first tag whose
                 CHANGELOG.md names the entry) rather than by day; What's new tags each
                 change with its release too. Not in the top bar or the sitemap: reached
                 from the short changelog's and What's new's links
- games.html     the public relay's games, live (fetched by the page from RELAY_GAMES)
- downloads.html every platform's zip and the APK of the last release, from this
                 repository's release of it (DL_URL; sizes and date from gh)
- faq.html       the FAQ, from src/faq.html (a template, as the landing page)
- update/latest.json, latest.json.sig
                 the update manifest the game checks once a day, and its signature
                 (OpenDeadlock's GALI-38): the release's update.json and update.json.sig,
                 which tools/release.py made and put in this repository's release (gh);
                 without them, the ones the site serves now are kept

with the screenshots it shows (docs/readme/, docs/changelog/) and the icon copied beside
them, so the folder can be served as it is (`python3 -m http.server -d dist`).
Plain Python, nothing to install; the colours and type are the modern UI's
(../modern-ui/ui.css).
"""
import argparse
import functools
import html
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(os.path.dirname(HERE), "opendeadlock")  # the checkout; --repo sets it
# no GitHub link in the top bar or footer (GALI-415): the OpenDeadlock repository is private,
# so a visitor found nothing there. Its files the pages used to link (README, KEYS.md, the
# settings) are pages of the site now (controls.html, the FAQ)
# the players' Discord server: finding games, questions, bugs
DISCORD_URL = "https://discord.gg/XdEABUBC6Z"
# the interface's design system, public (GALI-507): its screens, components and how to change them
DESIGN_URL = "https://galius-iv.github.io/design-system/"
# The downloads: the release's files again, as a release of this repository, which is
# public (the OpenDeadlock repository is private, so its releases' links work only for its
# members). The page links only here for downloads.
DL_URL = "https://github.com/galius-iv/galius-iv.github.io"
# where the pages are served: link previews and the sitemap need absolute addresses
SITE_URL = "https://galius-iv.github.io/"
# each page's file and the sentence search engines and link previews show for it
PAGES = {
    "home": ("index.html", "Deadlock 2 (1998) rebuilt from its own code: the same game, native "
             "on Windows, macOS, Linux and Android, in HD, with a modern interface, network play "
             "that works and the original's bugs fixed. Bring your own copy from GOG or Steam."),
    "downloads": ("downloads.html", "Download OpenDeadlock for Windows, macOS, Linux or Android. "
                  "You need your own copy of Deadlock 2."),
    "new": ("whatsnew.html", "Every change a player notices in OpenDeadlock against the original "
            "Deadlock 2: bug fixes, new features and quality of life, with screenshots."),
    "log": ("changelog.html", "OpenDeadlock's changelog, by release: what each release "
            "changed against the original Deadlock 2, one line a change."),
    # not in the top bar nor the sitemap (HIDDEN_PAGES): the short changelog links to it
    "details": ("changelog-details.html", "OpenDeadlock's full changelog, by release: every "
                "change against the original Deadlock 2 and how it was checked."),
    "games": ("games.html", "OpenDeadlock's network games on the public relay, live: games "
              "waiting for players, games under way, and how to join."),
    "controls": ("controls.html", "OpenDeadlock's keys and settings: every key of the original "
                 "and the port's new ones, and every setting of opendeadlock.ini with its default."),
    # GitHub Pages serves it for any address it has no file for (GALI-415)
    "notfound": ("404.html", "This page is not here. OpenDeadlock: Deadlock 2 (1998) rebuilt "
                 "from its own code."),
    "faq": ("faq.html", "Questions about OpenDeadlock: what you need, installing, network play, "
            "saves and reporting a bug."),
    # the game's Discord status links here: join/?c=CODE (GALI-439, GALI-441)
    "join": ("join/", "Join a network game of OpenDeadlock by its code: copy it, then paste it "
             "on the Join a Game screen."),
}
# The public relay (galius-iv/relay): its /games, JSON open to any page (CORS *), counts the
# games and names those their hosts listed (net_public=1); games.html fetches it.
HIDDEN_PAGES = {"details", "notfound", "join"}
# the short changelog: the changes a release shows before "... and N more" (as the
# Discord post cuts a long list)
SHORT_MAX = 12
RELAY_GAMES = "https://opendeadlock-relay.fly.dev/games"
# the relay's uptime, watched by UptimeRobot (its page refuses to be framed: a link)
RELAY_STATUS = "https://stats.uptimerobot.com/OMP1tX2SSi"
# UptimeRobot's monitor of the relay (its /healthz every 5 min): the monitor-specific key,
# read-only and for this one monitor, so it may be public. Shields draws the Games badges.
UPTIME_KEY = "m804709281-1c2aa9d9648118257c6ecd63"
UPTIME_BADGE = "https://img.shields.io/uptimerobot/%s/" + UPTIME_KEY + "?style=flat-square&amp;label=%s"

KINDS = [  # (key, label), in the filter's order
    ("feature", "Features"),
    ("qol", "QoL"),
    ("game", "Bug fixes"),
    ("port", "Port fixes"),
]

DOMAINS = [  # (key, label): where in the game a change is, CHANGELOG.md's [domain] after the
    ("battle", "Battle"),     # kind; What's new's sidebar, in this order. The keys are the
    ("armies", "Armies"),     # changelog header's list (its check_docs.py refuses others).
    ("ai", "AI"),
    ("colony", "Colony"),
    ("map", "World map"),
    ("empire", "Empire"),
    ("scenarios", "Scenarios"),
    ("multiplayer", "Multiplayer"),
    ("saves", "Saves"),
    ("interface", "Interface"),
    ("mobile", "Mobile"),
    ("system", "System"),
]

# The settings and platform changes that are features (a new way to play or a new
# platform); the rest of them are quality of life. By title, chosen by hand.
FEATURE = re.compile(r"modern UI|Android|Native Linux|Hotseat: several|\brelay\b|"
                     r"HD terrain|3D world map|zoom|\bfog\b|Realm borders|Health bars|"
                     r"A console|Keys can be remapped|IPv6|another language|Sharp on Retina|"
                     r"Alt\+Enter|Arrows on the world map|what it would produce|"
                     r"Custom terrain|random map before")


# ---------------------------------------------------------------- markdown

def inline(text):
    """CHANGELOG.md's inline markdown: code, bold, italics, links."""
    codes = []

    def keep(m):
        codes.append("<code>%s</code>" % html.escape(m.group(1)))
        return "\0%d\0" % (len(codes) - 1)

    text = re.sub(r"`([^`]+)`", keep, text)
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", text)

    def link(m):
        label, url = m.group(1), m.group(2)
        if not re.match(r"[a-z]+:", url) and not url.startswith("#"):
            # a file of the OpenDeadlock repository, which is private: the page that has it,
            # else the words alone (a link there is a 404 for any visitor)
            url = REPO_PAGES.get(url.split("#")[0])
            if not url:
                return label
        return '<a href="%s">%s</a>' % (html.escape(url), label)

    text = re.sub(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)\)", link, text)
    return re.sub(r"\0(\d+)\0", lambda m: codes[int(m.group(1))], text)


# the OpenDeadlock repository's files the site has a page for (inline() links there)
REPO_PAGES = {"KEYS.md": "controls.html#keys", "docs/arch/settings.md": "controls.html#settings",
              "opendeadlock.default.ini": "controls.html#settings", "NETWORK.md": "faq.html#online",
              "README.md": "index.html"}


IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)\)")


def figure(alt, src):
    src = img_path(src)
    return ('<figure><a href="%s"><img src="%s" alt="%s" loading="lazy"></a>'
            '<figcaption>%s</figcaption></figure>'
            % (src, src, html.escape(alt), inline(alt)))


def img_path(src):
    return "img/" + os.path.basename(src)


def png_size(src):
    """A PNG's width and height, from its header; None if it is not found."""
    for p in (src, os.path.join("docs", "changelog", os.path.basename(src))):
        path = os.path.join(ROOT, p)
        if os.path.isfile(path):
            with open(path, "rb") as f:
                head = f.read(24)
            if head[:8] == b"\x89PNG\r\n\x1a\n":
                return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    return None


def before_after(pics):
    """The entry's before/after pair for the slider, [(caption, src)] -> (before, after) or
    None: a `X-before.png` with `X-after.png`, or else with the first other `X-*.png` (the
    zoomed views: `colonyzoom-in`); both of one size, or the slider would not line up."""
    for b in [p for p in pics if os.path.basename(p[1]).endswith("-before.png")]:
        prefix = os.path.basename(b[1])[:-len("before.png")]
        others = [p for p in pics if p is not b and os.path.basename(p[1]).startswith(prefix)]
        others.sort(key=lambda p: not os.path.basename(p[1]).endswith("-after.png"))
        for a in others:
            size = png_size(b[1])
            if size and size == png_size(a[1]):
                return b, a
    return None


def compare(pair, small=False):
    """A before/after slider (compare.js): the after picture, the before over it clipped
    at the handle; a range input across it moves the handle, by mouse, touch or keys."""
    (bcap, bsrc), (acap, asrc) = pair
    w, h = png_size(bsrc)

    def label(cap, default):
        return html.escape(cap if 0 < len(cap) <= 40 else default)

    return ('<div class="compare%s" style="aspect-ratio:%d/%d">'
            '<img src="%s" alt="%s" loading="lazy">'
            '<div class="cmp-before"><img src="%s" alt="%s" loading="lazy"></div>'
            '<i class="cmp-handle"></i>'
            '<span class="cmp-label l">%s</span><span class="cmp-label r">%s</span>'
            '<input type="range" min="0" max="100" value="50" aria-label="Before and after">'
            '</div>' % (" small" if small else "", w, h, img_path(asrc), html.escape(acap),
                        img_path(bsrc), html.escape(bcap),
                        label(bcap, "Before"), label(acap, "After")))


def blocks(lines):
    """Split lines into blocks: ('p', text) ('ul', [items]) ('table', rows) ('img', [(alt, src)])."""
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            out.append(("table", rows))
            continue
        if re.match(r"[-*] ", line):
            items = []
            while i < len(lines) and lines[i].strip():
                if re.match(r"[-*] ", lines[i]):
                    items.append(lines[i][2:].strip())
                else:
                    items[-1] += " " + lines[i].strip()
                i += 1
            out.append(("ul", items))
            continue
        para = []
        while (i < len(lines) and lines[i].strip() and not lines[i].startswith("|")
               and not (para and re.match(r"[-*] ", lines[i]))):
            para.append(lines[i].strip())
            i += 1
        text = " ".join(para)
        imgs = IMAGE.findall(text)
        if imgs and not IMAGE.sub("", text).strip():
            out.append(("img", imgs))
        else:
            out.append(("p", text))
    return out


def render(blks, pair=None):
    """Blocks to HTML; a before/after `pair` becomes a slider where its pictures were."""
    parts = []
    skip = {pair[0][1], pair[1][1]} if pair else set()
    placed = [False]

    def shots(figs):
        figs = [(a, s) for a, s in figs
                if s not in skip and os.path.basename(s) not in HIDDEN_PICTURES]
        out = ""
        if skip and not placed[0]:
            out += compare(pair)
            placed[0] = True
        if figs:
            out += '<div class="shots">%s</div>' % "".join(figure(a, s) for a, s in figs)
        return out

    for kind, val in blks:
        if kind == "p":
            parts.append("<p>%s</p>" % inline(val))
        elif kind == "ul":
            parts.append("<ul>%s</ul>" % "".join("<li>%s</li>" % inline(x) for x in val))
        elif kind == "img":
            parts.append(shots(val))
        elif kind == "table":
            if any(IMAGE.search(c) for r in val for c in r):
                # a table of screenshots: its first row captions the pictures below
                caps, pics = val[0], [IMAGE.search(c) for r in val[1:] for c in r]
                parts.append(shots([(caps[k] if k < len(caps) else m.group(1), m.group(2))
                                    for k, m in enumerate(p for p in pics if p)]))
            else:
                head, *body = val
                parts.append("<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (
                    "".join("<th>%s</th>" % inline(c) for c in head),
                    "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % inline(c) for c in r)
                            for r in body)))
    return "\n".join(parts)


# ---------------------------------------------------------------- the changelog

def parse_changelog():
    """[(date, [entry])], each entry a dict: title, kind, key, domains, slug, lines."""
    text = open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read()
    intro, *days = re.split(r"^## ", text, flags=re.M)
    out, slugs = [], set()
    for day in days:
        head, _, rest = day.partition("\n")
        chunks = re.split(r"^### ", rest, flags=re.M)
        lead, entries = chunks[0], []
        for chunk in chunks[1:]:
            title, _, body = chunk.partition("\n")
            kind = ""
            if " -- " in title:
                title, kind = title.rsplit(" -- ", 1)
            domains = []
            m = re.search(r"\s*\[([a-z, ]+)\]\s*$", kind)
            if m:
                kind, domains = kind[:m.start()], [d.strip() for d in m.group(1).split(",")]
            if not domains:  # an older checkout: What's new would be one ungrouped list
                sys.exit("build.py: CHANGELOG.md's %r has no [domain] after its kind; is %s "
                         "up to date (git pull)?" % (title, ROOT))
            unknown = set(domains) - set(dict(DOMAINS))
            if unknown:
                sys.exit("build.py: CHANGELOG.md's %r names domains it does not know: %s"
                         % (title, ", ".join(sorted(unknown))))
            slug = base = re.sub(r"[^a-z0-9]+", "-", re.sub(r"`", "", title.lower())).strip("-")[:60]
            n = 2
            while slug in slugs:
                slug, n = "%s-%d" % (base, n), n + 1
            slugs.add(slug)
            key = kind_key(kind)
            if key in ("setting", "platform"):
                key = "feature" if FEATURE.search(title) else "qol"
            entries.append({"title": title.strip(), "kind": kind.strip(),
                            "key": key, "domains": domains, "slug": slug,
                            "lines": body.rstrip().split("\n")})
        out.append((head.strip(), lead.strip(), entries))
    return intro, out


def by_version(days):
    """The changelog's days regrouped by release: [(version, lead, [entry])], newest first.
    An entry belongs to the first tag whose CHANGELOG.md names it (by title); one no tag
    names yet is "Unreleased". Each entry gets its "version"."""
    try:
        tags = subprocess.check_output(["git", "tag", "--list", "v*", "--sort=v:refname"],
                                       cwd=ROOT, text=True).split()
    except (subprocess.CalledProcessError, OSError):
        tags = []
    first = {}
    for tag in tags:
        text = subprocess.check_output(["git", "show", tag + ":CHANGELOG.md"], cwd=ROOT, text=True)
        for title in re.findall(r"^### (.*)$", text, flags=re.M):
            first.setdefault(title.rsplit(" -- ", 1)[0].strip(), tag)
    groups = {}
    for _, lead, entries in days:
        for e in entries:
            e["version"] = first.get(e["title"], "Unreleased")
            groups.setdefault(e["version"], ([], []))[1].append(e)
        if lead:  # only "Before this log": the start, before the first release
            groups.setdefault(tags[0] if tags else "Unreleased", ([], []))[0].append(lead)
    order = ["Unreleased"] + tags[::-1]
    return [(v, "\n\n".join(groups[v][0]), groups[v][1]) for v in order if v in groups]


def kind_key(kind):
    first = kind.split(",")[0].split("(")[0].strip().lower()
    if first.startswith("port") or first == "documentation":
        return "port"
    if first.startswith("game"):
        return "game"
    if first.startswith("setting"):
        return "setting"
    return "platform"


def noticeable(entry, oldest=False):
    """False for the changes What's new leaves out: those nobody sees in play (unreachable
    code, a hostile peer ...), and the port's own bugs fixed in the oldest release (found
    before anyone played a release). A port fix of a later release fixes what players of an
    earlier one met (0.4.0's event log, its workers jumping back), so it is shown."""
    if entry["key"] == "port" and oldest:
        return False
    note = entry["kind"].lower()
    return not re.search(r"\bno (visible |audible )?effect|unreachable|none in play|bad peer|"
                         r"no visible|no audible|normal play unchanged|documentation", note)


SENTENCE = re.compile(r"(?<=[.!?])[\")]?\s+(?=[A-Z\"(`])")


def summary(entry):
    """Two or three sentences: what the player gets, from the entry's "After:" part."""
    prose = []
    for kind, val in blocks(entry["lines"]):
        if kind != "p":
            continue
        if re.match(r"(Checked|How|Not yet|Played|Reproduced)\b", val):
            break
        prose.append(val)
    text = " ".join(prose)
    text = re.sub(r"^((#\d+|`[0-9a-f]{7,12}`)(, (#\d+|`[0-9a-f]{7,12}`))*)[^.]*?\.\s+", "", text)
    text = re.sub(r"^#\d+, (`\w+`)? ?\([^)]*\)\.\s+", "", text)
    m = re.search(r"\bAfter(, ([^:]+))?:\s*", text)
    if m:
        rest = text[m.end():]
        text = (m.group(2)[0].upper() + m.group(2)[1:] + ": " + rest) if m.group(2) else rest
    text = re.split(r"\s+Checked( by)?[: ]", text)[0]
    sentences = [s.strip() for s in SENTENCE.split(text) if s.strip()]
    keep, size = [], 0
    for s in sentences:
        if keep and (len(keep) == 3 or size + len(s) > 300):
            break
        keep.append(s)
        size += len(s)
    text = " ".join(keep)
    if text:
        text = text[0].upper() + text[1:]
    return text


def short(entry, limit=150):
    """One short sentence for What's new: the summary's first, its asides in brackets
    dropped, cut at a clause (or a word) when it is still long."""
    text = summary(entry)
    text = re.sub(r"\s*\([^()]*\)", "", text)
    text = (SENTENCE.split(text) or [""])[0].strip()
    if len(text) > limit:
        cut = max(text.rfind(c, 0, limit) for c in ("; ", ": ", ", ", " -- "))
        if cut < limit // 2:
            cut = text.rfind(" ", 0, limit)
        text = text[:cut].rstrip(" ,;:-")
    text = text.rstrip(".")
    return text + "." if text else ""


def plain_title(entry):
    """The title without its setting's name in brackets: for the sidebar."""
    return re.sub(r"\s*\(`[^`]*`[^)]*\)", "", entry["title"]).strip()


# Screenshots the site does not show: frames caught halfway through an animation, which
# read as noise out of the game (zoomswitch's way in and out).
HIDDEN_PICTURES = {"zoomswitch-in.png", "zoomswitch-out.png"}


def images(entry):
    """The entry's screenshots: [(caption, src)], less HIDDEN_PICTURES."""
    return [p for p in _images(entry) if os.path.basename(p[1]) not in HIDDEN_PICTURES]


def _images(entry):
    out = []
    for kind, val in blocks(entry["lines"]):
        if kind == "img":
            out += val
        elif kind == "table":
            caps = val[0]
            pics = [IMAGE.search(c) for r in val[1:] for c in r]
            pics = [p for p in pics if p]
            if pics:
                out += [(caps[k] if k < len(caps) else p.group(1), p.group(2))
                        for k, p in enumerate(pics)]
        elif kind == "p":
            out += IMAGE.findall(val)
    return out


# ---------------------------------------------------------------- pages

def page(title, active, body, version, extra_head="", key=None):
    """A page; active is the top bar's link lit, key (default active) the PAGES entry. A <base>
    in extra_head goes first in the head: a browser resolves the stylesheet's and icons'
    addresses as it reaches them, so a <base> after them leaves them the page's folder's (the
    404 page at a nested address, join/)."""
    key = key or active
    base = re.search(r'\s*<base [^>]*>', extra_head)
    if base:
        extra_head = extra_head.replace(base.group(0), "")
        base = base.group(0).strip()
    nav = "".join('<a href="%s"%s>%s</a>' % (href, ' class="on"' if key == active else "", label)
                  for key, href, label in [("downloads", "downloads.html", "Downloads"),
                                           ("new", "whatsnew.html", "What's new"),
                                           ("controls", "controls.html", "Controls"),
                                           ("games", "games.html",
                                            'Online [<b class="n" id="nav-online">&ndash;</b>]'),
                                           ("faq", "faq.html", "FAQ")])
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">%(base)s
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s</title>
<meta name="description" content="%(desc)s">
<link rel="canonical" href="%(url)s">
<meta property="og:type" content="website">
<meta property="og:site_name" content="OpenDeadlock">
<meta property="og:title" content="%(title)s">
<meta property="og:description" content="%(desc)s">
<meta property="og:url" content="%(url)s">
<meta property="og:image" content="%(site)simg/og.jpg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="OpenDeadlock: Deadlock 2's world map in the modern interface">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#07090d">
<link rel="icon" href="img/icon-64.png">
<link rel="apple-touch-icon" href="img/icon-180.png">
<link rel="alternate" type="application/atom+xml" title="OpenDeadlock releases" href="feed.xml">
<link rel="stylesheet" href="style.css">%(extra)s
<!-- Google Tag Manager: the {'gtm.start', event: 'gtm.js'} push is what fires the container's
     triggers (Initialization / Page View); loading gtm.js without it sends GA nothing -->
<script>(function(w,d,s,l,i){w[l]=w[l]||[];w[l].push({'gtm.start':
new Date().getTime(),event:'gtm.js'});var f=d.getElementsByTagName(s)[0],
j=d.createElement(s),dl=l!='dataLayer'?'&l='+l:'';j.async=true;j.src=
'https://www.googletagmanager.com/gtm.js?id='+i+dl;f.parentNode.insertBefore(j,f);
})(window,document,'script','dataLayer','GTM-NRDTCGKT');</script>
</head><body>
<noscript><iframe src="https://www.googletagmanager.com/ns.html?id=GTM-NRDTCGKT"
height="0" width="0" style="display:none;visibility:hidden"></iframe></noscript>
<header class="top"><div class="wrap">
  <a class="brand" href="index.html"><img src="img/icon-64.png" alt="">OpenDeadlock</a>
  <button class="menu" aria-label="Menu" aria-expanded="false" aria-controls="nav"><i></i><i></i><i></i></button>
  <nav id="nav">%(nav)s<a class="ext" href="%(discord)s">Discord<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M6 3H3v10h10v-3M9 2h5v5M14 2 7 9" fill="none" stroke="currentColor" stroke-width="1.6"/></svg></a></nav>
</div></header>
<script>
// the phone's menu: the button opens the top bar's links below it; a link, Esc or a click
// outside closes them
(() => {
  const top = document.querySelector('.top'), btn = top.querySelector('.menu');
  const set = (open) => { top.classList.toggle('open', open); btn.setAttribute('aria-expanded', open); };
  btn.addEventListener('click', () => set(!top.classList.contains('open')));
  top.querySelectorAll('nav a').forEach((a) => a.addEventListener('click', () => set(false)));
  document.addEventListener('click', (e) => { if (!top.contains(e.target)) set(false); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') set(false); });
})();
// the top bar's Online count: the games on the public relay right now (waiting + under way),
// from its /games every 30 s; a dash when the relay is not reached
(() => {
  const n = document.getElementById('nav-online');
  const load = () => fetch(%(relay)s, { cache: 'no-store' }).then(r => r.json()).then(g => {
    n.textContent = (g.now.lobbies ?? 0) + (g.now.playing ?? 0);
  }).catch(() => { n.textContent = '\u2013'; });
  load();
  setInterval(() => { if (!document.hidden) load(); }, 30000);
})();
</script>
%(body)s
<footer><div class="wrap">
  <p><strong>Unofficial.</strong> Not affiliated with or endorsed by the rights holder of
  Deadlock 2. No game data is included: you need your own copy of Deadlock 2 (<a
  href="https://www.gog.com/game/deadlock_2_shrine_wars">GOG</a> or <a
  href="https://store.steampowered.com/app/328450">Steam</a>).</p>
  <div class="credits">
    <p><strong>Credits and thanks.</strong> Deadlock II: Shrine Wars was made by
    <strong>Cyberlore Studios</strong> and published by <strong>Accolade</strong> in 1998;
    every rule, picture and sound you play is theirs. Thanks to the players who kept it alive
    for 25 years on the Gallius IV forum, and to everyone on Discord who tests, reports bugs and
    hosts games. OpenDeadlock is built on <a href="https://libsdl.org">SDL 3</a>,
    <a href="https://github.com/richgel999/miniz">miniz</a>,
    <a href="https://github.com/nothings/stb">stb_truetype</a> and
    <a href="https://monocypher.org">Monocypher</a>, and set in
    <a href="https://fonts.google.com/specimen/Rajdhani">Rajdhani</a> by the Indian Type
    Foundry (SIL Open Font License).</p>
  </div>
  <p class="dim links">OpenDeadlock v%(version)s &middot; <a href="changelog.html">Changelog</a>
  &middot; <a href="feed.xml" type="application/atom+xml">Subscribe to releases (RSS/Atom)</a>
  &middot; <a href="%(design)s">Design system</a>
  &middot; <a href="%(discord)s">Discord</a></p>
</div></footer>
<script src="lightbox.js"></script>
<script src="compare.js"></script>
</body></html>
""" % {"title": html.escape(title), "desc": html.escape(PAGES[key][1]),
       "url": SITE_URL + ("" if key == "home" else PAGES[key][0]), "site": SITE_URL,
       "nav": nav, "relay": json.dumps(RELAY_GAMES), "body": body, "version": version, "discord": DISCORD_URL,
       "design": DESIGN_URL, "extra": extra_head, "base": "\n" + base if base else ""}


def entry_title(entry):
    return inline(entry["title"])


def domain_chips(entry):
    return "".join('<span class="chip d-%s">%s</span>' % (d, dict(DOMAINS)[d])
                   for d in entry["domains"])


def whatsnew(days, version, used):
    """Every change a player notices, one short sentence each, by release, newest first, and
    in each under Features, QoL, Bug fixes and Port fixes; the sidebar shows one domain's
    (Battle, Colony ...) or all, and jumps to a release."""
    oldest = days[-1][0] if days else None
    releases = [(ver, [e for e in entries if noticeable(e, ver == oldest)])
                for ver, _, entries in days]
    releases = [(ver, es) for ver, es in releases if es]
    items = [e for _, es in releases for e in es]
    counts = {}
    for e in items:
        for d in e["domains"]:
            counts[d] = counts.get(d, 0) + 1
    side = ['<a class="filt k-all on" href="#all" data-k="all">All<span>%d</span></a>' % len(items)]
    side += ['<a class="filt" href="#%s" data-k="%s">%s<span>%d</span></a>'
             % (k, k, label, counts[k]) for k, label in DOMAINS if counts.get(k)]
    side.append('<div class="section-title">Versions</div>')
    side += ['<a class="ver" href="#%s">%s</a>' % (anchor(ver), html.escape(ver))
             for ver, _ in releases]
    sections = []
    for ver, es in releases:
        cards = {}
        for e in es:
            pics = images(e)
            pair = before_after(pics)
            used.update(src for _, src in pics)
            pics = pics[:2]
            shots = ""
            if pair:
                shots = compare(pair, small=True)
            elif pics:
                shots = '<div class="thumbs">%s</div>' % "".join(
                    '<a href="%s"><img src="%s" alt="%s" loading="lazy"></a>'
                    % (img_path(src), img_path(src), html.escape(alt)) for alt, src in pics)
            cards.setdefault(e["key"], []).append(
                '<article class="item" id="%s" data-d="%s"><div class="item-text"><h3>%s</h3>'
                '<p>%s <a class="more" href="changelog-details.html#%s">More</a></p>'
                '<span class="meta">%s<span class="date">%s</span></span></div>%s</article>'
                % (e["slug"], " ".join(e["domains"]), inline(plain_title(e)), inline(short(e)),
                   e["slug"], domain_chips(e), html.escape(ver), shots))
        date = tag_date(ver) if ver != "Unreleased" else None
        groups = ['<section class="group k-%s"><h3 class="kind">%s</h3>%s</section>'
                  % (k, label, "\n".join(cards[k])) for k, label in KINDS if cards.get(k)]
        sections.append('<section class="release" id="%s"><h2>%s%s</h2>%s</section>'
                        % (anchor(ver), "Not released yet" if ver == "Unreleased" else html.escape(ver),
                           ' <span class="date">%s</span>' % date if date else "",
                           "\n".join(groups)))
    body = """<main class="wrap doc with-toc">
<aside class="toc side">%s</aside>
<div>
<h1>What's new</h1>
<p class="lead">What plays differently from the original Deadlock 2, release by release,
newest first; the sidebar shows one part of the game alone. The
<a href="changelog-details.html">full changelog</a> has the details.</p>
<p class="subscribe"><a class="btn" href="feed.xml" type="application/atom+xml"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2 2a12 12 0 0 1 12 12M2 6.5A7.5 7.5 0 0 1 9.5 14" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="3" cy="13" r="1.6" fill="currentColor"/></svg>Subscribe</a>
<span class="dim">to the releases: the feed (RSS/Atom) in your reader, or Discord's announcements.</span></p>
<div class="items">%s</div>
</div>
</main>
<script>
// the sidebar's filters: All, or one domain alone, each under Features, QoL and Bug fixes
// (a kind with none of the domain's hidden); the address keeps it (#battle), and an
// address naming a change (#its-slug) shows all
const filts = document.querySelectorAll('.filt'), items = document.querySelectorAll('.item');
function show(k) {
  if (![...filts].some(f => f.dataset.k === k)) k = 'all';
  filts.forEach(f => f.classList.toggle('on', f.dataset.k === k));
  items.forEach(i => i.hidden = k !== 'all' && !i.dataset.d.split(' ').includes(k));
  document.querySelectorAll('.group, .release').forEach(g => g.hidden = !g.querySelector('.item:not([hidden])'));
}
filts.forEach(f => f.addEventListener('click', e => {
  e.preventDefault();
  history.replaceState(null, '', f.dataset.k === 'all' ? location.pathname : '#' + f.dataset.k);
  show(f.dataset.k);
  window.scrollTo(0, 0);
}));
show(location.hash.slice(1));
</script>""" % ("".join(side), "\n".join(sections))
    return page("What's new - OpenDeadlock", "new", body, version)


def anchor(ver):
    return re.sub(r"[^a-z0-9]+", "-", ver.lower()).strip("-")


def tag_date(tag):
    """The release's day (its tag's commit), or None: Unreleased, or git cannot say."""
    try:
        return subprocess.check_output(["git", "log", "-1", "--format=%as", tag], cwd=ROOT,
                                       text=True, stderr=subprocess.DEVNULL).strip() or None
    except (subprocess.CalledProcessError, OSError):
        return None


def changelog(days, version):
    """The changelog in short, as the release's Discord post: each release, its date and
    its changes one line each (the title and where in the game), each line linking to its
    details on changelog-details.html; the port's own bugs fixed only counted. A long
    release shows its first SHORT_MAX and links to the rest."""
    toc, parts = [], []
    for ver, _, entries in days:
        shown = [e for e in entries if e["key"] != "port"]
        port = len(entries) - len(shown)
        toc.append('<a href="#%s">%s</a>' % (anchor(ver), html.escape(ver)))
        date = tag_date(ver) if ver != "Unreleased" else None
        head = "%d change%s" % (len(shown), "s" * (len(shown) != 1))
        if port:
            head += " &middot; %d port fix%s" % (port, "es" * (port != 1))
        lines = ['<li><a href="changelog-details.html#%s">%s</a> <span class="dom">(%s)</span></li>'
                 % (e["slug"], inline(plain_title(e)),
                    ", ".join(dict(DOMAINS)[d] for d in e["domains"]))
                 for e in shown[:SHORT_MAX]]
        more = len(shown) - SHORT_MAX
        rest = ('<a href="changelog-details.html#%s">... and %d more</a>' % (anchor(ver), more)
                if more > 0 else '<a href="changelog-details.html#%s">Details</a>' % anchor(ver))
        parts.append('<section class="rel" id="%s"><h2>%s%s</h2><p class="rel-meta">%s</p>'
                     '%s<p class="rel-more">%s</p></section>'
                     % (anchor(ver), html.escape(ver),
                        ' <span class="date">%s</span>' % date if date else "", head,
                        "<ul>%s</ul>" % "".join(lines) if lines else "", rest))
    body = """<main class="wrap doc with-toc">
<aside class="toc"><div class="section-title">Versions</div>%s</aside>
<div>
<h1>Changelog</h1>
<p class="lead">What each release changed against the original Deadlock 2, one line a
change. Each line links to its details in the <a href="changelog-details.html">full
changelog</a>: why, how it was checked, before/after screenshots and the port's own fixes.
<a href="whatsnew.html">What's new</a> has every change by where in the game.</p>
<p class="subscribe"><a class="btn" href="feed.xml" type="application/atom+xml"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2 2a12 12 0 0 1 12 12M2 6.5A7.5 7.5 0 0 1 9.5 14" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="3" cy="13" r="1.6" fill="currentColor"/></svg>Subscribe</a>
<span class="dim">to the releases: the feed (RSS/Atom) in your reader, or Discord's announcements.</span></p>
%s
</div>
</main>""" % ("".join(toc), "\n".join(parts))
    return page("Changelog - OpenDeadlock", "log", body, version)


def changelog_details(intro, days, version, used):
    toc, parts = [], []
    for ver, lead, entries in days:
        toc.append('<a href="#%s">%s</a>' % (anchor(ver), html.escape(ver)))
        sec = ['<h2 id="%s">%s</h2>' % (anchor(ver), html.escape(ver))]
        for e in entries:
            used.update(src for _, src in images(e))
            chip = '<span class="chip k-%s">%s</span>' % (e["key"], html.escape(e["kind"] or "change"))
            sec.append('<article id="%s" class="entry"><div class="card-head">%s%s'
                       '<h3><a href="#%s">%s</a></h3></div>%s</article>'
                       % (e["slug"], chip, domain_chips(e), e["slug"], entry_title(e),
                          render(blocks(e["lines"]), before_after(images(e)))))
        if lead:  # what the first steps changed, before the log began: the oldest, so last
            sec.append('<article id="before" class="entry"><div class="card-head">'
                       '<h3><a href="#before">Before this log</a></h3></div>%s</article>'
                       % render(blocks(lead.split("\n"))))
        parts.append("<section>%s</section>" % "\n".join(sec))
    intro_body = re.sub(r"^# .*\n", "", intro).strip()
    body = """<main class="wrap doc with-toc">
<aside class="toc"><div class="section-title">Versions</div>%s</aside>
<div>
<h1>Full changelog</h1>
<p class="lead">Every change in detail. The <a href="changelog.html">changelog</a> has each
release in short.</p>
<div class="intro">%s</div>
%s
</div>
</main>""" % ("".join(toc), render(blocks(intro_body.split("\n"))), "\n".join(parts))
    return page("Full changelog - OpenDeadlock", "log", body, version, key="details")


# The release's zips: (platform, its zip's tail, what it runs on). From the release notes
# release.py writes (OpenDeadlock's tools/release.py).
PLATFORMS = [
    ("Windows", "windows-x64", "64-bit Windows"),
    ("Windows", "windows-x86", "32-bit build: 32-bit or 64-bit Windows"),
    ("macOS", "macos-arm64", "macOS 26 or later, Apple silicon. Not notarized: once, in its folder, "
                             "<code>xattr -dr com.apple.quarantine .</code>"),
    ("Linux", "linux-x86_64", "x86_64, glibc 2.28 or later (2018 on); SDL3 is in the zip. The first "
                              "start opens your desktop's folder and file dialogs (xdg-desktop-portal or "
                              "zenity); without them, <code>gamedir=</code> in <code>opendeadlock.ini</code>"),
    ("Linux", "linux-arm64", "arm64, glibc 2.28 or later; SDL3 is in the zip. The first start opens "
                             "your desktop's folder and file dialogs (xdg-desktop-portal or zenity); "
                             "without them, <code>gamedir=</code> in <code>opendeadlock.ini</code>"),
]


NOT_FOUND = """<main class="wrap doc notfound">
<p class="eyebrow">404</p>
<h1>This territory is not on the map.</h1>
<p class="lead">The page you asked for is not here: it may have moved, or the address has a
typo. From here:</p>
<div class="cta">
  <a class="btn primary big" href="index.html">Home</a>
  <a class="btn big" href="downloads.html">Downloads</a>
  <a class="btn big" href="whatsnew.html">What's new</a>
  <a class="btn big" href="faq.html">FAQ</a>
</div>
</main>"""


# The join page (GALI-441): join/?c=CODE, where the Join game button of a host's Discord status
# leads (OpenDeadlock's platform/presence.h, PRESENCE_JOIN_URL; GALI-439). A query, not
# /join/CODE: GitHub Pages has no routes, and a path would come through the 404 page with a 404
# status. The code is checked against the relay's alphabet (net.c's is_code: six of
# 23456789ABCDEFGHJKLMNPQRSTUVWXYZ; case, spaces and dashes do not matter) and only ever put in
# as text. Nothing is asked of the relay: the game says whether the code still works. Without
# JavaScript the code is still in the address, and the page says where.
JOIN = """<main class="wrap doc joinpage">
<p class="eyebrow">Network game</p>
<h1 id="join-title">Join a game of OpenDeadlock</h1>
<div class="joincode" id="join-box" hidden>
  <span class="dim">The game's code</span>
  <b id="join-code"></b>
  <button class="btn primary" id="join-copy" type="button">Copy the code</button>
  <!-- the one-click "Open in OpenDeadlock" (opendeadlock://join/CODE) goes here once the game
       registers that link type (GALI-443): until then, the code is copied and pasted -->
  <a class="btn" id="join-open" hidden>Open in OpenDeadlock</a>
</div>
<p class="lead bad" id="join-bad" hidden>This is not a game's code. A code is six letters and
digits, such as <code>K7Q4MD</code>: ask the host for it again.</p>
<noscript><p class="lead">The game's code is the six letters and digits at the end of this
page's address, after <code>?c=</code>.</p></noscript>
<h2>How to join</h2>
<ol class="steps">
  <li>Start OpenDeadlock and choose <em>Multiplayer</em>, then <em>TCP/IP</em> and
  <em>Join a game</em>.</li>
  <li>On the Join a Game screen press <kbd>F2</kbd> (<em>Join by code</em>) and paste the code.
  The game finds the host through the relay: nothing to set up, no port to open.</li>
  <li>Or start it from a command line: <code id="join-cmd">DEADLOCK --join CODE</code>.</li>
</ol>
<p class="dim">You and the host need the same version of OpenDeadlock. A game takes no new
players once it has started, nor once it is full: the game says so if the code no longer
works.</p>
<div class="cta">
  <a class="btn primary big" href="downloads.html">Get OpenDeadlock</a>
  <a class="btn big" href="games.html">Other games waiting</a>
  <a class="btn big" href="%(discord)s">Discord</a>
</div>
<p class="dim">You need your own copy of Deadlock 2 (GOG or Steam) to play.</p>
</main>
<script>
(() => {
  const ALPHABET = '23456789ABCDEFGHJKLMNPQRSTUVWXYZ';
  const raw = new URLSearchParams(location.search).get('c') || '';
  const code = raw.toUpperCase().replace(/[\\s-]/g, '');
  const ok = code.length === 6 && [...code].every((ch) => ALPHABET.includes(ch));
  if (!raw) return;                         // no code given: the steps alone
  if (!ok) { document.getElementById('join-bad').hidden = false; return; }
  document.title = 'Join game ' + code + ' - OpenDeadlock';
  document.getElementById('join-title').textContent = 'Join game ' + code;
  document.getElementById('join-code').textContent = code;
  document.getElementById('join-cmd').textContent = 'DEADLOCK --join ' + code;
  document.getElementById('join-box').hidden = false;
  const copy = document.getElementById('join-copy');
  copy.addEventListener('click', () => {
    const done = () => { copy.textContent = 'Copied'; setTimeout(() => { copy.textContent = 'Copy the code'; }, 1500); };
    if (navigator.clipboard) navigator.clipboard.writeText(code).then(done, () => select());
    else select();
  });
  // no clipboard (an old browser, a page not over https): the code selected for Ctrl+C
  function select() {
    const r = document.createRange();
    r.selectNodeContents(document.getElementById('join-code'));
    const s = getSelection(); s.removeAllRanges(); s.addRange(r);
  }
})();
</script>"""


# the settings' sections (the OpenDeadlock checkout's tools/settings_table.py SECTIONS), as
# the Controls page names them; "test" is left out (the tests' and developers' own)
SETTING_SECTIONS = [("window", "Window"), ("map", "World map"), ("modern", "Modern UI"),
                    ("input", "Keys and mouse"), ("sound", "Sound"), ("network", "Network"),
                    ("battle", "Battles"), ("game", "Game"), ("ai", "Computer players"),
                    ("replays", "Replays"), ("info", "What the game tells you"),
                    ("system", "System")]


# the landing page's background video: the main menu, looping, muted until the visitor's
# button turns its sound on (GALI-415). The first of these there is; none, no video
HERO_VIDEO = next((p for p in (os.path.join(HERE, "src", "video", "mainmenu." + e) for e in ("webm", "mp4"))
                   if os.path.isfile(p)), None)


def hero_video(path, out):
    """the landing page's HERO_CLASS and HERO_VIDEO: the video copied to dist/video/ and its
    element, over the modern main menu's screenshot as its poster; nothing without one"""
    shutil.rmtree(os.path.join(out, "video"), ignore_errors=True)
    if not path or path == "none":
        return {"HERO_CLASS": "", "HERO_VIDEO": ""}
    if not os.path.isfile(path):
        sys.exit("build.py: no hero video %s" % path)
    os.makedirs(os.path.join(out, "video"))
    ext = os.path.splitext(path)[1].lower()
    shutil.copy(path, os.path.join(out, "video", "mainmenu" + ext))
    return {"HERO_CLASS": " has-video", "HERO_VIDEO": """
  <div class="hero-bg">
    <video autoplay muted loop playsinline preload="auto" poster="img/modern-mainmenu.png"
      aria-label="OpenDeadlock's main menu, moving">
      <source src="video/mainmenu%s" type="video/%s">
    </video>
    <button class="sound" type="button" aria-pressed="false" title="The video's sound">
      <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2 6h3l4-3v10l-4-3H2z" fill="currentColor"/><path d="M11 5.5a3.5 3.5 0 0 1 0 5M12.5 3.5a6 6 0 0 1 0 9" fill="none" stroke="currentColor" stroke-width="1.4"/></svg><span>Sound off</span>
    </button>
  </div>""" % (ext, "webm" if ext == ".webm" else "mp4")}


def keys_table():
    """KEYS.md's table: (where, key, what) rows, a blank where the row's above (shown blank)"""
    rows = []
    for line in open(os.path.join(ROOT, "KEYS.md"), encoding="utf-8"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.startswith("|") or len(cells) != 3 or cells[0] == "where" or set(cells[1]) <= set("-"):
            continue
        rows.append(tuple(cells))
    return rows


def settings_decls():
    """the OpenDeadlock checkout's PORT_SETTING declarations (its tools/settings_table.py), or
    None for a checkout without it"""
    tool = os.path.join(ROOT, "tools", "settings_table.py")
    if not os.path.isfile(tool):
        return None
    import importlib.util
    spec = importlib.util.spec_from_file_location("settings_table", tool)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return [dict(d, desc=mod.unescape(d["desc"])) for d in mod.declarations()]


def controls(version):
    """The keys (KEYS.md) and the settings (the declarations, as opendeadlock.ini lists
    them), with a filter: what was the OpenDeadlock repository's KEYS.md and settings table,
    which no visitor can open (GALI-415)."""
    krows, last = [], ""
    for where, key, what in keys_table():
        last = where or last
        krows.append('<tr%s data-where="%s"><td>%s</td><td class="k">%s</td><td>%s</td></tr>'
                     % (' class="new"' if "**" in key else "", html.escape(last.lower()),
                        inline(where), inline(key), inline(what)))
    decls = settings_decls()
    if decls is None:
        print("build.py: no tools/settings_table.py in the checkout: the Controls page lists no settings",
              file=sys.stderr)
        decls = []
    secs, toc = [], []
    for sec, label in SETTING_SECTIONS:
        ds = [d for d in decls if d["section"] == sec]
        if not ds:
            continue
        toc.append('<a href="#s-%s">%s</a>' % (sec, html.escape(label)))
        rows = []
        for d in ds:
            default = d["default"] if d["default"] is not None else ""
            rule = "PS_NEXT_GAME" in d["flags"]
            rows.append('<tr><td class="k"><code>%s</code>%s</td><td><code>%s</code></td><td>%s</td></tr>'
                        % (html.escape(d["key"]),
                           ' <span class="chip k-feature" title="A rule of the game: kept in its '
                           'saves, and the host\'s in a network game">rule</span>' if rule else "",
                           html.escape(default) if default != "" else "&ndash;",
                           html.escape(d["desc"])))
        secs.append('<h3 id="s-%s">%s</h3>\n<table class="ctl set"><thead><tr><th>Setting</th>'
                    '<th>Default</th><th>What it does</th></tr></thead><tbody>\n%s\n</tbody></table>'
                    % (sec, html.escape(label), "\n".join(rows)))
    return """<main class="wrap doc controls">
<h1>Controls and settings</h1>
<p class="lead">Every key of Deadlock 2 and the ones OpenDeadlock adds, and every setting
with its default. Nothing here needs changing to play: the defaults are the original game
with the port's fixes.</p>
<div class="filters"><input id="find" type="search" placeholder="Find a key or setting (e.g. zoom, save, F11)"
aria-label="Find a key or setting"> <a class="chip" href="#keys">Keys</a> <a class="chip" href="#settings">Settings</a></div>

<h2 id="keys">Keys</h2>
<p>The original's keys are unchanged; the <strong>bold</strong> ones are OpenDeadlock's. Any key can be moved: a line
<code>key.F6=E</code> in <code>opendeadlock.ini</code> makes E do what F6 does (letters, digits,
F1..F12, Esc, Enter, Space, Tab, the arrows, Home, End, PageUp, PageDown, Insert, Delete).</p>
<table class="ctl keys"><thead><tr><th>Where</th><th>Key</th><th>What</th></tr></thead><tbody>
%(keys)s
</tbody></table>

<h2 id="settings">Settings</h2>
<p>Three ways to change a setting:</p>
<ul>
  <li><strong>In the game</strong>: the Settings page has the ones players change most.</li>
  <li><strong>In <code>opendeadlock.ini</code></strong>, beside the program: the first start
  writes it with every setting below as a comment; remove the <code>;</code> in front of a line and
  change its value. A switch is on for <code>1</code> and off for <code>0</code>.</li>
  <li><strong>While playing</strong>, in the console: <code>set KEY VALUE</code> for this session,
  then <code>save</code> to keep it in the ini.</li>
</ul>
<p>Settings marked <span class="chip k-feature">rule</span> change how the game plays: each
game keeps the values it started with in its saves, and in a network game the host's apply.
Which ones are worth knowing: <a href="faq.html">the FAQ</a>.</p>
<nav class="toc inline">%(toc)s</nav>
%(secs)s
<p class="dim empty-find" id="nofind" hidden>Nothing matches.</p>
</main>
<script>
// the filter: rows whose text has every word typed; a heading whose table has none hides
(() => {
  const input = document.getElementById('find'), none = document.getElementById('nofind');
  const tables = [...document.querySelectorAll('table.ctl')];
  input.addEventListener('input', () => {
    const words = input.value.toLowerCase().split(/\\s+/).filter(Boolean);
    let shown = 0;
    tables.forEach(t => {
      let n = 0;
      t.querySelectorAll('tbody tr').forEach(tr => {
        const text = (tr.dataset.where || '') + ' ' + tr.textContent.toLowerCase();  // a blank Where is the row's above
        const ok = words.every(w => text.includes(w));
        tr.hidden = !ok; n += ok;
      });
      t.hidden = !n; shown += n;
      const h = t.previousElementSibling;
      if (h && h.tagName === 'H3') h.hidden = !n;
    });
    none.hidden = shown > 0;
  });
})();
</script>""" % {"keys": "\n".join(krows), "toc": "".join(toc), "secs": "\n".join(secs)}


@functools.lru_cache(None)
def release_info(version):
    """The release's date and its files' sizes, from GitHub (gh: the downloads' release,
    DL_URL's); ({}, None) when gh cannot say, and the page goes without them."""
    try:
        out = subprocess.check_output(
            ["gh", "release", "view", "v" + version, "-R", DL_URL.split("github.com/")[1],
             "--json", "publishedAt,assets"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL)
        data = json.loads(out)
        return {a["name"]: a["size"] for a in data["assets"]}, data["publishedAt"][:10]
    except (subprocess.CalledProcessError, OSError, ValueError, KeyError):
        return {}, None


def downloads(version):
    """Every platform's zip of the last release, with what it needs, and the checksums."""
    sizes, date = release_info(version)
    base = "%s/releases/download/v%s/" % (DL_URL, version)
    rows = []
    for name, tail, needs in PLATFORMS:
        zip_name = "opendeadlock-%s-%s.zip" % (version, tail)
        size = sizes.get(zip_name)
        if sizes and not size:      # a release made without this build (GALI-505): no row, as the APK's below
            continue
        rows.append(
            '<div class="dl-row"><div class="dl-what"><h3>%s <span>%s</span></h3><p>%s</p></div>'
            '<a class="btn primary" href="%s%s">Download%s</a></div>'
            % (name, tail.split("-", 1)[1], needs, base, zip_name,
               " <small>%.1f MB</small>" % (size / 1e6) if size else ""))
    apk = "opendeadlock-%s-android.apk" % version
    size = sizes.get(apk)
    # a release made without the APK (release.py --no-android, or by CI) has no Android
    # download: no row, rather than a button to a file that is not there (GALI-335)
    if not sizes or size:
        rows.append('<div class="dl-row"><div class="dl-what"><h3>Android <span>tablets</span></h3>'
                    '<p>Android 7 or later, tablets in landscape (arm64, x86_64). Tried on the '
                    'emulator so far. Install the APK and start it: the first start asks for your '
                    'Deadlock 2 folder or GOG\'s installer in Android\'s own pickers and copies the '
                    'game into the app.</p></div>'
                    '<a class="btn primary" href="%s%s">Download%s</a></div>'
                    % (base, apk, " <small>%.1f MB</small>" % (size / 1e6) if size else ""))
    sums = ('<a href="%sSHA256SUMS">SHA256SUMS</a>' % base) if (not sizes or "SHA256SUMS" in sizes) else ""
    body = """<main class="wrap doc downloads">
<h1>Downloads</h1>
<p class="lead">OpenDeadlock v%(v)s%(date)s. Unpack the zip anywhere and start
<code>opendeadlock</code>; the first start asks for your Deadlock 2 folder or GOG's installer.</p>
<div class="dl-list">%(rows)s</div>
<p class="dim small">%(sums)s%(sep)s<a href="%(rel)s">Release notes</a> &middot;
<a href="%(dl)s/releases">All releases</a> &middot; <a href="whatsnew.html">What's new</a> &middot;
<a href="faq.html">FAQ</a></p>
<p class="note">You need your own copy of Deadlock 2, installed from the CD, Steam or GOG, or GOG's
installer: no game data is in the download. Network games need the same version on every
machine.</p>
</main>""" % {"v": version, "date": ", released %s" % date if date else "", "rows": "".join(rows),
              "sums": sums, "sep": " &middot; " if sums else "",
              "rel": "%s/releases/tag/v%s" % (DL_URL, version), "dl": DL_URL}
    return page("Downloads - OpenDeadlock", "downloads", body, version)


def games(version):
    """The public games, live from the relay: the page fetches them every 30 s. A
    player's text (a game's name) goes in as text, never as HTML."""
    body = """<main class="wrap doc">
<h1>Games</h1>
<p class="lead">Network games on the public relay right now. Hosts who list their game
(<em>List my games publicly</em>, or <code>net_public=1</code>) show here with its code;
the others are only counted.</p>
<div class="stats" id="now">
  <div class="stat"><b data-k="playing">&ndash;</b><span>games under way</span></div>
  <div class="stat"><b data-k="lobbies">&ndash;</b><span>waiting for players</span></div>
  <div class="stat"><b data-k="players">&ndash;</b><span>players online</span></div>
</div>
<a class="uptime" href="%(uptime)s" target="_blank" rel="noopener" title="Relay status (UptimeRobot)">
<img src="%(up)s" alt="Relay status" height="20">
<img src="%(d7)s" alt="Relay uptime, 7 days" height="20">
<img src="%(d30)s" alt="Relay uptime, 30 days" height="20"></a>
<div class="section-title">Waiting for players</div>
<ul class="games" id="lobbies"><li class="empty busy">Loading&hellip;</li></ul>
<p class="dim join">Join with the game's code: F2 on the Join a Game screen, or
<code>--join CODE</code> on the command line. All players need the same version.</p>
<div class="schedule">
  <div>
    <h2>Nobody here yet? Schedule a game</h2>
    <p>Most games are arranged ahead on Discord: post a time (with your time zone), the
    map size, how many players and whether computer players fill the empty seats. At that
    time, host it (Multiplayer, then Host a game) and post its six-letter code there; it
    shows on this page too.</p>
  </div>
  <a class="btn primary" href="%(discord)s">Schedule on Discord</a>
</div>
<div class="section-title">Under way</div>
<ul class="games" id="playing"><li class="empty busy">Loading&hellip;</li></ul>
<div class="section-title">Played</div>
<div class="stats small" id="played">
  <div class="stat"><b data-k="today">&ndash;</b><span>today</span></div>
  <div class="stat"><b data-k="last7Days">&ndash;</b><span>last 7 days</span></div>
  <div class="stat"><b data-k="total">&ndash;</b><span>in all</span></div>
  <div class="stat"><b data-k="longestMinutes">&ndash;</b><span>longest, minutes</span></div>
</div>
<p class="dim status" id="status"></p>
<p class="dim">Is the relay up? Its uptime and any outages:
<a href="%(uptime)s" target="_blank" rel="noopener">relay status</a> (UptimeRobot).</p>
</main>
<script>
const URL_GAMES = %(url)s;
const el = (tag, cls, text) => { const e = document.createElement(tag);
  if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
function fill(box, obj) {
  box.querySelectorAll('b[data-k]').forEach(b => b.textContent = obj[b.dataset.k] ?? 0);
}
function list(ul, items, row, empty) {
  ul.replaceChildren(...(items.length ? items.map(row) : [el('li', 'empty', empty)]));
}
// the host's release (its git describe: v0.1.0); a game older than that field gives its
// build's date only
function release(l) { return l.release || 'v' + l.version; }
function game(name, meta) {
  const li = el('li'); li.append(el('span', 'name', name || 'A game'), meta); return li;
}
async function load() {
  const status = document.getElementById('status');
  try {
    const r = await fetch(URL_GAMES, { cache: 'no-store' });
    if (!r.ok) throw new Error(r.status);
    const g = await r.json();
    fill(document.getElementById('now'), g.now);
    fill(document.getElementById('played'), g.played);
    list(document.getElementById('lobbies'), g.lobbies, l => {
      const meta = el('span', 'meta');
      meta.append(el('span', '', l.players + '/' + l.max + ' players \u00b7 ' + release(l) + ' \u00b7 '));
      const code = el('button', 'code', l.code);
      code.title = 'Copy the code';
      code.onclick = () => navigator.clipboard?.writeText(l.code).then(() => {
        code.classList.add('copied'); setTimeout(() => code.classList.remove('copied'), 1200); });
      meta.append(code);
      return game(l.name, meta);
    }, 'No listed game is waiting for players. Schedule one below.');
    list(document.getElementById('playing'), g.playing,
      p => game(p.name, el('span', 'meta', p.players + ' players \u00b7 ' + (p.release ? p.release + ' \u00b7 ' : '') + p.minutes + ' min')),
      'No listed game is under way.');
    status.textContent = 'Updated ' + new Date().toLocaleTimeString() + ' \u00b7 every 30 s';
  } catch (e) {
    status.textContent = 'The relay could not be reached; trying again in 30 s.';
    document.querySelectorAll('.games li.busy').forEach(li => {   // no spinner left turning
      li.classList.remove('busy'); li.textContent = 'Not known yet.'; });
  }
}
load();
setInterval(() => { if (!document.hidden) load(); }, 30000);
</script>""" % {"url": json.dumps(RELAY_GAMES), "uptime": RELAY_STATUS,
              "up": UPTIME_BADGE % ("status", "relay"),
              "discord": DISCORD_URL,
              "d7": UPTIME_BADGE % ("ratio/7", "uptime%207%20days"),
              "d30": UPTIME_BADGE % ("ratio/30", "uptime%2030%20days")}
    return page("Games - OpenDeadlock", "games", body, version)


def last_tag():
    try:
        tag = subprocess.check_output(["git", "describe", "--tags", "--abbrev=0"], cwd=ROOT,
                                      text=True, stderr=subprocess.DEVNULL).strip()
        return tag.lstrip("v")
    except (subprocess.CalledProcessError, OSError):
        return None


def main():
    global ROOT
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", default=ROOT, help="the OpenDeadlock checkout (default ../opendeadlock)")
    ap.add_argument("--out", default=os.path.join(HERE, "dist"))
    ap.add_argument("--version", help="the release the download button names (default: the last tag)")
    ap.add_argument("--publish", action="store_true",
                    help="then push the built pages to this repository's gh-pages branch (GitHub Pages)")
    ap.add_argument("--hero-video", default=HERO_VIDEO,
                    help="the landing page's background video, a .webm or .mp4 (default "
                         "src/video/mainmenu.webm or .mp4 where there is one; none: the hero as before)")
    args = ap.parse_args()
    ROOT = os.path.abspath(args.repo)
    if not os.path.isfile(os.path.join(ROOT, "CHANGELOG.md")):
        sys.exit("build.py: no CHANGELOG.md in %s; give --repo" % ROOT)
    version = args.version or last_tag()
    if not version:
        sys.exit("build.py: no tag to name the release; give --version")

    intro, days = parse_changelog()
    days = by_version(days)
    entries = [e for _, _, es in days for e in es]
    counts = {k: sum(1 for e in entries if e["key"] == k) for k, _ in KINDS}

    shutil.rmtree(os.path.join(args.out, "img"), ignore_errors=True)  # only the pictures shown
    os.makedirs(os.path.join(args.out, "img"), exist_ok=True)
    used = set()
    pages = {"whatsnew.html": whatsnew(days, version, used),
             "changelog.html": changelog(days, version),
             "changelog-details.html": changelog_details(intro, days, version, used),
             "games.html": games(version),
             "downloads.html": downloads(version),
             "controls.html": page("Controls and settings - OpenDeadlock", "controls",
                                   controls(version), version),
             # any address GitHub Pages has no file for, at any depth: <base> keeps the
             # stylesheet's, pictures' and links' addresses the site's root
             "404.html": page("Page not found - OpenDeadlock", "notfound", NOT_FOUND, version,
                              extra_head='\n<base href="/">\n<meta name="robots" content="noindex">'),
             # one folder down: <base> keeps the addresses the site's root, as the 404 page's
             "join/index.html": page("Join a game - OpenDeadlock", "join", JOIN % {"discord": DISCORD_URL},
                                     version, extra_head='\n<base href="/">\n<meta name="robots" content="noindex">')}

    fields = {"VERSION": version, "DISCORD": DISCORD_URL, "DESIGN": DESIGN_URL,
              "RELEASE": "%s/releases/tag/v%s" % (DL_URL, version),
              "DOWNLOAD": "%s/releases/download/v%s/opendeadlock-%s" % (DL_URL, version, version),
              "SIZES": html.escape(json.dumps(release_info(version)[0])),
              "BUGS": str(counts["game"]),
              "QOL": str(counts["feature"] + counts["qol"])}
    fields.update(hero_video(args.hero_video, args.out))
    for name, key, title in [("index.html", "home", "OpenDeadlock - Deadlock 2: Shrine Wars, rebuilt for today"),
                             ("faq.html", "faq", "FAQ - OpenDeadlock")]:
        text = open(os.path.join(HERE, "src", name), encoding="utf-8").read()
        # a file the release does not have (no APK, no Linux arm64 build): no link to it, as on
        # Downloads (GALI-335, GALI-505)
        files = release_info(version)[0]
        if files:
            text = re.sub(r'\n *<a href="\{\{DOWNLOAD\}\}-([^"]+)">[^\n]*',
                          lambda m: m.group(0) if "opendeadlock-%s-%s" % (version, m.group(1)) in files else "", text)
        for k, v in fields.items():
            text = text.replace("{{%s}}" % k, v)
        body = re.search(r"<body>(.*)</body>", text, re.S).group(1).strip()
        pages[name] = page(title, key, body, version,
                           extra_head=ld_json(home_ld(version) if key == "home" else faq_ld(body)))
        used.update(re.findall(r'src="img/([^"]+)"', text))

    for name in ("style.css", "lightbox.js", "compare.js"):
        shutil.copy(os.path.join(HERE, "src", name), args.out)
    # the game's own type, Rajdhani (SIL OFL, fonts/OFL.txt), as the design system loads it
    shutil.rmtree(os.path.join(args.out, "fonts"), ignore_errors=True)
    shutil.copytree(os.path.join(HERE, "src", "fonts"), os.path.join(args.out, "fonts"))
    shutil.copy(os.path.join(ROOT, "assets", "icon", "out", "opendeadlock.png"),
                os.path.join(args.out, "img"))
    missing = []
    for src in sorted(used):
        found = [p for p in (src, os.path.join("docs", "changelog", os.path.basename(src)),
                             os.path.join("docs", "readme", os.path.basename(src)))
                 if os.path.isfile(os.path.join(ROOT, p))]
        if found:
            shutil.copy(os.path.join(ROOT, found[0]), os.path.join(args.out, "img"))
        elif os.path.basename(src) != "opendeadlock.png":
            missing.append(src)
    for src in missing:
        print("build.py: missing picture %s" % src, file=sys.stderr)
    og_image(os.path.join(args.out, "img"))
    icons(os.path.join(args.out, "img"))
    with open(os.path.join(args.out, "feed.xml"), "w", encoding="utf-8") as f:
        f.write(feed(days))
    with open(os.path.join(args.out, "llms.txt"), "w", encoding="utf-8") as f:
        f.write(llms(version, counts))
    swap = webp(os.path.join(args.out, "img"))
    for name, text in pages.items():
        os.makedirs(os.path.dirname(os.path.join(args.out, name)), exist_ok=True)
        with open(os.path.join(args.out, name), "w", encoding="utf-8") as f:
            f.write(sized(text, os.path.join(args.out, "img"), swap))
    released = tag_date("v" + version)  # the pages change with a release: the sitemap's lastmod
    with open(os.path.join(args.out, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n%s</urlset>\n'
                % "".join("  <url><loc>%s%s</loc>%s</url>\n"
                          % (SITE_URL, "" if k == "home" else name,
                             "<lastmod>%s</lastmod>" % released if released and k != "games" else "")
                          for k, (name, _) in PAGES.items() if k not in HIDDEN_PAGES))
    with open(os.path.join(args.out, "robots.txt"), "w", encoding="utf-8") as f:
        f.write("User-agent: *\nAllow: /\nSitemap: %ssitemap.xml\n" % SITE_URL)
    if not update_manifest(args.out, version) and args.publish:
        print("build.py: no update manifest: the game's update check will find none", file=sys.stderr)
    shown = sum(1 for ver, _, es in days for e in es if noticeable(e, ver == days[-1][0]))
    print("build.py: %s (v%s): %d changes, %d in What's new, %d pictures"
          % (args.out, version, len(entries), shown, len(used)))
    if missing:
        return 1
    if args.publish:
        publish(args.out, version)
    return 0


def ld_json(data):
    """A <script type="application/ld+json"> for the head: what search engines and AI
    answer engines read as the page's facts (schema.org)."""
    return '\n<script type="application/ld+json">%s</script>' % json.dumps(
        data, ensure_ascii=False).replace("</", "<\\/")


def home_ld(version):
    """The landing page's facts: the site, and OpenDeadlock as a free game for four
    systems, based on Deadlock II (Cyberlore, Accolade, 1998)."""
    return {"@context": "https://schema.org", "@graph": [
        {"@type": "WebSite", "@id": SITE_URL + "#site", "url": SITE_URL, "name": "OpenDeadlock",
         "description": PAGES["home"][1]},
        {"@type": ["VideoGame", "SoftwareApplication"], "@id": SITE_URL + "#game",
         "name": "OpenDeadlock", "alternateName": ["Deadlock 2 port", "Deadlock II: Shrine Wars port"],
         "url": SITE_URL, "description": PAGES["home"][1],
         "image": SITE_URL + "img/og.jpg", "softwareVersion": version,
         "applicationCategory": "GameApplication", "genre": ["Turn-based strategy", "4X"],
         "gamePlatform": ["Windows", "macOS", "Linux", "Android"],
         "operatingSystem": "Windows, macOS, Linux, Android",
         "playMode": ["SinglePlayer", "MultiPlayer"],
         "downloadUrl": SITE_URL + "downloads.html", "releaseNotes": SITE_URL + "changelog.html",
         "isAccessibleForFree": True,
         "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
         "softwareRequirements": "Your own copy of Deadlock II: Shrine Wars (GOG or Steam)",
         "sameAs": [DISCORD_URL],
         "isBasedOn": {"@type": "VideoGame", "name": "Deadlock II: Shrine Wars",
                       "alternateName": "Deadlock 2", "datePublished": "1998",
                       "author": {"@type": "Organization", "name": "Cyberlore Studios"},
                       "publisher": {"@type": "Organization", "name": "Accolade"},
                       "genre": ["Turn-based strategy", "4X"],
                       "sameAs": ["https://www.gog.com/game/deadlock_2_shrine_wars",
                                  "https://store.steampowered.com/app/328450"]}}]}


def faq_ld(body):
    """The FAQ's questions and answers (its <details>), as schema.org's FAQPage."""
    def text(h):
        h = re.sub(r"\{\{\w+\}\}", "", h)
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", h))).strip()
    qs = [{"@type": "Question", "name": text(q),
           "acceptedAnswer": {"@type": "Answer", "text": text(a)}}
          for q, a in re.findall(r"<summary>(.*?)</summary>(.*?)</details>", body, re.S)]
    return {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": qs}


def feed(days):
    """feed.xml: the releases as an Atom feed, newest first, each its changes one line a
    title (as the short changelog), for feed readers and anyone watching for releases."""
    esc = html.escape
    items, newest = [], None
    for ver, _, entries in days:
        date = tag_date(ver) if ver != "Unreleased" else None
        if not date:
            continue
        newest = newest or date
        shown = [e for e in entries if e["key"] != "port"]
        port = len(entries) - len(shown)
        lines = "".join("<li>%s</li>" % esc(html.unescape(plain_title(e))) for e in shown)
        if port:
            lines += "<li>%d port fix%s</li>" % (port, "es" * (port != 1))
        link = "%schangelog.html#%s" % (SITE_URL, anchor(ver))
        items.append("""  <entry>
    <title>OpenDeadlock %s</title>
    <id>%s</id>
    <link href="%s"/>
    <updated>%sT00:00:00Z</updated>
    <content type="html">%s</content>
  </entry>
""" % (esc(ver), link, link, date, esc("<ul>%s</ul>" % lines)))
    return """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>OpenDeadlock releases</title>
  <subtitle>Deadlock 2: Shrine Wars, rebuilt for today: what each release changed</subtitle>
  <id>%s</id>
  <link href="%s"/>
  <link rel="self" href="%sfeed.xml"/>
  <updated>%sT00:00:00Z</updated>
  <author><name>OpenDeadlock</name></author>
%s</feed>
""" % (SITE_URL, SITE_URL, SITE_URL, newest or "1998-01-01", "".join(items))


def llms(version, counts):
    """llms.txt (llmstxt.org): the site in plain Markdown for AI assistants and answer
    engines: what OpenDeadlock is, what it needs, and where each answer is."""
    return """# OpenDeadlock

> OpenDeadlock is Deadlock II: Shrine Wars (Cyberlore Studios, Accolade, 1998), a
> turn-based 4X strategy game, rebuilt from its own code to run natively on Windows,
> macOS, Linux and Android. Free; you need your own copy of Deadlock 2 (GOG or Steam).
> Unofficial fan project, not affiliated with the rights holder.

Key facts:

- Current version: %(version)s. Downloads: %(site)sdownloads.html
- The rules and balance are the original's, with %(bugs)d of its bugs fixed and %(qol)d
  improvements (most can be turned off in Settings).
- A classic interface (the original's screens, scaled) or a modern one at the window's
  size; HD terrain and a zooming 3D world map.
- Network play over the internet through a public relay (a six-letter code, no port to
  open), across Windows, macOS and Linux; hotseat; spectators; dedicated hosts.
- Every game is recorded as a replay; a score screen tells each finished game.
- It reads the game's files from an installed Deadlock 2 or from GOG's installer, and
  keeps the original's save format. No game data is included.

## Pages

- [Home](%(site)s): what OpenDeadlock is, what Deadlock 2 is, screenshots, getting started
- [Downloads](%(site)sdownloads.html): every system's build of the last release
- [What's new](%(site)swhatsnew.html): every change a player notices, with before/after screenshots
- [Changelog](%(site)schangelog.html): each release, one line a change ([Atom feed](%(site)sfeed.xml))
- [Controls](%(site)scontrols.html): every key, and every setting with its default
- [FAQ](%(site)sfaq.html): installing, settings, saves, multiplayer, reporting a bug
- [Online games](%(site)sgames.html): the public relay's games, live

## Elsewhere

- [Discord](%(discord)s): players, finding games, help
- [Design system](%(design)s): the modern interface's screens and components, and how to propose a change
- [Deadlock 2 on GOG](https://www.gog.com/game/deadlock_2_shrine_wars)
- [Deadlock 2 on Steam](https://store.steampowered.com/app/328450)
""" % {"version": version, "site": SITE_URL, "discord": DISCORD_URL, "design": DESIGN_URL,
       "bugs": counts["game"], "qol": counts["feature"] + counts["qol"]}


def icons(img):
    """img/icon-64.png (the tab's icon, the top bar's) and icon-180.png (a phone's home
    screen), from the 1024-pixel icon every page would otherwise load. Needs Pillow;
    without it, copies of the big one."""
    src = os.path.join(img, "opendeadlock.png")
    try:
        from PIL import Image
    except ImportError:
        for n in (64, 180):
            shutil.copy(src, os.path.join(img, "icon-%d.png" % n))
        return
    with Image.open(src) as im:
        for n in (64, 180):
            im.convert("RGBA").resize((n, n), Image.LANCZOS).save(
                os.path.join(img, "icon-%d.png" % n), optimize=True)


def og_image(img):
    """img/og.jpg, the picture link previews show (1200x630): the modern UI's world map,
    darkened at the bottom under the name and the line. Needs Pillow; without it there
    is none, and link previews go without a picture."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("build.py: no Pillow (pip install pillow): no og.jpg for link previews", file=sys.stderr)
        return
    shot = Image.open(os.path.join(img, "modern-worldmap.png")).convert("RGB")
    w, h = shot.size
    ch = round(w * 630 / 1200)
    top = (h - ch) // 2
    pic = shot.crop((0, top, w, top + ch)).resize((1200, 630), Image.LANCZOS)
    shade = Image.new("L", (1, 630))
    for y in range(630):
        shade.putpixel((0, y), max(0, min(235, int((y - 280) * 1.1))))
    pic.paste(Image.new("RGB", (1200, 630), (6, 10, 16)), (0, 0), shade.resize((1200, 630)))
    draw = ImageDraw.Draw(pic)

    def font(size, face):  # face: the index in Avenir Next.ttc, 0 Bold, 5 Medium
        for path, index in (("/System/Library/Fonts/Avenir Next.ttc", face),
                            ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0)):
            try:
                return ImageFont.truetype(path, size, index=index)
            except OSError:
                continue
        return ImageFont.load_default()
    icon = Image.open(os.path.join(img, "opendeadlock.png")).convert("RGBA").resize((96, 96))
    pic.paste(icon, (56, 450), icon)
    draw.text((172, 452), "OpenDeadlock", font=font(64, 0), fill=(255, 255, 255))
    draw.text((174, 530), "Deadlock 2, rebuilt for today's machines", font=font(32, 5),
              fill=(70, 224, 255))
    pic.save(os.path.join(img, "og.jpg"), quality=85, optimize=True, progressive=True)


def img_size(path):
    """A PNG's, GIF's or WebP's width and height, from its header; None for another."""
    try:
        with open(path, "rb") as f:
            head = f.read(30)
    except OSError:
        return None
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    if head[:4] == b"GIF8":
        return int.from_bytes(head[6:8], "little"), int.from_bytes(head[8:10], "little")
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        if head[12:16] == b"VP8 ":
            return (int.from_bytes(head[26:28], "little") & 0x3fff,
                    int.from_bytes(head[28:30], "little") & 0x3fff)
        if head[12:16] == b"VP8L":
            b = int.from_bytes(head[21:25], "little")
            return (b & 0x3fff) + 1, ((b >> 14) & 0x3fff) + 1
        if head[12:16] == b"VP8X":
            return int.from_bytes(head[24:27], "little") + 1, int.from_bytes(head[27:30], "little") + 1
    return None


def webp(img):
    """A WebP beside each PNG and GIF in img (the folder of pictures shown) that is smaller,
    {name: its .webp}: the pages then show the WebP (every browser of the last years reads
    it) and the PNG stays for links from elsewhere. A still picture is lossless when that
    costs little over lossy (the classic screens' pixels stay sharp), else lossy at 85; an
    animated GIF lossy at 80. Kept in .cache/webp/ by the source's size and time, so a
    build encodes only what changed. Needs Pillow; without it the pages keep PNG and GIF."""
    try:
        from PIL import Image, features
        if not features.check("webp"):
            raise ImportError
    except ImportError:
        print("build.py: no Pillow with WebP (pip install pillow): pictures served as PNG and GIF",
              file=sys.stderr)
        return {}
    import io
    cache = os.path.join(HERE, ".cache", "webp")
    os.makedirs(cache, exist_ok=True)
    swap = {}
    for name in sorted(os.listdir(img)):
        base, ext = os.path.splitext(name)
        if ext.lower() not in (".png", ".gif") or name == "opendeadlock.png" or name.startswith("icon-"):
            continue
        src = os.path.join(img, name)
        st = os.stat(src)
        key = os.path.join(cache, "%s-%d-%d.webp" % (name, st.st_size, int(st.st_mtime)))
        if not os.path.isfile(key):
            with Image.open(src) as im:
                if getattr(im, "is_animated", False):
                    out = io.BytesIO()
                    im.save(out, "WEBP", save_all=True, quality=80, method=4)
                    data = out.getvalue()
                else:
                    im = im.convert("RGBA" if "A" in im.getbands() or "transparency" in im.info
                                    else "RGB")
                    lossy, lossless = io.BytesIO(), io.BytesIO()
                    im.save(lossy, "WEBP", quality=85, method=4)
                    im.save(lossless, "WEBP", lossless=True, method=4)
                    data = (lossless.getvalue()
                            if len(lossless.getvalue()) <= len(lossy.getvalue()) * 1.15
                            else lossy.getvalue())
            with open(key, "wb") as f:
                f.write(data)
        if os.path.getsize(key) < st.st_size:
            shutil.copy(key, os.path.join(img, base + ".webp"))
            swap[name] = base + ".webp"
    before = sum(os.path.getsize(os.path.join(img, n)) for n in swap)
    after = sum(os.path.getsize(os.path.join(img, w)) for w in swap.values())
    print("build.py: %d pictures as WebP, %.1f MB in place of %.1f MB"
          % (len(swap), after / 1e6, before / 1e6))
    return swap


def sized(text, img, swap):
    """A page with its pictures as WebP where there is one (swap, from webp()), the links
    the lightbox opens too, and each <img> of img/ given its width and height, so the page
    does not jump as the pictures come in."""
    def tag(m):
        t = m.group(0)
        src = re.search(r'src="img/([^"]+)"', t)
        if src and " width=" not in t:
            size = img_size(os.path.join(img, src.group(1)))
            if size:
                t = t[:-1].rstrip("/").rstrip() + ' width="%d" height="%d">' % size
        return t
    text = re.sub(r"<img\b[^>]*>", tag, text)
    return re.sub(r'((?:src|href)="img/)([^"]+)"',
                  lambda m: '%s%s"' % (m.group(1), swap.get(m.group(2), m.group(2))), text)


def update_manifest(out, version):
    """update/latest.json and latest.json.sig in out: the release's update.json and its
    signature (gh, from DL_URL's release), else the ones served now (a release made before
    the manifest, or gh unable to say), so a publish never takes the manifest away. Checked
    only for being JSON naming a version: the game checks the signature."""
    dest = os.path.join(out, "update")
    os.makedirs(dest, exist_ok=True)
    files = {}
    for name in ("update.json", "update.json.sig"):
        try:
            files[name] = subprocess.check_output(
                ["gh", "release", "download", "v" + version, "-R", DL_URL.split("github.com/")[1],
                 "--pattern", name, "--output", "-"], stderr=subprocess.DEVNULL)
        except (subprocess.CalledProcessError, OSError):
            pass
    source = "the release v%s" % version
    if len(files) < 2:
        import urllib.request
        files = {}
        try:
            for name, served in (("update.json", "latest.json"), ("update.json.sig", "latest.json.sig")):
                req = urllib.request.Request(SITE_URL + "update/" + served, headers={"User-Agent": "build.py"})
                files[name] = urllib.request.urlopen(req, timeout=30).read()
            source = "the site as served now"
        except OSError:
            return False
    try:
        if not json.loads(files["update.json"]).get("version") or len(files["update.json.sig"]) != 64:
            raise ValueError
    except ValueError:
        print("build.py: the update manifest from %s is not one: left out" % source, file=sys.stderr)
        return False
    with open(os.path.join(dest, "latest.json"), "wb") as f:
        f.write(files["update.json"])
    with open(os.path.join(dest, "latest.json.sig"), "wb") as f:
        f.write(files["update.json.sig"])
    print("build.py: update/latest.json %s, from %s" % (json.loads(files["update.json"])["version"], source))
    return True


def publish(out, version):
    """The built folder as the gh-pages branch of this repository's origin, which GitHub
    Pages serves: one commit, replacing the last (the history of the pages is not kept;
    the sources' is, on main)."""
    url = subprocess.check_output(["git", "remote", "get-url", "origin"], cwd=HERE, text=True).strip()
    rev = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=HERE, text=True).strip()
    open(os.path.join(out, ".nojekyll"), "w").close()  # served as they are, no Jekyll
    git = lambda *a: subprocess.check_call(["git", *a], cwd=out)
    shutil.rmtree(os.path.join(out, ".git"), ignore_errors=True)
    git("init", "-q", "-b", "gh-pages")
    git("add", "-A")
    git("-c", "user.name=build.py", "-c", "user.email=build.py@localhost",
        "commit", "-q", "-m", "The pages, built from %s for v%s" % (rev, version))
    git("push", "-q", "--force", url, "gh-pages")
    shutil.rmtree(os.path.join(out, ".git"))
    print("build.py: published to %s (gh-pages)" % url)


if __name__ == "__main__":
    sys.exit(main())
