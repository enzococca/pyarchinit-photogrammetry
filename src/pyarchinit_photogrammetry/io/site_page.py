"""The page that presents a published site: what the project is, who is responsible, what can be seen.

:func:`write_page` writes it beside the viewer of :mod:`.site`::

    index.html        the page in the first language of the site
    en.html           the same in the other one (it.html when the first is English)
    app/page.css      its layout, the same for every site
    page/             its images (hero.jpg, logo.png, card-plan.jpg, person-1.jpg, logo-1.png) and colours.css;
                      icon.png without a logo

Static HTML without any script, under a policy that allows only the images and the styles of the site itself. Its
content is ``document.meta[KEY]`` (:func:`normalise` gives its form); the images are copied into the project's files
folder (:func:`add_image`), so that a project that moves keeps them.

Only what was typed goes out: no text is proposed for a description, a role or a licence, and an empty section is not
drawn. Every text is escaped and cut of the paths of this computer as the title of the site is; a link is
``https://`` or ``mailto:``, or it is left out. The people are those typed for the page, whatever the build does with
the names of the records (:func:`names_public` lists them for the consent). Every image is decoded and written again
(:func:`.site_media.clean_image`: no EXIF, no position) both when it enters the project and when the page is written,
under a name that says nothing of the original. What had to be left out is in the notes :func:`write_page` returns: an
image or a link never stops a build.
"""
from __future__ import annotations

import hashlib
import html
import json
import logging
import os
import re
import shutil
import uuid
import warnings
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

log = logging.getLogger("pyarchinit_photogrammetry")

KEY = "site_page"  # ``document.meta[KEY]``: the content of the page; the name of the folder of its images as well
THEMES = ("light", "warm")
SECTIONS = ("plan", "3d", "sections", "looks")
TEXTS = ("title", "subtitle", "description", "licence", "citation", "contacts")  # in both languages
LANGUAGES = ("it", "en")
DEFAULT_THEME = "warm"
DEFAULT_ACCENT = "#9a4a1c"
CONTRAST = 4.5  # of the accent on the background (WCAG AA for a text)
FOLDER = "page"  # of the images and the colours, in the site
ICON = f"{FOLDER}/icon.png"  # of a page without a logo: a square of its accent colour (none, and browsers ask the host)
FORMATS = ("JPEG", "MPO", "PNG", "WEBP")  # what Pillow calls them (MPO: the JPEG of many phones)
SIDES = {"hero": 2048, "logo": 640, "card": 1100, "person": 340}  # long side of the images: twice what is drawn
POLICY = "default-src 'none'; img-src 'self'; style-src 'self'; base-uri 'none'; form-action 'none'"

# what tells the files written here from those of the user's with the same names (:func:`is_ours`)
MARK = "pyarchinit-photogrammetry first page"
_META = f'<meta name="generator" content="{MARK}">'
_CSS_MARK = f"/* {MARK} */"
_OUR_NAMES = re.compile(r"(?:hero|logo|icon|card-(?:plan|3d|sections|looks)|person-\d+|logo-\d+)"
                        r"\.(?:jpg|png)(?:\.part)?")
_PERSON = re.compile(r"person-\d+\.(?:jpg|png)")

_COLOURS = {"light": {"paper": "#ffffff", "line": "#dde4e8"}, "warm": {"paper": "#fbfaf7", "line": "#e4dfd6"}}
_WORDS = {
    "explore": {"it": "Esplora", "en": "Explore"},
    "surveys": {"it": "I rilievi", "en": "The surveys"},
    "surveys_link": {"it": "Rilievi", "en": "Surveys"},
    "people": {"it": "Responsabili", "en": "People"},
    "language": {"it": "Italiano", "en": "English"},
    "caption": {"it": "Nell'immagine: un'ipotesi ricostruttiva, non lo stato attuale.",
                "en": "In the image: a reconstruction hypothesis, not the present state."},
    "licence": {"it": "Licenza:", "en": "Licence:"},
    "citation": {"it": "Come citare:", "en": "How to cite:"},
    "contacts": {"it": "Contatti:", "en": "Contacts:"},
    "made": {"it": "Realizzato con pyarchinit-photogrammetry.", "en": "Made with pyarchinit-photogrammetry."},
}
_MONTHS = {
    "it": ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
           "novembre", "dicembre"),
    "en": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December"),
}
_BUTTONS = {"plan": {"it": "Apri la mappa", "en": "Open the map"}, "3d": {"it": "Apri il 3D", "en": "Open the 3D"},
            "sections": {"it": "Apri i prospetti", "en": "Open the elevations"}}
_CARDS = {  # what the viewer does in each view, true of every site that has it
    "plan": ({"it": "La mappa", "en": "The map"},
             {"it": "Il rilievo visto dall'alto, con i suoi livelli", "en": "The survey from above, with its layers"}),
    "3d": ({"it": "Modello 3D", "en": "3D model"},
           {"it": "Il rilievo in tre dimensioni, da girare e misurare",
            "en": "The survey in three dimensions, to turn and measure"}),
    "sections": ({"it": "Prospetti e sezioni", "en": "Elevations and sections"},
                 {"it": "Le superfici viste di fronte, con le quote", "en": "The surfaces seen from the front, "
                                                                            "with their heights"}),
    "looks": ({"it": "Ipotesi ricostruttive", "en": "Reconstructions"},
              {"it": "Le parti ricostruite, sopra il rilievo", "en": "The reconstructed parts, over the survey"}),
}


