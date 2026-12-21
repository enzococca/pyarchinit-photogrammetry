"""What an answer changed, told by the program.

A model may write that it did a thing no tool did. The program knows which tools ran and what they answered: here it
keeps them, call by call, and says it in one line of its own (``Turn.deeds``), shown apart from the words of the model
and never sent to it."""
from __future__ import annotations

import logging

from .actions import TITLES, is_quick
from .facts import action_name

log = logging.getLogger(__name__)

_WORDS = {
    "it": {"made": "Modifiche fatte: {0}.", "none": "Nessuna modifica fatta {0}.",
           "undone": "Nessuna modifica portata a termine {0}.", "broken": "Non portate a termine: {0}.",
           "unsaid": "Il programma non sa se hanno modificato qualcosa: {0}.",
           "project": "nel progetto", "places": "in {0} o nel progetto",
           "late": "«{0}», fermata, è poi arrivata in fondo: ha fatto le sue modifiche."},
    "en": {"made": "Changes made: {0}.", "none": "No change was made {0}.",
           "undone": "No change was completed {0}.", "broken": "Not completed: {0}.",
           "unsaid": "The program does not know whether these changed anything: {0}.",
           "project": "in the project", "places": "in {0} or in the project",
           "late": "'{0}', stopped, ran to the end all the same: its changes were made."}}
LABEL = {"it": "Dal programma", "en": "From the program"}  # before the line, in the language of the conversation
_FACTS = ("product", "stones", "units", "file", "changed", "chunk")  # of the answer of an action, in a few words


class Deeds:
    """The changes of one answer; ``plugins``: the tools of the plugins offered for it, by name."""

    def __init__(self, language: str, plugins: dict | None = None):
        self.language, self.plugins = language, plugins or {}
        self.made: list[str] = []
        self._broken: dict[str, str] = {}  # what did not end well, by the tool: gone once that tool does
        self._unsaid: list[str] = []
        self._nowhere = False  # a tool whose place is not said was called: "no change" is said with no place

    def ran(self, name: str, arguments: dict, result: dict) -> None:
        """The tool ``name`` was run with ``arguments`` (the real names) and answered ``result``."""
        action, plugin = action_name(name), self.plugins.get(name)
        if plugin is not None:
            self._plugin(name, plugin, arguments, result)
        elif action is not None and action != "show" and not is_quick(action, arguments):  # those change the view alone
            title = TITLES[self.language].get(action, action)
            if result.get("ran") is True:
                if action == "select_photos" and not result.get("changed"):
                    return
                facts = [str(result[k]) for k in _FACTS if result.get(k) not in (None, "", [])]
                self._done(name, f"{title} ({', '.join(facts)})" if facts else title)
            elif result.get("stopped") is True:  # it may have changed something before it stopped, or end all the same
                if result.get("began") is not False:  # stopped while it waited for Esegui, it never ran
                    self._unsaid.append(title)
            elif result.get("declined") is not True:
                self._broken[name] = title

    def _plugin(self, name: str, plugin, arguments: dict, result: dict) -> None:
        changes = getattr(plugin, "changes", None)
        if changes is False:
            return
        if changes is None:  # an older plugin, which does not say: not even its errors tell that nothing changed
            self._unsaid.append(name)
            return
        self._nowhere = self._nowhere or not getattr(plugin, "where", "")
        failed = "error" in result
        if not failed or (result.get("done") and callable(changes)):  # what it did before it failed, when it says it
            try:
                said = changes(arguments, result) if callable(changes) else name
            except Exception:  # it ran: better its bare name than a change not told
                log.warning("what the tool %s changed is not told", name, exc_info=True)
                said = name
            if said:
                self.made.append(str(said))
        if failed:
            self._broken[name] = name
        else:
            self._broken.pop(name, None)

    def _done(self, name: str, said: str) -> None:
        self.made.append(said)
        self._broken.pop(name, None)

    def text(self) -> str:
        """The line for the user, in the language of the conversation."""
        words = _WORDS[self.language]
        places = dict.fromkeys(str(p.where) for p in self.plugins.values() if getattr(p, "where", ""))
        where = "" if self._nowhere else words["places"].format(", ".join(places)) if places else words["project"]
        out = []
        if self.made:
            out.append(words["made"].format("; ".join(self.made)))
        elif self._broken:
            out.append(words["undone"].format(where).replace(" .", "."))
        elif not self._unsaid:
            out.append(words["none"].format(where).replace(" .", "."))
        if self._broken:
            out.append(words["broken"].format("; ".join(self._broken.values())))
        if self._unsaid:
            out.append(words["unsaid"].format(", ".join(dict.fromkeys(self._unsaid))))
        return " ".join(out)


def late(language: str, title: str) -> str:
    """The word of the program on an action that was stopped and ran to the end all the same."""
    return _WORDS[language if language in _WORDS else "en"]["late"].format(title)


__all__ = ["LABEL", "Deeds", "late"]
