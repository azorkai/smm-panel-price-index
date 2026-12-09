"""Build the static data site in docs/ (GitHub Pages: deploy from branch main, folder /docs).

Called at the end of update.py. Reads data/ and history/, rewrites docs/ from
scratch. Standard library only; no JavaScript and no external assets in the
generated pages.
"""

import csv
import datetime
import html
import json
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://panelcompare.github.io/smm-panel-price-index/"
RAW = "https://raw.githubusercontent.com/panelcompare/smm-panel-price-index/main/"
REPO = "https://github.com/panelcompare/smm-panel-price-index"
DOI = "https://doi.org/10.5281/zenodo.24519005"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
SITE_NAME = "SMM Panel Price Index"
START_DAY = "2026-09-07"

CSS = """
:root{color-scheme:light dark;--brand:#1f48c9;--accent:#f2b84b;--ink:#0f172a;--muted:#5b6478;--line:#e3e8f2;--soft:#f5f7fc;--bg:#fff}
@media (prefers-color-scheme:dark){:root{--brand:#7aa2ff;--ink:#e6ebf5;--muted:#9aa6bf;--line:#26314a;--soft:#111a2e;--bg:#0b1120}}
*{box-sizing:border-box}
body{font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;margin:0;color:var(--ink);background:var(--bg)}
a{color:var(--brand);text-underline-offset:2px}
header{background:#0b1120;border-bottom:3px solid #1f48c9;box-shadow:inset 0 -3px 0 0 #1f48c9}
header nav{max-width:1000px;margin:0 auto;padding:12px 18px;display:flex;flex-wrap:wrap;gap:6px 20px;align-items:center}
header nav a{color:#dbe5ff;text-decoration:none;font-weight:550;font-size:.95rem}
header nav a:hover{color:#fff}
header nav a.home{display:flex;align-items:center;gap:9px;color:#fff;font-weight:700;margin-right:auto}
main,footer{max-width:1000px;margin:0 auto;padding:0 18px}
h1{font-size:1.85rem;line-height:1.2;letter-spacing:-.015em;margin:1.6rem 0 .5rem}
h2{font-size:1.2rem;margin:2rem 0 .6rem;letter-spacing:-.01em}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch;border:1px solid var(--line);border-radius:12px}
table{border-collapse:collapse;width:100%;font-size:.93rem}
th,td{border-bottom:1px solid var(--line);padding:8px 12px;text-align:left;white-space:nowrap}
tr:last-child td{border-bottom:0}
th{background:var(--soft);font-weight:650;font-size:.82rem;text-transform:uppercase;letter-spacing:.03em;color:var(--muted)}
tbody tr:hover td{background:var(--soft)}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
.meta{color:var(--muted);font-size:.9rem}
.chart{color:var(--brand);width:100%;height:auto;background:var(--soft);border:1px solid var(--line);border-radius:12px}
footer{margin:3rem auto 2rem;padding-top:14px;border-top:1px solid var(--line);font-size:.88rem;color:var(--muted)}
code{font-size:.9em;background:var(--soft);padding:1px 5px;border-radius:5px}
""".strip()


def esc(v):
    return html.escape("" if v is None else str(v), quote=True)


def read_csv(rel):
    path = os.path.join(ROOT, rel)
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def fmt_price(v):
    """Listed price per 1,000 in USD; keeps small prices readable."""
    if v is None:
        return ""
    if v >= 1:
        return f"${v:,.2f}"
    s = f"{v:.4f}".rstrip("0")
    if s.endswith("."):
        s += "0"
    return "$" + s


def fmt_int(v):
    n = num(v)
    return "" if n is None else f"{int(round(n)):,}"


def fmt_range(lo, hi):
    if lo is None or hi is None:
        return ""
    return f"{fmt_price(lo)} to {fmt_price(hi)}"


def jsonld(obj):
    # "</" must not appear inside a script element; \/ is still valid JSON.
    body = json.dumps(obj, ensure_ascii=True, indent=2).replace("</", "<\\/")
    return f'<script type="application/ld+json">\n{body}\n</script>'