# ---------------------------------------------------------------------------------------------- what is written here
def _text(path: Path) -> str:
    """The text of ``path``, "" when it is no file or a link."""
    try:
        return path.read_text(encoding="utf-8", errors="replace") if path.is_file() and not path.is_symlink() else ""
    except OSError:
        return ""


def is_page(path: Path) -> bool:
    """Whether the file ``path`` is a page written here: it says so in its head."""
    return _META in _text(path).partition("<title>")[0]


def is_ours(path: Path) -> bool:
    """Whether ``path`` - ``map.html``, ``it.html``, ``en.html`` or the folder ``page`` of a site - was written by this
    program. Only its content says it: the viewer by what it loads and its 3D view, a page by its head, the folder by
    the first line of its colours (or when it is empty: a build stopped there)."""
    path = Path(path)
    if path.name == FOLDER:
        return path.is_dir() and not path.is_symlink() and (
            _text(path / "colours.css").startswith(_CSS_MARK) or not any(path.iterdir()))
    if path.name == "map.html":
        text = _text(path)
        return 'src="app/main.js"' in text and 'id="view3d"' in text
    return is_page(path)


def remove(path: Path) -> None:
    """``path`` (:func:`is_ours`) taken away, when it is ours; of the folder of the images only the files with the names
    written here, the colours last: those of the user's stay, and the folder with them."""
    if not is_ours(path):
        return
    if path.name != FOLDER:
        path.unlink(missing_ok=True)
        return
    from .site import _system_file

    ours = [f for f in path.iterdir() if _OUR_NAMES.fullmatch(f.name) and not f.is_dir()]
    for f in [*ours, path / "colours.css"]:
        f.unlink(missing_ok=True)
    left = list(path.iterdir())
    if all(_system_file(f.name) for f in left):
        shutil.rmtree(path)


# ---------------------------------------------------------------------------------------------- the content
def _string(value) -> str:
    """``value`` when it is a text, without the characters a page cannot hold; "" for anything else."""
    if not isinstance(value, str):
        return ""
    value = value.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8", "replace").decode("utf-8")
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", value)


def _languages(value) -> dict:
    value = value if isinstance(value, dict) else {}
    return {lang: _string(value.get(lang)) for lang in LANGUAGES}


def _survey(value: dict) -> dict:
    """The line of a survey in both languages and, only when there is one, its ``date`` as it was typed: an empty one is
    a date the user cleared, and no date is shown then."""
    when = value.get("date")
    if when is None:
        return _languages(value)
    return {**_languages(value), "date": _string(when if isinstance(when, str) else str(when)).strip()}


def _day(value: str) -> date | None:
    """The first day of ``value``: ``YYYY``, ``YYYY-MM`` or ``YYYY-MM-DD``; None when it is none of them."""
    if not re.fullmatch(r"\d{4}(-\d\d(-\d\d)?)?", value, re.ASCII):
        return None
    try:
        return date.fromisoformat((value + "-01-01")[:10])
    except ValueError:
        return None


def date_ok(value: str) -> bool:
    """Whether the page can show the date ``value`` of a survey: one :func:`_day` reads, or none."""
    return not value.strip() or _day(value.strip()) is not None


def shown_date(line: dict, date) -> str:
    """The date the page shows for a survey: the one typed in its ``line`` (:func:`normalise`), else ``date``, that of
    the chunk. None when the one typed is empty or cannot be read: the window says so, never another date instead."""
    if "date" not in line:
        return str(date or "")
    return line["date"] if _day(line["date"]) is not None else ""


def _file(value) -> str:
    """The name of an image of the project: a name alone, never a path."""
    name = _string(value)
    return name if re.fullmatch(r"[^/\\:\n\t]+", name) and name.strip(". ") else ""


def normalise(data: dict | None) -> dict:
    """The content of the page with every key present and nothing else: a value of the wrong type is dropped.
    ``turned_off``: the user turned the page off by hand, for the window that fills it in; never published."""
    data = data if isinstance(data, dict) else {}
    accent = _string(data.get("accent")).lower()
    people = [p for p in data.get("people") or [] if isinstance(p, dict)] \
        if isinstance(data.get("people"), (list, tuple)) else []
    logos = [x for x in data.get("logos") or [] if isinstance(x, dict)] \
        if isinstance(data.get("logos"), (list, tuple)) else []
    cards = data.get("cards") if isinstance(data.get("cards"), dict) else {}
    surveys = data.get("surveys") if isinstance(data.get("surveys"), dict) else {}
    return {
        "enabled": data.get("enabled") is True,
        "turned_off": data.get("turned_off") is True and data.get("enabled") is not True,
        **{key: _languages(data.get(key)) for key in TEXTS},
        "hero": _file(data.get("hero")), "hero_is_reconstruction": data.get("hero_is_reconstruction") is True,
        "logo": _file(data.get("logo")),
        "accent": accent if re.fullmatch(r"#[0-9a-f]{6}", accent) else DEFAULT_ACCENT,
        "theme": data.get("theme") if data.get("theme") in THEMES else DEFAULT_THEME,
        "people": [{"name": _string(p.get("name")), "role": _languages(p.get("role")),
                    "institution": _string(p.get("institution")), "photo": _file(p.get("photo")),
                    "link": _string(p.get("link")).strip()} for p in people],
        "logos": [{"image": _file(x.get("image")), "name": _string(x.get("name")),
                   "link": _string(x.get("link")).strip()} for x in logos],
        "cards": {s: _file(cards.get(s)) for s in SECTIONS if _file(cards.get(s))},
        "surveys": {str(k): _survey(v) for k, v in surveys.items() if isinstance(v, dict)},
    }


