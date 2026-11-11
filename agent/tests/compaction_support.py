"""Phase 8 fixtures: real runtime, scripted provider, no network or compaction stand-in."""
from django.test import TestCase

from agent.llm.types import Message, content_from_json
from agent.runtime import compaction
from agent.runtime.events import EventWriter
from agent.tests.support import (FakeProvider, add_message, install_fake_provider,
                                 make_conversation, make_run)
from agent.tests.web_support import block_network


class ClosingProvider(FakeProvider):
    """Observe closure at the provider boundary, including early stream termination."""
    def __init__(self):
        super().__init__()
        self.closed = 0

    def stream(self, request):
        try:
            yield from super().stream(request)
        finally:
            self.closed += 1


class CompactionCase(TestCase):
    def setUp(self):
        super().setUp()
        block_network(self)
        self.fake = install_fake_provider(self, ClosingProvider())
        self.conversation = make_conversation(use_memory=False)
        self.run = make_run(self.conversation)
        self.events = EventWriter(self.run.pk)

    def history(self, count=8):
        return [add_message(self.conversation, 'user' if i % 2 == 0 else 'assistant',
                            f'HISTORY-{i + 1}-RECORD') for i in range(count)]

    def compact(self, *, force=True, context_window=32_000):
        return compaction.compact(self.run, self.fake, context_window=context_window,
                                  events=self.events, force=force)

    def snapshot(self):
        return list(self.conversation.messages.order_by('seq').values())

    def assert_unchanged(self, rows, *, summary='', upto=0):
        self.conversation.refresh_from_db()
        self.assertEqual((self.conversation.summary, self.conversation.summary_upto_seq),
                         (summary, upto))
        self.assertEqual(self.snapshot(), rows)
        self.assertFalse(self.run.events.filter(type='context.compacted').exists())


def canonical(rows):
    return [Message(row.role, content_from_json(row.content)) for row in rows]


def request_text(request):
    """Search text without constraining how summary instructions are framed."""
    return '\n'.join([part.text for part in request.system] +
                     [block.text for message in request.messages for block in message.content
                      if hasattr(block, 'text')])
