"""The GPT-Live protocol of Jarvis, without Qt: the events are those recorded in a real conversation."""
import json
import threading

from pyarchinit_photogrammetry.assistant import live, plugin_tools
from pyarchinit_photogrammetry.assistant.providers import ToolSpec


def conversation(run_tool=lambda name, args: {"marker": 7}, spawn=None):
    sent, seen = [], []
    c = live.Conversation(sent.append, run_tool, lambda kind, value=None: seen.append((kind, value)),
                          spawn=spawn or (lambda work: work()))
    return c, sent, seen


def call(call_id, name, arguments="{}"):
    return {"type": "response.event", "delegation_id": "d1", "event": {
        "type": "response.output_item.done",
        "item": {"type": "function_call", "call_id": call_id, "name": name, "arguments": arguments}}}


DONE = {"type": "response.event", "delegation_id": "d1", "event": {"type": "response.completed", "response": {}}}
STARTED = {"type": "session.started", "session": {"id": "live_1"}}


def test_the_session_start_message():
    message = live.start("gpt-6-luna", "marin", [{"type": "function", "name": "markers"}], "istruzioni")
    assert message["type"] == "session.start"
    assert message["session"]["model"] == "gpt-live-1.2" and message["session"]["instructions"] == "istruzioni"
    assert message["session"]["audio"] == {"format": {"type": "audio/pcm", "rate": 24000},
                                           "output": {"voice": "marin"}}
    assert message["session"]["delegation"] == {"type": "responses", "responses": {
        "model": "gpt-6-luna", "instructions": "istruzioni", "tool_choice": "auto",
        "tools": [{"type": "function", "name": "markers"}]}}


def test_tools_are_the_reads_the_actions_and_the_plugins_ones_that_openai_accepts():
    def provider(document):
        spec = lambda n: ToolSpec(n, "d", {"type": "object", "properties": {}})
        return [plugin_tools.PluginTool(spec(n), lambda a: {}, changes=False) for n in ("ok_tool", "x" * 80)]

    entry = plugin_tools.register(provider, owner="p")
    try:
        specs, plugins = live.tools(object())
    finally:
        plugin_tools.unregister(entry)
    names = [s["name"] for s in specs]
    assert {"project_summary", "markers", "guide_search", "act_build", "act_run_script", "foto", "p_ok_tool"} <= set(names)
    assert all(len(n) <= 64 for n in names) and len(names) == len(set(names)) and list(plugins) == ["p_ok_tool"]
    assert all(s["type"] == "function" and s["parameters"]["type"] == "object" for s in specs)


def test_audio_goes_only_after_the_session_started():
    c, sent, seen = conversation()
    c.audio(b"\x01\x00")
    assert not sent
    c.receive(STARTED)
    c.audio(b"\x01\x00")
    assert sent == [{"type": "session.input_audio.append", "audio": "AQA="}] and seen[0] == ("started", None)


def test_audio_and_transcripts_coming_back():
    c, _, seen = conversation()
    c.receive({"type": "session.output_audio.delta", "delta": "AQA="})
    c.receive({"type": "session.input_transcript.delta", "delta": "Ciao "})
    c.receive({"type": "session.output_transcript.delta", "delta": "Eccomi"})
    c.receive({"type": "error", "error": {"message": "limite"}})
    c.receive({"type": "session.closed", "reason": "expired"})
    assert seen == [("audio", b"\x01\x00"), ("heard", "Ciao "), ("said", "Eccomi"), ("error", "limite"),
                    ("closed", "expired")]


def test_the_outputs_go_after_the_response_is_completed_once():
    ran = []
    c, sent, seen = conversation(lambda name, args: ran.append((name, args)) or {"n": len(ran)})
    c.receive(call("a", "markers"))
    c.receive(call("b", "dem_statistics", '{"chunk": "uno"}'))
    c.pump()
    assert ran == [("markers", {}), ("dem_statistics", {"chunk": "uno"})] and not sent
    c.receive(DONE)
    c.pump()
    assert [m["type"] for m in sent] == ["response.item.create", "response.item.create", "response.create"]
    assert sent[0]["item"] == {"type": "function_call_output", "call_id": "a", "output": '{"n": 1}'}
    c.receive(DONE)  # the answer that follows has no calls: nothing more to send
    c.pump()
    assert len(sent) == 3 and ("working", "markers") in seen


def test_a_slow_tool_is_waited_for():
    later = []
    c, sent, _ = conversation(spawn=later.append)
    c.receive(call("a", "markers"))
    c.receive(DONE)
    c.pump()
    assert not sent
    later.pop()()
    c.pump()
    assert [m["type"] for m in sent] == ["response.item.create", "response.create"]


def test_bad_arguments_failures_and_long_results_become_outputs():
    def run(name, args):
        if name == "rotto":
            raise RuntimeError("guasto")
        return {"testo": "a" * 50000}

    c, sent, _ = conversation(run)
    for message in (call("a", "x", "{storto"), call("b", "rotto"), call("c", "lungo"), DONE):
        c.receive(message)
    c.pump()
    outputs = [m["item"]["output"] for m in sent if m["type"] == "response.item.create"]
    assert "error" in outputs[0] and "guasto" in outputs[1]
    assert len(outputs[2]) < 21000 and json.loads(outputs[2])["tagliato"]


def test_after_close_nothing_is_sent_or_run():
    later = []
    c, sent, _ = conversation(spawn=later.append)
    c.receive(STARTED)
    c.receive(call("a", "markers"))
    c.receive(DONE)
    c.close()
    assert sent == [{"type": "session.close"}]
    later.pop()()
    c.pump()
    c.audio(b"\0\0")
    assert len(sent) == 1 and c.cancelled()


def test_tools_run_one_after_the_other_in_the_order_asked():
    order, done = [], threading.Event()

    def run(name, args):
        order.append(name)
        if len(order) == 3:
            done.set()
        return {}

    c = live.Conversation(lambda m: None, run, lambda kind, value=None: None)
    for name in ("uno", "due", "tre"):
        c.receive(call(name, name))
    assert done.wait(5) and order == ["uno", "due", "tre"]
    c.close()


def delegated(message, delegation):
    return {**message, "delegation_id": delegation}


def test_two_delegations_are_answered_each_on_its_own():
    later = []
    c, sent, _ = conversation(spawn=later.append)
    c.receive(delegated(call("a", "act_build"), "d1"))
    c.receive(delegated(DONE, "d1"))
    c.receive(delegated(call("b", "markers"), "d2"))
    c.receive(delegated(DONE, "d2"))
    assert len(later) == 2  # a read never waits behind an action and its card
    later[1]()
    c.pump()
    assert [m["item"]["call_id"] for m in sent if m["type"] == "response.item.create"] == ["b"]
    later[0]()
    c.pump()
    assert [m["item"]["call_id"] for m in sent if m["type"] == "response.item.create"] == ["b", "a"]
    assert [m["type"] for m in sent].count("response.create") == 2


def test_the_language_of_the_answers_is_chosen_apart_from_the_one_spoken():
    english = live.instructions("it", "en")
    assert "Rispondi sempre in inglese" in english and "Sei Jarvis" in english
    assert "Rispondi sempre in italiano" in live.instructions("it", "it")
    assert "Always answer in Arabic" in live.instructions("en", "ar")
    assert live.instructions("it", "boh") == live.instructions("it", "it")
