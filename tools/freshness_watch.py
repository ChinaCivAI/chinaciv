"""Freshness watcher: zero model tokens, standard library only.

  uv run python tools/freshness_watch.py probe          which official hosts can this Mac open?
  uv run python tools/freshness_watch.py check [--all]  has a watched page changed since the last run?

probe: one GET per host (15 s timeout, one retry on timeout or 5xx, at most 4 hosts at once); page bodies are never saved.
check: reads data/manual/watch_pages.csv (url,label,cadence daily|weekly|monthly), hashes the visible text of each due
page and compares with data/watch/state.json. Exit code 0 unless the CSV is malformed (then 2).
"""
import argparse
import csv
import glob
import hashlib
import html
import http.client
import json
import re
import socket
import ssl
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlparse, urlsplit, urlunsplit

CIV = Path(__file__).resolve().parent.parent
MANUAL = CIV / "data" / "manual"
WATCH = CIV / "data" / "watch"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0.0.0 Safari/537.36")
TIMEOUT = 15
MAX_BODY = 5_000_000
CADENCE_HOURS = {"daily": 23, "weekly": 7 * 24 - 1, "monthly": 30 * 24 - 1}  # an hour of slack for a cron that drifts


def now_utc():
    return datetime.now(timezone.utc)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------- fetching (injectable) ----------

def fetch(url, timeout=TIMEOUT, read_body=True):
    """GET url. Returns (status, text). Raises urllib.error.HTTPError for 4xx/5xx, other exceptions for network failures."""
    req = urllib.request.Request(ascii_url(url), headers={"User-Agent": UA, "Accept": "text/html,*/*;q=0.8",
                                               "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.5"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        status = r.status
        if not read_body:
            return status, ""
        raw = r.read(MAX_BODY)
        charset = r.headers.get_content_charset()
    return status, decode_body(raw, charset)


def ascii_url(url):
    """Percent-encode non-ASCII characters (Chinese file names) so urllib accepts the address."""
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc.encode("idna").decode("ascii"), quote(p.path, safe="/%:@!$&'()*+,;=~-._"),
                       quote(p.query, safe="=&%+/?:@,;~-._"), ""))


def decode_body(raw, charset=None):
    tried = [charset] if charset else []
    m = re.search(rb'charset=["\']?([A-Za-z0-9_-]+)', raw[:4096])
    if m:
        tried.append(m.group(1).decode("ascii", "ignore"))
    for enc in tried + ["utf-8", "gb18030"]:
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", "replace")


def classify_error(exc):
    """Map an exception to: timeout, dns, tls, refused, reset, http-4xx, http-5xx, other."""
    if isinstance(exc, urllib.error.HTTPError):
        return "http-5xx" if exc.code >= 500 else "http-4xx"
    reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
    if isinstance(reason, (socket.timeout, TimeoutError)):
        return "timeout"
    if isinstance(reason, socket.gaierror):
        return "dns"
    if isinstance(reason, (ssl.SSLError, ssl.CertificateError)):
        return "tls"
    if isinstance(reason, ConnectionRefusedError):
        return "refused"
    if isinstance(reason, (ConnectionResetError, http.client.RemoteDisconnected)):
        return "reset"
    text = str(reason).lower()
    if "timed out" in text:
        return "timeout"
    if "name or service not known" in text or "nodename nor servname" in text or "getaddrinfo" in text:
        return "dns"
    if "ssl" in text or "certificate" in text:
        return "tls"
    if "refused" in text:
        return "refused"
    return "other"


def get_with_retry(url, fetch_fn, **kw):
    """One GET, plus one retry if the first failed with a timeout or a 5xx. Returns (status|None, text, error_class|None)."""
    for attempt in (0, 1):
        try:
            status, text = fetch_fn(url, **kw)
            return status, text, None
        except Exception as exc:  # noqa: BLE001 - every network failure is classified, none is fatal
            kind = classify_error(exc)
            if attempt == 0 and kind in ("timeout", "http-5xx"):
                continue
            return None, "", kind
    return None, "", "other"


