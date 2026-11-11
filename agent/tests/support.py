"""Shared test support: factories, a scripted FakeProvider, and tool-calling helpers.

Script a model and install it::

    fake = install_fake_provider(self)            # registers kind "fake" for this test
    fake.reply("Hello")                           # turn 1: plain text, streamed in chunks
    fake.call("tax_list", {"page": 1})            # turn 2: one tool call
    fake.calls(("tax_get", {"tax_id": 1}), ("tax_list", {}))   # turn 3: two calls
    fake.fail("rate_limit")                       # turn 4: ProviderError before any event
    fake.reply_then_fail(["par", "tial"], "unavailable")       # turn 5: error mid-stream
    fake.reply(["a", "b", "c"], before_event=hook)  # hook(index, event) runs before each
                                                    # event, e.g. to set cancel_requested
    conversation = make_conversation()            # its connection uses kind "fake"
    ... run the loop ...
    fake.requests[-1].messages                    # every ModelRequest it received
    fake.assert_exhausted()                       # every scripted turn was consumed

A model call with no scripted turn left raises ``ScriptExhausted``, a BaseException that
``except Exception`` in the code under test cannot swallow. The overrun is also recorded,
and ``install_fake_provider`` registers a cleanup that fails the test if one happened, so
even code that catches BaseException cannot make the test pass for the wrong reason.

Runs execute in the test thread with ``@override_settings(AGENT={"RUN_INLINE": True})``
(``runtime.executor.submit`` then calls ``loop.advance`` directly), or by calling
``agent.runtime.loop.advance(run.id)`` yourself.
"""

import itertools
from collections import deque
from typing import Callable, Iterable

from django.contrib.auth import get_user_model

from agent.llm import registry
from agent.llm.base import ConnectionCheck, ModelInfo, ProviderCapabilities, ProviderError
from agent.llm.types import (Block, Completed, Message, ModelRequest, StopReason, TextBlock,
                             TextDelta, ToolUseBlock, ToolUseStarted, Usage, content_to_json)
from agent.models import Conversation, LLMConnection, Run
from agent.models import Message as MessageRow
from agent.models.choices import RunStatus
from agent.security import crypto
from agent.tools.base import ToolContext, ToolResult, validate_arguments

FAKE_KIND = "fake"
FAKE_MODEL = "fake-model"
DEFAULT_USAGE = Usage(input_tokens=100, output_tokens=20)
_names = itertools.count(1)


# --------------------------------------------------------------------------- factories

def make_user(username: str | None = None, *, staff: bool = False, **fields):
    username = username or f"user{next(_names)}"
    fields.setdefault("first_name", username.capitalize())
    return get_user_model().objects.create_user(
        username=username, password="password", is_staff=staff, **fields)


def make_staff_user(username: str | None = None, **fields):
    return make_user(username or f"staff{next(_names)}", staff=True, **fields)


def make_connection(*, provider: str = FAKE_KIND, name: str | None = None,
                    base_url: str = "", api_key: str = "", default_model: str = FAKE_MODEL,
                    params: dict | None = None, **fields) -> LLMConnection:
    return LLMConnection.objects.create(
        name=name or f"Connection {next(_names)}", provider=provider, base_url=base_url,
        encrypted_api_key=crypto.encrypt(api_key), default_model=default_model,
        params={"context_window": 32_000, "max_output_tokens": 1_024} if params is None
        else params, **fields)


_UNSET = object()


def make_conversation(owner=None, *, connection=_UNSET, **fields) -> Conversation:
    """A conversation for ``owner`` (a new user if None) on a new fake connection."""
    owner = owner or make_user()
    if connection is _UNSET:
        connection = make_connection()
    fields.setdefault("model", connection.default_model if connection else "")
    return Conversation.objects.create(owner=owner, connection=connection, **fields)


def make_run(conversation: Conversation | None = None, *, status: str = RunStatus.QUEUED,
             **fields) -> Run:
    return Run.objects.create(conversation=conversation or make_conversation(),
                              status=status, **fields)


def add_message(conversation: Conversation, role: str, content: str | Iterable[Block],
                *, usage: Usage | None = None) -> MessageRow:
    """Append a message with the next seq. A string becomes one TextBlock."""
    blocks = [TextBlock(content)] if isinstance(content, str) else list(content)
    last = conversation.messages.order_by("-seq").values_list("seq", flat=True).first() or 0
    return MessageRow.objects.create(
        conversation=conversation, seq=last + 1, role=role, content=content_to_json(blocks),
        usage=usage.to_json() if usage else {})


# --------------------------------------------------------------------------- tools

