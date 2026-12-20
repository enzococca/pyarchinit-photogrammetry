"""What an answer changed, told by the program and not by the model (:mod:`pyarchinit_photogrammetry.assistant.deeds`)."""

import pytest

from pyarchinit_photogrammetry.assistant import session as S
from pyarchinit_photogrammetry.assistant.plugin_tools import PluginTool
from pyarchinit_photogrammetry.assistant.providers import ProviderError, Reply, ToolCall, ToolSpec
from pyarchinit_photogrammetry.plugins.api import Context

CLAIM = "I removed the empty material of the wall."


class _Fake:
    kind, model, label = "claude", "fake", "Fake"

    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def complete(self, messages, tools=None, on_text=None, cancel=None):
        self.calls.append((list(messages), tools))
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply


def _calls(*given):
    return Reply("", [ToolCall(f"c{i}", n, a) for i, (n, a) in enumerate(given)], "tool_calls", {})


def _end(text="done"):
    return Reply(text, [], "end", {})


@pytest.fixture
def wall(tmp_path):
    """A plugin with a tool that reads, one that builds (and refuses what has no name) and one that does not say."""
    ran = []

    def build(a):
        ran.append(a)
        return {"created": [a["name"]]} if a.get("name") else {"error": "a name is needed"}

    def tool(name, run, **kw):
        return PluginTool(ToolSpec(name, name, {"type": "object", "properties": {}}), run, **kw)

    context = Context("walls", tmp_path)
    context.add_assistant_tools(lambda document: [
        tool("measure", lambda a: {"height": 2}, changes=False, where="Blender"),
        tool("build", build, changes=lambda a, r: f"built «{r['created'][0]}»", where="Blender"),
        tool("idle", lambda a: {"already": True}, changes=lambda a, r: None, where="Blender"),
        tool("plain", lambda a: {"ok": True}, changes=True),
        tool("silent", lambda a: {"ok": True})])
    yield ran
    context.release()


def _ask(*replies, act=lambda name, args: {"ran": True}, language="en", **kw):
    fake = _Fake(replies)
    assistant = S.Assistant(fake, lambda: None, None, language=language)
    return assistant.ask("Make the wall realistic", act=act, **kw), assistant, fake


def test_a_claim_without_a_call_is_answered_by_the_program(wall):
    turn, _, _ = _ask(_calls(("walls_measure", {})), _end(CLAIM))
    assert turn.text == CLAIM  # the words of the model stay as they are
    assert turn.deeds == "No change was made in Blender or in the project."
    turn, _, _ = _ask(_end(CLAIM), language="it")
    assert turn.deeds == "Nessuna modifica fatta in Blender o nel progetto."


def test_what_really_ran_is_listed_once(wall):
    again = ("walls_build", {"name": "A"})
    turn, _, _ = _ask(_calls(again), _calls(again), _calls(("walls_build", {"name": "B"})), _end())
    assert turn.deeds == "Changes made: built «A»; built «B»."
    assert [a["name"] for a in wall] == ["A", "B"]


def test_a_refused_change_is_not_a_change(wall):
    turn, _, _ = _ask(_calls(("walls_build", {})), _end())
    assert turn.deeds == "No change was completed in Blender or in the project. Not completed: walls_build."
    turn, _, _ = _ask(_calls(("walls_build", {})), _calls(("walls_build", {"name": "A"})), _end())  # tried again
    assert turn.deeds == "Changes made: built «A»."


def test_a_tool_that_changed_nothing_this_time_and_one_that_always_does(wall):
    assert _ask(_calls(("walls_idle", {})), _end())[0].deeds.startswith("No change was made")
    assert _ask(_calls(("walls_plain", {})), _end())[0].deeds == "Changes made: walls_plain."


def test_a_tool_that_does_not_say_is_told_as_such(wall):
    turn, _, _ = _ask(_calls(("walls_silent", {})), _end())
    assert "No change" not in turn.deeds
    assert "walls_silent" in turn.deeds and "does not know" in turn.deeds


def test_the_actions_of_the_program(wall):
    facts = {"build": {"ran": True, "product": "dem", "chunk": "Trench"}, "show": {"ran": True, "shown": "dem"},
             "select_photos": {"ran": True, "changed": 3, "then": "disable"}, "stones": {"declined": True},
             "export": {"ran": True, "file": "dem.tif"}, "run_script": {"error": "NameError: x"}}
    one = lambda name, **args: _ask(_calls((f"act_{name}", args)), _end(), act=lambda n, a: facts[n])[0].deeds  # noqa: E731
    assert one("build", product="dem") == "Changes made: Build again (dem, Trench)."
    assert one("show", what="dem").startswith("No change was made")
    assert one("select_photos", by="all", then="disable") == "Changes made: Choose the photos (3)."
    assert one("select_photos", by="all").startswith("No change was made")  # a filter of the pane
    assert one("stones").startswith("No change was made")  # the user said no
    assert one("export", what="dem", format="tif") == "Changes made: Export (dem.tif)."
    assert one("run_script", source="x") == \
        "No change was completed in Blender or in the project. Not completed: Script."


