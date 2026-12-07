"""Build the static blog from posts/*.md.

    pip install markdown pygments
    python tools/build-blog.py

Reads posts/index.json (the post list, in display order) and posts/<slug>.md, and writes:

    blog/index.html            the post list
    blog/<slug>/index.html     one page per post
    blog/feed.xml              RSS feed
    sitemap.xml                home, blog and every post
    assets/pygments.css        syntax-highlighting colours

Markdown fences tagged `mermaid` become diagrams (drawn in the browser) and fences tagged `quiz` hold one
JSON question each. Everything else is rendered here, so the pages work with no server and no fetch().
"""
import datetime
import math
import zlib
from motifs import art
from diagrams import as_list, decorate
from model import key_of
import email.utils
import html
import json
import pathlib
import re

import markdown
from pygments.formatters import HtmlFormatter

ROOT = pathlib.Path(__file__).resolve().parent.parent
POSTS = ROOT / "posts"
BLOG = ROOT / "blog"
SITE = "https://tung1883.github.io"
SITE_NAME = "tung1883"

FENCE = re.compile(r"^```(mermaid|quiz)[ \t]*\n(.*?)\n```[ \t]*$", re.S | re.M)
TABLE = re.compile(r"(<table>.*?</table>)", re.S)


def esc(s):
    return html.escape(str(s), quote=True)


def fmt_date(s):
    d = datetime.date.fromisoformat(s)
    return "%d %s" % (d.day, d.strftime("%b %Y"))


def reading_minutes(md):
    words = len(re.sub(r"```.*?```", " ", md, flags=re.S).split())
    return max(1, round(words / 200))


def saved_layouts():
    f = POSTS / "layouts.json"
    return json.loads(f.read_text(encoding="utf8"))["layouts"] if f.exists() else {}


def render_post(md_text):
    """Markdown to (html, toc_items). Diagram and quiz fences are swapped in after conversion."""
    stash = []

    def take(m):
        kind, body = m.group(1), m.group(2)
        if kind == "quiz":
            q = json.loads(body)  # fail the build on a bad question
            assert 0 <= q["answer"] < len(q["options"]), "quiz answer out of range: " + q["q"][:50]
            stash.append('<div class="quiz" data-q="%s"></div>' % esc(json.dumps(q, ensure_ascii=False)))
        elif key_of(body) in saved_layouts():  # drawn by hand in the studio
            stash.append('<figure class="ed-fig">%s</figure>' % saved_layouts()[key_of(body)]["svg"].replace(chr(10), " "))
        else:
            src, icons = decorate(body)
            stash.append(as_list(body) or '<pre class="mermaid" data-icons="%s">%s</pre>' % (esc(json.dumps(icons)), esc(src)))
        return '<div class="ph" data-i="%d"></div>' % (len(stash) - 1)

    src = FENCE.sub(take, md_text)
    md = markdown.Markdown(
        extensions=["fenced_code", "tables", "sane_lists", "toc", "codehilite"],
        extension_configs={
            "codehilite": {"guess_lang": False, "css_class": "hl"},
            "toc": {"permalink": False},
        },
    )
    out = md.convert(src)
    for i, piece in enumerate(stash):
        out = out.replace('<div class="ph" data-i="%d"></div>' % i, piece)
    out = TABLE.sub(r'<div class="table-wrap">\1</div>', out)
    # a score line right before the first quiz
    first = out.find('<div class="quiz"')
    if first != -1:
        out = out[:first] + '<div class="quiz-score" aria-live="polite"></div>\n' + out[first:]
    toc = []
    for t in md.toc_tokens:
        toc.append((t["id"], t["name"]))
    return out, toc


def river(slug):
    """A hand-inked line, different for every post."""
    k = zlib.crc32(slug.encode())
    a, b, c = 23 + k % 17, 9 + (k >> 5) % 9, 4 + (k >> 11) % 4
    pts = " L".join("%d,%.1f" % (n * 2, 45 + math.sin(math.pi * n / 320) * (22 * math.sin(n * 2 / a + k % 7) + 11 * math.sin(n * 2 / b) + 4 * math.sin(n * 2 / c))) for n in range(321))
    return '<svg class="river" viewBox="0 0 640 90" aria-hidden="true"><path class="ink draw" pathLength="1" style="--i:0" d="M%s"/></svg>' % pts


