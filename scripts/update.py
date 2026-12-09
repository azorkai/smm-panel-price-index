"""Refresh the dataset from panelcompare.com.

Run daily by .github/workflows/update.yml, after the site's 22:05 UTC rebuild.

- data/            the latest copy of each published file, overwritten
- snapshots/       one copy of price-index.csv per index day, never rewritten
- history/         one row per service per day, appended for days not yet in it
- data/panels.*, data/services.*, data/platforms.csv, data/stats.json,
  history/stats-history.csv   the site's public API, flattened (optional: one
                              failing fetch keeps the previous file)
- datapackage.json            Frictionless Data Package, generated from SCHEMAS
- docs/                       static data site for GitHub Pages (scripts/build_site.py)

With --backfill it also rebuilds history/ from the API's per-service history
(about 50 days on 2026-10-28). That reads one endpoint per service, so it is
for the first run, not for the schedule.

Standard library only, so the workflow needs no install step.
"""

import csv
import io
import json
import os
import sys
import time
import urllib.request

BASE = "https://panelcompare.com"
UA = "smm-panel-price-index/1.0 (+https://github.com/panelcompare/smm-panel-price-index)"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FILES = [
    ("/data/price-index.csv", "data/price-index.csv"),
    ("/data/price-index.json", "data/price-index.json"),
    ("/data/panel-facts.csv", "data/panel-facts.csv"),
    ("/data/panel-facts.json", "data/panel-facts.json"),
]

HISTORY = "history/price-index-history.csv"
HISTORY_COLUMNS = [
    "day",
    "platform_slug",
    "service_slug",
    "service",
    "min_price_per_1000",
    "median_price_per_1000",
    "max_price_per_1000",
    "quotable_min_price_per_1000",
    "quotable_max_price_per_1000",
    "panels_sampled",
]


PANELS_COLUMNS = [
    "slug", "name", "domain", "website", "url", "status", "country_code", "currency",
    "min_deposit", "software_name", "software_confidence", "service_count",
    "category_count", "cheapest_per_1000", "uptime_pct_30d", "avg_response_ms",
    "feature_api", "feature_child_panel", "feature_drip_feed", "feature_refill",
    "feature_refill_days", "feature_cancel_button", "feature_geo_targeting",
    "feature_subscriptions", "feature_ticket_support", "feature_live_chat",
    "feature_email_support", "feature_mass_order", "feature_mcp",
    "payment_methods", "platforms", "languages", "listed_since",
]
# API features key -> CSV column suffix
FEATURE_KEYS = [
    ("api", "api"), ("childPanel", "child_panel"), ("dripFeed", "drip_feed"),
    ("refill", "refill"), ("refillDays", "refill_days"), ("cancelButton", "cancel_button"),
    ("geoTargeting", "geo_targeting"), ("subscriptions", "subscriptions"),
    ("ticketSupport", "ticket_support"), ("liveChat", "live_chat"),
    ("emailSupport", "email_support"), ("massOrder", "mass_order"), ("mcp", "mcp"),
]
SERVICES_COLUMNS = [
    "platform_slug", "platform", "service_slug", "service", "unit",
    "demand_tier", "reference_low_per_1000", "reference_median_per_1000",
    "reference_high_per_1000", "typical_order_min", "typical_order_max", "url",
]
PLATFORMS_COLUMNS = [
    "slug", "name", "services", "offerings", "panels_selling", "cheapest_per_1000", "url",
]
STATS_HISTORY = "history/stats-history.csv"
STATS_HISTORY_COLUMNS = [
    "day", "panels_total", "panels_active", "platforms", "canonical_services", "offerings",
]

PAGE_SLEEP = 0.3


def get(path):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as res:
        if res.status != 200:
            raise RuntimeError(f"{path}: HTTP {res.status}")
        return res.read()


def write(rel, body):
    path = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(body)


def read_history():
    path = os.path.join(ROOT, HISTORY)
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_history(rows):
    rows.sort(key=lambda r: (r["day"], r["platform_slug"], r["service_slug"]))
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=HISTORY_COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    write(HISTORY, buf.getvalue().encode("utf-8"))


def blank(v):
    # The API's floats carry binary noise (7.393750000000001); six decimals is
    # finer than any price the site prints.
    if v is None:
        return ""
    return round(v, 6) if isinstance(v, float) else v


