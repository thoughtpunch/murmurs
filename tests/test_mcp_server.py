"""Unit and end-to-end stdio protocol tests for murmurs.mcp_server (100% synthetic data)."""
import asyncio
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from helpers import create_synthetic_library

from murmurs import Store

HAS_MCP = importlib.util.find_spec("mcp") is not None


@unittest.skipUnless(HAS_MCP, "optional mcp extra not installed")
class McpServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = create_synthetic_library(Path(self.tmp.name))
        self.cache = Path(self.tmp.name) / "cache"
        self.store = Store(self.lib, self.cache)

    def tearDown(self):
        self.tmp.cleanup()

    def test_build_tools_resource_prompts_and_errors(self):
        from mcp.server.mcpserver.exceptions import ToolError

        from murmurs import mcp_server

        server = mcp_server.build(self.store)

        async def exercise():
            tools = await server.list_tools()
            tool_map = {t.name: t for t in tools}
            self.assertEqual(
                set(tool_map),
                {"library_status", "list_memos", "search_memos", "get_memo", "get_audio_path"},
            )
            for tool in tools:
                self.assertTrue(tool.annotations.read_only_hint)
                self.assertFalse(tool.annotations.destructive_hint)
                self.assertTrue(tool.annotations.idempotent_hint)
                self.assertFalse(tool.annotations.open_world_hint)

            # Call every tool via server.call_tool
            async def call_json(name: str, args: dict) -> dict:
                res = await server.call_tool(name, args)
                self.assertFalse(res.is_error)
                return json.loads(res.content[0].text)

            status = await call_json("library_status", {})
            self.assertEqual(status["recordings"], 3)

            listed = await call_json("list_memos", {"folder": "Ideas"})
            self.assertEqual(listed["total"], 1)

            searched = await call_json("search_memos", {"query": "roofer monday"})
            self.assertEqual(searched["memos_matched"], 1)

            memo = await call_json("get_memo", {"memo": "Roof plan", "start_s": 5})
            self.assertIn("Call the roofer Monday.", memo["text"])

            audio = await call_json("get_audio_path", {"memo": "Roof plan"})
            self.assertTrue(audio["on_this_mac"])
            self.assertTrue(audio["audio_path"].endswith(".m4a"))

            missing_audio = await call_json("get_audio_path", {"memo": "Not here"})
            self.assertFalse(missing_audio["on_this_mac"])
            self.assertIsNone(missing_audio["audio_path"])

            # Error path raises ToolError
            with self.assertRaises(ToolError):
                await server.call_tool("get_memo", {"memo": "does-not-exist"})

            # Resource: murmurs://status
            resources = await server.list_resources()
            self.assertEqual([str(r.uri) for r in resources], ["murmurs://status"])
            res_contents = await server.read_resource("murmurs://status")
            res_json = json.loads(res_contents[0].content)
            self.assertEqual(res_json["recordings"], 3)

            # Prompts: all four prompts and all branches
            prompts = await server.list_prompts()
            self.assertEqual(
                {p.name for p in prompts},
                {"voice_memos", "memo_summary", "memo_search", "memo_actions"},
            )
            p_empty = await server.get_prompt("voice_memos", {"request": ""})
            self.assertIn("list_memos", p_empty.messages[0].content.text)
            p_latest = await server.get_prompt("voice_memos", {"request": "latest"})
            self.assertIn("has_transcript: true", p_latest.messages[0].content.text)
            p_query = await server.get_prompt("voice_memos", {"request": "roof"})
            self.assertIn("search_memos", p_query.messages[0].content.text)

            p_sum_latest = await server.get_prompt("memo_summary", {"memo": "latest"})
            self.assertIn("most recent memo", p_sum_latest.messages[0].content.text)
            p_sum_named = await server.get_prompt("memo_summary", {"memo": "Roof plan"})
            self.assertIn("Roof plan", p_sum_named.messages[0].content.text)

            p_search_plain = await server.get_prompt("memo_search", {"query": "roof"})
            self.assertNotIn("constrained to", p_search_plain.messages[0].content.text)
            p_search_dates = await server.get_prompt(
                "memo_search", {"query": "roof", "since": "2026-12-01", "until": "2026-12-07"}
            )
            self.assertIn("constrained to", p_search_dates.messages[0].content.text)

            p_act_latest = await server.get_prompt("memo_actions", {"memo": "latest"})
            self.assertIn("most recent memo", p_act_latest.messages[0].content.text)
            p_act_named = await server.get_prompt("memo_actions", {"memo": "Roof plan"})
            self.assertIn("Roof plan", p_act_named.messages[0].content.text)

        asyncio.run(exercise())

    def test_serve_uses_stdio_transport(self):
        from murmurs import mcp_server

        fake = MagicMock()
        with patch.object(mcp_server, "build", return_value=fake):
            mcp_server.serve()
        fake.run.assert_called_once_with(transport="stdio")

    def test_stdio_end_to_end_protocol(self):
        from mcp import ClientSession
        from mcp.client.stdio import StdioServerParameters, stdio_client

        async def run_client():
            params = StdioServerParameters(
                command=sys.executable,
                args=[
                    "-m",
                    "murmurs",
                    "--library",
                    str(self.lib),
                    "--cache",
                    str(self.cache),
                    "mcp",
                ],
            )
            with open(os.devnull, "w", encoding="utf-8") as devnull:
                async with stdio_client(params, errlog=devnull) as (read, write), ClientSession(read, write) as session:
                    init = await session.initialize()
                    self.assertEqual(init.server_info.name, "murmurs")

                    tools = await session.list_tools()
                    self.assertEqual(len(tools.tools), 5)

                    res = await session.call_tool("library_status", {})
                    self.assertFalse(res.is_error)
                    self.assertIn('"recordings": 3', res.content[0].text)

                    search_res = await session.call_tool("search_memos", {"query": '"roof leaks"'})
                    self.assertFalse(search_res.is_error)
                    self.assertIn("Roof plan", search_res.content[0].text)

                    err_res = await session.call_tool("get_memo", {"memo": "unknown-id"})
                    self.assertTrue(err_res.is_error)

                    prompts = await session.list_prompts()
                    self.assertEqual(len(prompts.prompts), 4)

                    resources = await session.list_resources()
                    self.assertEqual(len(resources.resources), 1)
                    read_res = await session.read_resource("murmurs://status")
                    self.assertEqual(json.loads(read_res.contents[0].text)["recordings"], 3)

        asyncio.run(run_client())


if __name__ == "__main__":
    unittest.main()