def page(title, desc, canonical, body, root, day, ld=None):
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(canonical)}">
<link rel="icon" href="{root}favicon.svg" type="image/svg+xml">
<meta name="theme-color" content="#0b1120">
<meta property="og:type" content="website">
<meta property="og:site_name" content="SMM Panel Price Index · PanelCompare">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{SITE}social-card.png">
<meta property="og:image:width" content="1280">
<meta property="og:image:height" content="640">
<meta name="twitter:card" content="summary_large_image">
<style>{CSS}</style>
{jsonld(ld) if ld else ""}
</head>
<body>
<header>
<nav><a class="home" href="{root}index.html"><img src="{root}favicon.svg" width="22" height="22" alt="">SMM Panel Price Index</a><a href="{root}panels.html">Panels</a><a href="https://panelcompare.com">panelcompare.com</a></nav>
</header>
<main>
{body}
</main>
<footer>Data: PanelCompare (<a href="https://panelcompare.com">panelcompare.com</a>), <a href="{LICENSE_URL}">CC BY 4.0</a> · Updated {esc(day)} · <a href="{REPO}">Source repository</a></footer>
</body>
</html>
"""


def table(headers, rows, num_cols=()):
    """rows: list of lists of already-escaped HTML cell strings."""
    th = "".join(
        f'<th class="n">{h}</th>' if i in num_cols else f"<th>{h}</th>" for i, h in enumerate(headers)
    )
    trs = []
    for r in rows:
        tds = "".join(
            f'<td class="n">{c}</td>' if i in num_cols else f"<td>{c}</td>" for i, c in enumerate(r)
        )
        trs.append(f"<tr>{tds}</tr>")
    return f'<div class="scroll"><table><thead><tr>{th}</tr></thead><tbody>\n' + "\n".join(trs) + "\n</tbody></table></div>"


def chart_svg(points, label):
    """points: [(date, value)] sorted by date. Plain polyline, axes labelled with min/max and first/last date."""
    W, H = 800, 300
    L, R, T, B = 78, 16, 16, 38
    dates = [datetime.date.fromisoformat(d) for d, _ in points]
    vals = [v for _, v in points]
    d0, d1 = dates[0], dates[-1]
    span = max((d1 - d0).days, 1)
    vmin, vmax = min(vals), max(vals)
    pad = (vmax - vmin) * 0.05 or (abs(vmax) * 0.05) or 0.5
    ylo, yhi = vmin - pad, vmax + pad
    if vmin >= 0 and ylo < 0:
        ylo = 0.0

    def x(d):
        return L + (d - d0).days / span * (W - L - R)

    def y(v):
        return T + (yhi - v) / (yhi - ylo) * (H - T - B)

    coords = " ".join(f"{x(d):.1f},{y(v):.1f}" for d, v in zip(dates, vals))
    shape = (
        f'<polyline fill="none" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round" points="{coords}"/>'
        if len(points) > 1
        else f'<circle cx="{x(dates[0]):.1f}" cy="{y(vals[0]):.1f}" r="4" fill="#2b6cb0"/>'
    )
    t = 'font-size="12" fill="currentColor"'
    return (
        f'<svg class="chart" viewBox="0 0 {W} {H}" role="img" aria-label="{esc(label)}" xmlns="http://www.w3.org/2000/svg">'
        f"<title>{esc(label)}</title>"
        f'<line x1="{L}" y1="{T}" x2="{L}" y2="{H - B}" stroke="#8886"/>'
        f'<line x1="{L}" y1="{H - B}" x2="{W - R}" y2="{H - B}" stroke="#8886"/>'
        f'<text x="{L - 6}" y="{y(vmax) + 4:.1f}" text-anchor="end" {t}>{esc(fmt_price(vmax))}</text>'
        f'<text x="{L - 6}" y="{y(vmin) + 4:.1f}" text-anchor="end" {t}>{esc(fmt_price(vmin))}</text>'
        f'<text x="{L}" y="{H - 12}" text-anchor="start" {t}>{esc(points[0][0])}</text>'
        f'<text x="{W - R}" y="{H - 12}" text-anchor="end" {t}>{esc(points[-1][0])}</text>'
        f"{shape}</svg>"
    )


NO_PAGES = {"onlyfans", "adult-tube"}


def build():
    index = read_csv("data/price-index.csv")
    history = read_csv("history/price-index-history.csv")
    platforms = read_csv("data/platforms.csv")
    panels = read_csv("data/panels.csv")
    # Adult platforms stay in the CSVs but get no pages: GitHub Pages' content
    # policy is stricter than the data's licence.
    index = [r for r in index if r.get("platform_slug") not in NO_PAGES]
    history = [r for r in history if r.get("platform_slug") not in NO_PAGES]
    platforms = [p for p in platforms if p.get("slug") not in NO_PAGES]
    stats = {}
    sp = os.path.join(ROOT, "data/stats.json")
    if os.path.exists(sp):
        with open(sp, encoding="utf-8") as f:
            stats = json.load(f)
    if not index:
        raise RuntimeError("data/price-index.csv is empty")

    day = max(r["day"] for r in index)
    latest = [r for r in index if r["day"] == day]
    day_date = datetime.date.fromisoformat(day)
    back = (day_date - datetime.timedelta(days=30)).isoformat()

    hist = {}
    for r in history:
        hist.setdefault((r["platform_slug"], r["service_slug"]), []).append(r)
    for rows in hist.values():
        rows.sort(key=lambda r: r["day"])

    by_platform = {}
    for r in latest:
        by_platform.setdefault(r["platform_slug"], []).append(r)
    for rows in by_platform.values():
        rows.sort(key=lambda r: r["service"].lower())

    def change30(key, median_now):
        if median_now is None:
            return ""
        for h in hist.get(key, []):
            if h["day"] == back:
                old = num(h["median_price_per_1000"])
                if old:
                    pct = (median_now - old) / old * 100
                    return f"{pct:+.1f}%"
                return ""
        return ""

    out = os.path.join(ROOT, "docs")
    if os.path.abspath(out) != os.path.join(os.path.abspath(ROOT), "docs"):
        raise RuntimeError("refusing to rebuild an unexpected docs path")
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)

    urls = []  # sitemap entries

    def write(rel, text):
        path = os.path.join(out, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    write(".nojekyll", "")
    # Brand assets live in assets/ and are copied so every page can reference them.
    for name, dest in (("favicon.svg", "favicon.svg"), ("social-card.png", "social-card.png")):
        src = os.path.join(ROOT, "assets", name)
        if os.path.exists(src):
            with open(src, "rb") as f:
                data = f.read()
            with open(os.path.join(out, dest), "wb") as f:
                f.write(data)
    write("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {SITE}sitemap.xml\n")

    n_services = len(latest)
    n_panels = (stats.get("panels") or {}).get("active") or len(panels)
    platform_names = {p["slug"]: p["name"] for p in platforms}
    for r in latest:
        platform_names.setdefault(r["platform_slug"], r["platform"])

    # ---- service pages --------------------------------------------------
    service_pages = 0
    for r in latest:
        p_slug, s_slug = r["platform_slug"], r["service_slug"]
        key = (p_slug, s_slug)
        rows = hist.get(key, [])
        pts = [(h["day"], num(h["median_price_per_1000"])) for h in rows if num(h["median_price_per_1000"]) is not None]
        med = num(r["median_price_per_1000"])
        p25, p75 = num(r["p25_price_per_1000"]), num(r["p75_price_per_1000"])
        qlo, qhi = num(r["quotable_min_price_per_1000"]), num(r["quotable_max_price_per_1000"])
        sampled = fmt_int(r["panels_sampled"])
        name = r["service"]
        canonical = f"{SITE}{p_slug}/{s_slug}.html"
        title = f"{name} price per 1,000: daily history | {SITE_NAME}"
        desc = (
            f"{name}: median listed price per 1,000 is {fmt_price(med)} on {day} across {sampled} panels"
            + (f"; quotable range {fmt_range(qlo, qhi)}" if qlo is not None and qhi is not None else "")
            + f". Daily history over {len(pts)} days, CC BY 4.0."
        )
        facts = [
            ["Median", esc(fmt_price(med))],
            ["Quartiles (25th / 75th percentile)", esc(f"{fmt_price(p25)} / {fmt_price(p75)}")],
        ]
        if qlo is not None and qhi is not None:
            facts.append(["Quotable range", esc(fmt_range(qlo, qhi))])
        facts.append(["Panels sampled", esc(sampled)])
        facts.append(["Index day", esc(day)])
        facts_html = table(["Measure", "Listed price per 1,000 (USD)"], facts)
        chart = (
            chart_svg(pts, f"Median listed price per 1,000 for {name}, {pts[0][0]} to {pts[-1][0]}")
            if pts
            else "<p>No history yet.</p>"
        )
        last60 = list(reversed(rows[-60:]))
        hist_rows = [
            [
                esc(h["day"]),
                esc(fmt_price(num(h["median_price_per_1000"]))),
                esc(fmt_price(num(h["quotable_min_price_per_1000"]))),
                esc(fmt_price(num(h["quotable_max_price_per_1000"]))),
                esc(fmt_int(h["panels_sampled"])),
            ]
            for h in last60
        ]
        body = f"""<h1>{esc(name)} price per 1,000 — daily history</h1>
