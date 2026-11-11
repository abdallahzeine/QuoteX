"""MCP tools as agent tools (SPEC 9.3, 17 "MCP"): naming, schema, risk, results, cache.

Pure functions are tested directly. ``to_tool`` and ``server_tools`` are tested with real
``McpServer`` rows; the hub they call is replaced by ``RecordingHub`` through
``agent.mcp.hub.get_hub``, the seam the contract names.
"""

import hashlib
import json
from unittest import mock

from django.test import SimpleTestCase, TestCase
from jsonschema import Draft202012Validator, ValidationError

from agent.mcp import adapter
from agent.mcp.adapter import (IMAGE_PLACEHOLDER, McpCallResult, McpToolInfo, convert_result,
                               server_tools, to_tool, tool_name)
from agent.mcp.hub import McpError
from agent.tests.mcp_support import (RecordingHub, make_mcp_server, patch_hub, text_result,
                                     tool_info)
from agent.tests.support import tool_context
from agent.tools.base import TOOL_NAME_PATTERN, Risk, ToolResult, validate_arguments

COMPLEX_SCHEMA = {
    "type": "object",
    "title": "searchArguments",
    "properties": {
        "query": {"type": "string", "minLength": 1, "description": "What to find."},
        "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
        "mode": {"enum": ["fast", "deep"]},
        "tags": {"type": "array", "items": {"$ref": "#/$defs/tag"}},
    },
    "required": ["query"],
    "additionalProperties": False,
    "$defs": {"tag": {"type": "string", "pattern": "^[a-z]+$"}},
}


def sha8(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]


class ToolNameTests(SimpleTestCase):
    def test_server_slug_and_tool_name(self):
        self.assertEqual(tool_name("files", "read_file"), "mcp__files__read_file")

    def test_lower_cased_and_other_characters_replaced(self):
        self.assertEqual(tool_name("files", "ReadFile"), "mcp__files__readfile")
        self.assertEqual(tool_name("my-server", "get.item/2"), "mcp__my_server__get_item_2")
        self.assertEqual(tool_name("files", "Ünï code"), "mcp__files___n__code")

    def test_a_name_of_exactly_64_characters_is_kept(self):
        name = tool_name("files", "a" * 52)
        self.assertEqual(name, "mcp__files__" + "a" * 52)
        self.assertEqual(len(name), 64)

    def test_a_longer_name_is_cut_and_ends_with_the_hash_of_the_full_name(self):
        full = "mcp__files__" + "a" * 53  # 65 characters
        name = tool_name("files", "a" * 53)
        self.assertEqual(len(name), 64)
        self.assertEqual(name, full[:55] + "_" + sha8(full))

    def test_cut_names_that_share_a_prefix_stay_different(self):
        first = tool_name("files", "x" * 80 + "_one")
        second = tool_name("files", "x" * 80 + "_two")
        self.assertNotEqual(first, second)
        self.assertEqual(first[:55], second[:55])

    def test_a_long_slug_alone_can_force_the_cut(self):
        slug = "s" * 40
        name = tool_name(slug, "t" * 30)
        full = f"mcp__{slug}__{'t' * 30}"
        self.assertEqual(name, full[:55] + "_" + sha8(full))

    def test_names_are_stable(self):
        self.assertEqual(tool_name("files", "q" * 90), tool_name("files", "q" * 90))

    def test_every_result_matches_the_tool_name_pattern(self):
        for slug, mcp_name in [("files", "x"), ("a-b", "Get.Thing"), ("files", "日本語"),
                               ("files", "with space"), ("z" * 40, "y" * 100), ("files", "9lives"),
                               ("files", "-"), ("a", "b" * 52), ("a", "b" * 53)]:
            with self.subTest(slug=slug, name=mcp_name):
                self.assertRegex(tool_name(slug, mcp_name), TOOL_NAME_PATTERN)


class ToolInfoJsonTests(SimpleTestCase):
    def test_round_trip_through_json_text(self):
        info = McpToolInfo("search", "Find things.", COMPLEX_SCHEMA)
        stored = json.loads(json.dumps(info.to_json()))
        self.assertEqual(McpToolInfo.from_json(stored), info)

    def test_json_uses_the_field_names(self):
        data = McpToolInfo("t", "d", {"type": "object"}).to_json()
        self.assertEqual(data, {"name": "t", "description": "d",
                                "input_schema": {"type": "object"}})

    def test_missing_description_and_schema_take_the_defaults(self):
        self.assertEqual(McpToolInfo.from_json({"name": "bare"}), McpToolInfo("bare"))
        self.assertEqual(McpToolInfo("bare").input_schema, {"type": "object"})


