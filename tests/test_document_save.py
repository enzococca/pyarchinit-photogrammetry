"""A project that cannot be written where it is saved stays what it was and where it was, to be saved elsewhere."""
from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

import pyarchinit_photogrammetry as ppg
from pyarchinit_photogrammetry.core.removal import ChunkRemoval


def _fill(doc) -> list[str]:
    """Two chunks, the first with a photo kept in the files folder of the project; the paths stored in it."""
    folder = doc.files_dir / "sviluppate"
    folder.mkdir()
    Image.new("RGB", (40, 30), (90, 120, 40)).save(folder / "a.jpg")
    ch = doc.add_chunk("Saggio 1")
    ch.add_photos([folder / "a.jpg"])
    ch.meta["sfm"] = {"image_root": str(folder)}
    doc.add_chunk("Saggio 2")
    return _paths(doc)


def _paths(doc) -> list[str]:
    return [doc.chunks[0].cameras[0].path, doc.chunks[0].meta["sfm"]["image_root"]]


@pytest.fixture
def full(monkeypatch):
    """``full(folder)``: from then on nothing can be written as a project in ``folder``; ``full(None)``: it can."""
    real, where = Path.write_text, [None]

    def write(self, *a, **k):
        if where[0] is not None and self.parent == where[0] and ".ppg" in self.name:
            raise OSError(28, "No space left on device")
        return real(self, *a, **k)

    monkeypatch.setattr(Path, "write_text", write)

    def put(folder):
        where[0] = None if folder is None else Path(folder).resolve()

    return put


def test_save_as_that_cannot_write_changes_nothing(tmp_path, full):
    doc = ppg.Document()
    old, new = tmp_path / "vecchia" / "scavo.ppg", tmp_path / "nuova" / "scavo.ppg"
    old.parent.mkdir()
    new.parent.mkdir()
    doc.save(old)
    paths = _fill(doc)
    doc.save()
    text = old.read_text()
    removal = ChunkRemoval(doc, [doc.chunks[1]])
    removal.apply()
    doc.meta["sito"] = "Sito di prova"
    saves = doc.saves
    full(new.parent)
    with pytest.raises(OSError):
        doc.save(new)
    assert doc.path == old.resolve() and _paths(doc) == paths and old.read_text() == text
    assert not new.exists() and (new.parent / "scavo.ppg.files" / "sviluppate" / "a.jpg").is_file()  # left there
    assert doc.meta["sito"] == "Sito di prova" and doc.unsaved() and doc.saves == saves and removal.saved is None
    doc.save()  # the old place
    assert not new.exists()
    removal.undo()
    doc.save()
    again = ppg.Document.open(old)
    assert again.meta["sito"] == "Sito di prova" and _paths(again) == paths and len(again.chunks) == 2
    full(None)
    assert doc.save(new) == new.resolve()
    assert all(str(new.parent.resolve()) in p for p in _paths(doc))


def test_a_first_save_that_cannot_write_can_be_made_elsewhere(tmp_path, full):
    doc = ppg.Document()
    paths, files = _fill(doc), doc.files_dir
    bad = tmp_path / "disco"
    bad.mkdir()
    full(bad)
    with pytest.raises(OSError):
        doc.save(bad / "scavo.ppg")
    assert doc.path is None and _paths(doc) == paths and doc.files_dir == files and Path(paths[0]).is_file()
    bad.rename(tmp_path / "staccato")  # the disk goes away, its place cannot be made again
    bad.write_text("")
    with pytest.raises(ValueError):
        doc.save()  # a project without a place, as before
    good = tmp_path / "buono" / "scavo.ppg"
    good.parent.mkdir()
    doc.save(good)
    photo = Path(ppg.Document.open(good).chunks[0].cameras[0].path)
    assert good.parent.resolve() in photo.resolve().parents
    with Image.open(photo) as im:
        assert im.size == (40, 30)


def test_a_stop_while_writing_goes_back_too(tmp_path, monkeypatch):
    """Ctrl+C in a script."""
    doc = ppg.Document()
    paths = _fill(doc)

    def stop(*a, **k):
        raise KeyboardInterrupt

    monkeypatch.setattr(Path, "write_text", stop)
    with pytest.raises(KeyboardInterrupt):
        doc.save(tmp_path / "scavo.ppg")
    assert doc.path is None and _paths(doc) == paths