<p class="meta"><a href="index.html">{esc(platform_names.get(p_slug, r['platform']))}</a> · unit: {esc(r['unit'])} · USD · index day {esc(day)}</p>
{facts_html}
<p>Prices are what panels list per 1,000 {esc(r['unit'])}, not what an order delivers. The quotable range leaves out single-order packages and rows more than 10x from the median.</p>
<p>Live comparison of every panel selling this service: <a href="{esc(r['url'])}">{esc(name)} on PanelCompare</a></p>
<h2>Median over time</h2>
{chart}
<h2>Last {len(last60)} days</h2>
{table(["Day", "Median", "Quotable min", "Quotable max", "Panels"], hist_rows, num_cols=(1, 2, 3, 4))}
<p>Download: <a href="{RAW}history/price-index-history.csv">history/price-index-history.csv</a> (every service, every day) · <a href="{DOI}">DOI</a> · <a href="../index.html">All platforms</a></p>"""
        ld = {
            "@context": "https://schema.org",
            "@type": "Dataset",
            "name": f"{name} price per 1,000: daily history",
            "description": f"Daily distribution of listed prices per 1,000 {r['unit']} for {name} across SMM panels, in USD: median, quartiles and quotable range, from {pts[0][0] if pts else START_DAY}.",
            "url": canonical,
            "isPartOf": {"@type": "Dataset", "name": f"{SITE_NAME}: open data", "url": SITE},
            "license": LICENSE_URL,
            "isAccessibleForFree": True,
            "creator": {"@type": "Organization", "name": "PanelCompare", "url": "https://panelcompare.com"},
            "temporalCoverage": f"{pts[0][0] if pts else START_DAY}/{day}",
        }
        write(f"{p_slug}/{s_slug}.html", page(title, desc, canonical, body, "../", day, ld))
        urls.append(canonical)
        service_pages += 1

    # ---- platform pages -------------------------------------------------
    platform_pages = set()
    for p_slug, rows in by_platform.items():
        pname = platform_names.get(p_slug, p_slug)
        canonical = f"{SITE}{p_slug}/"
        total_panels = max((int(num(r["panels_sampled"]) or 0) for r in rows), default=0)
        trs = []
        for r in rows:
            med = num(r["median_price_per_1000"])
            qlo, qhi = num(r["quotable_min_price_per_1000"]), num(r["quotable_max_price_per_1000"])
            trs.append(
                [
                    f'<a href="{esc(r["service_slug"])}.html">{esc(r["service"])}</a>',
                    esc(fmt_price(med)),
                    esc(fmt_range(qlo, qhi)),
                    esc(fmt_int(r["panels_sampled"])),
                    esc(change30((p_slug, r["service_slug"]), med)),
                    f'<a href="{esc(r["url"])}">PanelCompare</a>',
                ]
            )
        title = f"{pname} service prices per 1,000: {len(rows)} services | {SITE_NAME}"
        desc = (
            f"Listed prices per 1,000 for {len(rows)} {pname} services on {day}: median, quotable range, "
            f"panels sampled (up to {total_panels}) and 30-day change. CC BY 4.0 open data."
        )
        body = f"""<h1>{esc(pname)} service prices per 1,000</h1>