class ConvertResultTests(SimpleTestCase):
    def convert(self, *parts, is_error=False) -> ToolResult:
        return convert_result(McpCallResult(tuple(parts), is_error))

    def test_text_parts_are_joined_with_blank_lines(self):
        result = self.convert({"type": "text", "text": "one"}, {"type": "text", "text": "two"})
        self.assertEqual(result.content, "one\n\ntwo")
        self.assertFalse(result.is_error)

    def test_an_image_becomes_a_placeholder_in_place(self):
        result = self.convert({"type": "text", "text": "Chart:"},
                              {"type": "image", "data": "AAAA", "mime_type": "image/png"},
                              {"type": "text", "text": "done"})
        self.assertEqual(result.content, f"Chart:\n\n{IMAGE_PLACEHOLDER}\n\ndone")
        self.assertNotIn("AAAA", str(result.content))

    def test_a_resource_becomes_a_placeholder_naming_its_uri(self):
        result = self.convert({"type": "resource", "uri": "file:///reports/q3.pdf",
                               "text": "RESOURCE BODY"})
        self.assertEqual(result.content, "[resource omitted: file:///reports/q3.pdf]")

    def test_no_parts_give_empty_content(self):
        result = self.convert()
        self.assertEqual((result.content, result.is_error), ("", False))

    def test_is_error_is_copied_and_the_text_kept(self):
        result = self.convert({"type": "text", "text": "No such file"}, is_error=True)
        self.assertTrue(result.is_error)
        self.assertEqual(result.content, "No such file")

    def test_every_result_is_tainted_even_an_error(self):
        self.assertTrue(self.convert({"type": "text", "text": "x"}).tainted)
        self.assertTrue(self.convert({"type": "text", "text": "x"}, is_error=True).tainted)
        self.assertTrue(self.convert().tainted)

    def test_summary_is_the_first_line(self):
        result = self.convert({"type": "text", "text": "Found 3 files\nfirst\nsecond"})
        self.assertEqual(result.summary, "Found 3 files")

    def test_summary_of_several_parts_is_the_first_line_of_the_first(self):
        result = self.convert({"type": "text", "text": "alpha"}, {"type": "text", "text": "beta"})
        self.assertEqual(result.summary, "alpha")

    def test_summary_is_cut_to_120_characters(self):
        line = "".join(str(index % 10) for index in range(300))
        self.assertEqual(self.convert({"type": "text", "text": line}).summary, line[:120])

    def test_the_summary_of_an_image_only_result_is_its_placeholder(self):
        result = self.convert({"type": "image", "data": "AAAA", "mime_type": "image/png"})
        self.assertEqual(result.summary, IMAGE_PLACEHOLDER)


class ToToolTests(TestCase):
    def setUp(self):
        self.server = make_mcp_server("files", "Files", timeout_s=7)
        self.info = McpToolInfo("read_file", "Read a file.", COMPLEX_SCHEMA)
        self.hub = RecordingHub(text_result("contents"))
        patch_hub(self, self.hub)
        self.tool = to_tool(self.server, self.info)

    def test_the_tool_declaration(self):
        self.assertEqual(self.tool.name, "mcp__files__read_file")
        self.assertEqual(self.tool.name, tool_name("files", "read_file"))
        self.assertEqual(self.tool.source, "mcp:files")
        self.assertIs(self.tool.risk, Risk.EXTERNAL)
        self.assertTrue(self.tool.taints)
        self.assertEqual(self.tool.uses, ())
        self.assertRegex(self.tool.name, TOOL_NAME_PATTERN)

    def test_the_description_is_prefixed_with_the_server_name(self):
        self.assertEqual(self.tool.description, "[Files] Read a file.")

    def test_the_schema_is_passed_through_untouched(self):
        self.assertEqual(dict(self.tool.input_schema), COMPLEX_SCHEMA)
        self.assertEqual(dict(self.tool.spec().input_schema), COMPLEX_SCHEMA)
        validate_arguments(self.tool.input_schema, {"query": "a", "tags": ["ok"]})
        with self.assertRaises(ValidationError):
            validate_arguments(self.tool.input_schema, {"query": "a", "tags": ["NOT OK"]})

    def test_the_handler_calls_the_hub_with_the_mcp_name_and_the_server_timeout(self):
        result = self.tool.handler(tool_context(), {"query": "invoice"})
        (server, name, args, timeout), = self.hub.calls
        self.assertEqual((server.pk, name, args, timeout), (self.server.pk, "read_file",
                                                            {"query": "invoice"}, 7))
        self.assertEqual((result.content, result.is_error, result.tainted), ("contents", False, True))

    def test_the_handler_uses_the_raw_mcp_name_not_the_sanitised_one(self):
        tool = to_tool(self.server, McpToolInfo("Get.Item-2", "x"))
        self.assertEqual(tool.name, "mcp__files__get_item_2")
        tool.handler(tool_context(), {})
        self.assertEqual(self.hub.calls[0][1], "Get.Item-2")

    def test_a_tool_error_result_becomes_an_error_result(self):
        self.hub.result = text_result("permission denied", is_error=True)
        result = self.tool.handler(tool_context(), {"query": "x"})
        self.assertTrue(result.is_error)
        self.assertEqual(result.content, "permission denied")

    def test_an_mcp_error_becomes_an_error_result_not_an_exception(self):
        self.hub.error = McpError("Timed out after 7 s waiting for read_file.")
        result = self.tool.handler(tool_context(), {"query": "x"})
        self.assertTrue(result.is_error)
        self.assertIn("Timed out after 7 s", str(result.content))
        self.assertIn("Timed out after 7 s", result.summary)


