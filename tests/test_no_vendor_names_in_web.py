"""The built site names no model or model vendor (credit is Rosé only): every html, json, js and css file under civ/web.

Test files (*.test.mjs) are left out: they never ship (tools/export_public.py skips them) and they hold these words
as the very strings they check pages for. There is no vendored third-party library under civ/web.
"""

import os
import json
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
_PRIVATE = [s.strip() for s in os.environ.get("CHINACIV_PRIVATE_DENYLIST", "").split(",") if s.strip()]
BANNED = re.compile("|".join(["kimi", "qwen", "claude", "anthropic", "moonshot", "千问", "通义"] + [re.escape(s) for s in _PRIVATE]), re.I)  # private names come from the environment
LANE_TAG = re.compile(r"(?<![a-z0-9])k1\d[a-z]?(?![a-z0-9])", re.I)  # an internal researcher lane code such as k12a
EXTS = {".html", ".json", ".js", ".mjs", ".css"}


class NoVendorNamesInWebTest(unittest.TestCase):
    def test_no_model_or_vendor_name(self):
        hits = []
        for p in sorted(WEB.rglob("*")):
            if not p.is_file() or p.suffix not in EXTS or p.name.endswith(".test.mjs"):
                continue
            text = p.read_text(encoding="utf-8", errors="ignore")
            if p.suffix == ".json":  # sources.json escapes its Chinese: read it as data too
                text += json.dumps(json.loads(text), ensure_ascii=False)
            hits += [f"{p.relative_to(WEB)}: {m.group(0)}" for m in BANNED.finditer(text)]
        self.assertEqual(hits, [])

    def test_no_internal_lane_tag(self):
        hits = []
        for p in sorted(WEB.rglob("*")):
            if not p.is_file() or p.suffix not in EXTS or p.name.endswith(".test.mjs"):
                continue
            text = p.read_text(encoding="utf-8", errors="ignore")
            if p.suffix == ".json":
                text += json.dumps(json.loads(text), ensure_ascii=False)
            hits += [f"{p.relative_to(WEB)}: {m.group(0)}" for m in LANE_TAG.finditer(text)]
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
