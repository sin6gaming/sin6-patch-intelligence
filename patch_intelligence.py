#!/usr/bin/env python3
"""SIN-6 Patch Intelligence v1.0: read-only Steam RSS to a public patch feed."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import tempfile
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime, parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

GAMES = {
    1938090: "Call of Duty",
    2344520: "Diablo IV",
    2357570: "Overwatch",
    1808500: "ARC Raiders",
    4126040: "Aniimo",
    1623730: "Palworld",
    2399830: "ARK: Survival Ascended",
    1203620: "Enshrouded",
}
TITLE = "SIN-6 | Patch Intelligence"
HOST = "store.steampowered.com"
MAX_BYTES = 5 * 1024 * 1024
MAX_STATE = 25 * 1024 * 1024
RSS_LIMIT = 80
BOOTSTRAP_DAYS = 30
ATOM = "http://www.w3.org/2005/Atom"
ET.register_namespace("atom", ATOM)
EXCLUDE = re.compile(
    r"\b(?:store update|shop update|item shop|cosmetics? (?:shop|store)|"
    r"roadmap|(?:update|patch) preview|sneak peek|coming soon|"
    r"livestream|live stream|trailer|dev(?:eloper)? (?:update|diary|feedback)|"
    r"community crunch|community spotlight|steam awards?|giveaway|"
    r"free (?:trial|weekend)|play (?:\w+ )?for free|"
    r"sale|discount|merch(?:andise)?|server maintenance|update notice)\b", re.I)
DIRECT = re.compile(
    r"\b(?:patch\s*notes?|hot\s*fix(?:es)?|change\s*log|"
    r"release notes?|bug fixes|balance changes|balance update|"
    r"gameplay update|live update|major update|minor update|"
    r"maintenance patch|client update|server update)\b", re.I)
VERSION = re.compile(r"\b(?:v(?:ersion)?\s*)?\d+(?:\.\d+){1,5}\b", re.I)
UPDATE = re.compile(r"\b(?:patch|update|version|build)\b", re.I)
RELEASED = re.compile(r"\b(?:out now|now live|released|available now|is live)\b", re.I)
BODY_RELEASE = re.compile(
    r"\b(?:release|released|releasing|launch|launched|launching)\b[^.!?]{0,100}"
    r"\bv?\d+(?:\.\d+){1,5}\b[^.!?]{0,130}\b(?:update|patch)\b", re.I)


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1
        elif tag in ("p", "br", "div", "li", "h1", "h2", "h3"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.hidden:
            self.hidden -= 1
        elif tag in ("p", "div", "li", "h1", "h2", "h3"):
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def clean_title(value: str) -> str:
    # Neutralize Discord-style mentions and controls, preserve readable title.
    value = unicodedata.normalize("NFKC", value)
    value = "".join(" " if unicodedata.category(c).startswith("C") else c for c in value)
    value = " ".join(value.split())
    return value.replace("@", "＠").replace("<", "‹").replace(">", "›")[:300]


def plain_body(value: str) -> str:
    parser = PlainText()
    parser.feed(value[:100_000])
    return " ".join("".join(parser.parts).split())


def classify(title: str, body: str = "") -> str | None:
    """Conservative classification: not a general news or every-season feed."""
    if not title or EXCLUDE.search(title):
        return None
    if DIRECT.search(title) or (VERSION.search(title) and UPDATE.search(title)):
        return "Patch / hotfix"
    # Version-only titles, e.g. Palworld v1.1.3, are accepted.
    if re.fullmatch(r"(?:[\w .:®™-]{0,55}\s)?v\d+(?:\.\d+){1,5}(?:\s+\([^)]+\))?", title, re.I):
        return "Patch / hotfix"
    # Some Steam release titles omit the word patch. Require explicit body evidence.
    if RELEASED.search(title) and BODY_RELEASE.search(plain_body(body)[:4000]):
        return "Versioned game update"
    return None


def source_url(app: int) -> str:
    if app not in GAMES:
        raise ValueError("Unknown Steam app")
    return f"https://{HOST}/feeds/news/app/{app}/?l=english"


def canonical_link(app: int, value: str) -> str | None:
    try:
        u = urlsplit(value.strip())
        if u.scheme != "https" or u.netloc.lower() != HOST:
            return None
        match = re.fullmatch(r"/news/app/(\d+)/view/(\d{1,25})/?", u.path)
        if not match or int(match[1]) != app:
            return None
        return f"https://{HOST}/news/app/{app}/view/{match[2]}"
    except (ValueError, AttributeError):
        return None


def fingerprint(app: int, title: str, date: datetime) -> str:
    key = f"{app}|{date.date().isoformat()}|{' '.join(title.casefold().split())}"
    return hashlib.sha256(key.encode()).hexdigest()


def date_from(value: str) -> datetime:
    dt = parsedate_to_datetime(value)
    if dt is None or dt.tzinfo is None:
        raise ValueError("Missing timezone")
    return dt.astimezone(timezone.utc)


def parse_source(app: int, data: bytes, now: datetime) -> tuple[list[dict], dict]:
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Invalid feed size")
    # Reject DTD/entity declarations before XML parser (no network entity lookups).
    if b"\x00" in data or re.search(rb"<!\s*(?:DOCTYPE|ENTITY)", data, re.I):
        raise ValueError("Unsafe XML declaration or encoding")
    root = ET.fromstring(data)
    if root.tag != "rss" or root.find("channel") is None:
        raise ValueError("Expected RSS channel")
    items = root.findall("./channel/item")
    if not items:
        raise ValueError("Feed contains no entries")
    candidates = []
    valid = rejected = external = 0
    for node in items:
        link = canonical_link(app, node.findtext("link", ""))
        if not link:
            external += 1
            continue
        title = clean_title(node.findtext("title", ""))
        try:
            date = date_from(node.findtext("pubDate", ""))
            if date > now + timedelta(hours=12) or date.year < 2000:
                raise ValueError("Implausible date")
        except (TypeError, ValueError, OverflowError):
            rejected += 1
            continue
        if not title:
            rejected += 1
            continue
        valid += 1
        kind = classify(title, node.findtext("description", ""))
        if not kind:
            continue
        candidates.append({
            "app": app, "title": title, "link": link,
            "id": link, "date": format_datetime(date, usegmt=True),
            "fingerprint": fingerprint(app, title, date), "kind": kind,
        })
    if not valid:
        raise ValueError("No valid game-specific Steam announcements")
    # A feed with unusual malformed items is not considered safe to update.
    if rejected:
        raise ValueError(f"{rejected} malformed official RSS entries")
    candidates.sort(key=lambda x: (date_from(x["date"]), x["id"]), reverse=True)
    return candidates, {"game": GAMES[app], "scanned": len(items), "matched": len(candidates), "excluded_untrusted": external}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Unexpected Steam RSS redirect")


def fetch(app: int) -> bytes:
    req = urllib.request.Request(source_url(app), headers={
        "User-Agent": "SIN6-Patch-Intelligence/1.0 (public RSS reader)",
        "Accept": "application/rss+xml, application/xml, text/xml",
        "Accept-Encoding": "identity",
    })
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=20) as response:
        if response.status != 200 or response.geturl() != req.full_url:
            raise ValueError("Unexpected Steam HTTP response")
        return response.read(MAX_BYTES + 1)


def new_state() -> dict:
    return {"schema": 1, "initialized": False, "seen_ids": [], "seen_fingerprints": [], "items": []}


def validate_state(state: dict) -> None:
    if not isinstance(state, dict) or state.get("schema") != 1 or not isinstance(state.get("initialized"), bool):
        raise ValueError("Unsupported state schema")
    for key in ("seen_ids", "seen_fingerprints", "items"):
        if not isinstance(state.get(key), list):
            raise ValueError("Malformed state ledger")
    ids, fingerprints = state["seen_ids"], state["seen_fingerprints"]
    if len(set(ids)) != len(ids) or len(set(fingerprints)) != len(fingerprints):
        raise ValueError("Duplicate ledger keys")
    if any(not isinstance(v, str) or not re.fullmatch(r"https://store\.steampowered\.com/news/app/\d+/view/\d{1,25}", v) for v in ids):
        raise ValueError("Invalid stored ID")
    if any(not isinstance(v, str) or not re.fullmatch("[a-f0-9]{64}", v) for v in fingerprints):
        raise ValueError("Invalid fingerprint")
    if not state["initialized"] and (ids or fingerprints or state["items"]):
        raise ValueError("Uninitialized state contains entries")
    retained = set()
    if len(state["items"]) > RSS_LIMIT:
        raise ValueError("Oversized retained history")
    for item in state["items"]:
        if item["app"] not in GAMES or canonical_link(item["app"], item["link"]) != item["link"]:
            raise ValueError("Invalid retained link")
        if item["id"] != item["link"] or item["id"] not in ids or item["id"] in retained:
            raise ValueError("Invalid retained ID")
        if item["fingerprint"] not in fingerprints or item["fingerprint"] != fingerprint(item["app"], item["title"], date_from(item["date"])):
            raise ValueError("Invalid retained fingerprint")
        if item["kind"] not in ("Patch / hotfix", "Versioned game update") or clean_title(item["title"]) != item["title"]:
            raise ValueError("Invalid retained title/type")
        retained.add(item["id"])


def load_state(path: Path) -> dict:
    if not path.exists():
        return new_state()
    if path.stat().st_size > MAX_STATE:
        raise ValueError("State ledger too large")
    state = json.loads(path.read_text(encoding="utf-8"))
    validate_state(state)
    return state


def merge(state: dict, per_game: dict[int, list[dict]], now: datetime) -> tuple[dict, dict]:
    validate_state(state)
    if set(per_game) != set(GAMES):
        raise ValueError("All eight sources required; publication stopped")
    ids, prints = set(state["seen_ids"]), set(state["seen_fingerprints"])
    stored = list(state["items"])
    counts = {}
    for app, entries in per_game.items():
        added = duplicates = bootstrap_skipped = 0
        for item in entries:
            dup = item["id"] in ids or item["fingerprint"] in prints
            ids.add(item["id"])
            prints.add(item["fingerprint"])
            if dup:
                duplicates += 1
                continue
            if not state["initialized"] and (added >= 1 or date_from(item["date"]) < now - timedelta(days=BOOTSTRAP_DAYS)):
                bootstrap_skipped += 1
                continue
            stored.append(item)
            added += 1
        counts[app] = {"new": added, "duplicates": duplicates, "bootstrap_skipped": bootstrap_skipped}
    stored.sort(key=lambda x: (date_from(x["date"]), x["id"]), reverse=True)
    result = {"schema": 1, "initialized": True, "seen_ids": sorted(ids),
              "seen_fingerprints": sorted(prints), "items": stored[:RSS_LIMIT]}
    validate_state(result)
    return result, counts


def validate_base(value: str) -> str:
    u = urlsplit(value)
    if u.scheme != "https" or not u.netloc or u.username or u.password or u.query or u.fragment:
        raise ValueError("Pages base URL must be a public HTTPS URL without credentials or query")
    return value.rstrip("/") + "/"


def rss_bytes(state: dict, base: str) -> bytes:
    validate_state(state)
    base = validate_base(base)
    root = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(root, "channel")
    for key, value in {
        "title": TITLE, "link": base,
        "description": "Official Steam patch and versioned game update links for eight SIN-6 games.",
        "language": "en-us", "ttl": "60",
    }.items():
        ET.SubElement(channel, key).text = value
    ET.SubElement(channel, f"{{{ATOM}}}link", {"href": base + "patch-notes.xml", "rel": "self", "type": "application/rss+xml"})
    if state["items"]:
        ET.SubElement(channel, "lastBuildDate").text = state["items"][0]["date"]
    for item in state["items"]:
        n = ET.SubElement(channel, "item")
        ET.SubElement(n, "title").text = f"[{GAMES[item['app']]}] {item['title']}"
        ET.SubElement(n, "link").text = item["link"]
        ET.SubElement(n, "guid", {"isPermaLink": "true"}).text = item["id"]
        ET.SubElement(n, "pubDate").text = item["date"]
        ET.SubElement(n, "category").text = item["kind"]
        ET.SubElement(n, "description").text = f"{item['kind']} for {GAMES[item['app']]}. Open the official Steam announcement for details."
    ET.indent(root)
    data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    assert len(ET.fromstring(data).findall("./channel/item")) == len(state["items"])
    return data


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(data)
    try:
        temp.chmod(0o644)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def generate(state_path: Path, out: Path, base: str, loader=fetch, now=None) -> dict:
    now = now or datetime.now(timezone.utc)
    state = load_state(state_path)
    base = validate_base(base)
    errors, per_game, status = [], {}, {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {app: pool.submit(loader, app) for app in GAMES}
        for app, future in futures.items():
            try:
                per_game[app], status[app] = parse_source(app, future.result(), now)
            except Exception as error:
                errors.append(f"{GAMES[app]}: {type(error).__name__}: {str(error)[:180]}")
    if errors:
        raise RuntimeError("Refresh stopped, existing state/feed unchanged:\n" + "\n".join(errors))
    result, counts = merge(state, per_game, now)
    feed = rss_bytes(result, base)
    report = {"version": "1.0", "checked_utc": now.isoformat(), "sources_ok": len(GAMES),
              "retained": len(result["items"]), "games": [
                  {**status[app], **counts[app], "steam_app": app, "source": source_url(app)}
                  for app in GAMES]}
    rows = "".join(
        f"<tr><td>{html.escape(s['game'])}</td><td>{s['scanned']}</td><td>{s['matched']}</td><td>{s['new']}</td></tr>"
        for s in report["games"])
    index = f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{TITLE}</title><style>body{{background:#101415;color:#e7f1eb;font:16px/1.6 system-ui;max-width:760px;margin:40px auto;padding:0 20px}}a,h1{{color:#63ff54}}table{{width:100%;border-collapse:collapse}}td,th{{text-align:left;border-bottom:1px solid #36423c;padding:8px}}code{{overflow-wrap:anywhere}}</style>
<h1>{TITLE}</h1><p>Official Steam patch and versioned update links. More than a gaming clan, you are our people.</p>
<p><a href="patch-notes.xml">Subscribe to the RSS feed</a> · <a href="status.json">Refresh status</a></p>
<p>Last successful check: {html.escape(report['checked_utc'])}. Sources: 8/8. Retained entries: {report['retained']}.</p>
<table><thead><tr><th>Game</th><th>Scanned</th><th>Matched</th><th>New</th></tr></thead><tbody>{rows}</tbody></table>
<p>Only Steam announcements that match the patch filter are included. Some games publish detailed patch notes elsewhere.</p></html>"""
    atomic_write(out / "patch-notes.xml", feed)
    atomic_write(out / "status.json", (json.dumps(report, indent=2) + "\n").encode())
    atomic_write(out / "index.html", index.encode())
    atomic_write(state_path, (json.dumps(result, indent=2, ensure_ascii=False) + "\n").encode())
    return report


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", required=True, help="Public GitHub Pages site base")
    p.add_argument("--state", type=Path, default=Path("state.json"))
    p.add_argument("--out", type=Path, default=Path("site"))
    p.add_argument("--fixture-dir", type=Path, help="Offline testing only: eight APPID.xml files")
    args = p.parse_args()
    try:
        loader = (lambda app: (args.fixture_dir / f"{app}.xml").read_bytes()) if args.fixture_dir else fetch
        print(json.dumps(generate(args.state, args.out, args.base_url, loader), indent=2))
        return 0
    except Exception as error:
        print(f"STOP: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
