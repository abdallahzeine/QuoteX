"""The tool catalogue (SPEC 8.2, 8.5, 11.2): which tools a run is offered, in which order,
and what the settings page lists.

Web, memory, skill and MCP behaviour belongs to later phases. Their functions that the
registry calls are replaced by ``stand_in_for_later_phases`` (no search backend unless a
test gives one) and, for MCP, a stand-in ``server_tools``; the registry itself is real.
"""

from django.test import TestCase

from agent.models import AgentSettings, McpServer, ToolPolicy
from agent.models.choices import McpApproval, McpStatus, MemoryWriteMode, PolicyRule
from agent.tools import memory_tools, skill_tools
from agent.tools.base import Risk, Tool, ToolResult
from agent.tools.erp import erp_tools
from agent.tools.registry import (Catalogue, CatalogueEntry, build_catalogue,
                                  describe_catalogue, static_tools)
from agent.tools.web import web_tools
from agent.tests.support import (FakeSearchBackend, make_conversation, replace_function,
                                 stand_in_for_later_phases)

MEMORY_NAMES = {tool.name for tool in memory_tools.TOOLS}
MEMORY_WRITES = set(memory_tools.WRITE_TOOL_NAMES)


def names(catalogue: Catalogue) -> list[str]:
    return [tool.name for tool in catalogue.tools]


def mcp_tool(server: McpServer) -> Tool:
    return Tool(f"mcp__{server.slug}__read", f"[{server.name}] Read.", {"type": "object"},
                Risk.EXTERNAL, f"mcp:{server.slug}", lambda ctx, args: ToolResult("ok"))


class StaticToolsTests(TestCase):
    def test_every_builtin_toolset_in_order(self):
        expected = erp_tools() + web_tools() + memory_tools.TOOLS + skill_tools.TOOLS
        self.assertEqual([t.name for t in static_tools()], [t.name for t in expected])
        self.assertEqual(static_tools(), expected)


class BuildCatalogueTests(TestCase):
    def setUp(self):
        stand_in_for_later_phases(self)
        self.conversation = make_conversation()

    def test_sorted_by_source_then_name(self):
        catalogue = build_catalogue(self.conversation)
        keys = [(tool.source, tool.name) for tool in catalogue.tools]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual([spec.name for spec in catalogue.specs()], names(catalogue))
        self.assertEqual(catalogue.specs()[0], catalogue.tools[0].spec())

    def test_default_catalogue(self):
        catalogue = build_catalogue(self.conversation)
        offered = set(names(catalogue))
        self.assertTrue({tool.name for tool in erp_tools()} <= offered)
        self.assertTrue(MEMORY_NAMES <= offered)
        self.assertTrue({"skill_load", "skill_read_file", "web_fetch"} <= offered)
        self.assertNotIn("web_search", offered)  # no usable search backend
        self.assertEqual(len(offered), len(names(catalogue)))
        self.assertEqual(dict(catalogue.denied), {})
        self.assertEqual(catalogue.memory_write_mode, MemoryWriteMode.AUTO)

    def test_web_search_is_offered_when_a_backend_is_usable(self):
        stand_in_for_later_phases(self, search_backend=FakeSearchBackend())
        self.assertIn("web_search", names(build_catalogue(self.conversation)))

    def test_get_finds_offered_tools_only(self):
        ToolPolicy.objects.create(tool_name="tax_delete", rule=PolicyRule.DENY)
        catalogue = build_catalogue(self.conversation)
        self.assertEqual(catalogue.get("tax_list").name, "tax_list")
        self.assertIsNone(catalogue.get("tax_delete"))
        self.assertIsNone(catalogue.get("web_search"))
        self.assertIsNone(catalogue.get("no_such_tool"))

    def test_denied_tools_are_kept_aside_by_name(self):
        for name, rule in (("tax_delete", "deny"), ("memory_save", "deny"),
                           ("tax_create", "ask"), ("tax_list", "allow")):
            ToolPolicy.objects.create(tool_name=name, rule=rule)
        catalogue = build_catalogue(self.conversation)
        self.assertNotIn("tax_delete", names(catalogue))
        self.assertNotIn("memory_save", names(catalogue))
        self.assertEqual(set(catalogue.denied), {"tax_delete", "memory_save"})
        self.assertEqual(catalogue.denied["tax_delete"].risk, Risk.DESTRUCTIVE)
        self.assertEqual(catalogue.denied["tax_delete"].source, "erp")
        self.assertIn("tax_create", names(catalogue))
        self.assertEqual(catalogue.policies["tax_create"], PolicyRule.ASK)
        self.assertEqual(catalogue.policies["tax_list"], PolicyRule.ALLOW)
        self.assertEqual(catalogue.policies["tax_delete"], PolicyRule.DENY)

    def test_no_memory_tools_when_the_conversation_does_not_use_memory(self):
        conversation = make_conversation(use_memory=False)
        self.assertFalse(MEMORY_NAMES & set(names(build_catalogue(conversation))))

    def test_memory_write_mode(self):
        settings = AgentSettings.load()
        settings.memory_write_mode = MemoryWriteMode.OFF
        settings.save()
        catalogue = build_catalogue(self.conversation)  # loads the row itself
        self.assertIn("memory_search", names(catalogue))
        self.assertFalse(MEMORY_WRITES & set(names(catalogue)))
        self.assertEqual(catalogue.memory_write_mode, MemoryWriteMode.OFF)
        self.assertEqual(dict(catalogue.denied), {})

        ask = AgentSettings(pk=AgentSettings.SINGLETON_PK, memory_write_mode="ask")
        catalogue = build_catalogue(self.conversation, settings=ask)
        self.assertTrue(MEMORY_NAMES <= set(names(catalogue)))
        self.assertEqual(catalogue.memory_write_mode, MemoryWriteMode.ASK)


