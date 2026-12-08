"""Tests for tools/freshness_watch.py. No network: every fetch is injected."""
import http.client
import socket
import ssl
import sys
import tempfile
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import freshness_watch as fw  # noqa: E402


def write(path, text):
    Path(path).write_text(text, encoding="utf-8")


class CollectLinks(unittest.TestCase):
    def test_grouping_by_host_and_codes(self):
        with tempfile.TemporaryDirectory() as d:
            write(Path(d) / "web_city_a.csv",
                  "行政区划代码,名称,原表直链\n110000,北京,https://a.gov.cn/x1\n110000,北京,https://a.gov.cn/x2\n"
                  "120000,天津,https://b.gov.cn/y\n130000,石家庄,http://c.gov.cn/insecure\n140000,太原,\n")
            write(Path(d) / "web_province_b.csv", "省代码,原文直链\n31,https://a.gov.cn/x1\n32,https://b.gov.cn/z\n")
            write(Path(d) / "other.csv", "行政区划代码,原表直链\n999,https://ignored.cn/\n")
            h = fw.collect_links(d)
        self.assertEqual(sorted(h), ["a.gov.cn", "b.gov.cn"])
        self.assertEqual(h["a.gov.cn"]["links"], {"https://a.gov.cn/x1", "https://a.gov.cn/x2"})
        self.assertEqual(h["a.gov.cn"]["codes"], {"110000", "31"})
        self.assertEqual(h["b.gov.cn"]["codes"], {"120000", "32"})

    def test_probe_one_get_per_host_and_summary(self):
        hosts = {"a.cn": {"links": {"https://a.cn/1", "https://a.cn/2"}, "codes": {"1", "2"}},
                 "b.cn": {"links": {"https://b.cn/1"}, "codes": {"2", "3"}}}
        calls = []

        def fake(url, timeout=15, read_body=True):
            calls.append(url)
            if "b.cn" in url:
                raise urllib.error.HTTPError(url, 403, "no", {}, None)
            return 200, ""
        res = fw.probe_hosts(hosts, fake, checked_at="T")
        self.assertEqual(len(calls), 2)
        self.assertTrue(res["a.cn"]["ok"])
        self.assertEqual(res["b.cn"]["status"], "http-4xx")
        s = fw.summarize_probe(res, hosts)
        self.assertEqual((s["hosts_ok"], s["hosts_failed"]), (1, 1))
        self.assertEqual(s["cities_on_reachable"], 2)
        self.assertEqual(s["cities_only_on_unreachable"], 1)


class Hashing(unittest.TestCase):
    def test_stable_under_whitespace_and_tags(self):
        a = "<html><body><h1>标题</h1><p>数据  123</p><script>var t=1;</script></body></html>"
        b = "<div class='x'>\n  <b>标题</b>\n\n <span>数据 123</span> <style>p{}</style><!-- c --></div>"
        self.assertEqual(fw.text_hash(a), fw.text_hash(b))

    def test_changes_when_text_changes(self):
        self.assertNotEqual(fw.text_hash("<p>数据 123</p>"), fw.text_hash("<p>数据 124</p>"))