def _shown_people(page: dict) -> list[dict]:
    """The people the page shows: those with a name."""
    return [p for p in page["people"] if p["name"].strip()]


def names_public(page: dict | None) -> dict:
    """What the page makes public of people, for the consent: the names, how many photos, whether there are contacts
    (the field of that name, an e-mail address in any text typed, the ``mailto:`` link of a person or of a logo)."""
    page = normalise(page)
    people = _shown_people(page)
    logos = [x for x in page["logos"] if x["name"].strip() or x["image"]]
    texts = [v for key in TEXTS for v in page[key].values()] + [v for x in page["surveys"].values() for v in x.values()]
    texts += [v for p in people for v in (p["name"], p["institution"], *p["role"].values())]
    texts += [x["name"] for x in logos]
    links = [x["link"] for x in people + logos if _link(x["link"])]
    return {"people": [p["name"].strip() for p in people], "photos": sum(bool(p["photo"]) for p in people),
            "contacts": any(v.strip() for v in page["contacts"].values()) or any(map(_EMAIL.search, texts + links))
            or any(x.lower().startswith("mailto:") for x in links)}


# ---------------------------------------------------------------------------------------------- the images
def image_folder(document) -> Path:
    """Where the images of the page are kept, in the project's files folder (made by the first :func:`add_image`,
    never by asking where it is)."""
    return document.files_path / KEY


def _clean(src: Path, stem: Path, side: int) -> Path:
    """``src`` written again beside ``stem`` without its metadata; ValueError, naming the file, when it is not a
    readable JPEG, PNG or WebP."""
    from PIL import Image

    from .site_media import clean_image, looks_active

    if not src.is_file():
        raise ValueError(f"{src.name}: file not found")
    if src.suffix.lower() in (".svg", ".svgz") or looks_active(src):
        raise ValueError(f"{src.name}: an SVG can hold scripts and is never published; save it as PNG and use that")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(src) as im:
                kind = im.format
    except (Image.DecompressionBombWarning, Image.DecompressionBombError) as e:
        raise ValueError(f"{src.name}: the image is too large, the limit is {Image.MAX_IMAGE_PIXELS // 1_000_000} "
                         "megapixels; reduce it and choose it again") from e
    except Exception as e:  # noqa: BLE001 - whatever Pillow raises on a file it cannot open
        raise ValueError(f"{src.name}: image not readable ({type(e).__name__}); use a JPEG, PNG or WebP") from e
    if kind not in FORMATS:
        raise ValueError(f"{src.name}: {kind} images are not used here; use a JPEG, PNG or WebP")
    try:
        return clean_image(src, stem, side)
    except ValueError as e:
        raise ValueError(f"{src.name}: {e}") from e


def clean_copy(src, folder: Path) -> str:
    """Copy the image ``src`` into ``folder``, cleaned; return the name of the copy, one of its own each time.
    ValueError, with a text for the user, for an SVG or an unreadable file."""
    return _clean(Path(src), Path(folder) / f"image-{uuid.uuid4().hex[:12]}", SIDES["hero"]).name


_ADDED = re.compile(r"image-[0-9a-f]{12}\.(?:jpg|png)")  # the names :func:`clean_copy` gives


def image_names(page: dict) -> set[str]:
    """The images of the project the content ``page`` names."""
    page = normalise(page)
    return {n for n in (page["hero"], page["logo"], *page["cards"].values(), *(p["photo"] for p in page["people"]),
                        *(x["image"] for x in page["logos"])) if n}


def remove_unused(document, page: dict) -> None:
    """The images made by :func:`add_image` that ``page`` no longer names taken out of the project: no other file. One
    that cannot be deleted stays, said in the log."""
    folder, used = image_folder(document), image_names(page)
    for f in list(folder.iterdir()) if folder.is_dir() else ():
        if _ADDED.fullmatch(f.name) and f.name not in used and not f.is_dir():
            try:
                f.unlink(missing_ok=True)
            except OSError as exc:
                log.warning("image of the page not deleted: %s (%s)", f.name, exc)


def removed_chunks(document) -> list:
    """The chunks removed in this session that can still come back with Modifica > Annulla."""
    return [c for r in document.removals if getattr(r, "kind", "") == "chunks" and r.state == "removed"
            for c in r.chunks]


def prune(document) -> None:
    """On open, the surveys of chunks no longer in the project dropped from the page: a chunk made later can have the
    key of one of them."""
    page, keys = document.meta.get(KEY), {str(c.key) for c in document.chunks}
    surveys = page.get("surveys") if isinstance(page, dict) else None
    if isinstance(surveys, dict) and set(surveys) - keys:
        document.meta[KEY] = {**page, "surveys": {k: v for k, v in surveys.items() if k in keys}}


def add_image(document, src) -> str:
    """Copy the image ``src`` into the project for the page, cleaned; return the name of the copy, one of its own
    each time. ValueError, with a text for the user, for an SVG, an unreadable file, a project never saved."""
    if document.path is None:
        raise ValueError("save the project first: the images of the page are kept beside it")
    return clean_copy(src, image_folder(document))