def backfill():
    services = []
    offset = 0
    while True:
        page = json.loads(get(f"/api/v1/services?limit=200&offset={offset}"))
        services += page["data"]
        nxt = page["_meta"]["pagination"]["next"]
        if not nxt:
            break
        offset += 200
    rows = []
    for s in services:
        p, sv = s["platform"]["slug"], s["slug"]
        detail = json.loads(get(f"/api/v1/services/{p}/{sv}?limit=1"))["data"]
        for h in detail.get("priceIndexHistory") or []:
            rows.append(
                {
                    "day": h["day"],
                    "platform_slug": p,
                    "service_slug": sv,
                    "service": s["name"],
                    "min_price_per_1000": blank(h.get("minPricePer1000")),
                    "median_price_per_1000": blank(h.get("medianPricePer1000")),
                    "max_price_per_1000": blank(h.get("maxPricePer1000")),
                    "quotable_min_price_per_1000": blank(h.get("quotableMinPricePer1000")),
                    "quotable_max_price_per_1000": blank(h.get("quotableMaxPricePer1000")),
                    "panels_sampled": blank(h.get("panelsSampled")),
                }
            )
        time.sleep(0.5)
    write_history(rows)
    print(f"backfill: {len(rows)} rows from {len(services)} services")


def api_pages(path):
    """Every row of a paginated /api/v1 list, following _meta.pagination.next."""
    rows = []
    offset = 0
    while True:
        sep = "&" if "?" in path else "?"
        page = json.loads(get(f"{path}{sep}limit=200&offset={offset}"))
        rows += page["data"]
        nxt = page["_meta"]["pagination"]["next"]
        if not nxt or not page["data"]:
            break
        offset += 200
        time.sleep(PAGE_SLEEP)
    return rows


