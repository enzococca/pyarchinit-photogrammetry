"""Language-model providers of the assistant.

Two shapes: the OpenAI chat-completions API (local servers - LM Studio, llama.cpp, Ollama, Unsloth - on this
computer only, or OpenAI itself with a key) and Claude through the ``anthropic`` SDK. Both stream: ``complete``
hands each text delta to ``on_text`` and, as soon as ``cancel()`` is true (checked every 0.1 s, also while the
model is still thinking), stops and returns what was received with ``stop="end"``.

Requests to this computer never go through a proxy and no request follows a redirect: the text of a local model
never leaves the computer, and a key never reaches another host.
"""
from __future__ import annotations

import ast
import http.client
import ipaddress
import json
import logging
import queue
import re
import socket
import threading
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Protocol, runtime_checkable

log = logging.getLogger(__name__)

DEFAULT_CLAUDE = "claude-opus-5-5"
CLAUDE_CHOICES = ("claude-opus-5-5", "claude-opus-5")
OPENAI_URL = "https://api.openai.com/v1"
# the AI service of PCSS (Poznan Supercomputing and Networking Center): open models behind OpenAI's API
PCSS_URL = "https://llm.hpc.psnc.pl/v1"
PCSS_DEFAULT = "Qwen4-35B-A3B"  # the best of the service in the evaluation (docs/gui/assistant.md)
# of one answer of a PCSS model, its reasoning included: room to think, but a model that loops (one did for over
# 40 MB in an evaluation) stops before it eats the quota of the account
PCSS_MAX_TOKENS = 16384
# models of a service that do not chat: embeddings, rerankers, speech, images, OCR
_NOT_CHAT = re.compile(r"(?i)embed|rerank|whisper|image|ocr|tts|speech|audio|guard|\bbge\b|bge-|\be5\b|multilingual-e5")
REMOTE_NAMES = {"openai": "OpenAI", "pcss": "PCSS"}
LOCAL_SERVERS = {"lmstudio": "http://127.0.0.1:1234/v1", "llama.cpp": "http://127.0.0.1:8080/v1",
                 "ollama": "http://127.0.0.1:11434/v1", "unsloth": "http://127.0.0.1:8000/v1"}
MAX_TOKENS = 8192  # of one Claude answer, and of one answer of a local model (one that repeats itself never ends)
STOPS = ("end", "tool_calls", "length", "refusal")
CANCEL_POLL = 0.1  # seconds between two looks at cancel()


@dataclass
class ToolSpec:
    """A tool the model may call: ``parameters`` is a JSON schema of type object; ``acts``: the tool changes the
    project or the window (an action of :mod:`.actions`), offered only when the session has a window to act in."""
    name: str
    description: str
    parameters: dict
    acts: bool = False


@dataclass
class ToolCall:
    """A call asked by the model. Arguments that are not a JSON object arrive as ``{"_invalid_json": raw}``.
    ``from_text``: the model wrote the call in its text instead of making it (:func:`text_tool_calls`)."""
    id: str
    name: str
    arguments: dict
    from_text: bool = False


@dataclass
class Message:
    """One message of the conversation: role "system", "user", "assistant" or "tool" (a tool result: ``content``
    is JSON text, ``tool_call_id`` names the call and ``error`` marks a failed call)."""
    role: str
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str | None = None
    error: bool = False


@dataclass
class Reply:
    """An answer: ``stop`` is "end", "tool_calls", "length" or "refusal"."""
    text: str
    tool_calls: list[ToolCall]
    stop: str
    usage: dict


# (address, model) of those that take function tools only with reasoning switched off (OpenAI's newer models in
# chat completions say so with a 400): remembered for the run, so only the first request is refused
_NO_EFFORT: set[tuple[str, str]] = set()


class ProviderError(Exception):
    """A provider cannot answer (address refused, server down or cut off, key missing or rejected)."""


class ContextOverflow(ProviderError):
    """The request is longer than the context of the model (a server's HTTP 400 that says so). ``tokens``: the
    size of the context the server named, None when it did not."""

    def __init__(self, message: str, tokens: int | None = None):
        super().__init__(message)
        self.tokens = tokens


# how servers say the request does not fit: llama.cpp "exceeds the available context size (32768 tokens)",
# LM Studio "...context length of 4096...", "...the context overflows...", OpenAI "context_length_exceeded"
_OVERFLOW = re.compile(r"context[ _](size|length|window)|exceeds the available context|context overflows|n_ctx",
                       re.IGNORECASE)