def tool_context(user=None, *, conversation_id: int = 0, run_id: int = 0,
                 tool_call_id: int = 0, cancelled: Callable[[], bool] = lambda: False):
    return ToolContext(user=user, conversation_id=conversation_id, run_id=run_id,
                       tool_call_id=tool_call_id, cancelled=cancelled)


def find_tool(name: str):
    from agent.tools.erp import erp_tools

    for tool in erp_tools():
        if tool.name == name:
            return tool
    raise LookupError(f"No ERP tool named {name!r}")


def call_tool(name: str, args: dict, *, user=None, validate: bool = True) -> ToolResult:
    """Run an ERP tool's handler as the dispatcher would after validation.

    With ``validate`` the arguments are first checked against the tool's input_schema with
    ``tools.base.validate_arguments`` (format checking included, as in the dispatcher), so
    a test cannot pass arguments the model would never be allowed to send.
    """
    tool = find_tool(name)
    if validate:
        validate_arguments(tool.input_schema, args)
    return tool.handler(tool_context(user or make_user()), args)


# --------------------------------------------------------------------------- FakeProvider

class ScriptExhausted(BaseException):
    """The code under test made more model calls than the test scripted. A BaseException
    so that a broad ``except Exception`` in the loop cannot turn it into a failed run."""

def _chunks(text: str | list[str]) -> list[str]:
    if isinstance(text, list):
        return text
    words = text.split(" ")
    return [word + (" " if index < len(words) - 1 else "") for index, word in enumerate(words)]


class FakeProvider:
    """A scripted LLMProvider. Each ``stream`` call consumes the next scripted turn."""

    kind = FAKE_KIND
    capabilities = ProviderCapabilities()

    def __init__(self, connection=None, *, models=(FAKE_MODEL,), check_result=None):
        self.configs = [connection] if connection else []
        self.turns: deque = deque()
        self.requests: list[ModelRequest] = []
        self.models = [ModelInfo(model) for model in models]
        self.check_result = check_result or ConnectionCheck(True, "Connected.", True, FAKE_MODEL)
        self.overruns: list[str] = []  # one message per model call made with no turn left
        self._ids = itertools.count(1)

    # scripting ------------------------------------------------------------------
    def script(self, events: list, before_event: Callable | None = None) -> "FakeProvider":
        """Add a raw turn: StreamEvents to yield, or an exception to raise when reached."""
        self.turns.append((list(events), before_event))
        return self

    def reply(self, text: str | list[str], *, usage: Usage = DEFAULT_USAGE,
              stop: StopReason = StopReason.END, before_event: Callable | None = None):
        chunks = _chunks(text)
        message = Message("assistant", [TextBlock("".join(chunks))])
        events = [TextDelta(chunk) for chunk in chunks] + [Completed(message, stop, usage)]
        return self.script(events, before_event)

    def call(self, name: str, input: dict | None = None, *, id: str | None = None,
             text: str = "", usage: Usage = DEFAULT_USAGE):
        return self.calls((name, input or {}, id), text=text, usage=usage)

    def calls(self, *calls, text: str = "", usage: Usage = DEFAULT_USAGE):
        """Calls are (name, input) or (name, input, id) tuples, or ToolUseBlocks."""
        blocks = [call if isinstance(call, ToolUseBlock) else self._use(*call) for call in calls]
        events = [TextDelta(text)] if text else []
        events += [ToolUseStarted(block.id, block.name) for block in blocks]
        content = ([TextBlock(text)] if text else []) + blocks
        events.append(Completed(Message("assistant", content), StopReason.TOOL_USE, usage))
        return self.script(events)

    def fail(self, kind: str, message: str = "Scripted provider failure.",
             retryable: bool | None = None):
        return self.script([ProviderError(kind, message, retryable)])

    def reply_then_fail(self, chunks: list[str], kind: str, message: str = "Stream broke."):
        return self.script([TextDelta(chunk) for chunk in chunks]
                           + [ProviderError(kind, message)])

    def _use(self, name, input, id=None):
        return ToolUseBlock(id or f"call_{next(self._ids)}", name, dict(input))

    # LLMProvider ----------------------------------------------------------------
    def stream(self, request: ModelRequest):
        self.requests.append(request)
        if not self.turns:
            message = f"FakeProvider has no scripted turn left (call {len(self.requests)})"
            self.overruns.append(message)
            raise ScriptExhausted(message)
        events, before_event = self.turns.popleft()
        for index, event in enumerate(events):
            if before_event:
                before_event(index, event)
            if isinstance(event, BaseException):
                raise event
            yield event

    def list_models(self) -> list[ModelInfo]:
        return list(self.models)

    def check(self) -> ConnectionCheck:
        return self.check_result

    # inspection -----------------------------------------------------------------
    @property
    def last_request(self) -> ModelRequest:
        return self.requests[-1]

    def assert_not_overrun(self):
        """Fail if any model call found no scripted turn, even if the error was caught."""
        if self.overruns:
            raise AssertionError("; ".join(self.overruns))

    def assert_exhausted(self):
        """Every scripted turn was used, and no call ran past the script."""
        self.assert_not_overrun()
        if self.turns:
            raise AssertionError(f"{len(self.turns)} scripted turn(s) were not used")


