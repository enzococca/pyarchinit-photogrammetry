"""Every menu path the guide and the program quote is a path of the menus.

A path is the title of a menu of the menu bar, in Italian or in English, followed by ``>`` and by what is under it:
``*Strumenti > DEM e terreno > Curve di livello...*``, ``Tools > DEM and terrain > Contour lines``. It is looked up in the
menu bar of its own language, that of the title it starts with: English pages quote some paths in Italian, and *File*,
*QGIS* and *PyArchInit* are the same in both. It may go to a new line.

* A step may be shortened after a whole word (*Ricollega foto* for *Ricollega foto (altra cartella)...*). In a path
  between marks (``*...*`` or backticks) nothing but a punctuation mark or a parenthesis may follow the name of the
  entry; without marks the sentence may go on after it.
* What follows a command is in its window (*Strumenti > Plugin... > Nuovo plugin...*): not checked.
* The menu *Plugin* and *File > Esporta > Dai plugin* are filled by the plugins, which live in another repository: what is
  under them is not checked. Their panes in *Vista > Pannelli* are in ``PLUGIN_PANES``.
* The paths of other programs (Metashape's *File > Append*) are listed in ``OTHER_PROGRAMS``, matched by whole steps: a new one is added there, so
  that a path of ours that is wrong cannot pass for somebody else's.
* The submenus that went away (``GONE``) are refused also without the menu in front (*Pulizia e confidenza > Pulisci il
  modello*).

Read: the pages of ``docs/`` (not the plans of the development nor the notes of the past releases, which describe the
menus of their version), the two README, the texts, the docstrings and the comments of the package, the assistant's
cases and the English catalog of the interface."""
from __future__ import annotations

import ast
import io
import json
import os
import re
import tokenize
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PPG_RENDERER", "software")

REPO = Path(__file__).resolve().parents[1]
PACKAGE = REPO / "src" / "pyarchinit_photogrammetry"
SKIPPED_FOLDERS = ("superpowers", "releases")

OTHER_PROGRAMS = (
    "File > Append", "File > Append di Metashape", "File > Import > Import Cameras", "Workflow > Add Photos", "Workflow > Align Chunks",
    "Tools > Camera Calibration", "Tools > Run Script",  # Metashape
    "View > Cameras > Set Active Object as Camera", "Vista > Camere > Imposta oggetto attivo come camera",
    "Edit > Preferences > Extensions", "Modifica > Preferenze > Estensioni",  # Blender
    "File > Save As",  # LibreOffice Calc, Excel
)
PLUGIN_PANES = ("terrio",)
GONE = ("Pulizia e confidenza", "Cleaning and confidence", "Diagnostica dell'allineamento",
        "Diagnostics of the alignment", "Disegno su ortofoto", "Drawing on the orthophoto", "Segment Anything 2.1")

_END = re.compile(r"[*`|«»\"\[\]<]|\n\s*\n|(?<!\w)_|_(?!\w)")  # what closes a quoted path: the marks around it
_NEXT = re.compile(r"(\*\*|\*)\s*(?:>|&gt;)\s*\1(?!\*)")  # between two steps marked one by one
_STOP = re.compile(r"[,.;:()]")  # where the sentence goes on, for a path without marks


def clean(label: str) -> str:
    return re.sub(r"\s+", " ", label.replace("&", "").replace("’", "'")).strip().rstrip(".").strip()


ANY = object()  # in a menu: filled by the plugins, anything is under it


def other_program(steps: list[str]) -> bool:
    """Whether the path is one of ``OTHER_PROGRAMS`` (or goes on in a window of its), each step whole."""
    whole = [clean(_STOP.split(s)[0]) for s in steps]
    return any(whole[:len(other)] == other for other in (o.split(" > ") for o in OTHER_PROGRAMS))


def candidates(step: str, menu: dict, marked: bool = False) -> list[tuple[str, bool]]:
    """The entries of ``menu`` the step ``step`` may be: a name it starts with (the longest), else the names it is the
    beginning of; with each, whether the path may go on (no words of the sentence after the name). ``marked``: the path
    is between marks, there is no sentence after the name."""
    text = clean(step)
    whole = [(len(name), k, not text[len(name):].strip(" .")) for k in menu
             for name in {k, re.sub(r"\s*\(.*\)", "", k)} if re.match(re.escape(name) + r"(?!\w)", text)]
    if marked:
        whole = [w for w in whole if w[2] or re.match(r"\s*[^\w\s]", text[w[0]:])]
    if whole:
        return [max(whole)[1:]]
    short = clean(_STOP.split(text)[0])
    return [(k, short == text) for k in menu if short and re.match(re.escape(short) + r"(?!\w)", k)]