def cell(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return round(v, 6)
    return v


def get_in(d, *keys):
    for k in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def csv_bytes(columns, rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=columns, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({c: cell(r.get(c)) for c in columns})
    return buf.getvalue().encode("utf-8")


def json_bytes(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def update_panels():
    panels = api_pages("/api/v1/panels")
    panels.sort(key=lambda p: p["slug"])
    flat = []
    nested = []
    for p in panels:
        uptime = get_in(p, "reliability", "uptimePct30d")
        uptime = round(uptime, 2) if isinstance(uptime, (int, float)) else None
        feats = p.get("features") or {}
        row = {
            "slug": p["slug"],
            "name": p.get("name"),
            "domain": p.get("domain"),
            "website": p.get("website"),
            "url": p.get("url"),
            "status": p.get("status"),
            "country_code": p.get("countryCode"),
            "currency": p.get("currency"),
            "min_deposit": p.get("minDeposit"),
            "software_name": get_in(p, "software", "name"),
            "software_confidence": get_in(p, "software", "confidence"),
            "service_count": get_in(p, "catalogue", "serviceCount"),
            "category_count": get_in(p, "catalogue", "categoryCount"),
            "cheapest_per_1000": get_in(p, "catalogue", "cheapestPer1000"),
            "uptime_pct_30d": uptime,
            "avg_response_ms": get_in(p, "reliability", "avgResponseMs"),
            "payment_methods": ";".join(p.get("paymentMethods") or []),
            "platforms": ";".join(p.get("platforms") or []),
            "languages": ";".join(p.get("languages") or []),
            "listed_since": p.get("listedSince"),
        }
        for api_key, col in FEATURE_KEYS:
            row["feature_" + col] = feats.get(api_key)
        flat.append(row)
        nested.append(
            {
                "slug": p["slug"],
                "name": p.get("name"),
                "domain": p.get("domain"),
                "website": p.get("website"),
                "url": p.get("url"),
                "status": p.get("status"),
                "countryCode": p.get("countryCode"),
                "currency": p.get("currency"),
                "minDeposit": p.get("minDeposit"),
                "software": {
                    "name": get_in(p, "software", "name"),
                    "confidence": get_in(p, "software", "confidence"),
                },
                "catalogue": {
                    "serviceCount": get_in(p, "catalogue", "serviceCount"),
                    "categoryCount": get_in(p, "catalogue", "categoryCount"),
                    "cheapestPer1000": get_in(p, "catalogue", "cheapestPer1000"),
                },
                "reliability": {
                    "uptimePct30d": uptime,
                    "avgResponseMs": get_in(p, "reliability", "avgResponseMs"),
                },
                "features": {k: feats.get(k) for k, _ in FEATURE_KEYS},
                "paymentMethods": p.get("paymentMethods") or [],
                "platforms": p.get("platforms") or [],
                "languages": p.get("languages") or [],
                "listedSince": p.get("listedSince"),
            }
        )
    write("data/panels.csv", csv_bytes(PANELS_COLUMNS, flat))
    write("data/panels.json", json_bytes(nested))
    print(f"panels: {len(flat)} rows")


def update_services():
    services = api_pages("/api/v1/services")
    rows = []
    for s in services:
        rows.append(
            {
                "platform_slug": get_in(s, "platform", "slug"),
                "platform": get_in(s, "platform", "name"),
                "service_slug": s["slug"],
                "service": s.get("name"),
                "unit": s.get("unit"),
                "demand_tier": s.get("demandTier"),
                "reference_low_per_1000": get_in(s, "referencePricePer1000", "low"),
                "reference_median_per_1000": get_in(s, "referencePricePer1000", "median"),
                "reference_high_per_1000": get_in(s, "referencePricePer1000", "high"),
                "typical_order_min": get_in(s, "typicalOrder", "min"),
                "typical_order_max": get_in(s, "typicalOrder", "max"),
                "url": s.get("url"),
            }
        )
    rows.sort(key=lambda r: (r["platform_slug"], r["service_slug"]))
    write("data/services.csv", csv_bytes(SERVICES_COLUMNS, rows))
    write("data/services.json", json_bytes(rows))
    print(f"services: {len(rows)} rows")


def update_stats(day):
    data = json.loads(get("/api/v1/stats"))["data"]
    write("data/stats.json", json_bytes(data))
    plats = []
    for p in data.get("platforms") or []:
        plats.append(
            {
                "slug": p.get("slug"),
                "name": p.get("name"),
                "services": p.get("services"),
                "offerings": p.get("offerings"),
                "panels_selling": p.get("panelsSelling"),
                "cheapest_per_1000": p.get("cheapestPer1000"),
                "url": p.get("url"),
            }
        )
    write("data/platforms.csv", csv_bytes(PLATFORMS_COLUMNS, plats))

    path = os.path.join(ROOT, STATS_HISTORY)
    rows = []
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    rows = [r for r in rows if r["day"] != day]
    rows.append(
        {
            "day": day,
            "panels_total": get_in(data, "panels", "total"),
            "panels_active": get_in(data, "panels", "active"),
            "platforms": get_in(data, "catalogue", "platforms"),
            "canonical_services": get_in(data, "catalogue", "canonicalServices"),
            "offerings": get_in(data, "catalogue", "offerings"),
        }
    )
    rows.sort(key=lambda r: r["day"])
    write(STATS_HISTORY, csv_bytes(STATS_HISTORY_COLUMNS, rows))
    print(f"stats: {len(plats)} platforms, history {len(rows)} days")


def optional(label, fn, *args):
    # The price index is the dataset's core; an extra file failing to refresh
    # keeps yesterday's copy rather than stopping the run.
    try:
        fn(*args)
    except Exception as e:  # noqa: BLE001
        print(f"{label}: skipped ({type(e).__name__}: {e})", file=sys.stderr)


# --- datapackage.json -------------------------------------------------------

S, N, I, B, D, DT = "string", "number", "integer", "boolean", "date", "datetime"

SCHEMAS = {
    "data/price-index.csv": ("price-index", "Price index, latest day", [
        ("platform_slug", S), ("platform", S), ("service_slug", S), ("service", S), ("unit", S),
        ("day", D), ("currency", S), ("min_price_per_1000", N), ("p25_price_per_1000", N),
        ("median_price_per_1000", N), ("p75_price_per_1000", N), ("max_price_per_1000", N),
        ("panels_sampled", I), ("url", S), ("quotable_min_price_per_1000", N),
        ("quotable_max_price_per_1000", N), ("comparable", B), ("computed_at", DT),
    ]),
    "data/panel-facts.csv": ("panel-facts", "Per-panel domain and activity facts", [
        ("slug", S), ("name", S), ("domain", S), ("url", S), ("domain_registered", D),
        ("domain_age_years", N), ("domain_expires", D), ("registrar", S), ("registry_source", S),
        ("tls_issuer", S), ("tls_valid_to", D), ("tranco_rank", I), ("tranco_list_day", D),
        ("order_counter", I), ("order_counter_read", D), ("order_counter_status", S),
        ("order_counter_per_day", N), ("facts_checked", D),
    ]),
    "data/panels.csv": ("panels", "Panels: stated and measured facts", [
        ("slug", S), ("name", S), ("domain", S), ("website", S), ("url", S), ("status", S),
        ("country_code", S), ("currency", S), ("min_deposit", N), ("software_name", S),
        ("software_confidence", S), ("service_count", I), ("category_count", I),
        ("cheapest_per_1000", N), ("uptime_pct_30d", N), ("avg_response_ms", I),
        ("feature_api", B), ("feature_child_panel", B), ("feature_drip_feed", B),
        ("feature_refill", B), ("feature_refill_days", I), ("feature_cancel_button", B),
        ("feature_geo_targeting", B), ("feature_subscriptions", B), ("feature_ticket_support", B),
        ("feature_live_chat", B), ("feature_email_support", B), ("feature_mass_order", B),
        ("feature_mcp", B), ("payment_methods", S), ("platforms", S), ("languages", S),
        ("listed_since", DT),
    ]),
    "data/services.csv": ("services", "Canonical services", [
        ("platform_slug", S), ("platform", S), ("service_slug", S), ("service", S), ("unit", S),
        ("demand_tier", S), ("reference_low_per_1000", N),
        ("reference_median_per_1000", N), ("reference_high_per_1000", N),
        ("typical_order_min", I), ("typical_order_max", I), ("url", S),
    ]),
    "data/platforms.csv": ("platforms", "Platforms", [
        ("slug", S), ("name", S), ("services", I), ("offerings", I), ("panels_selling", I),
        ("cheapest_per_1000", N), ("url", S),
    ]),
    HISTORY: ("price-index-history", "Price index history, one row per service per day", [
        ("day", D), ("platform_slug", S), ("service_slug", S), ("service", S),
        ("min_price_per_1000", N), ("median_price_per_1000", N), ("max_price_per_1000", N),
        ("quotable_min_price_per_1000", N), ("quotable_max_price_per_1000", N),
        ("panels_sampled", I),
    ]),
    STATS_HISTORY: ("stats-history", "Index size per day", [
        ("day", D), ("panels_total", I), ("panels_active", I), ("platforms", I),
        ("canonical_services", I), ("offerings", I),
    ]),
}


def write_datapackage():
    resources = []
    for path, (name, title, fields) in SCHEMAS.items():
        if not os.path.exists(os.path.join(ROOT, path)):
            continue
        resources.append(
            {
                "path": path,
                "name": name,
                "title": title,
                "profile": "tabular-data-resource",
                "format": "csv",
                "mediatype": "text/csv",
                "encoding": "utf-8",
                "schema": {"fields": [{"name": n, "type": t} for n, t in fields]},
            }
        )
    pkg = {
        "profile": "data-package",
        "name": "smm-panel-price-index",
        "id": "https://doi.org/10.5281/zenodo.24519005",
        "title": "SMM Panel Price Index",
        "description": (
            "Daily price index for SMM panels: per-service prices per 1,000 units, "
            "plus panel, service and platform tables, from panelcompare.com open data."
        ),
        "homepage": "https://panelcompare.com/price-index",
        "licenses": [
            {
                "name": "CC-BY-4.0",
                "path": "https://creativecommons.org/licenses/by/4.0/",
                "title": "Creative Commons Attribution 4.0 International",
            }
        ],
        "contributors": [{"title": "PanelCompare", "path": "https://panelcompare.com", "role": "author"}],
        "resources": resources,
    }
    write("datapackage.json", json_bytes(pkg))
    print(f"datapackage.json: {len(resources)} resources")


def main():
    if "--backfill" in sys.argv:
        backfill()

    bodies = {}
    for src, dest in FILES:
        bodies[dest] = get(src)
        write(dest, bodies[dest])

    index = list(csv.DictReader(io.StringIO(bodies["data/price-index.csv"].decode("utf-8"))))
    if not index or "day" not in index[0]:
        raise RuntimeError("price-index.csv has no rows or no day column")
    day = max(r["day"] for r in index)

    snapshot = f"snapshots/price-index/{day}.csv"
    if not os.path.exists(os.path.join(ROOT, snapshot)):
        write(snapshot, bodies["data/price-index.csv"])

    history = read_history()
    # The site recomputes the current day several times a day, so a day already
    # in the file is replaced by the newer reading rather than kept twice.
    history = [r for r in history if r["day"] != day]
    for r in index:
        if r["day"] != day:
            continue
        history.append({k: r.get(k, "") for k in HISTORY_COLUMNS})
    write_history(history)
    print(f"index day {day}: {sum(1 for r in index if r['day'] == day)} services")

    optional("panels", update_panels)
    optional("services", update_services)
    optional("stats", update_stats, day)
    write_datapackage()

    # The static site is derived from the files above; failing to build it
    # must not fail the data refresh.
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import build_site

        build_site.build()
    except Exception as e:  # noqa: BLE001
        import traceback

        traceback.print_exc()
        print(f"build_site: skipped ({type(e).__name__}: {e})", file=sys.stderr)


if __name__ == "__main__":
    main()