# ---------- probe ----------

def link_columns(header):
    return [i for i, h in enumerate(header) if "直链" in h]


def code_columns(header):
    return [i for i, h in enumerate(header) if h in ("行政区划代码", "地级代码", "省代码")]


def collect_links(manual_dir=MANUAL):
    """{host: {"links": set(https urls), "codes": set(行政区划代码)}} from web_city_* and web_province* CSVs."""
    hosts = {}
    files = sorted(glob.glob(str(Path(manual_dir) / "web_city_*.csv")) + glob.glob(str(Path(manual_dir) / "web_province*.csv")))
    for f in files:
        with open(f, encoding="utf-8-sig", newline="") as fh:
            rows = csv.reader(fh)
            header = next(rows, [])
            lc, cc = link_columns(header), code_columns(header)
            for row in rows:
                code = next((row[i].strip() for i in cc if i < len(row) and row[i].strip()), "")
                for i in lc:
                    if i >= len(row):
                        continue
                    for url in re.findall(r"https://[^\s;,，；|]+", row[i]):
                        host = urlparse(url).hostname
                        if not host:
                            continue
                        h = hosts.setdefault(host, {"links": set(), "codes": set()})
                        h["links"].add(url)
                        if code:
                            h["codes"].add(code)
    return hosts


def probe_hosts(hosts, fetch_fn=fetch, checked_at=None, workers=4):
    checked_at = checked_at or iso(now_utc())

    def one(host):
        url = sorted(hosts[host]["links"])[0]
        status, _, err = get_with_retry(url, fetch_fn, read_body=False)
        return host, {"status": status if err is None else err, "ok": err is None and 200 <= status < 400,
                      "sample_url": url, "links": len(hosts[host]["links"]),
                      "city_codes": len(hosts[host]["codes"]), "checked_at": checked_at}

    with ThreadPoolExecutor(max_workers=workers) as ex:
        return dict(ex.map(one, sorted(hosts)))


def summarize_probe(result, hosts):
    ok = [h for h, r in result.items() if r["ok"]]
    bad = [h for h in result if h not in ok]
    reach = set().union(*[hosts[h]["codes"] for h in ok]) if ok else set()
    unreach = set().union(*[hosts[h]["codes"] for h in bad]) if bad else set()
    classes = {}
    for h in bad:
        classes[str(result[h]["status"])] = classes.get(str(result[h]["status"]), 0) + 1
    return {"hosts_ok": len(ok), "hosts_failed": len(bad), "failed_by_class": classes,
            "cities_on_reachable": len(reach), "cities_only_on_unreachable": len(unreach - reach),
            "cities_on_unreachable": len(unreach), "cities_total": len(reach | unreach)}


