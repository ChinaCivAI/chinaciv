"""IndexNow: tell search engines which pages of an export changed (https://www.indexnow.org/documentation).

  uv run python tools/indexnow.py EXPORT_DIR [--previous OLD_EXPORT_DIR_OR_SITEMAP] [--post]

Reads EXPORT_DIR/sitemap.xml (written by the --index export) and the key file EXPORT_DIR/<key>.txt (a file whose name is the key
and whose only content is the key; the copy in web/ travels into every export). The changed URLs are the ones whose lastmod
differs from the previous sitemap, or that are new; with no --previous, every URL. The default is a DRY RUN: it prints the
payload(s) and sends nothing. Only `--post` sends them (a POST of JSON to https://api.indexnow.org/indexnow), and that is a
publish step: run it after the new export is live and the key file answers at https://HOST/<key>.txt, on the owner's word.
"""
import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

ENDPOINT = "https://www.bing.com/indexnow"  # api.indexnow.org answered 403 on 7 Dec 2026; Bing answered 200
MAX_URLS = 10000  # IndexNow's limit per request
KEY_NAME = re.compile(r"^[A-Za-z0-9-]{8,128}$")
LOC = re.compile(r"<url>\s*<loc>([^<]+)</loc>(?:\s*<lastmod>([^<]*)</lastmod>)?", re.S)


def read_sitemap(path: Path) -> dict[str, str]:
    """{url: lastmod ("" when absent)} of a sitemap.xml."""
    import html
    return {html.unescape(u).strip(): (d or "").strip() for u, d in LOC.findall(Path(path).read_text(encoding="utf-8"))}


def find_key(out: Path) -> str:
    """The key: the one `<key>.txt` in the export's root whose content is exactly its name. Raises ValueError on none or several."""
    keys = [p.stem for p in Path(out).glob("*.txt")
            if KEY_NAME.match(p.stem) and p.read_text(encoding="utf-8").strip() == p.stem]
    if len(keys) != 1:
        raise ValueError(f"expected one IndexNow key file <key>.txt in {out}, found {len(keys)}")
    return keys[0]


def changed(new: dict[str, str], old: dict[str, str] | None) -> list[str]:
    """URLs of `new` that are not in `old` or whose lastmod differs; every URL when there is no `old`."""
    return [u for u, d in new.items() if old is None or old.get(u) != d]


def payloads(host_url: str, key: str, urls: list[str]) -> list[dict]:
    """The request bodies: {host, key, keyLocation, urlList}, at most MAX_URLS each; every URL must be on the host."""
    host = urlsplit(host_url).netloc
    bad = [u for u in urls if urlsplit(u).netloc != host]
    if bad:
        raise ValueError(f"URL not on {host}: {bad[0]}")
    return [{"host": host, "key": key, "keyLocation": f"https://{host}/{key}.txt", "urlList": urls[i:i + MAX_URLS]}
            for i in range(0, len(urls), MAX_URLS)]


def post(body: dict) -> int:
    req = urllib.request.Request(ENDPOINT, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("export")
    ap.add_argument("--previous", help="the previous export directory, or its sitemap.xml")
    ap.add_argument("--post", action="store_true", help="send the payload(s); without it nothing is sent")
    args = ap.parse_args(argv)
    out = Path(args.export)
    new = read_sitemap(out / "sitemap.xml")
    if not new:
        raise SystemExit(f"{out}/sitemap.xml lists no URL (is it an --index export?)")
    prev = None
    if args.previous:
        pp = Path(args.previous)
        prev = read_sitemap(pp if pp.is_file() else pp / "sitemap.xml")
    urls = changed(new, prev)
    bodies = payloads(next(iter(new)), find_key(out), urls)
    print(f"{len(urls)} of {len(new)} URLs changed; {len(bodies)} request(s) to {ENDPOINT}")
    for b in bodies:
        if args.post:
            print(f"POST {len(b['urlList'])} URLs -> HTTP {post(b)}")
        else:
            print(json.dumps({**b, "urlList": b["urlList"][:3] + (["..."] if len(b["urlList"]) > 3 else [])}, ensure_ascii=False, indent=2))
    if not args.post:
        print("dry run: nothing sent (add --post to send)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