def follow(steps: list[str], menu: dict | None, marked: bool = False) -> list[str] | None:
    """The path of ``menu`` the ``steps`` are, None when there is none; what is in the window of a command or is filled
    by the plugins as it is written."""
    if not steps or menu is None or ANY in menu:
        return list(steps)
    for name, goes_on in candidates(steps[0], menu, marked):
        rest = follow(steps[1:], menu[name], marked) if goes_on else []
        if rest is not None:
            return [name, *rest]
    return None


def read_tree(window) -> dict:
    """The menu bar of ``window``, in the language of the session."""
    from pyarchinit_photogrammetry.gui import i18n

    def walk(menu):
        return {clean(i18n.tr(a.text())): walk(a.menu()) if a.menu() is not None else None
                for a in menu.actions() if not a.isSeparator()}

    return {clean(i18n.tr(a.text())): walk(a.menu()) for a in window.menuBar().actions()}


def find_paths(text: str, roots) -> list[tuple[int, bool, list[str]]]:
    """The paths in ``text``: where each starts, whether it is between marks, and its steps as they are written."""
    start = re.compile(r"(?<![\w>])(?<!> )(%s)(?:\*\*|\*)?\s*(?:>|&gt;)\s*"
                       % "|".join(re.escape(r).replace(r"\ ", r"\s+") for r in sorted(roots, key=len, reverse=True)))
    out = []
    for m in start.finditer(text):
        begin = re.match(r"(?:\*\*|\*)?", text[m.end():]).end() + m.end()  # **Tools** > **TIN**
        steps = [m.group(1)]
        while True:
            end = _END.search(text, begin)
            end = end.start() if end else len(text)
            steps += re.split(r">|&gt;", text[begin:end])
            further = _NEXT.match(text, end)  # **Tools** > **DEM and terrain** > **Contour lines**: the steps after too
            if further is None:
                break
            begin = further.end()
        marked = m.start() > 0 and text[m.start() - 1] in "*`" and text[end:end + 1] == text[m.start() - 1]
        out.append((m.start(), marked, [re.sub(r"\s+", " ", s).strip() for s in steps]))
    return out


def python_texts(path: Path):
    """``(line, text)`` of every string (joined as Python joins them) and block of comments of a module."""
    source = path.read_text(encoding="utf-8")
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and ">" in node.value:
            yield node.lineno, node.value
    block: list[str] = []
    first = last = 0
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type != tokenize.COMMENT:
            continue
        if block and tok.start[0] != last + 1:
            yield first, "\n".join(block)
            block = []
        if not block:
            first = tok.start[0]
        last = tok.start[0]
        block.append(tok.string.lstrip("#: "))
    if block:
        yield first, "\n".join(block)


def json_texts(path: Path):
    """``(line, text)`` of the strings of a JSON file."""
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        for quoted in re.findall(r'"(?:[^"\\]|\\.)*"', line):
            yield n, json.loads(quoted)


def pages() -> list[Path]:
    docs = REPO / "docs"
    return [p for p in sorted(docs.rglob("*.md")) if p.relative_to(docs).parts[0] not in SKIPPED_FOLDERS] \
        + [REPO / "README.md", REPO / "README.it.md"]


def wrong_paths(texts, trees: dict[str, dict]) -> list[tuple[int, str]]:
    """``(line, path)`` of the paths of ``texts`` (pairs line, text) that are in no menu."""
    roots = {r for menus in trees.values() for r in menus}
    out = []
    for line, text in texts:
        for begin, marked, steps in find_paths(text, roots | set(GONE)):
            quoted = " > ".join(steps)
            if other_program(steps):
                continue
            if any(follow(steps, menus, marked) is not None for menus in trees.values()):
                continue
            out.append((line + text.count("\n", 0, begin), quoted[:160]))
    return out