<p class="meta">{len(rows)} services · USD · index day {esc(day)} · <a href="../index.html">All platforms</a></p>
{table(["Service", "Median", "Quotable range", "Panels sampled", "30-day change of median", "Live comparison"], trs, num_cols=(1, 2, 3, 4))}
<p>Prices are what panels list, not what an order delivers. The quotable range leaves out single-order packages and rows more than 10x from the median. The 30-day change compares the median with the median 30 days earlier ({esc(back)}); it is blank where that day has no value.</p>"""
        write(f"{p_slug}/index.html", page(title, desc, canonical, body, "../", day))
        urls.append(canonical)
        platform_pages.add(p_slug)

    # ---- panels page ----------------------------------------------------
    def yn(v):
        return "Yes" if v == "true" else ("No" if v == "false" else "")

    panel_rows = []
    for p in sorted(panels, key=lambda p: p["name"].lower()):
        panel_rows.append(
            [
                f'<a href="{esc(p["url"])}">{esc(p["name"])}</a>',
                esc(p["software_name"]),
                esc(fmt_int(p["service_count"])),
                esc(fmt_price(num(p["cheapest_per_1000"]))),
                esc(p["uptime_pct_30d"]),
                esc(yn(p["feature_api"])),
                esc((p["listed_since"] or "")[:10]),
            ]
        )
    panels_url = f"{SITE}panels.html"
    write(
        "panels.html",
        page(
            f"{len(panels)} SMM panels: services listed, uptime, API | {SITE_NAME}",
            f"{len(panels)} SMM panels tracked on {day}: detected panel software, services listed, cheapest listed price per 1,000, 30-day uptime and API availability. CC BY 4.0.",
            panels_url,
            f"""<h1>SMM panels tracked ({len(panels)})</h1>
