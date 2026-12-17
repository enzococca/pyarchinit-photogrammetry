"""The files of the proxies no proxy uses any more, and the deletion of proxies as a step of *Modifica > Annulla*.

A solid built again, or deleted, is still wanted by the project as it is saved and by the undo: its file stays where it
is during the session. When the session ends (:meth:`ProxyFiles.sweep`, as the files of what was removed from the
workspace) it goes, if it is surely the program's own and nothing names it. In doubt a file stays: one too many is
better than one lost."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from ..archaeo.proxies import file_key, file_path, place_proxies, stored_file
from .i18n import tr

log = logging.getLogger("pyarchinit_photogrammetry.gui")

BUILT = ("plane", "dem", "thickness", "min")  # the ``base`` of a proxy the program built (a plugin writes its own)


def built_here(entry: dict) -> bool:
    """Whether the solid of ``entry`` is one the program built: not modelled in Blender, nor of unknown origin."""
    return bool(entry.get("file")) and entry.get("base") in BUILT


def _stamp(path: Path):
    """What tells a file from another written later in its place; None when there is none."""
    try:
        st = path.lstat()
    except OSError:
        return None
    return (st.st_size, st.st_mtime_ns) if path.is_file() and not path.is_symlink() else None


def _place(path: Path) -> str:
    return os.path.realpath(path).casefold()


class ProxyFiles:
    """The files of the proxies the program wrote or stopped using in this session, as they were then."""

    def __init__(self):
        self._seen: dict[tuple, tuple] = {}  # (chunk key, file in one form) -> (file, stamp)

    def wrote(self, chunk, entry: dict) -> None:
        """The program has just written the file of ``entry``."""
        stamp = _stamp(file_path(chunk.data_dir, entry))
        if stamp is not None:
            self._seen[chunk.key, file_key(entry["file"])] = (entry["file"], stamp)

    def moved(self, chunk, entry: dict, was: str) -> None:
        """The file ``was`` has the name in ``entry`` now: what was known of it goes with it."""
        seen = self._seen.pop((chunk.key, file_key(was)), None)
        if seen is not None:
            self._seen[chunk.key, file_key(entry["file"])] = (entry["file"], seen[1])

    def leave(self, chunk, entry: dict) -> None:
        """``entry`` goes: its file, built by the program, may be wanted by nobody at the end of the session. One that
        another program has written over since it was noted stays as it was noted: not the program's own."""
        if built_here(entry) and (chunk.key, file_key(entry["file"])) not in self._seen:
            self.wrote(chunk, entry)

    def ours(self, chunk, file: str) -> bool:
        """Whether ``file`` is one the program wrote, or left, in this session, and nobody changed since."""
        seen = self._seen.get((chunk.key, file_key(file)))
        return seen is not None and seen[1] == _stamp(file_path(chunk.data_dir, {"file": file}))

    def sweep(self, doc, discarded: bool = False) -> list[str]:
        """The session of ``doc`` has ended, with its undo: the files noted that no proxy names - of any chunk, in the
        project as it is saved and in ``doc`` - are deleted, if they are as they were noted. ``discarded``: the user
        said not to save ``doc``, so only what is saved counts. Returns them."""
        seen, self._seen = self._seen, {}
        if not seen or doc is None or doc.path is None:
            return []
        try:
            named = {_place(file_path(doc.files_dir / f"chunk_{c['key']}", e))
                     for c in json.loads(Path(doc.path).read_text())["chunks"]
                     for e in (c.get("meta") or {}).get("proxies") or []}
            if not discarded:  # whoever has the document may still save it
                named |= {_place(file_path(c.data_dir, e)) for c in doc.chunks for e in c.meta.get("proxies") or []}
        except Exception as exc:  # noqa: BLE001 - what the project names is not known: nothing is deleted
            log.warning("File dei proxy non sistemati: %s", exc)
            return []
        gone = []
        for (key, _file), (file, stamp) in seen.items():
            folder = doc.files_dir / f"chunk_{key}"
            path = file_path(folder, {"file": file})
            if path.parent != folder / "proxies" or _place(path) in named or _stamp(path) != stamp:
                continue
            try:
                path.unlink()
                gone.append(stored_file(path, folder))
            except OSError:
                pass
        return gone


def undo_entries(history, key) -> list[dict]:
    """The proxies of the chunk ``key`` a step of *Modifica > Annulla* may bring back: those deleted, and those of the
    project before and after a script."""
    out = []
    for step in history.entries if history is not None else ():
        if isinstance(step.action, ProxiesDeleted):
            out += [e for _i, e in step.action.rows] if step.action.chunk.key == key else []
            continue
        for snapshot in (getattr(step.action, "before", None), getattr(step.action, "after", None)):
            chunk = snapshot.get(key) if isinstance(snapshot, dict) else None
            if isinstance(chunk, dict):
                out += (chunk.get("meta") or {}).get("proxies") or []
    return [e for e in out if isinstance(e, dict) and e.get("file")]


class ProxiesDeleted:
    """Proxies deleted from the pane: undo puts them back where they were in the list, with the solid in their file."""

    def __init__(self, window, chunk, rows: list[tuple[int, dict]]):
        self.window, self.chunk, self.rows = window, chunk, rows

    def undo(self) -> None:
        entries = list(self.chunk.meta.get("proxies") or [])
        for i, e in self.rows:
            ((there, name),) = place_proxies(entries, [(e.get("tipo"), e.get("us"), e.get("area"), e.get("ppg_id"),
                                                        e.get("sito"))])
            if there is not None:  # built anew meanwhile
                self.window.log_pane.info(tr("Il proxy {0} c'è già: quello eliminato non torna", there.get("name")))
                continue
            if str(e.get("name")).casefold() in {str(x.get("name")).casefold() for x in entries}:
                e["name"] = name
            entries.insert(min(i, len(entries)), e)
        self.window._set_proxies(self.chunk, entries)

    def redo(self) -> None:
        entries = self.chunk.meta.get("proxies") or []
        gone = {(e.get("name"), file_key(e.get("file"))) for _i, e in self.rows}
        out = [(i, e) for i, e in enumerate(entries) if (e.get("name"), file_key(e.get("file"))) in gone]
        self.window._set_proxies(self.chunk, [e for e in entries if not any(e is x for _i, x in out)])