@pytest.fixture(scope="module")
def trees(tmp_path_factory):
    from PySide6.QtWidgets import QApplication

    from pyarchinit_photogrammetry.core.document import Document
    from pyarchinit_photogrammetry.gui import i18n
    from pyarchinit_photogrammetry.gui.main_window import MainWindow

    QApplication.instance() or QApplication([])
    out = {}
    try:
        for lang, plugins, export, formats, view, panes in (
                ("it", "Plugin", "Esporta", "Dai plugin", "Vista", "Pannelli"),
                ("en", "Plugins", "Export", "From the plugins", "View", "Panes")):
            i18n.set_current(lang)
            w = MainWindow(Document(), autoconnect=False, check_updates=False)
            tree = read_tree(w)
            w.setWindowModified(False)
            w.close()
            tree[plugins] = tree["Plugin"] = {ANY: None}
            tree["File"][export][formats] = {ANY: None}
            tree[view][panes].update(dict.fromkeys(PLUGIN_PANES))
            out[lang] = tree
    finally:
        i18n.set_current("it")
    return out


def test_the_paths_of_the_guide_are_in_the_menus(trees):
    wrong = [f"{p.relative_to(REPO)}:{line}: {path}" for p in pages()
             for line, path in wrong_paths([(1, p.read_text(encoding="utf-8"))], trees)]
    assert not wrong, "\n".join(wrong)


def test_the_paths_of_the_program_and_of_the_assistant_are_in_the_menus(trees):
    """Messages, tooltips, docstrings and comments, the facts and the answers of the assistant, the English catalog."""
    wrong = [f"{p.relative_to(REPO)}:{line}: {path}" for p in sorted(PACKAGE.rglob("*.py"))
             for line, path in wrong_paths(python_texts(p), trees)]
    for p in (*sorted((PACKAGE / "assistant").rglob("*.json")), PACKAGE / "gui" / "translations" / "en.json"):
        wrong += [f"{p.relative_to(REPO)}:{line}: {path}" for line, path in wrong_paths(json_texts(p), trees)]
    assert not wrong, "\n".join(wrong)


@pytest.mark.parametrize("text, good", [
    ("*Strumenti > DEM e terreno > Curve di livello...*", True),
    ("*Tools > DEM and\nterrain > Contour lines*", True),  # on two lines, without the dots
    ("**Strumenti > Plugin... > Nuovo plugin...**", True),  # in the window of a command
    ("(Flusso di lavoro > Foto e chunk > Ricollega foto, o l'altro).", True),  # shortened, the sentence goes on
    ("*Plugin > Samgeo > Pannello Samgeo*", True),
    ("*File > Esporta > Dai plugin > Linee elettriche (DXF)...*", True),
    ("*Strumenti > Curve di livello...*", False),  # where it was
    ("*File > Esporta > Linee elettriche (DXF)...*", False),
    ("*Tools > DEM and terrain > Curve di livello...*", False),  # two languages in one path
    ("*Flusso di lavoro > Foto e chunk > Rico*", False),  # shortened inside a word
    ("*File > Esporta > Nuvola di punti E57 (terrio)...*", False),  # a plugin's, not our point cloud
    ("*File > Export > Orthophoto PMTiles (terrio)...*", False),
    ("*Strumenti > DEM e terreno > Curve di livello dal TIN...*", False),  # under TIN e linee di rottura
    ("*File > Append* di Metashape", True),  # another program's
    ("*File > Append projects...*", True),  # ours, found in the menu and not because it starts as Metashape's
    ("*File > Append chunks...*", False),
    ("**Strumenti** > **DEM e terreno** > **Curve di livello...**", True),  # the steps marked one by one
    ("*Tools* > *DEM and terrain* >\n*Contour lines*", True),
    ("**Strumenti** > **DEM e terreno** > **Curve di livello dal TIN...**", False),  # wrong in the third step
    ("*Tools* > *DEM and terrain* > *Curve di livello...*", False),
    ("the undo of Edit > Undo work on the sets shown (`shown_units`)", True),  # no marks: the sentence goes on
    ("*Pulizia e confidenza > Pulisci il modello...*", False),  # a submenu that went away, without its menu
])
def test_how_a_path_is_read(trees, text, good):
    assert (wrong_paths([(1, text)], trees) == []) is good