class McpCatalogueTests(TestCase):
    def setUp(self):
        stand_in_for_later_phases(self)
        replace_function(self, "agent.mcp.adapter", "server_tools",
                         lambda server: (mcp_tool(server),))
        McpServer.objects.create(name="Files", slug="files", approval=McpApproval.AUTO,
                                 status=McpStatus.OK)
        McpServer.objects.create(name="Fresh", slug="fresh", approval=McpApproval.ASK,
                                 status=McpStatus.UNKNOWN)
        McpServer.objects.create(name="Off", slug="off", enabled=False, status=McpStatus.OK)
        McpServer.objects.create(name="Broken", slug="broken", status=McpStatus.ERROR)
        self.conversation = make_conversation()

    def test_tools_of_enabled_working_servers_with_their_approval(self):
        catalogue = build_catalogue(self.conversation)
        mcp = [name for name in names(catalogue) if name.startswith("mcp__")]
        self.assertEqual(mcp, ["mcp__files__read", "mcp__fresh__read"])
        keys = [(tool.source, tool.name) for tool in catalogue.tools]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(catalogue.server_approval["mcp:files"], McpApproval.AUTO)
        self.assertEqual(catalogue.server_approval["mcp:fresh"], McpApproval.ASK)

    def test_a_deny_policy_applies_to_mcp_tools(self):
        ToolPolicy.objects.create(tool_name="mcp__files__read", rule=PolicyRule.DENY)
        catalogue = build_catalogue(self.conversation)
        self.assertNotIn("mcp__files__read", names(catalogue))
        self.assertIn("mcp__files__read", catalogue.denied)


class DescribeCatalogueTests(TestCase):
    def setUp(self):
        stand_in_for_later_phases(self)

    def entries(self, **kwargs) -> dict[str, CatalogueEntry]:
        listed = describe_catalogue(**kwargs)
        keys = [(entry.tool.source, entry.tool.name) for entry in listed]
        self.assertEqual(keys, sorted(keys))
        return {entry.tool.name: entry for entry in listed}

    def test_lists_every_static_tool_with_policy_and_availability(self):
        ToolPolicy.objects.create(tool_name="tax_delete", rule=PolicyRule.DENY)
        ToolPolicy.objects.create(tool_name="tax_create", rule=PolicyRule.ASK)
        entries = self.entries()
        self.assertEqual(set(entries), {tool.name for tool in static_tools()})
        self.assertEqual((entries["tax_list"].policy, entries["tax_list"].available),
                         (None, True))
        self.assertEqual((entries["tax_create"].policy, entries["tax_create"].available),
                         (PolicyRule.ASK, True))
        self.assertEqual((entries["tax_delete"].policy, entries["tax_delete"].available),
                         (PolicyRule.DENY, False))
        self.assertFalse(entries["web_search"].available)
        self.assertTrue(entries["web_search"].reason.strip())
        self.assertTrue(entries["web_fetch"].available)

    def test_web_search_is_available_with_a_backend(self):
        stand_in_for_later_phases(self, search_backend=FakeSearchBackend())
        entry = self.entries()["web_search"]
        self.assertTrue(entry.available)
        self.assertEqual(entry.reason, "")

    def test_memory_writes_are_unavailable_when_memory_writes_are_off(self):
        settings = AgentSettings(pk=AgentSettings.SINGLETON_PK, memory_write_mode="off")
        entries = self.entries(settings=settings)
        self.assertTrue(entries["memory_search"].available)
        for name in MEMORY_WRITES:
            with self.subTest(name):
                self.assertFalse(entries[name].available)
                self.assertTrue(entries[name].reason.strip())