# ---------------------------------------------------------------------------------------------- the colours
def _luminance(colour: str) -> float:
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a: str, b: str) -> float:
    low, high = sorted((_luminance(a), _luminance(b)))
    return (high + 0.05) / (low + 0.05)


def accent_on(background: str, accent: str) -> tuple[str, str]:
    """``accent`` darkened until its contrast on ``background`` (a light one) is :data:`CONTRAST`, and the colour of
    the text on it: black or white, the one that reads better."""
    accent = accent.lower()
    parts = [int(accent[i:i + 2], 16) for i in (1, 3, 5)]
    colour = accent
    for step in range(99, -1, -1):
        if _contrast(colour, background) >= CONTRAST:
            break
        colour = "#" + "".join(f"{round(c * step / 100):02x}" for c in parts)
    return colour, max(("#ffffff", "#000000"), key=lambda text: _contrast(colour, text))


def shown_colours(theme: str, accent: str) -> tuple[str, str, str]:
    """The background of ``theme``, ``accent`` as it is shown on it and the colour of the text of a button
    (:func:`accent_on`)."""
    paper = _COLOURS[theme]["paper"]
    return (paper, *accent_on(paper, accent))


def _colours(page: dict) -> str:
    theme = _COLOURS[page["theme"]]
    _paper, accent, on_accent = shown_colours(page["theme"], page["accent"])
    return (f"{_CSS_MARK}\n:root {{\n  --accent: {accent}; --on-accent: {on_accent}; --paper: {theme['paper']}; "
            f"--line: {theme['line']};\n}}\n")


# ---------------------------------------------------------------------------------------------- texts and links
def _link(value: str) -> str | None:
    """``value`` when it is a link the page may carry (``https://`` with a host and no password, ``mailto:`` with an
    address), else None."""
    if re.search(r"[\s<>\"\\\x00-\x1f]", value):
        return None
    if re.fullmatch(r"(?i:mailto):[^@?]+@[^@?]+(\?.*)?", value):
        return value
    try:
        parts = urlsplit(value)
        return value if parts.scheme == "https" and parts.hostname and "@" not in parts.netloc else None
    except ValueError:
        return None


def link_ok(value: str) -> bool:
    """Whether the page can carry the link ``value`` of a person or of a logo: one :func:`_link` takes, or none."""
    return not value.strip() or _link(value.strip()) is not None


def _anchor(link: str, inner: str, cls: str = "") -> str:
    rel = ' rel="noopener noreferrer"' if link.lower().startswith("https:") else ""
    return f'<a{cls and f" class={chr(34)}{cls}{chr(34)}"} href="{html.escape(link)}"{rel}>{inner}</a>'


# an address starts a word and its parts have a length: a long unbroken word is read once, not once a letter
_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,8}")
_LINKS = re.compile(r"https://[^\s<>\"]+|" + _EMAIL.pattern)


def _trimmed(found: str) -> str:
    """The address ``found`` in a text without the punctuation and the apostrophe that follow it; a closing bracket
    stays when the address opens it."""
    end, more = len(found), found.count(")") - found.count("(")
    while end and (found[end - 1] in ".,;:!?'\u2019" or (found[end - 1] == ")" and more > 0)):
        more -= found[end - 1] == ")"
        end -= 1
    return found[:end]


def _linked(text: str) -> str:
    """``text`` escaped, its https addresses and its e-mail addresses made links, its lines kept."""
    out, last = [], 0
    for m in _LINKS.finditer(text):
        found = _trimmed(m.group())
        link = _link(found if found.startswith("https://") else f"mailto:{found}")
        if link is None:
            continue
        out += [html.escape(text[last:m.start()]), _anchor(link, html.escape(found))]
        last = m.start() + len(found)
    return "".join(out + [html.escape(text[last:])]).replace("\n", "<br>")


def _paragraphs(text: str) -> str:
    return "".join(f"<p>{html.escape(p.strip()).replace(chr(10), '<br>')}</p>"
                   for p in re.split(r"\n\s*\n", text) if p.strip())


def _roots(images: Path) -> list[str]:
    """The folders of this computer the page may not name: those of the site and, from ``images``, the project's."""
    from .site import _private_roots

    roots = _private_roots(None)
    if images.parent.name.endswith(".files"):
        roots += [str(images.parent.parent), str(images.parent.resolve().parent)]
    return [r for r in roots if len(r) > 1]  # a project in / makes no folder private, as in ``_private_roots``


def _without_paths(page: dict, roots: list[str]) -> dict:
    """``page`` with its texts cut of the paths of this computer as the title of the site is, a line at a time (a
    path in a long description does not take the rest with it)."""
    from .site import _scrub

    def cut(value):
        if isinstance(value, dict):
            return {k: cut(v) for k, v in value.items()}
        return "\n".join(_scrub(line, roots) for line in value.split("\n"))

    return {**page, **{key: cut(page[key]) for key in TEXTS},
            "people": [{**p, **{k: cut(p[k]) for k in ("name", "role", "institution")}} for p in page["people"]],
            "logos": [{**x, "name": cut(x["name"])} for x in page["logos"]],
            "surveys": {k: cut(v) for k, v in page["surveys"].items()}}


def _initials(name: str) -> str:
    """The initials of the first and the last word of ``name``."""
    words = [w for w in re.split(r"[\s.,]+", name) if w[:1].isalnum()]
    return "".join(w[0] for w in ([words[0], words[-1]] if len(words) > 1 else words)).upper()


