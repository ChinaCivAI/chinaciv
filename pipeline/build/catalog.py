"""sources.json – the Almanac's bibliography, generated from the registry + manifests.

Each source cites only the raw files its latest process() used (interim "files"),
or every manifest entry if it did not say, plus any local file it lists through local_files().
"""

import re

from ..core.fetch import read_manifest
from ..core.store import load_interim_payload, write_web
from ..sources import SOURCES

REQUIRES: list[str] = []
PRODUCES = ["sources.json"]
RUN_LAST = True


def public_name(path: str) -> str:
    """A working file's name as the site shows it: no vendor prefix (the file on disk keeps its name)."""
    return re.sub(r"(?<![A-Za-z])(?:qwen|kimi)_", "src_", path, flags=re.I)


def build() -> None:
    out = []
    for s in SOURCES:
        try:
            payload = load_interim_payload(s.id)
        except FileNotFoundError:
            payload = {}
        manifest = read_manifest(s.id)
        used = payload.get("files")  # raw files the latest process() said it used, else cite them all
        names = sorted(manifest) if used is None else [f for f in sorted(used) if f in manifest]
        if used is not None and len(names) < len(used):
            print(f"    ! {s.id}: {len(used) - len(names)} used file(s) missing from manifest")
        files = [
            {"file": name, "url": m["url"], "retrieved": m["retrieved"], "sha256": m["sha256"], "bytes": m["bytes"]}
            for name in names
            for m in [manifest[name]]
        ]
        # Local transcriptions (e.g. data/manual/*.csv) are not downloads: the source lists them itself.
        if hasattr(s, "local_files"):
            files += s.local_files()
        files = [{**f, "file": public_name(f["file"]), "url": public_name(f["url"])} for f in files]
        vintage = payload.get("vintage")
        out.append({**s.info.to_dict(), "vintage": vintage, "files": files})
    write_web("sources.json", out)