class Check(unittest.TestCase):
    NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
    ROW = {"url": "https://x.cn/p", "label": "P", "cadence": "daily"}

    def run_once(self, state, body=None, exc=None, force=True, now=None):
        def fake(url, timeout=15, read_body=True):
            if exc:
                raise exc
            return 200, body
        return fw.run_check([self.ROW], state, fake, now=now or self.NOW, force=force)

    def test_new_unchanged_changed(self):
        state = {}
        lines, s = self.run_once(state, "<p>a</p>")
        self.assertTrue(lines[0].startswith("NEW"))
        lines, s = self.run_once(state, "<div>  a </div>")
        self.assertTrue(lines[0].startswith("UNCHANGED"))
        lines, s = self.run_once(state, "<p>b</p>")
        self.assertTrue(lines[0].startswith("CHANGED"))
        self.assertEqual(s["changed"], [self.ROW["url"]])

    def test_error_keeps_old_hash(self):
        state = {}
        self.run_once(state, "<p>a</p>")
        old = state[self.ROW["url"]]["hash"]
        lines, s = self.run_once(state, exc=urllib.error.HTTPError("u", 404, "x", {}, None))
        self.assertTrue(lines[0].startswith("ERROR"))
        self.assertEqual(state[self.ROW["url"]]["hash"], old)
        self.assertEqual(s["counts"]["ERROR"], 1)

    def test_cadence_due(self):
        entry = {"checked_at": fw.iso(self.NOW - timedelta(hours=5))}
        self.assertFalse(fw.is_due(entry, "daily", self.NOW))
        self.assertTrue(fw.is_due(entry, "daily", self.NOW, force=True))
        entry = {"checked_at": fw.iso(self.NOW - timedelta(hours=24))}
        self.assertTrue(fw.is_due(entry, "daily", self.NOW))
        self.assertFalse(fw.is_due(entry, "weekly", self.NOW))
        entry = {"checked_at": fw.iso(self.NOW - timedelta(days=8))}
        self.assertTrue(fw.is_due(entry, "weekly", self.NOW))
        self.assertFalse(fw.is_due(entry, "monthly", self.NOW))
        self.assertTrue(fw.is_due(None, "monthly", self.NOW))

    def test_not_due_is_skipped_without_fetch(self):
        state = {self.ROW["url"]: {"hash": "h", "checked_at": fw.iso(self.NOW - timedelta(hours=1))}}
        lines, s = self.run_once(state, "<p>a</p>", force=False)
        self.assertEqual((lines, s["counts"]["SKIPPED"]), ([], 1))

    def test_retry_once_on_timeout_only(self):
        n = {"c": 0}

        def flaky(url, timeout=15, read_body=True):
            n["c"] += 1
            if n["c"] == 1:
                raise socket.timeout()
            return 200, "ok"
        self.assertEqual(fw.get_with_retry("u", flaky)[0], 200)
        self.assertEqual(n["c"], 2)
        n["c"] = 0

        def refused(url, timeout=15, read_body=True):
            n["c"] += 1
            raise ConnectionRefusedError()
        self.assertEqual(fw.get_with_retry("u", refused)[2], "refused")
        self.assertEqual(n["c"], 1)

    def test_malformed_csv(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "w.csv"
            write(p, "url,label,cadence\nhttps://x.cn,L,hourly\n")
            with self.assertRaises(fw.MalformedCsv):
                fw.read_watch_pages(p)
            write(p, "url,label\nhttps://x.cn,L\n")
            with self.assertRaises(fw.MalformedCsv):
                fw.read_watch_pages(p)
            write(p, "url,label,cadence\n")
            self.assertEqual(fw.read_watch_pages(p), [])


class AsciiUrl(unittest.TestCase):
    def test_chinese_path_is_percent_encoded(self):
        u = fw.ascii_url("https://x.cn/files/成都2025.pdf?a=1")
        self.assertTrue(u.isascii())
        self.assertEqual(u, "https://x.cn/files/%E6%88%90%E9%83%BD2025.pdf?a=1")
        self.assertEqual(fw.ascii_url("https://x.cn/a%20b/c.html"), "https://x.cn/a%20b/c.html")


class ErrorClasses(unittest.TestCase):
    def test_classes(self):
        U = urllib.error.URLError
        cases = [
            (socket.timeout(), "timeout"),
            (U(socket.timeout("timed out")), "timeout"),
            (U(socket.gaierror(8, "nodename nor servname provided")), "dns"),
            (U(ssl.SSLCertVerificationError("bad cert")), "tls"),
            (U(ConnectionRefusedError(61, "refused")), "refused"),
            (urllib.error.HTTPError("u", 404, "nf", {}, None), "http-4xx"),
            (urllib.error.HTTPError("u", 503, "x", {}, None), "http-5xx"),
            (http.client.RemoteDisconnected("closed"), "reset"),
            (U(ConnectionResetError(54, "reset")), "reset"),
            (ValueError("weird"), "other"),
        ]
        for exc, want in cases:
            self.assertEqual(fw.classify_error(exc), want, repr(exc))


if __name__ == "__main__":
    unittest.main()
