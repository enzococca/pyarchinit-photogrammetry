"""The page of a site: its words in both languages, and the looks a viewer chooses for the layers (opacity, colour,
width, size, fill) kept in the browser only where storage answers. The page itself is driven in a browser by hand
(there is no JavaScript runner here): these read its files."""
from __future__ import annotations

import re

from pyarchinit_photogrammetry.io import site

APP = site.VIEWER / "app"


def _words() -> dict[str, set[str]]:
    """The keys of ``WORDS`` in i18n.js, by language (the texts taken out first: a colon inside one is no key)."""
    source = (APP / "i18n.js").read_text(encoding="utf-8")
    block = source[source.index("export const WORDS"):source.index("};", source.index("export const WORDS"))]
    block = re.sub(r"'(?:[^'\\]|\\.)*'", "''", block)
    parts = re.split(r"^\s{2}(it|en): \{", block, flags=re.M)
    return {parts[i]: set(re.findall(r"(\w+)\s*:", parts[i + 1])) for i in range(1, len(parts), 2)}


def test_every_word_of_the_page_is_in_both_languages():
    words = _words()
    assert set(words) == {"it", "en"}
    assert words["it"] == words["en"], words["it"] ^ words["en"]
    used = set()
    for name in ("main.js", "records.js", "extras.js"):
        used |= set(re.findall(r"\bword\('(\w+)'\)", (APP / name).read_text(encoding="utf-8")))
    assert used - words["it"] == set()
    looks = {"layerStyle", "opacity", "colour", "lineWidth", "pointSize", "fill", "fillOpacity", "reset"}
    assert looks <= used and looks <= words["it"]


def test_the_storage_of_the_browser_is_always_read_in_a_try():
    """A private window or blocked storage throws on ``localStorage``: the page must work without it."""
    lines = (APP / "main.js").read_text(encoding="utf-8").splitlines()
    uses = [i for i, line in enumerate(lines) if "localStorage" in line]
    assert len(uses) >= 4  # the language and the looks, each read and written
    for i in uses:
        assert any(line.strip().startswith("try {") for line in lines[max(0, i - 3):i]), lines[i]


def test_the_styles_of_the_drawings_stay_cached_with_the_looks():
    """13000 stones and contours on a plan: a style is made once for each key, and the key carries the looks; a
    change of the looks of a layer empties its cache once (its version), never a style per feature per render."""
    main = (APP / "main.js").read_text(encoding="utf-8")
    body = main[main.index("function vectorStyle(def)"):main.index("async function vectorLayer")]
    assert "const key = `${colour}|${kind}|${label}|${alpha}|${width}|${radius}|${fill}`" in body
    assert "if (!cache.has(key))" in body and "state.lookVersion.get(def.url)" in body
    assert body.count("new ol.style.Style(") == 1
