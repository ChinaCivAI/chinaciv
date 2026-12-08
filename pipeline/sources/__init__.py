"""Registry of data sources, discovered automatically.

To add a source, drop a module in this package containing a Source subclass
with an `info = SourceInfo(...)` class attribute. Nothing else to register.

Modules named in DISABLED are the US sources of the original map. They are kept, unchanged, but not
discovered, so `fetch`, `process`, `list` and the Almanac skip them in the China build.
"""

from __future__ import annotations

import importlib
import pkgutil

from ..core.source import Source


DISABLED = {
    "acs", "bea_gdp", "bls_qcew", "cbsa_delineation", "cdc_places", "census_boundaries", "census_gazetteer", "dmdc",
    "eia_860m", "eia_coal", "eia_shale_plays", "faf5", "ipeds", "mirta", "msha_mines", "natural_earth_roads", "nlcd",
    "noaa_billion", "nps", "nps_visits", "nrhp_nhl", "nsf_herd", "oldcc", "openfema", "pep", "transport_hubs",
    "usrc_2020",
}


def _discover() -> list[Source]:
    found: dict[str, Source] = {}
    for m in pkgutil.iter_modules(__path__):
        if m.name in DISABLED:
            continue
        mod = importlib.import_module(f"{__name__}.{m.name}")
        for obj in vars(mod).values():
            if (
                isinstance(obj, type)
                and issubclass(obj, Source)
                and obj.__module__ == mod.__name__
                and getattr(obj, "info", None) is not None
            ):
                inst = obj()
                if inst.id in found:
                    raise RuntimeError(f"duplicate source id {inst.id!r}")
                found[inst.id] = inst
    return sorted(found.values(), key=lambda s: s.id)


SOURCES = _discover()
BY_ID = {s.id: s for s in SOURCES}
