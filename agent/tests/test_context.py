"""System prompt parts, the message window and the request for a model call (SPEC 7.3, 7.4).

The skill index and the memory part come from later phases; ``stand_in_for_later_phases``
fixes what those functions return, so these tests check only where the context puts
them.
"""

from datetime import datetime, timezone

from django.test import TestCase

from agent.llm.types import Message, SystemPart, TextBlock, ToolResultBlock, ToolUseBlock, Usage
from agent.models import AgentSettings
from agent.prompts.system import BASE_INSTRUCTIONS, ERP_PRIMER
from agent.runtime import context
from agent.runtime.context import SUMMARY_PREFIX, WindowEstimate
from agent.tools.registry import Catalogue
from agent.tests.support import (add_message, find_tool, make_connection, make_conversation,
                                 make_run, make_user, stand_in_for_later_phases)

NOW = datetime(2026, 11, 11, 9, 30, tzinfo=timezone.utc)  # a Wednesday
LATER = datetime(2026, 11, 12, 18, 5, tzinfo=timezone.utc)
SKILLS = "quote-to-cash: From quote to paid invoice."
MEMORY = "Memory:\n- [fact] Head office: Amman"
CUSTOM = "Always write amounts in USD."


def layla():
    return make_user("layla.h", first_name="Layla", last_name="Haddad")


class SystemPartsTests(TestCase):
    def test_all_six_parts_in_order(self):
        stand_in = stand_in_for_later_phases(self, skill_index=SKILLS, memory=MEMORY)
        owner = layla()
        conversation = make_conversation(owner, use_memory=True)
        settings = AgentSettings(pk=1, custom_instructions=CUSTOM)
        parts = context.system_parts(conversation, settings=settings, now=NOW)
        self.assertEqual(len(parts), 6)
        self.assertEqual(parts[0], SystemPart(BASE_INSTRUCTIONS, True))
        self.assertEqual(parts[1], SystemPart(ERP_PRIMER, True))
        self.assertIn(CUSTOM, parts[2].text)
        self.assertIn(SKILLS, parts[3].text)
        self.assertIn(MEMORY, parts[4].text)
        self.assertEqual([part.stable for part in parts], [True] * 5 + [False])
        self.assertEqual(stand_in.memory_store.users, [owner])

    def test_volatile_tail_has_the_date_weekday_and_user(self):
        stand_in_for_later_phases(self)
        conversation = make_conversation(layla(), use_memory=False)
        tail = context.system_parts(conversation, settings=AgentSettings(pk=1), now=NOW)[-1]
        self.assertFalse(tail.stable)
        self.assertIn("2026-11-11", tail.text)
        self.assertIn("Wednesday", tail.text)
        self.assertIn("09:30", tail.text)
        self.assertIn("Layla", tail.text)

    def test_empty_parts_are_left_out(self):
        stand_in = stand_in_for_later_phases(self, memory="")
        conversation = make_conversation(use_memory=True)
        parts = context.system_parts(conversation, settings=AgentSettings(pk=1), now=NOW)
        self.assertEqual(parts[:2], [SystemPart(BASE_INSTRUCTIONS, True),
                                     SystemPart(ERP_PRIMER, True)])
        self.assertEqual(len(parts), 3)
        self.assertFalse(parts[2].stable)
        self.assertEqual(len(stand_in.memory_store.users), 1)

    def test_no_memory_part_when_the_conversation_does_not_use_memory(self):
        stand_in = stand_in_for_later_phases(self, skill_index=SKILLS, memory=MEMORY)
        conversation = make_conversation(use_memory=False)
        parts = context.system_parts(conversation, settings=AgentSettings(pk=1), now=NOW)
        self.assertEqual(len(parts), 4)
        self.assertIn(SKILLS, parts[2].text)
        self.assertFalse(any(MEMORY in part.text for part in parts))
        self.assertEqual(stand_in.memory_store.users, [])

    def test_the_stable_prefix_does_not_change_with_time(self):
        stand_in_for_later_phases(self, skill_index=SKILLS, memory=MEMORY)
        conversation = make_conversation(layla())
        settings = AgentSettings(pk=1, custom_instructions=CUSTOM)
        first = context.system_parts(conversation, settings=settings, now=NOW)
        second = context.system_parts(conversation, settings=settings, now=LATER)
        self.assertEqual(first[:-1], second[:-1])
        self.assertNotEqual(first[-1], second[-1])


