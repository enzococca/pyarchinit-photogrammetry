"""Tools that plugins add to the assistant.

A plugin registers a provider with ``context.add_assistant_tools(provider)`` (:mod:`..plugins.api`); when the
assistant prepares its tools, ``provider(document)`` is called with the open project (None when there is none) and
returns a list of :class:`PluginTool`. Their names reach the model prefixed with the name of the plugin
(``<owner>_<name>``), so two plugins hardly take the same name (when they do, the first keeps it). The session
(:mod:`.session`) offers them only when it has a window, and leaves out a name longer than 64 characters or one of
the program's own tools. A provider that fails is written in the log and left out: the assistant keeps working
without its tools.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, replace
from typing import Callable

from .providers import ToolSpec

log = logging.getLogger(__name__)

HOOK = 2  # the form of the hook (Context.assistant_hook); 2: PluginTool.changes and .where

_providers: list[tuple[str, Callable]] = []


@dataclass
class PluginTool:
    """A tool of a plugin: ``spec`` what the model sees, ``run(arguments)`` -> a JSON-able dict, the result;
    ``local_frame``: the result is in the shifted local frame of the project, its coordinates can reach the model
    (what :data:`.privacy.SHIFT_KEYS` and any key with ``shift`` hold does not). The filter knows a coordinate by its
    key (``bounds``, ``location``, ``x``...) and, with ``local_frame``, a list by its numbers beyond 1e5: a tool must
    not return absolute coordinates counting on it (:meth:`.privacy.Filter.facts`); ``rounds``: the rounds of tool
    calls a request may need when this tool is offered (0: the assistant's own limit).

    ``changes`` (``HOOK`` 2) tells the program what a call that did not answer ``error`` changed, so that the answer says
    it whatever the model writes (:mod:`.deeds`): False, nothing, it only reads; a function ``changes(arguments, result)``
    -> a few words for the user, in the language of the interface, or None when that call changed nothing; True, always,
    and the name of the tool is told; None (the default), not said, and the user reads that the program does not know, also
    of an ``error``. An ``error`` answer with a ``done`` field (what was made before it failed) goes to the function too.
    ``where``: the other program the changes are in ("Blender"), for the words "no change was made in ..."."""
    spec: ToolSpec
    run: Callable[[dict], dict]
    local_frame: bool = False
    rounds: int = 0
    changes: Callable[[dict, dict], str | None] | bool | None = None
    where: str = ""


def _prefix(owner: str) -> str:
    owner = re.sub(r"[^a-z0-9_]+", "_", str(owner or "plugin").lower()).strip("_") or "plugin"
    return owner + "_"


def register(provider: Callable[[object], list[PluginTool]], owner: str = "") -> tuple[str, Callable]:
    """``provider(document)`` -> a list of :class:`PluginTool`, asked every time the assistant prepares its tools;
    ``owner``: the name of the plugin, the prefix of the names. Returns the entry, for :func:`unregister`."""
    entry = (_prefix(owner or getattr(provider, "__module__", "")), provider)
    _providers.append(entry)
    return entry


def unregister(entry) -> None:
    _providers[:] = [p for p in _providers if p is not entry]


def providers() -> list[tuple[str, Callable]]:
    return list(_providers)


def tools(document) -> list[PluginTool]:
    """Every tool the registered plugins offer for ``document``, named ``<owner>_<name>``. A provider that raises,
    or returns something else than tools, is logged and skipped; a name already taken is kept by the first."""
    out: list[PluginTool] = []
    taken: set[str] = set()
    for prefix, provider in list(_providers):
        try:
            offered = list(provider(document) or [])
        except Exception:  # a plugin must not break the assistant
            log.warning("assistant tools of the plugin %s left out", prefix[:-1], exc_info=True)
            continue
        for tool in offered:
            if not isinstance(tool, PluginTool) or not isinstance(tool.spec, ToolSpec):
                log.warning("the plugin %s offered an assistant tool that is not a PluginTool: %r", prefix[:-1], tool)
                continue
            name = prefix + str(tool.spec.name)
            if name in taken:
                log.warning("assistant tool %s offered twice: the second left out", name)
                continue
            taken.add(name)
            out.append(replace(tool, spec=replace(tool.spec, name=name)))
    return out


__all__ = ["PluginTool", "register", "unregister", "providers", "tools", "HOOK"]
