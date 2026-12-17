"""Plugins add tools to the assistant (:mod:`pyarchinit_photogrammetry.assistant.plugin_tools`)."""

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
        assert Context.assistant_hook == 1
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
        assert "bad" in caplog.text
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