# ---------------------------------------------------------------------------------------------- what the site has
def _views(manifest: dict) -> list[str]:
    """The :data:`SECTIONS` the site of ``manifest`` has something for."""
    found = set()
    for chunk in manifest.get("chunks") or []:
        if chunk.get("sections"):
            found.add("sections")
        for layer in chunk.get("layers") or []:
            kind, name = layer.get("type"), layer.get("id")
            if kind == "looks" or name == "looks":
                found |= {"looks", "3d"}
            elif kind in ("tiles", "points", "volumes"):
                found.add("3d")
            elif name != "sections":  # the traces of the sections alone make no map
                found.add("plan")
    return [s for s in SECTIONS if s in found]


def _surveys(page: dict, manifest: dict, notes: list[str], roots: list[str]) -> list[dict]:
    """The chunks of the site by date (those without one last; the date in ``page["surveys"]`` wins over that of
    the manifest: :func:`shown_date`; one that cannot be read is noted), each with its line there: that
    of its ``key`` when the manifest gives one, else of its label. Never of its ``id``, which is only its position in the
    site: the line of another survey would be shown."""
    from .site import _scrub

    chunks = list(manifest.get("chunks") or [])
    keys = [str(c["key"] if "key" in c else c.get("label", "")) for c in chunks]
    for key, line in page["surveys"].items():
        if key not in keys and any(line[lang].strip() for lang in LANGUAGES):  # a date alone is no loss
            notes.append(f"page: the text of the survey {_scrub(key, roots)!r} is left out, "
                         "the site has no such survey")
    for key in dict.fromkeys(keys):
        line = page["surveys"].get(key) or {}
        if line.get("date") and _day(line["date"]) is None:
            notes.append(f"page: the date of the survey {_scrub(key, roots)!r} is left out, "
                         "write it as YYYY, YYYY-MM or YYYY-MM-DD")
    lines = [page["surveys"].get(key) or {} for key in keys]
    out = [{"date": shown_date(line, c.get("date")), "label": str(c.get("label") or ""),
            "line": line} for c, line in zip(chunks, lines)]
    return sorted(out, key=lambda s: (not s["date"], s["date"]))


# ---------------------------------------------------------------------------------------------- the default pictures
def _reduced(raster: Path, out: Path, paper: str) -> Path:
    """The orthophoto ``raster`` of a site as a picture of a card, its empty parts in the colour ``paper``; the empty
    edges and the stray patches left out (:func:`.site._bulk`), or a small survey in a large raster would be a spot."""
    import numpy as np
    import rasterio
    from PIL import Image
    from rasterio.enums import Resampling
    from rasterio.windows import Window

    from .site import _bulk

    with rasterio.open(raster) as src:
        shrink = max(1.0, max(src.width, src.height) / 1024)
        small = max(1, round(src.height / shrink)), max(1, round(src.width / shrink))
        r0, r1, c0, c1 = _bulk(src.dataset_mask(out_shape=small) > 0) or (0, small[0], 0, small[1])
        dy, dx = src.height / small[0], src.width / small[1]
        window = Window(c0 * dx, r0 * dy, (c1 - c0) * dx, (r1 - r0) * dy)
        scale = min(1.0, SIDES["card"] / max(window.width, window.height))
        shape = max(1, round(window.height * scale)), max(1, round(window.width * scale))
        rgb = src.read([1, 2, 3], window=window, out_shape=(3, *shape), resampling=Resampling.average)
        alpha = src.read(4, window=window, out_shape=shape, resampling=Resampling.average) if src.count >= 4 \
            else src.dataset_mask(window=window, out_shape=shape)
    picture = Image.new("RGB", shape[::-1], paper)
    picture.paste(Image.fromarray(np.moveaxis(rgb, 0, -1)), mask=Image.fromarray(alpha))
    picture.save(out)
    return out