def install_fake_provider(testcase, fake: FakeProvider | None = None, *,
                          kind: str = FAKE_KIND) -> FakeProvider:
    """Register ``fake`` as provider kind ``kind`` until the test ends.

    Every connection with ``provider=kind`` then yields this same instance; the
    ConnectionConfig it was built from is appended to ``fake.configs``. At cleanup the test
    fails if any model call ran past the script (``assert_not_overrun``).
    """
    fake = fake or FakeProvider()

    def factory(config):
        fake.configs.append(config)
        return fake

    testcase.addCleanup(registry.register_kind(kind, factory))
    testcase.addCleanup(fake.assert_not_overrun)
    return fake


# --------------------------------------------------------------------------- later phases

class StaticMemory:
    """What ``memory.store.get_store().for_prompt(user)`` returns in runtime tests."""

    def __init__(self, text: str):
        self.text = text

    def render(self) -> str:
        return self.text


class StaticMemoryStore:
    """A memory store whose prompt part is fixed text; records whom it was asked about."""

    def __init__(self, text: str = ""):
        self.text = text
        self.users = []

    def search(self, user, query: str, limit: int = 8):
        return []

    def for_prompt(self, user):
        self.users.append(user)
        return StaticMemory(self.text)


class FakeSearchBackend:
    """A usable search backend that never touches the network."""

    def search(self, query: str, max_results: int):
        return []


class CompactionSpy:
    """Stands in for ``runtime.compaction.compact`` (phase 8): records each call and does
    nothing. ``model_calls_before`` is how many model calls ``fake`` had received when the
    loop called it, which shows where in the step the call happened."""

    def __init__(self, fake: FakeProvider | None = None, error: BaseException | None = None):
        self.fake = fake
        self.error = error
        self.calls: list[dict] = []

    def __call__(self, run, provider, *args, **kwargs):
        self.calls.append({
            "run_id": run.pk, "context_window": kwargs.get("context_window"),
            "force": bool(kwargs.get("force", False)), "provider": provider,
            "model_calls_before": len(self.fake.requests) if self.fake else None,
        })
        if self.error is not None:
            raise self.error
        return None

    @property
    def points(self) -> list[tuple[int | None, bool]]:
        return [(call["model_calls_before"], call["force"]) for call in self.calls]


def replace_function(testcase, module_name: str, name: str, replacement) -> None:
    """Replace ``<module_name>.<name>`` until the test ends: in its own module and in every
    loaded ``agent.*`` module that imported it by name, so the replacement holds whether
    the caller writes ``module.name(...)`` or ``from module import name``."""
    import importlib
    import sys
    from unittest import mock

    for runtime_module in ("agent.runtime.loop", "agent.runtime.context",
                           "agent.runtime.dispatcher", "agent.runtime.executor",
                           "agent.runtime.runs", "agent.runtime.model_step",
                           "agent.tools.registry"):
        importlib.import_module(runtime_module)
    module = importlib.import_module(module_name)
    original = getattr(module, name)
    targets = [module] + [
        loaded for loaded_name, loaded in list(sys.modules.items())
        if loaded is not None and loaded is not module and loaded_name.startswith("agent.")
        and getattr(loaded, name, None) is original]
    for target in targets:
        patcher = mock.patch.object(target, name, replacement)
        patcher.start()
        testcase.addCleanup(patcher.stop)


def stand_in_for_later_phases(testcase, *, fake: FakeProvider | None = None,
                              search_backend=None, skill_index: str = "",
                              memory: str = "", compaction_error: BaseException | None = None
                              ) -> CompactionSpy:
    """Replace the later-phase functions the harness calls, until the test ends:

    - ``tools.web.search.backend_from_settings`` returns ``search_backend`` (None: no
      usable backend, so the registry drops ``web_search``);
    - ``skills.registry.skill_index`` returns ``skill_index`` ("" : no enabled skill);
    - ``memory.store.get_store`` returns a ``StaticMemoryStore(memory)``;
    - ``runtime.compaction.compact`` is a ``CompactionSpy`` (returned) that does nothing,
      or raises ``compaction_error``.

    Only what these functions return is fixed; the phase-1 code under test is real.
    """
    replace_function(testcase, "agent.tools.web.search", "backend_from_settings",
                     lambda *args, **kwargs: search_backend)
    replace_function(testcase, "agent.skills.registry", "skill_index",
                     lambda *args, **kwargs: skill_index)
    store = StaticMemoryStore(memory)
    replace_function(testcase, "agent.memory.store", "get_store", lambda *args, **kwargs: store)
    spy = CompactionSpy(fake, compaction_error)
    replace_function(testcase, "agent.runtime.compaction", "compact", spy)
    spy.memory_store = store
    return spy