def test_told_also_when_the_answer_never_comes(wall):
    turn, _, _ = _ask(_calls(("walls_build", {"name": "A"})), ProviderError("the service is down"))
    assert turn.error and turn.deeds == "Changes made: built «A»."
    turn, _, _ = _ask(_calls(("act_build", {"product": "dem"})), _end(), act=lambda n, a: {"stopped": True})
    # stopped while it ran, it may have changed something before it stopped, or finish all the same
    assert turn.cancelled and turn.deeds == "The program does not know whether these changed anything: Build again."


def test_it_is_not_sent_to_the_model_and_the_rule_is(wall):
    turn, assistant, fake = _ask(_calls(("walls_build", {"name": "A"})), _end())
    assistant.ask("And now?", act=lambda n, a: {"ran": True})
    sent = "\n".join(m.content for m in fake.calls[-1][0])
    assert turn.deeds not in sent and turn.deeds not in "\n".join(assistant.sent_log)
    for language, words in (("en", "Never say that you changed"), ("it", "Non dire mai di aver modificato")):
        assert words in S.Assistant(fake, lambda: None, None, language=language).system_prompt()


def test_a_tool_whose_words_fail_is_still_told(tmp_path):
    context = Context("odd", tmp_path)
    context.add_assistant_tools(lambda document: [
        PluginTool(ToolSpec("x", "x", {"type": "object", "properties": {}}), lambda a: {}, changes=lambda a, r: r["no"])])
    try:
        assert _ask(_calls(("odd_x", {})), _end())[0].deeds == "Changes made: odd_x."
    finally:
        context.release()


def test_a_tool_of_an_older_plugin_that_fails_is_not_known_either(tmp_path):
    context = Context("old", tmp_path)
    context.add_assistant_tools(lambda document: [
        PluginTool(ToolSpec("x", "x", {"type": "object", "properties": {}}), lambda a: {"error": "half done"})])
    try:
        deeds = _ask(_calls(("old_x", {})), _end())[0].deeds
        assert deeds == "The program does not know whether these changed anything: old_x."
    finally:
        context.release()


def test_no_place_is_said_for_a_tool_that_does_not_say_where(tmp_path):
    context = Context("away", tmp_path)
    context.add_assistant_tools(lambda document: [
        PluginTool(ToolSpec("x", "x", {"type": "object", "properties": {}}), lambda a: {}, changes=lambda a, r: None),
        PluginTool(ToolSpec("y", "y", {"type": "object", "properties": {}}), lambda a: {}, changes=False)])
    try:
        assert _ask(_calls(("away_y", {})), _end())[0].deeds == "No change was made in the project."  # x was not called
        assert _ask(_calls(("away_x", {})), _end())[0].deeds == "No change was made."
    finally:
        context.release()


def test_what_a_tool_did_before_it_failed_is_told(tmp_path):
    context = Context("half", tmp_path)
    context.add_assistant_tools(lambda document: [
        PluginTool(ToolSpec("x", "x", {"type": "object", "properties": {}}), lambda a: {"error": "step 3 failed", "done": ["A", "B"]},
                   changes=lambda a, r: "built " + ", ".join(r["done"]), where="Blender"),
        PluginTool(ToolSpec("z", "z", {"type": "object", "properties": {}}), lambda a: {"error": "no"},
                   changes=lambda a, r: "never", where="Blender")])
    try:
        assert _ask(_calls(("half_x", {})), _end())[0].deeds == "Changes made: built A, B. Not completed: half_x."
        assert _ask(_calls(("half_z", {})), _end())[0].deeds == "No change was completed in Blender or in the project. Not completed: half_z."
    finally:
        context.release()


def test_the_label_is_in_the_language_of_the_conversation():
    from pyarchinit_photogrammetry.assistant.deeds import LABEL, late

    assert LABEL == {"it": "Dal programma", "en": "From the program"}
    assert late("it", "Disegna le pietre") == "«Disegna le pietre», fermata, è poi arrivata in fondo: ha fatto le sue modifiche."
    assert late("en", "Draw the stones") == "'Draw the stones', stopped, ran to the end all the same: its changes were made."