def default_pictures(site: Path, page: dict, manifest: dict, where: Path) -> dict[str, Path]:
    """``{section: picture}`` made in the folder ``where`` for the cards ``page`` has no picture for, from what is in
    the site ``site`` already: the orthophoto, else the shaded relief, for the map; the first elevation or section with
    an image for the sections; a view of the model, else of the cloud, else of the volumes for the 3D, and of the model
    with the looks for the reconstructions (:func:`.site_view.draw`); of the latest survey: by the date the page shows
    (:func:`shown_date`), else by that of the chunk, which is then for this alone. One made before in ``where`` from the
    same files is taken as it is. The chunks of ``manifest`` carry their ``key`` and their ``date``, as in
    :func:`write_page`.
    None for what the site does not have yet or cannot be drawn; no view in 3D while a model or a cloud is still to come
    (a layer without ``url``: they are written last, and the pictures made again)."""
    from . import site_view

    page, out = normalise(page), {}
    found: dict[str, str] = {}
    scenes: dict[str, list[dict]] = {}

    def when(chunk: dict) -> str:
        return shown_date(page["surveys"].get(str(chunk.get("key", "")), {}), chunk.get("date")) or \
            str(chunk.get("date") or "")

    for chunk in sorted(manifest.get("chunks") or [], key=when, reverse=True):
        layers = {x.get("id"): x for x in chunk.get("layers") or [] if x.get("url")}
        rasters = [("plan", layers[k]["url"]) for k in ("ortho", "hillshade") if k in layers]
        rasters += [("sections", (x.get("ortho") or {}).get("url")) for x in chunk.get("sections") or []]
        for section, url in rasters:
            if url:
                found.setdefault(section, url)
        solid = next((layers[k] for k in ("model", "cloud", "volumes") if k in layers), None)
        if solid is not None:
            scenes.setdefault("3d", [solid])
        if "looks" in layers:
            scenes.setdefault("looks", [layers[k] for k in ("model", "looks") if k in layers])
    if any(x.get("id") in ("model", "cloud") and not x.get("url")
           for chunk in manifest.get("chunks") or [] for x in chunk.get("layers") or []):
        scenes = {}
    paper = _COLOURS[page["theme"]]["paper"]

    def made(section: str, layers: list[dict], draw) -> Path | None:
        """The picture that ``draw(path)`` makes, or the one already there: its name says from what it was made."""
        files = [site / "site.json", *(site / x["url"] for x in layers)]
        stamps = [(p.stat().st_mtime_ns, p.stat().st_size) if p.is_file() else None for p in files]
        source = json.dumps([str(site), paper, [[x["url"], x.get("origin")] for x in layers], stamps])
        path = where / f"{section}-{hashlib.sha256(source.encode()).hexdigest()[:16]}.png"
        if not path.exists():
            new = draw(where / f"{section}-new.png")  # one left half written is never taken
            if new is None:
                return None
            os.replace(new, path)
        return path

    for section, url in found.items():
        if not page["cards"].get(section):
            out[section] = made(section, [{"url": url}], lambda to, url=url: _reduced(site / url, to, paper))
    for section, layers in scenes.items():
        if page["cards"].get(section):
            continue
        try:
            picture = made(section, layers, lambda to, layers=layers: site_view.draw(site, layers, to, paper))
        except Exception as exc:  # noqa: BLE001 - a card without its picture never takes the site down
            log.warning("no picture for the card %s: %s", section, exc)
            continue
        if picture is not None:
            out[section] = picture
    return out


# ---------------------------------------------------------------------------------------------- the page
class _Images:
    """The images of the page, written into its folder; those that cannot be are noted."""

    def __init__(self, source: Path, folder: Path, notes: list[str]):
        self.source, self.folder, self.notes = source, folder, notes

    def put(self, name: str, stem: str, kind: str, what: str) -> str:
        """The image ``name`` of the project written as ``stem``: its address in the site, "" without it."""
        if not name:
            return ""
        try:
            src = self.source / name
            # only what is in the folder of the project: what a link there leads to was never chosen for the page
            if src.is_symlink() or src.resolve().parent != self.source.resolve():
                raise ValueError(f"{name}: a link to another file is not published")
            return f"{FOLDER}/{_clean(src, self.folder / stem, SIDES[kind]).name}"
        except (ValueError, OSError) as e:
            why = e if isinstance(e, ValueError) else f"{name}: {type(e).__name__}"
            self.notes.append(f"page: {what} left out - {why}")
            return ""


def published(site: Path) -> dict:
    """What the files of a page in the folder ``site`` make public, read from the files themselves: ``files`` (their
    names there), ``people`` (names), ``photos`` (how many of people), ``contacts`` (the field, or an e-mail address in
    any text or link), ``dates`` (how many surveys have one) and ``digest`` (of every file; "" without any)."""
    def bare(text: str) -> str:
        return html.unescape(re.sub(r"<[^>]*>", "", text))  # a text typed is escaped: the tags are ours

    pages = [n for n in ("index.html", *(f"{x}.html" for x in LANGUAGES)) if is_page(site / n)]
    folder = site / FOLDER
    images = sorted(f.name for f in folder.iterdir() if f.is_file() and not f.is_symlink()) if is_ours(folder) else []
    people, contacts, dates, digest = [], False, 0, hashlib.sha256()
    for name in pages:
        text = _text(site / name)
        people += [bare(n) for n in re.findall(r'<li class="person">.*?<b>(.*?)</b>', text, re.DOTALL)]
        contacts = contacts or '<p class="contacts">' in text or 'href="mailto:' in text.lower() or \
            bool(_EMAIL.search(bare(text)))
        surveys = text.partition('<dl class="surveys">')[2].partition("</dl>")[0]
        dates = max(dates, surveys.count("<dt><time "))  # the same surveys in every language
    for name in [*pages, *(f"{FOLDER}/{n}" for n in images)]:
        digest.update(name.encode("utf-8") + b"\0" + hashlib.sha256((site / name).read_bytes()).digest())
    files = pages + [n for n in ("map.html", FOLDER) if is_ours(site / n)]
    return {"files": files, "people": list(dict.fromkeys(people)), "contacts": contacts, "dates": dates,
            "photos": sum(bool(_PERSON.fullmatch(n)) for n in images),
            "digest": digest.hexdigest() if pages or images else ""}


