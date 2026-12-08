"""The loading screen in web/index.html: id kept, its images exist, and the preloaded data files are exactly the ones
js/main.js awaits before the first frame."""
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"


class LoadingScreenTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = (WEB / "index.html").read_text(encoding="utf-8")
        cls.main = (WEB / "js" / "main.js").read_text(encoding="utf-8")

    def test_loading_id_and_status_line_kept(self):
        self.assertIn('<div id="loading"', self.index)
        self.assertIn('id="ld-status"', self.index)
        self.assertIn('getElementById("loading")', self.main)  # fade-out and error path find it by id
        self.assertIn('"ld-status"', self.main)

    def test_preload_list_matches_first_frame_fetches(self):
        body = self.main[self.main.index("async function main()"):]
        first = body[: body.index("]);")]  # the Promise.all that gates the first frame
        fetched = set(re.findall(r'loadJSON\("([a-z0-9_-]+)"', first))
        listed = re.search(r'\[((?:"[a-z0-9_-]+",? ?)+)\]\.forEach\(function \(n\)', self.index).group(1)
        preloaded = set(re.findall(r'"([a-z0-9_-]+)"', listed))
        self.assertIn('l.rel = "preload"; l.as = "fetch"; l.crossOrigin = "anonymous"', self.index)  # same mode and credentials as fetch("data/x.json")
        self.assertEqual(fetched, preloaded)
        self.assertEqual(len(fetched), 6)

    def test_pictures_exist_and_fit_budget(self):
        for name, kb in (("phone", 45), ("desktop", 70)):
            f = WEB / "img" / "loading" / f"{name}.webp"
            self.assertTrue(f.is_file(), f)
            self.assertLess(f.stat().st_size, kb * 1024, f)
            self.assertIn(f"img/loading/{name}.webp", self.index)
        self.assertIn('fetchpriority="high"', self.index)

    def test_sweep_respects_reduced_motion(self):
        self.assertRegex(self.index, r"prefers-reduced-motion: reduce\) \{ #loading \.ld-sweep \{ display: none")


if __name__ == "__main__":
    unittest.main()
