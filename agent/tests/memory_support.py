"""Phase-5 fixtures: real memory, isolated unrelated future facilities."""
from django.test import TestCase
from agent.models import MemoryItem
from agent.tests.support import (CompactionSpy, make_conversation, make_user,
                                 replace_function, tool_context)
from agent.tools.base import validate_arguments
from agent.tools.memory_tools import TOOLS


def isolate_unrelated(testcase):
    replace_function(testcase, 'agent.skills.registry', 'skill_index', lambda **kw: '')
    replace_function(testcase, 'agent.runtime.compaction', 'compact', CompactionSpy())
    replace_function(testcase, 'agent.tools.web.search', 'backend_from_settings', lambda *a: None)


def note(owner, **fields):
    return MemoryItem.objects.create(**({'owner': owner, 'title': 'Delivery preference',
                                        'content': 'Use violet crates.', 'kind': 'preference'} | fields))


def call_tool(name, args, *, user, conversation):
    """Use the actual memory declaration and validation, never a replacement Tool."""
    tool = next(tool for tool in TOOLS if tool.name == name)
    validate_arguments(tool.input_schema, args)
    return tool.handler(tool_context(user, conversation_id=conversation.pk), args)


class MemoryCase(TestCase):
    def setUp(self):
        super().setUp()
        self.user = make_user()
        self.other = make_user()
        self.staff = make_user(staff=True)
        self.conversation = make_conversation(self.user)
        self.conversations = {self.user.pk: self.conversation}

    def call(self, name, args, user=None):
        actor = user or self.user
        if actor.pk not in self.conversations:
            self.conversations[actor.pk] = make_conversation(actor)
        return call_tool(name, args, user=actor, conversation=self.conversations[actor.pk])