class _Writer:
    """The page in one language: :meth:`html`."""

    def __init__(self, page: dict, manifest: dict, lang: str, languages: list[str]):
        self.page, self.manifest, self.lang, self.languages = page, manifest, lang, languages

    def word(self, key: str) -> str:
        return html.escape(_WORDS[key][self.lang], quote=False)

    def text(self, value: dict | None) -> tuple[str, str]:
        """``value`` in the language of the page, else in the other one with the attribute that says so."""
        value = value or {}
        for lang in (self.lang, *LANGUAGES):
            if (value.get(lang) or "").strip():
                return value[lang].strip(), "" if lang == self.lang else f' lang="{lang}"'
        return "", ""

    def date(self, value: str) -> str:
        """The date ``value`` (:func:`_day`) as it is written in the language; any other text as it is."""
        day = _day(value)
        if day is None:
            return html.escape(value)
        words = [str(day.day), _MONTHS[self.lang][day.month - 1], value[:4]]  # as many as were given
        return f'<time datetime="{value}">{" ".join(words[-1 - value.count("-"):])}</time>'

    def view(self, section: str) -> str:
        view = "3d" if section == "looks" else section
        return f"map.html?view={view}&amp;lang={self.lang}"

    def title(self) -> tuple[str, str]:
        text, lang = self.text(self.page["title"])
        return (" ".join(text.split()), lang) if text else (str(self.manifest.get("title") or ""), "")

    def header(self, sections: list[tuple[str, str]]) -> str:
        logo = f'<img class="logo" src="{self.page["logo"]}" alt="{html.escape(self.title()[0])}">' \
            if self.page["logo"] else ""
        links = [f'<a class="jump" href="#{name}">{word}</a>' for name, word in sections]
        for n, lang in enumerate(self.languages):
            if lang != self.lang:
                links.append(f'<a href="{_page_name(n, lang)}" lang="{lang}" hreflang="{lang}">'
                             f'{_WORDS["language"][lang]}</a>')
        nav = f"<nav>{''.join(links)}</nav>" if links else ""
        return f'<header class="wide top">{logo}{nav}</header>\n' if logo or nav else ""

    def intro(self, views: list[str]) -> str:
        page, out = self.page, []
        if page["hero"]:
            out.append(f'<img class="hero" src="{page["hero"]}" alt="{html.escape(self.title()[0])}">\n')
        out.append('<div class="wide intro">\n')
        if page["hero"] and page["hero_is_reconstruction"]:
            out.append(f'<p class="caption">{self.word("caption")}</p>\n')
        title, lang = self.title()
        out.append(f'<div class="name"><h1{lang}>{html.escape(title)}</h1>')
        subtitle, lang = self.text(page["subtitle"])
        if subtitle:
            out.append(f'<p class="subtitle"{lang}>{html.escape(subtitle)}</p>')
        buttons = [v for v in ("plan", "3d") if v in views] or [v for v in views if v in _BUTTONS]
        links = [f'<a class="button" href="{self.view(v)}">{_BUTTONS[v][self.lang]}</a>' for v in buttons] or \
            [f'<a class="button" href="map.html?lang={self.lang}">{_BUTTONS["plan"][self.lang]}</a>']
        out.append(f'<p class="buttons">{"".join(links)}</p></div>\n')
        text, lang = self.text(page["description"])
        if text:
            out.append(f'<div class="text"{lang}>{_paragraphs(text)}</div>\n')
        return "".join(out) + "</div>\n"

    def explore(self, views: list[str]) -> str:
        cards, pictures = [], self.page["cards"]
        # beside cards with a picture, a plain block where there is none: the titles stay in line
        blank = '<i class="blank" aria-hidden="true"></i>' if any(pictures.get(v) for v in views) else ""
        for v in views:
            picture = f'<img src="{pictures[v]}" alt="" loading="lazy">' if pictures.get(v) else blank
            name, what = (html.escape(words[self.lang], quote=False) for words in _CARDS[v])
            cards.append(f'<a class="card" href="{self.view(v)}">{picture}<b>{name}</b> <span>{what}</span></a>\n')
        return f'<div class="cards{" four" if len(cards) == 4 else ""}">\n{"".join(cards)}</div>' if cards else ""

    def surveys(self, surveys: list[dict]) -> str:
        """The surveys; nothing when they are only names, without a date or a line typed for any of them."""
        if not any(s["date"] or self.text(s["line"])[0] for s in surveys):
            return ""
        out = []
        for s in surveys:
            label = html.escape(s["label"])
            line, lang = self.text(s["line"])
            rows = [f"<dt>{self.date(s['date'])}</dt>", f"<dd>{label}</dd>" if label else ""] if s["date"] \
                else [f"<dt>{label}</dt>" if label else ""]
            rows.append(f"<dd{lang}>{html.escape(line)}</dd>" if line else "")
            if any(rows):
                out.append(f"<div>{' '.join(r for r in rows if r)}</div>\n")
        return f'<dl class="surveys">\n{"".join(out)}</dl>' if out else ""

    def people(self) -> str:
        out = []
        for p in _shown_people(self.page):
            name = html.escape(p["name"].strip())
            face = f'<img class="face" src="{p["photo"]}" alt="" loading="lazy">' if p["photo"] else \
                f'<span class="face initials" aria-hidden="true">{html.escape(_initials(p["name"]))}</span>'
            role, lang = self.text(p["role"])
            rows = [face, f'<b>{_anchor(p["link"], name) if p["link"] else name}</b>',
                    f"<span{lang}>{html.escape(role)}</span>" if role else "",
                    f'<span>{html.escape(p["institution"].strip())}</span>' if p["institution"].strip() else ""]
            out.append(f"<li class=\"person\">{' '.join(r for r in rows if r)}</li>\n")
        return f'<ul class="people">\n{"".join(out)}</ul>' if out else ""

    def footer(self) -> str:
        logos = []
        for x in self.page["logos"]:
            name = html.escape(x["name"].strip())
            inner = f'<img src="{x["image"]}" alt="{name}">' if x["image"] else name
            if inner:
                logos.append(f"<li>{_anchor(x['link'], inner) if x['link'] else inner}</li>")
        out = [f'<ul class="logos">{"".join(logos)}</ul>'] if logos else []
        licence, lang = self.text(self.page["licence"])
        given = self.manifest.get("licence")
        if licence:
            out.append(f"<p{lang}>{_linked(licence)}</p>")
        elif isinstance(given, dict) and given.get("spdx"):
            name, link = html.escape(str(given["spdx"])), _link(str(given.get("url") or ""))
            out.append(f"<p>{self.word('licence')} {_anchor(link, name) if link else name}</p>")
        for key in ("citation", "contacts"):
            text, lang = self.text(self.page[key])
            if text:
                mark = ' class="contacts"' if key == "contacts" else ""  # what :func:`published` looks for
                out.append(f"<p{mark}>{self.word(key)} <span{lang}>{_linked(text)}</span></p>")
        out.append(f"<p>{self.word('made')}</p>")
        return f'<footer><div class="wide">\n{chr(10).join(out)}\n</div></footer>\n'

    def html(self, views: list[str], surveys: list[dict]) -> str:
        parts = [(key, key if key != "surveys" else "surveys_link", body) for key, body in
                 (("explore", self.explore(views)), ("surveys", self.surveys(surveys)), ("people", self.people()))
                 if body]
        sections = "".join(f'<section id="{key}"><div class="wide"><h2>{self.word(key)}</h2>\n{body}\n'
                           "</div></section>\n" for key, _link_word, body in parts)
        return f"""<!doctype html>
<html lang="{self.lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{POLICY}">
<meta name="referrer" content="no-referrer">
{_META}
<title>{html.escape(self.title()[0])}</title>
<link rel="icon" href="{self.page["logo"] or ICON}">
<link rel="stylesheet" href="{FOLDER}/colours.css">
<link rel="stylesheet" href="app/page.css">
</head>
<body>
{self.header([(key, self.word(word)) for key, word, _body in parts])}<main>
{self.intro(views)}{sections}</main>
{self.footer()}</body>
</html>
"""