<p class="meta">Index day {esc(day)} · listed alphabetically, not ranked · each name links to the panel's page on PanelCompare</p>
{table(["Panel", "Software", "Services listed", "Cheapest per 1,000", "30-day uptime %", "API", "Listed since"], panel_rows, num_cols=(2, 3, 4))}
<p>Full per-panel columns: <a href="{RAW}data/panels.csv">data/panels.csv</a> · <a href="{RAW}data/panels.json">data/panels.json</a>. Uptime is measured by PanelCompare's own checks; the other columns are what panels publish or what PanelCompare's crawler reads from their catalogues.</p>""",
            "",
            day,
        ),
    )
    urls.append(panels_url)

    # ---- home page ------------------------------------------------------
    pf_rows = []
    for p in platforms or [{"slug": s, "name": platform_names[s], "services": str(len(v)), "panels_selling": "", "cheapest_per_1000": "", "url": ""} for s, v in by_platform.items()]:
        slug = p["slug"]
        link = f'<a href="{esc(slug)}/">{esc(p["name"])}</a>' if slug in platform_pages else (
            f'<a href="{esc(p["url"])}">{esc(p["name"])}</a>' if p.get("url") else esc(p["name"])
        )
        pf_rows.append(
            [link, esc(fmt_int(p["services"])), esc(fmt_int(p["panels_selling"])), esc(fmt_price(num(p["cheapest_per_1000"])))]
        )

    downloads = [
        ("data/price-index.csv", "Latest index, one row per service"),
        ("data/price-index.json", "Latest index (JSON)"),
        ("history/price-index-history.csv", "Daily history, one row per service per day"),
        ("data/panels.csv", "Panels: stated and measured facts"),
        ("data/panels.json", "Panels (JSON)"),
        ("data/services.csv", "Canonical services"),
        ("data/platforms.csv", "Platforms"),
        ("data/panel-facts.csv", "Per-panel domain and activity facts"),
        ("history/stats-history.csv", "Index size per day"),
        ("datapackage.json", "Frictionless Data Package descriptor"),
    ]
    dl_rows = [
        [f'<a href="{RAW}{p}"><code>{esc(p)}</code></a>', esc(d)]
        for p, d in downloads
        if os.path.exists(os.path.join(ROOT, p))
    ]
    desc = (
        f"Open daily price index for SMM panels: listed prices per 1,000 for {n_services} services on "
        f"{len(by_platform)} platforms across {n_panels} panels, since {START_DAY}. CC BY 4.0, source panelcompare.com."
    )
    home_body = f"""<h1>SMM Panel Price Index — open data</h1>