class MessageWindowTests(TestCase):
    def test_every_message_in_seq_order_as_canonical_messages(self):
        conversation = make_conversation()
        use = ToolUseBlock("call_1", "tax_list", {"page": 1})
        result = ToolResultBlock("call_1", "page one", False)
        add_message(conversation, "user", "List taxes.")
        add_message(conversation, "assistant", [TextBlock("Looking."), use])
        add_message(conversation, "user", [result])
        self.assertEqual(context.message_window(conversation), [
            Message("user", [TextBlock("List taxes.")]),
            Message("assistant", [TextBlock("Looking."), use]),
            Message("user", [result]),
        ])

    def test_summary_replaces_the_messages_it_covers(self):
        conversation = make_conversation(summary="Created VAT.", summary_upto_seq=2)
        add_message(conversation, "user", "old question")
        add_message(conversation, "user", "old answer")
        add_message(conversation, "assistant", "Anything else?")
        add_message(conversation, "user", "No.")
        self.assertEqual(context.message_window(conversation), [
            Message("user", [TextBlock(SUMMARY_PREFIX + "Created VAT.")]),
            Message("assistant", [TextBlock("Anything else?")]),
            Message("user", [TextBlock("No.")]),
        ])

    def test_a_following_user_message_joins_the_summary_message(self):
        conversation = make_conversation(summary="Earlier work.", summary_upto_seq=1)
        add_message(conversation, "assistant", "covered")
        add_message(conversation, "user", "Next task.")
        add_message(conversation, "assistant", "On it.")
        self.assertEqual(context.message_window(conversation), [
            Message("user", [TextBlock(SUMMARY_PREFIX + "Earlier work."),
                             TextBlock("Next task.")]),
            Message("assistant", [TextBlock("On it.")]),
        ])


class BuildTests(TestCase):
    def setUp(self):
        stand_in_for_later_phases(self)
        self.catalogue = Catalogue(tools=(find_tool("tax_create"), find_tool("tax_list")))

    def test_request_for_the_next_model_call(self):
        conversation = make_conversation(use_memory=False, model="chosen-model")
        add_message(conversation, "user", "Hello")
        run = make_run(conversation)
        settings = AgentSettings(pk=1, custom_instructions=CUSTOM)
        request = context.build(run, catalogue=self.catalogue, settings=settings, now=NOW)
        self.assertEqual(request.model, "chosen-model")
        self.assertEqual(list(request.system),
                         context.system_parts(conversation, settings=settings, now=NOW))
        self.assertEqual(list(request.messages), [Message("user", [TextBlock("Hello")])])
        self.assertEqual(list(request.tools), list(self.catalogue.specs()))
        self.assertEqual([spec.name for spec in request.tools], ["tax_create", "tax_list"])
        self.assertIsNone(request.max_output_tokens)
        self.assertEqual(dict(request.params), {})

    def test_an_empty_model_means_the_connection_default(self):
        connection = make_connection(default_model="house-model")
        conversation = make_conversation(connection=connection, model="", use_memory=False)
        add_message(conversation, "user", "Hi")
        request = context.build(make_run(conversation), catalogue=self.catalogue, now=NOW)
        self.assertEqual(request.model, "house-model")

    def test_settings_default_to_the_workspace_row(self):
        settings = AgentSettings.load()
        settings.custom_instructions = CUSTOM
        settings.save()
        conversation = make_conversation(use_memory=False)
        add_message(conversation, "user", "Hi")
        request = context.build(make_run(conversation), catalogue=self.catalogue)
        self.assertTrue(any(CUSTOM in part.text for part in request.system))
        self.assertFalse(request.system[-1].stable)


class EstimateTests(TestCase):
    def test_without_a_reply_every_character_counts(self):
        conversation = make_conversation()
        add_message(conversation, "user", "a" * 400)
        self.assertEqual(context.estimate_input_tokens(conversation),
                         WindowEstimate(input_tokens=100, since_seq=0))

    def test_starts_from_the_last_reply_reported_input(self):
        conversation = make_conversation()
        add_message(conversation, "user", "a" * 4_000)
        add_message(conversation, "assistant", "b" * 40, usage=Usage(input_tokens=900))
        add_message(conversation, "user", "c" * 40)
        last = add_message(conversation, "assistant", "", usage=Usage(input_tokens=1_000,
                                                                      output_tokens=50))
        add_message(conversation, "user", "d" * 400)
        add_message(conversation, "user", "e" * 80)
        self.assertEqual(context.estimate_input_tokens(conversation),
                         WindowEstimate(input_tokens=1_120, since_seq=last.seq))