def cmd_probe(args, fetch_fn=fetch):
    hosts = collect_links()
    print(f"{sum(len(h['links']) for h in hosts.values())} https links on {len(hosts)} hosts; probing one link per host...")
    result = probe_hosts(hosts, fetch_fn)
    WATCH.mkdir(parents=True, exist_ok=True)
    (WATCH / "reachability.json").write_text(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    s = summarize_probe(result, hosts)
    print(f"hosts ok {s['hosts_ok']} / failed {s['hosts_failed']}  failed by class: {s['failed_by_class']}")
    print(f"cities on reachable hosts: {s['cities_on_reachable']}; on unreachable hosts: {s['cities_on_unreachable']} "
          f"(only on unreachable: {s['cities_only_on_unreachable']}); distinct total {s['cities_total']}")
    bad = sorted((h for h in result if not result[h]["ok"]), key=lambda h: -result[h]["city_codes"])[:10]
    for h in bad:
        r = result[h]
        print(f"  unreachable {h}  {r['status']}  cities {r['city_codes']}  links {r['links']}")
    return 0


# ---------- check ----------

def page_text(markup):
    t = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1\s*>", " ", markup)
    t = re.sub(r"(?s)<!--.*?-->", " ", t)
    t = re.sub(r"(?s)<[^>]*>", " ", t)
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def text_hash(markup):
    return hashlib.sha256(page_text(markup).encode("utf-8")).hexdigest()


def is_due(entry, cadence, now, force=False):
    if force or not entry or not entry.get("checked_at"):
        return True
    last = datetime.strptime(entry["checked_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return now - last >= timedelta(hours=CADENCE_HOURS[cadence])


class MalformedCsv(Exception):
    pass


def read_watch_pages(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rd = csv.DictReader(fh)
        if rd.fieldnames is None or [c.strip() for c in rd.fieldnames] != ["url", "label", "cadence"]:
            raise MalformedCsv(f"{path}: header must be url,label,cadence (got {rd.fieldnames})")
        rows = []
        for n, r in enumerate(rd, start=2):
            if None in r or any(v is None for v in r.values()):
                raise MalformedCsv(f"{path} line {n}: wrong number of columns")
            r = {k: v.strip() for k, v in r.items()}
            if not r["url"].startswith(("http://", "https://")):
                raise MalformedCsv(f"{path} line {n}: bad url {r['url']!r}")
            if r["cadence"] not in CADENCE_HOURS:
                raise MalformedCsv(f"{path} line {n}: cadence must be daily|weekly|monthly, got {r['cadence']!r}")
            rows.append(r)
    return rows


def run_check(rows, state, fetch_fn=fetch, now=None, force=False):
    """Returns (lines, summary). Mutates state."""
    now = now or now_utc()
    stamp = iso(now)
    lines, changed, counts = [], [], {"UNCHANGED": 0, "CHANGED": 0, "NEW": 0, "ERROR": 0, "SKIPPED": 0}
    for r in rows:
        url, entry = r["url"], state.get(r["url"])
        if not is_due(entry, r["cadence"], now, force):
            counts["SKIPPED"] += 1
            continue
        status, text, err = get_with_retry(url, fetch_fn)
        if err:
            counts["ERROR"] += 1
            state.setdefault(url, {})["last_error"] = {"class": err, "at": stamp}
            state[url]["label"] = r["label"]
            lines.append(f"ERROR     {err:9} {r['label']}  {url}")
            continue
        h = text_hash(text)
        if not entry or not entry.get("hash"):
            verdict, state[url] = "NEW", {"hash": h, "checked_at": stamp, "changed_at": stamp, "label": r["label"]}
        elif entry["hash"] == h:
            verdict = "UNCHANGED"
            state[url] = {**entry, "checked_at": stamp, "label": r["label"]}
            state[url].pop("last_error", None)
        else:
            verdict = "CHANGED"
            state[url] = {"hash": h, "checked_at": stamp, "changed_at": stamp, "label": r["label"]}
            changed.append(url)
        counts[verdict] += 1
        lines.append(f"{verdict:9} {r['label']}  {url}")
    return lines, {"run_at": stamp, "counts": counts, "changed": changed}


def cmd_check(args, fetch_fn=fetch):
    try:
        rows = read_watch_pages(MANUAL / "watch_pages.csv")
    except (MalformedCsv, OSError) as e:
        print(f"malformed watch_pages.csv: {e}", file=sys.stderr)
        return 2
    WATCH.mkdir(parents=True, exist_ok=True)
    sp = WATCH / "state.json"
    state = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
    lines, summary = run_check(rows, state, fetch_fn, force=args.all)
    for ln in lines:
        print(ln)
    c = summary["counts"]
    print(f"{len(rows)} pages: " + ", ".join(f"{k} {v}" for k, v in c.items()))
    sp.write_text(json.dumps(state, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    (WATCH / "last_run.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("probe")
    c = sub.add_parser("check")
    c.add_argument("--all", action="store_true", help="ignore cadence")
    args = ap.parse_args(argv)
    return cmd_probe(args) if args.cmd == "probe" else cmd_check(args)


if __name__ == "__main__":
    sys.exit(main())
