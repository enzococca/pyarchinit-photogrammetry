"""Plugins add tools to the assistant (:mod:`pyarchinit_photogrammetry.assistant.plugin_tools`)."""

import json
import logging

from pyarchinit_photogrammetry.assistant import plugin_tools
from pyarchinit_photogrammetry.assistant.plugin_tools import PluginTool
from pyarchinit_photogrammetry.assistant.providers import ToolSpec
from pyarchinit_photogrammetry.plugins.api import Context


def _tool(name, run=None, **kw):
    spec = ToolSpec(name=name, description=f"the tool {name}", parameters={"type": "object", "properties": {}})
    return PluginTool(spec=spec, run=run or (lambda arguments: {"ok": True}), **kw)


def test_registered_tools_are_prefixed_with_the_plugin(tmp_path):
    seen = []

    def provider(document):
        seen.append(document)
        return [_tool("scene", local_frame=True, rounds=40), _tool("check")]

    context = Context("blender-em", tmp_path)
    context.add_assistant_tools(provider)
    try:
        assert Context.assistant_hook == 2
        document = object()
        mine = [t for t in plugin_tools.tools(document) if t.spec.name.startswith("blender_em_")]
        assert [t.spec.name for t in mine] == ["blender_em_scene", "blender_em_check"]
        assert seen == [document]
        assert mine[0].local_frame is True and mine[0].rounds == 40
        assert mine[1].local_frame is False and mine[1].rounds == 0
        assert mine[0].run({}) == {"ok": True}
        assert mine[0].spec.description == "the tool scene"
        # the provider's own objects are left as they are
        assert [t.spec.name for t in provider(document)] == ["scene", "check"]
    finally:
        context.release()


def test_a_failing_provider_is_left_out_not_raised(tmp_path, caplog):
    def broken(document):
        raise RuntimeError("no Blender")

    good = Context("good", tmp_path / "a")
    bad = Context("bad", tmp_path / "b")
    bad.add_assistant_tools(broken)
    good.add_assistant_tools(lambda document: [_tool("hello")])
    try:
        with caplog.at_level(logging.WARNING):
            names = [t.spec.name for t in plugin_tools.tools(None)]
        assert "good_hello" in names
        assert not any(n.startswith("bad_") for n in names)
        assert "assistant tools of the plugin bad left out" in caplog.text
    finally:
        good.release()
        bad.release()


def test_disabling_the_plugin_removes_its_tools(tmp_path):
    before = len(plugin_tools.providers())
    context = Context("prova", tmp_path)
    context.add_assistant_tools(lambda document: [_tool("one")])
    assert len(plugin_tools.providers()) == before + 1
    assert len(context.contributions.assistant) == 1
    assert "prova_one" in [t.spec.name for t in plugin_tools.tools(None)]
    context.release()
    assert len(plugin_tools.providers()) == before
    assert context.contributions.assistant == []
    assert "prova_one" not in [t.spec.name for t in plugin_tools.tools(None)]


def test_a_provider_offering_something_else_is_skipped(tmp_path, caplog):
    context = Context("odd", tmp_path)
    context.add_assistant_tools(lambda document: ["not a tool", _tool("fine")])
    try:
        with caplog.at_level(logging.WARNING):
            names = [t.spec.name for t in plugin_tools.tools(None)]
        assert "odd_fine" in names
        assert "not a PluginTool" in caplog.text
    finally:
        context.release()


def test_the_same_name_twice_keeps_the_first(tmp_path, caplog):
    context = Context("twice", tmp_path)
    context.add_assistant_tools(lambda document: [_tool("x", run=lambda a: {"first": True}),
                                                  _tool("x", run=lambda a: {"second": True})])
    try:
        with caplog.at_level(logging.WARNING):
            mine = [t for t in plugin_tools.tools(None) if t.spec.name == "twice_x"]
        assert len(mine) == 1 and mine[0].run({}) == {"first": True}
        assert "offered twice" in caplog.text
    finally:
        context.release()


def test_a_provider_returning_none_offers_nothing(tmp_path):
    before = [t.spec.name for t in plugin_tools.tools(None)]
    context = Context("empty", tmp_path)
    context.add_assistant_tools(lambda document: None)
    try:
        assert [t.spec.name for t in plugin_tools.tools(None)] == before
    finally:
        context.release()


def test_the_hook_has_one_source():
    assert Context.assistant_hook == plugin_tools.HOOK


# ---------------------------------------------------------------- the session


class _Fake:
    """Scripted replies in order (the last one repeated); ``calls`` keeps (messages, tools) of every request."""

    kind, model, label = "claude", "fake", "Fake"

    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def complete(self, messages, tools=None, on_text=None, cancel=None):
        self.calls.append((list(messages), tools))
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


def _session(replies, document=None, **kw):
    from pyarchinit_photogrammetry.assistant import session as S

    fake = _Fake(replies)
    return S.Assistant(fake, lambda: document, None, language="en", **kw), fake


def _calls(*names_and_args):
    from pyarchinit_photogrammetry.assistant.providers import Reply, ToolCall

    return Reply("", [ToolCall(f"call_{i}", n, a) for i, (n, a) in enumerate(names_and_args)], "tool_calls", {})


def _text(t):
    from pyarchinit_photogrammetry.assistant.providers import Reply

    return Reply(t, [], "end", {})


