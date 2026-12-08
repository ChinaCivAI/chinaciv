"""The local server gzips text files when the browser accepts it, and leaves images and plain requests alone."""
import functools
import gzip
import http.client
import http.server
import threading
import unittest

from pipeline.__main__ import GzipHandler
from pipeline.core.paths import WEB


class GzipServeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = functools.partial(GzipHandler, directory=str(WEB))
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def get(self, path, gz=True):
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.request("GET", path, headers={"Accept-Encoding": "gzip"} if gz else {})
        r = c.getresponse()
        body = r.read()
        return r, body

    def test_json_is_gzipped_and_round_trips(self):
        r, body = self.get("/data/cities.json")
        self.assertEqual(r.status, 200)
        self.assertEqual(r.getheader("Content-Encoding"), "gzip")
        self.assertEqual(int(r.getheader("Content-Length")), len(body))
        _, plain = self.get("/data/cities.json", gz=False)
        self.assertEqual(gzip.decompress(body), plain)
        self.assertLess(len(body), len(plain) / 2)

    def test_plain_client_gets_plain_bytes(self):
        r, body = self.get("/index.html", gz=False)
        self.assertIsNone(r.getheader("Content-Encoding"))
        self.assertIn(b"<html", body.lower())

    def test_images_are_not_gzipped_and_missing_is_404(self):
        r, _ = self.get("/og-image.png")
        self.assertIsNone(r.getheader("Content-Encoding"))
        r, _ = self.get("/data/nope.json")
        self.assertEqual(r.status, 404)


if __name__ == "__main__":
    unittest.main()