class ServerToolsTests(TestCase):
    def test_the_tools_of_the_cache_in_order(self):
        server = make_mcp_server("files", "Files", tools=[
            tool_info("zeta", "Last."), tool_info("alpha", "First."), tool_info("mid", "Mid.")])
        tools = server_tools(server)
        self.assertEqual([tool.name for tool in tools],
                         ["mcp__files__zeta", "mcp__files__alpha", "mcp__files__mid"])
        self.assertEqual([tool.description for tool in tools],
                         ["[Files] Last.", "[Files] First.", "[Files] Mid."])
        self.assertEqual({tool.source for tool in tools}, {"mcp:files"})
        self.assertEqual({tool.risk for tool in tools}, {Risk.EXTERNAL})

    def test_the_catalogue_is_built_from_the_cache_without_connecting(self):
        patcher = mock.patch("agent.mcp.hub.get_hub", side_effect=AssertionError("connected"))
        patcher.start()
        self.addCleanup(patcher.stop)
        server = make_mcp_server("files", tools=[tool_info("a"), tool_info("b")])
        self.assertEqual(len(server_tools(server)), 2)

    def test_disabled_tools_are_named_by_their_mcp_name(self):
        server = make_mcp_server("files", tools=[tool_info("a"), tool_info("get.item"),
                                                 tool_info("c")],
                                 disabled_tools=["get.item", "not-a-tool"])
        self.assertEqual([tool.name for tool in server_tools(server)],
                         ["mcp__files__a", "mcp__files__c"])

    def test_no_cache_means_no_tools(self):
        self.assertEqual(tuple(server_tools(make_mcp_server("empty"))), ())

    def test_a_damaged_cache_entry_is_skipped_not_fatal(self):
        server = make_mcp_server("files", tools=[tool_info("good")])
        server.tools_cache = [{"description": "no name"}, "not a dict", None,
                              *server.tools_cache]
        self.assertEqual([tool.name for tool in server_tools(server)], ["mcp__files__good"])

    def test_names_that_sanitise_alike_stay_unique_and_each_calls_its_own_tool(self):
        hub = RecordingHub()
        patch_hub(self, hub)
        originals = ["get.item", "get-item", "Get_Item", "get_item"]
        server = make_mcp_server("files", tools=[tool_info(name) for name in originals])
        tools = server_tools(server)
        names = [tool.name for tool in tools]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(names[0], "mcp__files__get_item")
        self.assertTrue(all(TOOL_NAME_PATTERN.match(name) for name in names))
        for tool in tools:
            tool.handler(tool_context(), {})
        called = [call[1] for call in hub.calls]
        self.assertEqual(len(set(called)), len(called))
        self.assertEqual(called[0], "get.item")
        self.assertTrue(set(called) <= set(originals))

    def test_long_names_are_valid_and_unique(self):
        server = make_mcp_server("files", tools=[tool_info("p" * 90 + "1"),
                                                 tool_info("p" * 90 + "2")])
        names = [tool.name for tool in server_tools(server)]
        self.assertEqual(len(set(names)), 2)
        self.assertTrue(all(len(name) <= 64 and TOOL_NAME_PATTERN.match(name) for name in names))

    def test_a_schema_the_dispatcher_cannot_validate_never_reaches_it(self):
        bad = {
            "unknown type": {"type": "bogus"},
            "unknown nested type": {"type": "object",
                                    "properties": {"a": {"type": "bogus"}}},
            "bad pattern": {"type": "object",
                            "properties": {"a": {"type": "string", "pattern": "("}}},
            "dangling ref": {"type": "object", "properties": {"a": {"$ref": "#/nope"}}},
        }
        for index, (label, schema) in enumerate(bad.items()):
            with self.subTest(label):
                server = make_mcp_server(f"bad{index}", tools=[tool_info("broken", "x", schema),
                                                               tool_info("fine", "y")])
                tools = {tool.name: tool for tool in server_tools(server)}
                self.assertIn(f"mcp__bad{index}__fine", tools)  # a bad sibling costs nothing
                for tool in tools.values():  # kept (made permissive) or dropped, never a crash
                    Draft202012Validator.check_schema(tool.input_schema)
                    try:
                        validate_arguments(tool.input_schema, {"a": "x"})
                    except ValidationError:
                        pass

    def test_a_good_schema_is_not_altered_by_the_check(self):
        server = make_mcp_server("files", tools=[McpToolInfo("search", "x", COMPLEX_SCHEMA)])
        (tool,) = server_tools(server)
        self.assertEqual(dict(tool.input_schema), COMPLEX_SCHEMA)

    def test_module_constants(self):
        self.assertEqual((adapter.NAME_PREFIX, adapter.MAX_NAME_LENGTH), ("mcp__", 64))