def head(title, desc, url, root, kind="website", extra=""):
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="icon" type="image/svg+xml" href="{root}assets/logo.svg">
<link rel="canonical" href="{esc(url)}">
<meta property="og:type" content="{kind}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:site_name" content="{SITE_NAME}">
<meta name="twitter:card" content="summary">
<link rel="alternate" type="application/rss+xml" title="{SITE_NAME} blog" href="{SITE}/blog/feed.xml">
<script>document.documentElement.className="js"</script>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono&family=IBM+Plex+Sans:wght@600&family=Instrument+Sans:ital,wght@0,400;0,600;1,400&display=swap">
<script>try{{if(localStorage.getItem("theme")!=="dark")document.documentElement.setAttribute("data-theme","light")}}catch(e){{}}</script>
<link rel="stylesheet" href="{root}assets/blog.css">
<link rel="stylesheet" href="{root}assets/pygments.css">
{extra}</head>
<body>
<div id="grid-floor"></div>
<div class="shell">
<header class="site-head">
  <a class="home" href="{root}index.html">&larr; {SITE_NAME}</a>
  <span class="sep">/</span>
  <a class="here" href="{root}blog/index.html">blog</a>
  <span class="spacer"></span>
  <a class="rss" href="{root}blog/feed.xml" title="RSS feed">rss</a>
  <button id="theme-toggle" type="button" aria-label="Toggle light/dark theme" title="toggle theme">&#9728;</button>
</header>
"""


def tail(root):
    return f"""</div>
<script src="{root}assets/blog-page.js"></script>
</body>
</html>
"""


def write_home():
    """posts/home.json (edited in the studio) into the marked places of index.html."""
    data, index = POSTS / "home.json", ROOT / "index.html"
    if not data.exists():
        return
    h, page = json.loads(data.read_text(encoding="utf8")), index.read_text(encoding="utf8")

    def put(a, z, text):
        i, j = page.index(a) + len(a), page.index(z)
        return page[:i] + text + page[j:]

    for name in ("kicker", "headline", "lead"):
        page = put("<!--%s-->" % name, "<!--/%s-->" % name, h[name])
    about = "".join(chr(10) + "    <p>%s</p>" % p for p in h["about"])
    page = put("<!--about-->", "<!--/about-->", about + chr(10) + "  ")
    page = put("/*projects*/", "/*/projects*/", json.dumps(h["projects"], ensure_ascii=False, indent=1).replace("</", "<" + chr(92) + "/"))
    index.write_text(page, encoding="utf8")


def build():
    everything = json.loads((POSTS / "index.json").read_text(encoding="utf8"))
    posts = [p for p in everything if not p.get("planned")]   # pages, feed and sitemap
    BLOG.mkdir(exist_ok=True)

    # syntax-highlighting stylesheet (dark code blocks in both themes)
    css = HtmlFormatter(style="github-dark").get_style_defs(':root:not([data-theme="light"]) .hl')
    css += chr(10) + HtmlFormatter(style="friendly").get_style_defs(':root[data-theme="light"] .hl')
    (ROOT / "assets" / "pygments.css").write_text(
        "/* generated by tools/build-blog.py */\n" + css + "\n.post-body .hl,:root[data-theme=light] .post-body .hl{background:var(--surface)}\n", encoding="utf8")

    for i, p in enumerate(posts):
        md_text = (POSTS / (p["slug"] + ".md")).read_text(encoding="utf8")
        body, toc = render_post(md_text)
        mins = p.get("minutes") or reading_minutes(md_text)
        p["_minutes"] = mins
        url = f"{SITE}/blog/{p['slug']}/"
        root = "../../"
        toc_items = "".join('<li><a href="#%s">%s</a></li>' % (esc(i_), esc(n)) for i_, n in toc)
        toc_html = (
            '<nav class="post-toc" aria-label="Contents"><div class="post-toc-title">contents</div><ol>%s</ol></nav>' % toc_items
        ) if len(toc) >= 3 else ""
        toc_inline = toc_html.replace('class="post-toc"', 'class="post-toc inline"')
        mates = [q for q in posts if q.get("series", "") == p.get("series", "")]
        k = mates.index(p)
        prev_p = mates[k - 1] if k > 0 else None
        next_p = mates[k + 1] if k + 1 < len(mates) else None
        series_box = ""
        if p.get("series"):
            rows = ""
            for q in everything:
                if q.get("series") != p["series"]:
                    continue
                label = esc(q["title"])
                if q.get("planned"):
                    rows += '<li class="soon">%s <small>soon</small></li>' % label
                elif q["slug"] == p["slug"]:
                    rows += '<li class="here">%s</li>' % label
                else:
                    rows += '<li><a href="../%s/index.html">%s</a></li>' % (q["slug"], label)
            series_box = '<nav class="series-box" aria-label="Series"><div class="post-toc-title">%s</div><ul>%s</ul></nav>' % (esc(p["series"]), rows)
        pager = ""
        if prev_p or next_p:
            pager = '<nav class="pager">'
            pager += ('<a class="prev" href="../%s/index.html"><small>&larr; previous</small><span>%s</span></a>' % (prev_p["slug"], esc(prev_p["title"]))) if prev_p else "<span></span>"
            pager += ('<a class="next" href="../%s/index.html"><small>next &rarr;</small><span>%s</span></a>' % (next_p["slug"], esc(next_p["title"]))) if next_p else "<span></span>"
            pager += "</nav>"
        tags = " · ".join(esc(t) for t in p.get("tags", []))
        page = head(f"{p['title']} · {SITE_NAME}", p["summary"], url, root, "article")
        page += f"""<div class="post-layout">