def _page_name(position: int, lang: str) -> str:
    return "index.html" if position == 0 else f"{lang}.html"


def write_page(folder: Path, page: dict, manifest: dict, images: Path, roots=(),
               pictures: dict[str, Path] | None = None) -> list[str]:
    """Write the page of ``page`` into the site ``folder``; return the notes of what was left out.

    ``manifest``: what ``site.json`` holds (the languages, the first one being ``index.html``; the chunks, for what
    can be explored and for the dates; the title and the licence when the page has none). ``images``: the folder of
    the images ``page`` names (:func:`image_folder`); ``pictures``: ``{section: path}`` those of the cards without one
    of their own (:func:`default_pictures`); ``roots``: more folders of this computer no text may name. The viewer is
    expected at ``map.html``. The files of a page written there before are taken away first, not those of
    the user's (:func:`is_ours`)."""
    from .site import _PATH, VIEWER, _decoded, _names_root

    folder, images, notes = Path(folder), Path(images), []
    roots = _roots(images) + list(roots)
    page = _without_paths(normalise(page), roots)
    target = folder / FOLDER
    for name in (FOLDER, *(f"{lang}.html" for lang in LANGUAGES)):
        remove(folder / name)
    target.mkdir(parents=True, exist_ok=True)
    (folder / "app").mkdir(exist_ok=True)
    shutil.copyfile(VIEWER / "app" / "page.css", folder / "app" / "page.css")
    (target / "colours.css").write_text(_colours(page), encoding="utf-8")

    views, surveys = _views(manifest), _surveys(page, manifest, notes, roots)
    defaults, chosen = pictures or {}, page["cards"]
    pictures = _Images(images, target, notes)
    page["hero"] = pictures.put(page["hero"], "hero", "hero", "the large image")
    page["logo"] = pictures.put(page["logo"], "logo", "logo", "the logo")
    if not page["logo"]:
        from PIL import Image

        Image.new("RGB", (32, 32), accent_on(_COLOURS[page["theme"]]["paper"], page["accent"])[0]).save(folder / ICON)
    page["cards"] = {}
    for s in views:
        name, source = chosen.get(s, ""), pictures
        if not name and s in defaults:
            name, source = defaults[s].name, _Images(defaults[s].parent, target, notes)
        page["cards"][s] = source.put(name, f"card-{s}", "card", f"the picture of {s!r}")
    shown = _shown_people(page)
    for kind, items, key in (("person", page["people"], "photo"), ("logo", page["logos"], "image")):
        for n, item in enumerate(items, 1):  # the position in the list of the user, for the notes
            if kind == "person" and not any(item is p for p in shown):
                continue
            item[key] = pictures.put(item[key], f"{kind}-{n}", kind, f"the image of {kind} {n}")
            private = any(_names_root(text, roots) or _PATH.search(text)  # of this computer, or of any: as in the texts
                          for text in (item["link"], _decoded(item["link"])))
            if item["link"] and (private or _link(item["link"]) is None):
                notes.append(f"page: the link of {kind} {n} left out, only https:// and mailto: links without a private "
                             "folder, of any computer, are published")
                item["link"] = ""
    languages = [x for x in manifest.get("languages") or LANGUAGES if x in LANGUAGES] or list(LANGUAGES)
    for n, lang in enumerate(languages):
        text = _Writer(page, manifest, lang, languages).html(views, surveys)
        (folder / _page_name(n, lang)).write_text(text, encoding="utf-8")
    return notes