<p>A daily index of the prices SMM panels list per 1,000 units for {n_services} canonical services on {len(by_platform)} platforms, built from the public catalogues of {n_panels} panels. Published by PanelCompare (<a href="https://panelcompare.com">panelcompare.com</a>) under <a href="{LICENSE_URL}">CC BY 4.0</a>, refreshed every day, with history since {START_DAY}.</p>
<p class="meta">Latest index day: <strong>{esc(day)}</strong> · Citable archive: <a href="{DOI}">doi.org/10.5281/zenodo.24519005</a> · Live index: <a href="https://panelcompare.com/price-index">panelcompare.com/price-index</a> · <a href="panels.html">Panels</a></p>
<h2>Files</h2>
{table(["File", "What it holds"], dl_rows)}
<h2>Platforms</h2>
{table(["Platform", "Services", "Panels selling", "Cheapest per 1,000"], pf_rows, num_cols=(1, 2, 3))}
<p>Prices are what panels list per 1,000 units, not what an order delivers. Method: <a href="https://panelcompare.com/methodology">panelcompare.com/methodology</a>. Source repository: <a href="{REPO}">github.com/panelcompare/smm-panel-price-index</a>.</p>"""
    variables = [
        ("Median listed price per 1,000", "Median of every active listing for a service, in USD", "USD"),
        ("Quotable price range", "Cheapest and dearest listing that is not a single-order package and sits within 10x of the median", "USD"),
        ("Panels sampled", "Distinct panels selling a service", "panels"),
        ("Services listed", "Number of services a panel lists", "services"),
        ("Cheapest listed price per 1,000", "Lowest listed price per 1,000 across a panel's catalogue", "USD"),
        ("30-day uptime", "Share of PanelCompare's availability checks a panel answered in the last 30 days", "percent"),
    ]
    ld = {
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": "SMM Panel Price Index: open data",
        "description": (
            "Daily open price index for SMM panels, the wholesale resellers behind social-media engagement services: "
            f"listed prices per 1,000 units for {n_services} canonical services on {len(by_platform)} platforms, plus tables of "
            f"{n_panels} panels, services and platforms. Median, quartiles and quotable range per service per day, from {START_DAY}."
        ),
        "url": SITE,
        "identifier": DOI,
        "sameAs": ["https://panelcompare.com/price-index", DOI, REPO],
        "license": LICENSE_URL,
        "creator": {"@type": "Organization", "name": "PanelCompare", "url": "https://panelcompare.com"},
        "publisher": {"@type": "Organization", "name": "PanelCompare", "url": "https://panelcompare.com"},
        "temporalCoverage": f"{START_DAY}/..",
        "dateModified": day,
        "isAccessibleForFree": True,
        "inLanguage": "en",
        "keywords": ["smm panel", "price index", "social media marketing", "market prices", "price per 1000", "open data", "price comparison"],
        "variableMeasured": [{"@type": "PropertyValue", "name": n, "description": d, "unitText": u} for n, d, u in variables],
        "distribution": [
            {
                "@type": "DataDownload",
                "name": p,
                "encodingFormat": "text/csv",
                "contentUrl": RAW + p,
            }
            for p, _ in downloads
            if p.endswith(".csv") and os.path.exists(os.path.join(ROOT, p))
        ],
    }
    write("index.html", page(f"{SITE_NAME} — open data, daily, CC BY 4.0", desc, SITE, home_body, "", day, ld))
    urls.insert(0, SITE)

    # ---- sitemap ----------------------------------------------------------
    sm = "".join(f"<url><loc>{esc(u)}</loc><lastmod>{esc(day)}</lastmod></url>\n" for u in urls)
    write(
        "sitemap.xml",
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + sm + "</urlset>\n",
    )
    print(f"site: {len(urls)} pages ({service_pages} service, {len(platform_pages)} platform) in docs/")


if __name__ == "__main__":
    build()