_CONTEXT_TOKENS = re.compile(r"context[ _](?:size|length|window)[^0-9]{0,20}?(\d[\d,.]*)|n_ctx\D{0,5}(\d+)",
                             re.IGNORECASE)


def context_overflow(detail: str, where: str) -> ContextOverflow | None:
    """A :class:`ContextOverflow` when the error text ``detail`` of an HTTP 400 says the context is exceeded."""
    if not detail or not _OVERFLOW.search(detail):
        return None
    m = _CONTEXT_TOKENS.search(detail)
    tokens = None
    if m:
        digits = re.sub(r"\D", "", m.group(1) or m.group(2) or "")
        tokens = int(digits) if digits else None
    return ContextOverflow(f"{where} ha risposto 400: {detail}", tokens)


@runtime_checkable
class Provider(Protocol):
    kind: str   # "local" | "claude" | "openai" | "pcss"
    model: str
    label: str  # shown in the pane

    def complete(self, messages: list[Message], tools: list[ToolSpec] | None = None,
                 on_text: Callable[[str], None] | None = None,
                 cancel: Callable[[], bool] | None = None) -> Reply: ...

    def list_models(self) -> list[str]: ...

    def check(self) -> str: ...


def is_loopback(url: str) -> bool:
    """True when ``url`` is an http(s) address of this computer (localhost or a loopback address)."""
    try:
        parsed = urllib.parse.urlparse(url)
        host = parsed.hostname
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https") or not host:
        return False
    if "@" in parsed.netloc or "\\" in parsed.netloc:  # userinfo: parsers disagree on the host
        return False
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.split("%")[0]).is_loopback
    except ValueError:
        return False


def _ssl_context():
    from ..updates import _ssl_context as context

    return context()


