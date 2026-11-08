# Third-party data

The files in this directory are third-party datasets. They are **not** covered
by the license of the renshuu source code; each keeps its own license, listed
below. License texts are in [`LICENSES/`](LICENSES/). `scripts/fetch_data.sh`
re-downloads every file from its original source.

| Path | Source | License |
|---|---|---|
| `vocab/n1.csv` … `vocab/n5.csv` | [open-anki-jlpt-decks](https://github.com/jamsinclair/open-anki-jlpt-decks) by Jamie Sinclair, based on Jonathan Waller's JLPT lists ([tanos.co.uk](http://www.tanos.co.uk/jlpt/)) | MIT ([`LICENSES/open-anki-jlpt-decks-MIT.txt`](LICENSES/open-anki-jlpt-decks-MIT.txt)); underlying lists CC BY |
| `kanji/kanji.json` | [kanji-data](https://github.com/davidluzgouveia/kanji-data) by David Gouveia, derived from KANJIDIC2 | MIT ([`LICENSES/kanji-data-MIT.txt`](LICENSES/kanji-data-MIT.txt)); KANJIDIC2 content CC BY-SA 4.0 ([`LICENSES/EDRDG-licence.txt`](LICENSES/EDRDG-licence.txt)) |
| `kanji/krad.json`, `kanji/krad_components.json` | [krad-unicode](https://github.com/hoffmannjp/krad-unicode), a Unicode/JSON conversion of the EDRDG [RADKFILE/KRADFILE](https://www.edrdg.org/krad/kradinf.html) | CC BY-SA ([`LICENSES/krad-unicode-CC-BY-SA-3.0.txt`](LICENSES/krad-unicode-CC-BY-SA-3.0.txt), [`LICENSES/EDRDG-licence.txt`](LICENSES/EDRDG-licence.txt)) |
| `kanji/topo.txt` | [TopoKanji](https://github.com/scriptin/topokanji) `lists/aozora.txt` | Multi-licensed by the author; used here under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| `kanjivg/kanji/*.svg` | [KanjiVG](https://kanjivg.tagaini.net) by Ulrich Apel | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) ([`LICENSES/KanjiVG-CC-BY-SA-3.0.txt`](LICENSES/KanjiVG-CC-BY-SA-3.0.txt)) |
| `unicode/EquivalentUnifiedIdeograph.txt`, `unicode/CJKRadicals.txt` | [Unicode Character Database](https://www.unicode.org/ucd/) 18.0.0, © Unicode, Inc. Used to give radical-variant components a meaning | [Unicode License v3](https://www.unicode.org/license.txt) ([`LICENSES/Unicode-License-v3.txt`](LICENSES/Unicode-License-v3.txt)) |

## EDRDG acknowledgement

`kanji/kanji.json` and the `kanji/krad*.json` files use data from the KANJIDIC2
and RADKFILE/KRADFILE dictionary files. These files are the property of the
[Electronic Dictionary Research and Development Group](https://www.edrdg.org/),
and are used in conformance with the Group's
[licence](https://www.edrdg.org/edrdg/licence.html).

## Changes from the originals

- `kanji/kanji.json`: the WaniKani-derived fields (`wk_level`, `wk_meanings`,
  `wk_readings_on`, `wk_readings_kun`, `wk_radicals`) were removed by
  `scripts/strip_wanikani.py`. WaniKani content is not covered by the dataset's
  license, and the app does not use it. All other fields are unchanged.
- All other files are unmodified copies of the upstream releases.
