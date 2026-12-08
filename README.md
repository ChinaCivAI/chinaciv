# ChinaCiv

A China port of [usaciv](https://karpathy.ai/usaciv) by Andrej Karpathy: a strategy-game-style hex map of China
that works as a Chinese-language explorer of official statistics. It covers 339 cities, with provinces, lenses
(map layers) and a page for each city.

- Live site: https://chinaciv.ai (the map and interface are in Chinese)
- English data pages: https://chinaciv.ai/en/
- Open data (CC BY 4.0): https://chinaciv.ai/data/

This is an explorer, not a playable game. The Civilization-style interface is kept on purpose. The hex map is a
schematic drawing, not a surveyed or officially reviewed map.

## Run it

You need Python 3.11 or later and [uv](https://docs.astral.sh/uv/).

```bash
uv run python -m pipeline serve --port 4411
```

Then open http://127.0.0.1:4411/. The pipeline uses only the standard library plus Pillow (for city share cards).

Tests:

```bash
uv run python -m unittest discover -s tests
```

Three tests read local audit data that is not in this repository and are expected to error.

## Where the data comes from

Figures come from official statistical bulletins and yearbooks: the National Bureau of Statistics (including the
2020 census), provincial and city statistics bureaus, and ministry publications. Every figure carries a link to its
source, and each city page shows the year of the figure. Curated inputs live in `data/manual/` as CSV files;

Some inputs were typed in from printed tables and checked by a second read; where a city has no published figure the
site says so and leaves it blank. The data is not an official product and may contain errors. Please open an issue
if you find one.

## Layout

- `pipeline/` builds the map and data (`sources/` reads inputs, `build/` assembles them)
- `web/` is the static front end, with generated city, ranking and English pages
- `tools/` export and SEO scripts
- `tests/` Python tests; `web/js/**/*.test.mjs` are Node tests
- `docs/` data contracts and the glossary; `docs/PORT-AND-UPSTREAM-README.md` is the earlier README, including
  Karpathy's original text

## Credit and licence

The map engine, interface and art come from Andrej Karpathy's usaciv (MIT). This port changes the data pipeline and
the China-specific parts. See `LICENSE`: it keeps his copyright line and adds one for this port. Data licensed
CC BY 4.0 at https://chinaciv.ai/data/ applies to the published datasets; check each upstream source's own terms
before reuse.