def test_plugin_tools_need_the_window(tmp_path):
    ran = []
    context = Context("blender-em", tmp_path)
    context.add_assistant_tools(lambda document: [_tool("scene", run=lambda a: ran.append(a) or {"objects": 3})])
    try:
        assistant, fake = _session([_calls(("blender_em_scene", {})), _text("done")])
        assistant.ask("What is in the scene?")
        assert "blender_em_scene" not in [t.name for t in fake.calls[0][1]]
        assert "blender_em_scene" not in fake.calls[0][0][0].content
        result = json.loads([m for m in fake.calls[1][0] if m.role == "tool"][0].content)
        assert "error" in result and ran == []

        assistant, fake = _session([_calls(("blender_em_scene", {"what": "walls"})), _text("done")])
        assistant.ask("What is in the scene?", act=lambda name, arguments: {"ran": True})
        assert "blender_em_scene" in [t.name for t in fake.calls[0][1]]
        assert "blender_em_scene" in fake.calls[0][0][0].content
        assert ran == [{"what": "walls"}]  # run here, not through act
        result = json.loads([m for m in fake.calls[1][0] if m.role == "tool"][0].content)
        assert result == {"objects": 3}
    finally:
        context.release()


def test_a_failing_or_odd_plugin_tool_answers_an_error(tmp_path):
    def boom(arguments):
        raise RuntimeError("Blender is closed")

    context = Context("p", tmp_path)
    context.add_assistant_tools(lambda document: [_tool("boom", run=boom), _tool("odd", run=lambda a: [1, 2])])
    try:
        assistant, fake = _session([_calls(("p_boom", {}), ("p_odd", {})), _text("done")])
        assistant.ask("?", act=lambda name, arguments: {"ran": True})
        results = [json.loads(m.content) for m in fake.calls[1][0] if m.role == "tool"]
        assert results[0] == {"error": "RuntimeError: Blender is closed"}
        assert "error" in results[1] and "list" in results[1]["error"]
    finally:
        context.release()


def test_a_local_frame_tool_keeps_its_coordinates_for_an_external_model(tmp_path):
    from pyarchinit_photogrammetry.core.document import Document

    document = Document(tmp_path / "Rilievo.ppg")
    document.meta["sito"] = "Tell Sultan"
    data = {"location": [1.2, 3.4, 0.5], "ppg_shift": [486298, 2577982, 197], "name": "Tell Sultan wall"}
    context = Context("b", tmp_path)
    context.add_assistant_tools(lambda d: [_tool("local", run=lambda a: dict(data), local_frame=True),
                                           _tool("plain", run=lambda a: dict(data))])
    try:
        assistant, fake = _session([_calls(("b_local", {}), ("b_plain", {})), _text("done")], document)
        assistant.ask("?", act=lambda name, arguments: {"ran": True})
        local, plain = [json.loads(m.content) for m in fake.calls[1][0] if m.role == "tool"]
        assert local == {"location": [1.2, 3.4, 0.5], "name": "Sito A wall"}
        assert plain == {"name": "Sito A wall"}
    finally:
        context.release()


def test_too_long_or_taken_names_are_not_offered(tmp_path, caplog):
    long_ = Context("x", tmp_path / "x")
    long_.add_assistant_tools(lambda document: [_tool("a" * 70), _tool("ok")])
    taken = Context("dem", tmp_path / "dem")  # dem + statistics = dem_statistics, a tool of the program
    taken.add_assistant_tools(lambda document: [_tool("statistics", run=lambda a: {"mine": True})])
    try:
        assistant, fake = _session([_text("done")])
        with caplog.at_level(logging.WARNING):
            assistant.ask("?", act=lambda name, arguments: {"ran": True})
        names = [t.name for t in fake.calls[0][1]]
        assert "x_ok" in names
        assert "x_" + "a" * 70 not in names
        assert names.count("dem_statistics") == 1  # the program's own
        assert next(t for t in fake.calls[0][1] if t.name == "dem_statistics").description != "the tool statistics"
        assert "longer than 64" in caplog.text and "dem_statistics" in caplog.text
    finally:
        long_.release()
        taken.release()


def test_a_plugin_tool_raises_the_round_cap(tmp_path):
    context = Context("r", tmp_path)
    context.add_assistant_tools(lambda document: [_tool("step", run=lambda a: {"ok": a.get("i")}, rounds=40)])
    try:
        replies = [_calls(("r_step", {"i": i})) for i in range(12)] + [_text("done")]
        assistant, fake = _session(replies)
        assert assistant.max_tool_rounds == 8
        turn = assistant.ask("?", act=lambda name, arguments: {"ran": True})
        assert turn.text == "done"
        assert len(fake.calls) == 13
        assert all(tools for _, tools in fake.calls[:13])  # tools offered in every round, the 13th too
        # without the window the plugin's rounds do not count: the program's own limit holds
        assistant, fake = _session([_calls(("dem_statistics", {"i": i})) for i in range(12)] + [_text("done")])
        assistant.ask("?")
        assert len(fake.calls) == 9
    finally:
        context.release()


def test_names_with_other_characters_are_not_offered(tmp_path, caplog):
    context = Context("c", tmp_path)
    context.add_assistant_tools(lambda document: [_tool("scene read"), _tool("scène"), _tool("a.b"), _tool("ok-dash")])
    try:
        assistant, fake = _session([_text("done")])
        with caplog.at_level(logging.WARNING):
            assistant.ask("?", act=lambda name, arguments: {"ran": True})
        names = [t.name for t in fake.calls[0][1]]
        assert "c_ok-dash" in names
        assert not {"c_scene read", "c_scène", "c_a.b"} & set(names)
        assert "only letters, digits" in caplog.text and "c_a.b" in caplog.text
    finally:
        context.release()