def _address(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    return parsed.netloc or url


def _server_name(base_url: str) -> str:
    for name, url in LOCAL_SERVERS.items():
        if url.rstrip("/") == base_url:
            return name
    return _address(base_url)


def _cancelled(cancel: Callable[[], bool] | None) -> bool:
    if cancel is None:
        return False
    try:
        return bool(cancel())
    except Exception:  # a broken callback never stops the answer
        log.debug("cancel() ha sollevato un errore", exc_info=True)
        return False


class _Cancelled(Exception):
    """Raised inside a reply being read when ``cancel()`` became true."""


class _Whole(Exception):
    """A server that answered with one JSON body instead of a stream: the body, out of the line reader."""

    def __init__(self, body: bytes):
        super().__init__("whole")
        self.body = body


class _Sockets:
    """The sockets of one request, so that a cancel can shut them down (the server sees the client gone)."""

    def __init__(self):
        self._socks: list = []
        self._lock = threading.Lock()
        self._shut = False

    def add(self, sock):
        with self._lock:
            self._socks.append(sock)
            if self._shut:
                self._close(sock)

    def shutdown(self):
        with self._lock:
            self._shut = True
            for sock in self._socks:
                self._close(sock)

    @staticmethod
    def _close(sock):
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


def _tracked(base, sockets: _Sockets):
    class Tracked(base):
        def connect(self):
            super().connect()
            sockets.add(self.sock)

    return Tracked


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Redirects refused: the answer that redirects reaches the caller as the HTTP error it is."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class _HTTP(urllib.request.HTTPHandler):
    def __init__(self, sockets: _Sockets):
        super().__init__()
        self._sockets = sockets

    def http_open(self, req):
        return self.do_open(_tracked(http.client.HTTPConnection, self._sockets), req)


class _HTTPS(urllib.request.HTTPSHandler):
    def __init__(self, sockets: _Sockets):
        super().__init__(context=_ssl_context())
        self._sockets = sockets

    def https_open(self, req):
        return self.do_open(_tracked(http.client.HTTPSConnection, self._sockets), req, context=self._context)


class _Partial:
    """What an answer has received so far: kept when it is cancelled."""

    def __init__(self):
        self.text: list[str] = []
        self.usage: dict = {}

    def reply(self) -> Reply:
        return Reply("".join(self.text), [], "end", self.usage)


class OpenAICompatible:
    """The chat-completions API of OpenAI: a local server (loopback only, key optional), OpenAI or the AI service of
    PCSS (with a key). Open models (local and PCSS) may write their tool calls in the text: they are read there."""

    def __init__(self, base_url: str, model: str, api_key: str | None = None, timeout: float = 120.0,
                 kind: str | None = None):
        self.base_url = base_url.rstrip("/")
        self.kind = kind or ("local" if api_key is None else "openai")
        if not is_loopback(self.base_url):
            if api_key is None:
                raise ProviderError("solo indirizzi di questo computer senza chiave")
            if self.kind == "local":
                raise ProviderError("un server locale deve essere su questo computer")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        self._text_replies = 0  # replies whose calls were read from the text

    @property
    def label(self) -> str:
        if self.kind == "local":
            return f"Locale · {_server_name(self.base_url)} · {self.model}"
        return f"{REMOTE_NAMES.get(self.kind, 'OpenAI')} · {self.model}"

    # HTTP
    def _opener(self, sockets: _Sockets):
        handlers = [_NoRedirect(), _HTTP(sockets), _HTTPS(sockets)]
        if is_loopback(self.base_url):  # never through a proxy: the text stays on this computer
            handlers.insert(0, urllib.request.ProxyHandler({}))
        return urllib.request.build_opener(*handlers)

    def _open(self, path: str, body: dict | None = None, stream: bool = False, sockets: _Sockets | None = None):
        url = f"{self.base_url}{path}"
        headers = {"Accept": "text/event-stream" if stream else "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
        try:
            return self._opener(sockets or _Sockets()).open(request, timeout=self.timeout)
        except urllib.error.HTTPError as exc:
            try:
                detail = exc.read().decode("utf-8", "replace").strip()[:300]
            except Exception:
                detail = ""
            if exc.code in (401, 403):
                raise ProviderError(f"{_address(url)}: chiave non valida o senza permesso ({exc.code})") from exc
            overflow = context_overflow(detail, _address(url)) if exc.code in (400, 413) else None
            if overflow is not None:
                raise overflow from exc
            raise ProviderError(f"{_address(url)} ha risposto {exc.code}: {detail or exc.reason}") from exc
        except (urllib.error.URLError, OSError, http.client.HTTPException, ValueError) as exc:
            reason = getattr(exc, "reason", exc)
            raise ProviderError(f"{_address(url)} non risponde: {reason}") from exc

    def _broken(self, exc: Exception) -> ProviderError:
        """A transport error after the request was sent, in the words of the engine."""
        if isinstance(exc, (TimeoutError, socket.timeout)):
            return ProviderError(f"{_address(self.base_url)} non risponde: {exc}")
        return ProviderError(f"{_address(self.base_url)}: risposta interrotta ({exc})")

    # messages
    @staticmethod
    def _message(message: Message) -> dict:
        if message.role == "tool":
            return {"role": "tool", "tool_call_id": message.tool_call_id, "content": message.content}
        out: dict = {"role": message.role, "content": message.content}
        if message.role == "assistant" and message.tool_calls:
            out["tool_calls"] = [{"id": call.id, "type": "function",
                                  "function": {"name": call.name,
                                               "arguments": json.dumps(call.arguments, ensure_ascii=False)}}
                                 for call in message.tool_calls]
        return out

    @staticmethod
    def _tool(tool: ToolSpec) -> dict:
        return {"type": "function",
                "function": {"name": tool.name, "description": tool.description, "parameters": tool.parameters}}

    def complete(self, messages: list[Message], tools: list[ToolSpec] | None = None,
                 on_text: Callable[[str], None] | None = None,
                 cancel: Callable[[], bool] | None = None) -> Reply:
        """One answer. A local model that writes its tool calls as JSON in the text instead of making them (small
        models do) gets them read from the text: the reply then has those calls, ``from_text`` set, and its text
        without the JSON (:func:`text_tool_calls`)."""
        reply = self._complete(messages, tools, on_text, cancel)
        if self.kind in ("local", "pcss") and tools and not reply.tool_calls and reply.stop == "end" and not _cancelled(cancel):
            self._text_replies += 1  # ids unique over the conversation: text_<reply>_<i>
            calls, rest = text_tool_calls(reply.text, prefix=f"text_{self._text_replies}")
            if calls:
                return Reply(rest, calls, "tool_calls", reply.usage)
        return reply

    def _complete(self, messages: list[Message], tools: list[ToolSpec] | None,
                  on_text: Callable[[str], None] | None, cancel: Callable[[], bool] | None) -> Reply:
        sent = [m for m in messages if not (m.role == "user" and not m.content.strip())]
        body: dict = {"model": self.model, "messages": [self._message(m) for m in sent], "stream": True}
        if self.kind == "local":  # a small model can repeat itself for ever: the answer is cut ("length")
            body["max_tokens"] = MAX_TOKENS
        elif self.kind == "pcss":  # so can an open model on the service, at the cost of the account's tokens
            body["max_tokens"] = PCSS_MAX_TOKENS
        if tools:
            body["tools"] = [self._tool(t) for t in tools]
            body["tool_choice"] = "auto"
            if (self.base_url, self.model) in _NO_EFFORT:
                body["reasoning_effort"] = "none"
        # The request is read in a thread of its own and its lines handed over a queue: this thread looks at
        # cancel() every CANCEL_POLL seconds whatever the socket does. Shutting the socket down from another thread
        # does not wake a blocked recv() on Windows: waiting for it made a cancel last until the server answered.
        sockets, partial = _Sockets(), _Partial()
        items: queue.Queue = queue.Queue()
        stop = threading.Event()

        def ask():
            try:
                return self._open("/chat/completions", body, stream=True, sockets=sockets)
            except ProviderError as exc:
                if not tools or "reasoning_effort" in body or "reasoning_effort" not in str(exc):
                    raise
                body["reasoning_effort"] = "none"
                response = self._open("/chat/completions", body, stream=True, sockets=sockets)
                _NO_EFFORT.add((self.base_url, self.model))
                return response

        def read():
            try:
                response = ask()
                try:
                    if "json" in (response.headers.get("Content-Type") or ""):  # a server that does not stream
                        items.put(("whole", response.read()))
                        return
                    for raw in response:
                        if stop.is_set():
                            return
                        items.put(("line", raw))
                    items.put(("end", None))
                finally:
                    response.close()
            except BaseException as exc:  # handed to the caller's thread
                if not stop.is_set():
                    items.put(("error", exc))

        def lines():
            while True:
                try:
                    kind, item = items.get(timeout=CANCEL_POLL)
                except queue.Empty:
                    kind, item = "wait", None
                if kind in ("wait", "line", "error") and _cancelled(cancel):
                    raise _Cancelled
                if kind == "wait":
                    continue
                if kind == "error":
                    raise item
                if kind == "end":
                    return
                if kind == "whole":
                    raise _Whole(item)
                yield item

        threading.Thread(target=read, name="assistant-openai", daemon=True).start()
        try:
            try:
                return self._stream(lines(), on_text, cancel, partial)
            except _Whole as whole:
                return self._whole(json.loads(whole.body), on_text)
        except _Cancelled:
            return partial.reply()
        except ProviderError:
            raise
        except (OSError, http.client.HTTPException, ValueError) as exc:
            raise self._broken(exc) from exc
        finally:
            stop.set()
            sockets.shutdown()  # the server sees the client gone; the reader thread ends on its own

    def _stream(self, response, on_text, cancel, partial: _Partial) -> Reply:
        calls: dict[int, dict] = {}
        finish = None
        done = False
        for raw in response:
            if _cancelled(cancel):
                return partial.reply()
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                done = True
                break
            try:
                chunk = json.loads(payload)
            except json.JSONDecodeError:
                log.debug("SSE non JSON: %s", payload[:200])
                continue
            if chunk.get("error"):
                raise ProviderError(f"{_address(self.base_url)}: {chunk['error']}")
            if chunk.get("usage"):
                partial.usage = _openai_usage(chunk["usage"])
            for choice in chunk.get("choices") or []:
                delta = choice.get("delta") or {}
                piece = delta.get("content")
                if piece:
                    partial.text.append(piece)
                    if on_text is not None:
                        on_text(piece)
                for position, call in enumerate(delta.get("tool_calls") or []):
                    slot = calls.setdefault(call.get("index", position), {"id": "", "name": "", "arguments": ""})
                    slot["id"] = call.get("id") or slot["id"]
                    function = call.get("function") or {}
                    slot["name"] = function.get("name") or slot["name"]
                    arguments = function.get("arguments")
                    if isinstance(arguments, dict):  # some servers send the object at once
                        arguments = json.dumps(arguments)
                    slot["arguments"] += arguments or ""
                if choice.get("finish_reason"):
                    finish = choice["finish_reason"]
            if _cancelled(cancel):
                return partial.reply()
        if not done and finish is None:
            raise ProviderError(f"{_address(self.base_url)}: risposta interrotta prima della fine")
        tool_calls = [_tool_call(calls[i], i) for i in sorted(calls)]
        return Reply("".join(partial.text), tool_calls, _openai_stop(finish, tool_calls), partial.usage)

    def _whole(self, data: dict, on_text) -> Reply:
        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        text = message.get("content") or ""
        if text and on_text is not None:
            on_text(text)
        calls = [{"id": c.get("id") or "", "name": (c.get("function") or {}).get("name") or "",
                  "arguments": (c.get("function") or {}).get("arguments") or ""}
                 for c in message.get("tool_calls") or []]
        for slot in calls:
            if isinstance(slot["arguments"], dict):
                slot["arguments"] = json.dumps(slot["arguments"])
        tool_calls = [_tool_call(slot, i) for i, slot in enumerate(calls)]
        return Reply(text, tool_calls, _openai_stop(choice.get("finish_reason"), tool_calls),
                     _openai_usage(data.get("usage") or {}))

    def list_models(self) -> list[str]:
        response = self._open("/models")
        try:
            data = json.loads(response.read())
        except (ValueError, OSError, http.client.HTTPException) as exc:
            raise ProviderError(f"{_address(self.base_url)}: elenco dei modelli illeggibile ({exc})") from exc
        finally:
            response.close()
        if not isinstance(data, dict):
            raise ProviderError(f"{_address(self.base_url)}: elenco dei modelli illeggibile")
        models = [m["id"] for m in data.get("data") or [] if isinstance(m, dict) and m.get("id")]
        if self.kind == "pcss":  # the service lists its embeddings, speech and image models too
            models = [m for m in models if not _NOT_CHAT.search(m)]
        return models

    def check(self) -> str:
        return f"ok: {len(self.list_models())} modelli"


# a JSON block written as text: fenced (```json, ```python, ``` ...) or inside <tool_call> tags, else any object in the text
_FENCED = re.compile(r"(?:<tool_call>\s*)?^[ \t]*```[\w-]*[ \t]*\n(?P<body>.*?)^[ \t]*```[ \t]*$(?:\s*</tool_call>)?",
                     re.MULTILINE | re.DOTALL)
_TAGGED = re.compile(r"<tool_call>\s*(?P<body>.*?)\s*</tool_call>", re.DOTALL)
_TOOL_NAME = re.compile(r"^[A-Za-z_][\w.\-]*$")
# the XML of Qwen3-Coder: <tool_call><function=NAME><parameter=KEY>VALUE</parameter>...</function></tool_call>, from
# the start of a line; Qwen models also drop the opener, double </function> or leave a stray </tool_call>
_CLOSER = r"(?:</function>|</tool_call>)"
_XML_CALL = re.compile(r"^[ \t]*(?:<tool_call>\s*)?<function=(?P<name>[^>\n]*)>"
                       r"(?P<body>(?:\s*<parameter=[^>\n]*>.*?</parameter>)*)\s*" + _CLOSER + r"(?:\s*" + _CLOSER + r")*",
                       re.MULTILINE | re.DOTALL)
_XML_PARAMETER = re.compile(r"<parameter=(?P<key>[^>\n]*)>(?P<value>.*?)</parameter>", re.DOTALL)


def _as_call(value) -> tuple[str, dict] | None:
    """(name, arguments) when ``value`` has the shape of a tool call: ``{"name": ..., "arguments": {...}}`` (also
    "parameters", arguments as JSON text, or the OpenAI ``{"function": {...}}``); None for any other JSON."""
    if not isinstance(value, dict):
        return None
    if isinstance(value.get("function"), dict) and "name" not in value:
        if set(value) - {"function", "type", "id"}:  # the OpenAI shape: nothing else around the function
            return None
        value = value["function"]
    name = value.get("name")
    key = "arguments" if "arguments" in value else "parameters" if "parameters" in value else None
    if not isinstance(name, str) or not _TOOL_NAME.match(name) or key is None:
        return None
    if set(value) - {"name", "arguments", "parameters", "type", "id"}:
        return None
    arguments = value[key]
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments) if arguments.strip() else {}
        except json.JSONDecodeError:
            return None
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        return None
    try:  # a Python literal may hold what JSON cannot (bytes, sets, tuples as keys): such a block is not a call
        json.dumps(arguments)
    except (TypeError, ValueError):
        return None
    return name, arguments


def _xml_call(match: re.Match) -> tuple[str, dict] | None:
    """(name, arguments) of a call written in the XML of Qwen3-Coder; None when the name is not a tool name. A value
    loses one newline at each end and is decoded as JSON when it is JSON (numbers, lists, objects), else kept as
    written."""
    name = match.group("name").strip()
    if not _TOOL_NAME.match(name):
        return None
    arguments: dict = {}
    for parameter in _XML_PARAMETER.finditer(match.group("body")):
        key, value = parameter.group("key").strip(), parameter.group("value")
        if not key:
            return None
        value = value[1:] if value.startswith("\n") else value
        value = value[:-1] if value.endswith("\n") else value
        try:
            arguments[key] = json.loads(value)
        except (json.JSONDecodeError, ValueError):
            arguments[key] = value
    return name, arguments


def _calls_in(body: str) -> list[tuple[str, dict]] | None:
    """The calls of a JSON text (or a Python literal) that is only tool calls (one object, or a list of them); None
    otherwise."""
    try:
        value = json.loads(body)
    except (json.JSONDecodeError, ValueError):
        try:  # a block written as a Python literal (None, True, single quotes): small models do
            value = ast.literal_eval(body.strip())
        except Exception:  # noqa: BLE001 - not a literal, or one that cannot be built ({[1]: 2}): it stays text
            return None
    items = value if isinstance(value, list) else [value]
    calls = [_as_call(v) for v in items]
    return calls if items and all(c is not None for c in calls) else None


def text_tool_calls(text: str, prefix: str = "text") -> tuple[list[ToolCall], str]:
    """The tool calls a model wrote as JSON (or as Qwen's XML) in ``text`` and the text without them; their ids ``<prefix>_<i>``.

    What counts as a call: a fenced block (```json, ```python, ``` ...) or a ``<tool_call>`` block whose whole content
    is one call or a list of calls, or - when there is no such block - a line on its own from which the JSON of the
    calls starts. A block or a line of its own counts EVEN INSIDE PROSE ("Controllo.\n```json {...}```\nHo letto:
    ..."): a deliberate choice, small local models (Qwen2.5-Coder) write their calls exactly so. A call is JSON (or a
    Python literal) with exactly the shape ``{"name": ..., "arguments": {...}}`` ("parameters" too, arguments as JSON
    text, or the OpenAI ``{"function": {...}}``) whose arguments are JSON; any other JSON stays text, and so does a
    call written in the middle of a sentence. The XML of Qwen3-Coder counts too, from the start of a line:
    ``<tool_call><function=NAME><parameter=KEY>VALUE</parameter>...</function></tool_call>``, with or without the
    opener and with closers doubled or stray, only parameters inside (:func:`_xml_call`). The name is not checked here: an unknown tool reaches the tools, which
    answer it as they answer a real call."""
    text = text or ""
    found: list[tuple[str, dict]] = []
    spans: list[tuple[int, int]] = []
    blocks: list[tuple[int, list[tuple[str, dict]]]] = []
    for pattern in (_FENCED, _TAGGED, _XML_CALL):
        for m in pattern.finditer(text):
            if any(a <= m.start() < b for a, b in spans):
                continue
            if pattern is _XML_CALL:
                call = _xml_call(m)
                calls = [call] if call else None
            else:
                calls = _calls_in(m.group("body"))
            if calls:
                blocks.append((m.start(), calls))
                spans.append(m.span())
    for _, calls in sorted(blocks, key=lambda block: block[0]):  # in the order they were written
        found += calls
    if not found:  # bare: the whole answer (or its lines from the first "{" or "[") is the JSON of the calls
        stripped = text.strip()
        for start in (0, *(i + 1 for i, ch in enumerate(stripped) if ch == "\n")):
            head = stripped[start:].lstrip()
            if head[:1] not in ("{", "["):
                continue
            try:
                value, end = json.JSONDecoder().raw_decode(head)
            except (json.JSONDecodeError, ValueError):
                continue
            items = value if isinstance(value, list) else [value]
            calls = [_as_call(v) for v in items]
            if items and all(c is not None for c in calls):
                found = calls
                offset = text.index(stripped) + start + (len(stripped[start:]) - len(head))
                spans.append((offset, offset + end))
                break
    if not found:
        return [], text
    rest = text
    for a, b in sorted(spans, reverse=True):
        rest = rest[:a] + rest[b:]
    calls = [ToolCall(f"{prefix}_{i}", name, arguments, from_text=True) for i, (name, arguments) in enumerate(found)]
    return calls, rest.strip()


def _arguments(raw: str) -> dict:
    """The arguments of a tool call: a JSON object, else ``{"_invalid_json": raw}`` for the session to answer."""
    if not raw.strip():
        return {}
    try:
        arguments = json.loads(raw)
    except json.JSONDecodeError:
        return {"_invalid_json": raw}
    return arguments if isinstance(arguments, dict) else {"_invalid_json": raw}


def _tool_call(slot: dict, position: int) -> ToolCall:
    return ToolCall(slot["id"] or f"call_{position}", slot["name"], _arguments(slot["arguments"]))


def _openai_stop(finish: str | None, tool_calls: list[ToolCall]) -> str:
    if tool_calls or finish in ("tool_calls", "function_call"):
        return "tool_calls"
    return {"length": "length", "content_filter": "refusal"}.get(finish or "", "end")


def _openai_usage(usage: dict) -> dict:
    return {"input_tokens": usage.get("prompt_tokens", 0), "output_tokens": usage.get("completion_tokens", 0)}


CLAUDE_STOPS = {"tool_use": "tool_calls", "max_tokens": "length", "model_context_window_exceeded": "length",
                "refusal": "refusal"}


class Claude:
    """Claude through the ``anthropic`` SDK, with prompt caching on the system text and on the tools.

    The SDK tries a failed request once more: an endpoint that never answers fails after about twice ``timeout``
    plus its back-off."""

    kind = "claude"

    def __init__(self, model: str = DEFAULT_CLAUDE, api_key: str | None = None, base_url: str | None = None,
                 timeout: float = 120.0):
        try:
            import anthropic
        except ImportError as exc:
            raise ProviderError("manca la libreria anthropic: installa l'extra assistant "
                                "(pip install \"pyarchinit-photogrammetry[assistant]\")") from exc
        if api_key is None:
            from .keys import get_key

            api_key = get_key("claude")
        if not api_key:
            raise ProviderError("manca la chiave di Claude (ANTHROPIC_API_KEY o il portachiavi)")
        self._anthropic = anthropic
        self.model = model or DEFAULT_CLAUDE
        self.base_url = base_url
        self.max_tokens = MAX_TOKENS
        self.client = anthropic.Anthropic(api_key=api_key, base_url=base_url, timeout=timeout, max_retries=1)

    @property
    def label(self) -> str:
        return f"Claude · {self.model}"

    @staticmethod
    def _request(messages: list[Message], tools: list[ToolSpec] | None) -> dict:
        system = "\n\n".join(m.content for m in messages if m.role == "system" and m.content)
        turns: list[dict] = []
        for message in messages:
            if message.role == "system":
                continue
            if message.role == "tool":
                result = {"type": "tool_result", "tool_use_id": message.tool_call_id, "content": message.content}
                if message.error:
                    result["is_error"] = True
                role, blocks = "user", [result]
            elif message.role == "assistant":
                role = "assistant"
                blocks = [{"type": "text", "text": message.content}] if message.content else []
                blocks += [{"type": "tool_use", "id": c.id, "name": c.name, "input": c.arguments}
                           for c in message.tool_calls]
            else:  # an empty user text is refused by the API: skipped
                role, blocks = "user", [{"type": "text", "text": message.content}] if message.content.strip() else []
            if not blocks:
                continue
            if turns and turns[-1]["role"] == role:  # the API wants the roles to alternate
                turns[-1]["content"].extend(blocks)
            else:
                turns.append({"role": role, "content": blocks})
        for turn in turns:  # a single text block travels as plain text
            if len(turn["content"]) == 1 and turn["content"][0]["type"] == "text":
                turn["content"] = turn["content"][0]["text"]
        request: dict = {"messages": turns}
        if system:
            request["system"] = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
        if tools:
            specs = [{"name": t.name, "description": t.description, "input_schema": t.parameters} for t in tools]
            specs[-1]["cache_control"] = {"type": "ephemeral"}
            request["tools"] = specs
        return request

    def complete(self, messages: list[Message], tools: list[ToolSpec] | None = None,
                 on_text: Callable[[str], None] | None = None,
                 cancel: Callable[[], bool] | None = None) -> Reply:
        """The SDK reads in a thread of its own; this one hands the text on and looks at ``cancel()`` meanwhile,
        so that a cancel is honoured while Claude is still thinking."""
        request = self._request(messages, tools)
        items: queue.Queue = queue.Queue()
        stop = threading.Event()
        current: dict = {}

        def read():
            try:
                with self.client.messages.stream(model=self.model, max_tokens=self.max_tokens, **request) as stream:
                    current["stream"] = stream
                    if stop.is_set():
                        return
                    for event in stream:
                        if stop.is_set():
                            return
                        items.put(("event", event))
                    items.put(("final", stream.get_final_message()))
            except BaseException as exc:  # handed to the caller's thread
                if not stop.is_set():
                    items.put(("error", exc))

        threading.Thread(target=read, name="assistant-claude", daemon=True).start()
        shown: list[str] = []  # the text handed to on_text: what a cancelled answer keeps
        raw_inputs: dict[int, str] = {}
        finished = False
        while True:
            try:
                kind, item = items.get(timeout=CANCEL_POLL)
            except queue.Empty:
                kind, item = "wait", None
            if kind in ("wait", "event") and _cancelled(cancel):
                stop.set()
                stream = current.get("stream")
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        log.debug("chiusura dello stream", exc_info=True)
                return Reply("".join(shown), [], "end", {})
            if kind == "wait":
                continue
            if kind == "error":
                raise self._error(item) from item
            if kind == "final":
                if not finished:
                    raise ProviderError(f"{self._where()}: risposta interrotta prima della fine")
                return self._reply(item, raw_inputs)
            event = item
            if event.type == "text":
                shown.append(event.text)
                if on_text is not None:
                    on_text(event.text)
            elif event.type == "content_block_delta" and getattr(event.delta, "type", "") == "input_json_delta":
                raw_inputs[event.index] = raw_inputs.get(event.index, "") + event.delta.partial_json
            elif event.type == "message_stop":
                finished = True

    @staticmethod
    def _reply(message, raw_inputs: dict[int, str]) -> Reply:
        text = "".join(b.text for b in message.content if b.type == "text")
        calls = []
        for index, block in enumerate(message.content):
            if block.type != "tool_use":
                continue
            raw = raw_inputs.get(index)
            arguments = _arguments(raw) if raw is not None else dict(block.input or {})
            calls.append(ToolCall(block.id, block.name, arguments))
        stop = CLAUDE_STOPS.get(message.stop_reason or "", "end")
        return Reply(text, calls, stop, _claude_usage(message.usage))

    def _where(self) -> str:
        return _address(self.base_url) if self.base_url else "Claude"

    def _error(self, exc: BaseException) -> ProviderError:
        anthropic = self._anthropic
        where = self._where()
        if isinstance(exc, ProviderError):
            return exc
        if isinstance(exc, anthropic.AuthenticationError):
            return ProviderError("chiave di Claude non valida")
        if isinstance(exc, anthropic.APIConnectionError):
            return ProviderError(f"{where} non risponde: {exc}")
        if isinstance(exc, anthropic.APIStatusError):
            return ProviderError(f"{where} ha risposto {exc.status_code}: {exc.message}")
        if isinstance(exc, TimeoutError) or "Timeout" in type(exc).__name__:  # httpx timeouts while streaming
            return ProviderError(f"{where} non risponde: {exc or type(exc).__name__}")
        return ProviderError(f"{where}: risposta interrotta ({exc or type(exc).__name__})")

    def list_models(self) -> list[str]:
        try:
            return [m.id for m in self.client.models.list()]
        except Exception as exc:
            raise self._error(exc) from exc

    def check(self) -> str:
        return f"ok: {len(self.list_models())} modelli"


def _claude_usage(usage) -> dict:
    if usage is None:
        return {}
    keys = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
    return {k: getattr(usage, k, None) or 0 for k in keys}


def probe_local(timeout: float = 0.5) -> list[tuple[str, str, list[str]]]:
    """The local servers that answer ``GET /models``: (name, base_url, models), in the order of LOCAL_SERVERS."""
    servers = list(LOCAL_SERVERS.items())

    def ask(item):
        name, url = item
        try:
            return name, url, OpenAICompatible(url, "", timeout=timeout, kind="local").list_models()
        except ProviderError:
            return None

    if not servers:
        return []
    with ThreadPoolExecutor(max_workers=len(servers)) as pool:
        return [found for found in pool.map(ask, servers) if found is not None]


def make_provider(kind: str, model: str = "", base_url: str = "", api_key: str | None = None) -> Provider:
    """A provider of ``kind`` ("local", "claude", "openai" or "pcss"); keys from the environment or the keyring.
    A "local" provider is on this computer, with or without a key."""
    if kind == "local":
        if not base_url:
            found = probe_local()
            if not found:
                raise ProviderError("nessun server locale risponde (LM Studio, llama.cpp, Ollama, Unsloth)")
            _, base_url, models = found[0]
            model = model or (models[0] if models else "")
        return OpenAICompatible(base_url, model, api_key=api_key, kind="local")
    if kind == "openai":
        if api_key is None:
            from .keys import get_key

            api_key = get_key("openai")
        if not api_key:
            raise ProviderError("manca la chiave di OpenAI (OPENAI_API_KEY o il portachiavi)")
        return OpenAICompatible(base_url or OPENAI_URL, model, api_key=api_key, kind="openai")
    if kind == "pcss":
        if api_key is None:
            from .keys import get_key

            api_key = get_key("pcss")
        if not api_key:
            raise ProviderError("manca la chiave del servizio AI di PCSS (PCSS_API_KEY o il portachiavi)")
        return OpenAICompatible(base_url or PCSS_URL, model or PCSS_DEFAULT, api_key=api_key, kind="pcss")
    if kind == "claude":
        return Claude(model or DEFAULT_CLAUDE, api_key=api_key, base_url=base_url or None)
    raise ProviderError(f"fornitore sconosciuto: {kind}")