class StaleServerTests(TestCase):
    """A handler outlives the catalogue that made it (a run may span an edit)."""

    def setUp(self):
        self.server = make_mcp_server("files", "Files", timeout_s=7)
        self.hub = RecordingHub(text_result("contents"))
        patch_hub(self, self.hub)
        self.tool = to_tool(self.server, McpToolInfo("read_file", "Read a file."))

    def call(self):
        return self.tool.handler(tool_context(), {"query": "x"})

    def test_a_disabled_server_is_refused_without_a_call(self):
        type(self.server).objects.filter(pk=self.server.pk).update(enabled=False)
        result = self.call()
        self.assertTrue(result.is_error)
        self.assertIn("disabled", str(result.content))
        self.assertEqual(self.hub.calls, [])

    def test_a_deleted_server_is_refused_without_a_call(self):
        type(self.server).objects.filter(pk=self.server.pk).delete()
        result = self.call()
        self.assertTrue(result.is_error)
        self.assertIn("no longer exists", str(result.content))
        self.assertEqual(self.hub.calls, [])

    def test_the_call_uses_the_row_as_it_is_now(self):
        type(self.server).objects.filter(pk=self.server.pk).update(timeout_s=33, url="http://127.0.0.1:9/new")
        self.call()
        (server, _, _, timeout), = self.hub.calls
        self.assertEqual((server.url, timeout), ("http://127.0.0.1:9/new", 33))


class CatalogueNamesTests(TestCase):
    """Tool names are unique across servers, and a name leads to its own server."""

    def setUp(self):
        from agent.tests.support import make_conversation

        self.hub = RecordingHub()
        patch_hub(self, self.hub)
        self.conversation = make_conversation()

    def catalogue(self):
        from agent.tools.registry import build_catalogue

        return build_catalogue(self.conversation)

    def mcp_tools(self, catalogue):
        return [tool for tool in catalogue.tools if tool.source.startswith("mcp:")]

    def test_slugs_that_sanitise_alike_keep_every_tool_with_its_own_server(self):
        make_mcp_server("a-b", tools=[tool_info("x")], approval="ask")
        make_mcp_server("a_b", tools=[tool_info("x")], approval="auto")
        catalogue = self.catalogue()
        tools = self.mcp_tools(catalogue)
        self.assertEqual(len(tools), 2)
        self.assertEqual(len({tool.name for tool in tools}), 2)
        self.assertEqual(len({spec.name for spec in catalogue.specs()}), len(catalogue.tools))
        by_source = {tool.source: tool for tool in tools}
        self.assertEqual(by_source["mcp:a-b"].name, "mcp__a_b__x")  # the first keeps the plain name
        for tool in tools:
            self.assertIs(catalogue.get(tool.name), tool)
            tool.handler(tool_context(), {})
        self.assertEqual([call[0].slug for call in self.hub.calls], ["a-b", "a_b"])

    def test_a_slug_and_tool_name_that_join_like_another_pair_stay_apart(self):
        make_mcp_server("a", tools=[tool_info("b__c")], approval="auto")
        make_mcp_server("a__b", tools=[tool_info("c")], approval="ask")
        catalogue = self.catalogue()
        tools = self.mcp_tools(catalogue)
        self.assertEqual(len({tool.name for tool in tools}), 2)
        for tool in tools:
            tool.handler(tool_context(), {})
            self.assertEqual(self.hub.calls[-1][0].slug, tool.source.removeprefix("mcp:"))
            self.assertEqual(catalogue.server_approval[tool.source],
                             "auto" if tool.source == "mcp:a" else "ask")

    def test_the_names_do_not_change_when_a_server_is_disabled(self):
        make_mcp_server("a-b", tools=[tool_info("x")])
        make_mcp_server("a_b", tools=[tool_info("x")])
        before = {tool.source: tool.name for tool in self.mcp_tools(self.catalogue())}
        type(make_mcp_server("a.b", tools=[tool_info("x")])).objects.filter(slug="a-b").update(enabled=False)
        after = {tool.source: tool.name for tool in self.mcp_tools(self.catalogue())}
        self.assertEqual(before["mcp:a_b"], after["mcp:a_b"])