# --------------------------------------------------------------------------- dispatcher

def make_tool(name: str, handler: Callable, *, risk=None, source: str = "erp"):
    """A small tool defined by a test. Accepts any object as arguments."""
    from agent.tools.base import Risk, Tool

    return Tool(name, f"Test tool {name}.", {"type": "object"}, risk or Risk.READ, source,
                handler)


def tax_catalogue(*extra, denied: Iterable[str] = (), policies: dict | None = None):
    """A Catalogue of the taxes tools plus ``extra`` tools, sorted like the registry's.
    ``denied`` names taxes tools held back by a deny policy; ``policies`` maps names to
    rules. Matching ToolPolicy rows are created too, so the catalogue agrees with the
    database whichever one the code reads."""
    from agent.models import ToolPolicy
    from agent.tools.erp import taxes
    from agent.tools.registry import Catalogue

    denied = tuple(denied)
    policies = dict(policies or {}) | {name: "deny" for name in denied}
    for name, rule in policies.items():
        ToolPolicy.objects.update_or_create(tool_name=name, defaults={"rule": rule})
    offered = [tool for tool in taxes.TOOLS if tool.name not in denied] + list(extra)
    return Catalogue(tools=tuple(sorted(offered, key=lambda tool: (tool.source, tool.name))),
                     denied={tool.name: tool for tool in taxes.TOOLS if tool.name in denied},
                     policies=policies)


def assistant_calls(conversation: Conversation, *blocks: ToolUseBlock, text: str = ""):
    """Append an assistant message holding ``blocks`` (after an optional text block)."""
    return add_message(conversation, "assistant",
                       ([TextBlock(text)] if text else []) + list(blocks),
                       usage=DEFAULT_USAGE)


def last_message(conversation: Conversation):
    from agent.llm.types import content_from_json

    row = conversation.messages.order_by("-seq").first()
    return row, content_from_json(row.content)


def event_rows(run: Run, *types: str) -> list[tuple[str, dict]]:
    """(type, payload) of the run's events in seq order, only ``types`` when given."""
    return [(event.type, event.payload) for event in run.events.order_by("seq")
            if not types or event.type in types]


# --------------------------------------------------------------------------- loop

def cancel_at(run: Run, index: int) -> Callable:
    """A FakeProvider ``before_event`` hook that sets the run's ``cancel_requested`` just
    before the scripted event at ``index`` is yielded."""
    def hook(position, event):
        if position == index:
            Run.objects.filter(pk=run.pk).update(cancel_requested=True)
    return hook


def collapsed_event_types(run: Run) -> list[str]:
    """Event types in seq order, each run of ``text.delta`` counted once (coalescing may
    split or join deltas)."""
    collapsed: list[str] = []
    for event in run.events.order_by("seq"):
        if not (event.type == "text.delta" and collapsed and collapsed[-1] == "text.delta"):
            collapsed.append(event.type)
    return collapsed


def run_statuses(run: Run) -> list[str]:
    return [event.payload["status"] for event in run.events.order_by("seq")
            if event.type == "run.status"]


class LoopTestCase:
    """Mixin for tests that drive ``loop.advance`` with a scripted FakeProvider.

    ``setUp`` installs the fake, the later-phase stand-ins (``self.compaction`` records
    where the loop compacts), replaces ``time.sleep`` (``self.sleep``) so retries do not
    wait, and makes a conversation in ``self.mode`` with one user message and a queued run.
    """

    mode = "auto"

    def setUp(self):
        from unittest import mock

        super().setUp()
        self.fake = install_fake_provider(self)
        self.compaction = stand_in_for_later_phases(self, fake=self.fake)
        patcher = mock.patch("time.sleep")
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)
        self.conversation = make_conversation(permission_mode=self.mode, use_memory=False)
        add_message(self.conversation, "user", "Do it.")
        self.run_row = make_run(self.conversation)

    def advance(self, run: Run | None = None) -> str:
        from agent.runtime import loop

        return loop.advance((run or self.run_row).id)

    def reload(self, run: Run | None = None) -> Run:
        return Run.objects.get(pk=(run or self.run_row).pk)

    def assert_finished(self, status: str, error: str = "", run: Run | None = None) -> Run:
        """The run ended (or paused) in ``status`` with exactly ``error``, and the fake
        used every scripted turn and no more."""
        run = self.reload(run)
        self.assertEqual((run.status, run.error), (status, error))
        self.fake.assert_exhausted()
        return run
