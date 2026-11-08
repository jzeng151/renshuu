#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
V="$ROOT/data/sources/vocab"; K="$ROOT/data/sources/kanji"
mkdir -p "$V" "$K"

for n in 1 2 3 4 5; do
  curl -fsSL "https://raw.githubusercontent.com/jamsinclair/open-anki-jlpt-decks/main/src/n$n.csv" -o "$V/n$n.csv"
done
curl -fsSL "https://raw.githubusercontent.com/davidluzgouveia/kanji-data/master/kanji.json" -o "$K/kanji.json"
uv run --directory "$ROOT/backend" --frozen python "$ROOT/scripts/strip_wanikani.py" "$K/kanji.json"
curl -fsSL "https://raw.githubusercontent.com/hoffmannjp/krad-unicode/master/krad.json" -o "$K/krad.json"
curl -fsSL "https://raw.githubusercontent.com/hoffmannjp/krad-unicode/master/krad_components.json" -o "$K/krad_components.json"
curl -fsSL "https://raw.githubusercontent.com/scriptin/topokanji/master/lists/aozora.txt" -o "$K/topo.txt" \
  || curl -fsSL "https://raw.githubusercontent.com/scriptin/topokanji/main/lists/aozora.txt" -o "$K/topo.txt"
U="$ROOT/data/sources/unicode"; mkdir -p "$U"
UCD_VERSION="${UCD_VERSION:-18.0.0}"
for f in EquivalentUnifiedIdeograph.txt CJKRadicals.txt; do
  curl -fsSL "https://www.unicode.org/Public/$UCD_VERSION/ucd/$f" -o "$U/$f"
done
KVG="$ROOT/data/sources/kanjivg"
if [ ! -d "$KVG/kanji" ]; then
  echo "== KanjiVG =="
  KVG_VERSION="${KVG_VERSION:-20250816}"
  KVG_SHA256="${KVG_SHA256:-69a2944ec1183086fdee5ba9c1f48bc306b867480a95b2f337f3203bf50689a3}"
  KVG_ZIP="$ROOT/data/sources/kanjivg.zip"
  [ -n "$KVG_SHA256" ] || { echo "KVG_SHA256 is required" >&2; exit 1; }
  curl -fsSL "https://github.com/KanjiVG/kanjivg/releases/download/r${KVG_VERSION}/kanjivg-${KVG_VERSION}-main.zip" -o "$KVG_ZIP"
  echo "$KVG_SHA256  $KVG_ZIP" | sha256sum -c -
  mkdir -p "$KVG"
  unzip -q "$KVG_ZIP" -d "$KVG"
  rm "$KVG_ZIP"
fi

echo "done: $(ls "$V" | wc -l) vocab files, $(ls "$K" | wc -l) kanji files"