<aside class="side-toc">{toc_html}{series_box}</aside>
<main class="post-panel">
  <div class="post-head">
    <a href="../index.html" class="post-back">&larr; all posts</a>
    <h1 class="post-h1">{esc(p['title'])}</h1>
    <div class="post-meta">{fmt_date(p['date'])} · {mins} min read{(' · ' + tags) if tags else ''}</div>
    <p class="post-sum-top">{esc(p['summary'])}</p>
    {art(p['slug']) or river(p['slug'])}
  </div>
  <article class="post-body">
{toc_inline}
{body}
  </article>
  {series_box}
  {pager}
</main>
</div>
"""
        page += tail(root)
        out = BLOG / p["slug"]
        out.mkdir(exist_ok=True)
        (out / "index.html").write_text(page, encoding="utf8")

    # index page
    groups, order = {}, []
    for p in everything:
        g = p.get("series", "")
        if g not in groups:
            groups[g] = []
            order.append(g)
        groups[g].append(p)
    cards = ""
    for g in order:
        if g:
            cards += '<h2 class="series-title">%s</h2>' % esc(g)
        for p in groups[g]:
            if p.get("planned"):
                cards += ('<div class="post-card planned"><span class="post-title">%s</span>'
                          '<span class="post-meta">coming soon</span><span class="post-sum">%s</span></div>'
                          % (esc(p["title"]), esc(p["summary"])))
                continue
            tags = " · ".join(esc(t) for t in p.get("tags", []))
            cards += (
                '<a class="post-card" href="%s/index.html"><span class="post-title">%s</span>'
                '<span class="post-meta">%s · %d min read%s</span><span class="post-sum">%s</span></a>\n'
                % (p["slug"], esc(p["title"]), fmt_date(p["date"]), p["_minutes"], (" · " + tags) if tags else "", esc(p["summary"]))
            )
    desc = "Long-form notes on software engineering: design, testing, verification, and the systems underneath."
    page = head(f"Blog · {SITE_NAME}", desc, f"{SITE}/blog/", "../")
    page += f"""<main class="list-panel">
  <h1 class="post-h1">blog</h1>
  <p class="blog-lead">{esc(desc)}</p>
  <div class="post-list">
{cards}  </div>
</main>
"""
    page += tail("../")
    (BLOG / "index.html").write_text(page, encoding="utf8")

    # RSS
    items = ""
    for p in posts:
        d = datetime.datetime.fromisoformat(p["date"]).replace(tzinfo=datetime.timezone.utc)
        items += (
            "<item><title>%s</title><link>%s/blog/%s/</link><guid>%s/blog/%s/</guid><pubDate>%s</pubDate><description>%s</description></item>\n"
            % (esc(p["title"]), SITE, p["slug"], SITE, p["slug"], email.utils.format_datetime(d), esc(p["summary"]))
        )
    (BLOG / "feed.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<rss version="2.0"><channel><title>%s blog</title><link>%s/blog/</link>'
        "<description>%s</description>\n%s</channel></rss>\n" % (SITE_NAME, SITE, esc(desc), items), encoding="utf8")

    # sitemap
    urls = [SITE + "/", SITE + "/blog/"] + [f"{SITE}/blog/{p['slug']}/" for p in posts]
    (ROOT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join("<url><loc>%s</loc></url>\n" % u for u in urls) + "</urlset>\n", encoding="utf8")
    home = ROOT / "index.html"
    page = home.read_text(encoding="utf8")
    if "<!--writing-->" in page:
        cards = "".join('<a href="blog/%s/index.html">%s<b>%s</b><span>%s</span></a>'
                        % (p["slug"], (art(p["slug"]) or river(p["slug"])).replace('class="river"', 'class="art"'), esc(p["title"]), p["date"])
                        for p in sorted(posts, key=lambda p: p["date"], reverse=True))
        a, z = page.index("<!--writing-->") + len("<!--writing-->"), page.index("<!--/writing-->")
        home.write_text(page[:a] + cards + page[z:], encoding="utf8")
    write_home()
    print("built", len(posts), "posts")


if __name__ == "__main__":
    build()
