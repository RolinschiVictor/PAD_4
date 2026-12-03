"""List the server's tools and exercise a valid and an invalid call over stdio."""

import argparse
import asyncio
from importlib.metadata import version
import os
from pathlib import Path
import sys

from mcp import Client, StdioServerParameters

from routes import ROUTES


async def demo(post_id):
    env = {name: value for name, value in os.environ.items() if name.startswith("MCP_")}
    server = StdioServerParameters(command=sys.executable,
                                   args=[str(Path(__file__).with_name("server.py"))], env=env)
    async with Client(server, read_timeout_seconds=20) as client:
        print(f"MCP SDK {version('mcp')} | protocol {client.protocol_version} | transport stdio")
        result = await client.list_tools()
        schemas = {tool.name: tool.input_schema for tool in result.tools}
        expected = {route.name: route.schema for route in ROUTES}
        if len(result.tools) != len(ROUTES) or schemas != expected or result.next_cursor:
            raise RuntimeError("Lista tool-urilor sau schemele diferă de inventarul API.")
        for tool in result.tools:
            print(f"{tool.name} → {tool.description}")
        print(f"PASS tools/list: {len(schemas)} tool-uri")

        name = "proxy_get_post" if post_id else "proxy_list_posts"
        args = {"id": post_id} if post_id else {"size": 1}
        valid = await client.call_tool(name, args)
        if valid.is_error or not valid.structured_content or valid.structured_content["status"] != 200:
            raise RuntimeError(f"Apelul {name} a eșuat: {valid.content}")
        print(f"PASS {name}: HTTP 200")

        invalid = await client.call_tool("proxy_create_post", {"text": "Lipsește autorul"})
        if not invalid.is_error or not any("userId" in item.text for item in invalid.content if item.type == "text"):
            raise RuntimeError("Parametrii invalizi trebuiau respinși cu o eroare care identifică userId.")
        print(f"PASS proxy_create_post: {invalid.content[0].text}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--post-id", help="Citește postarea cu acest ID în demo.")
    parser.add_argument("--mapping", action="store_true", help="Afișează tabelul Markdown al rutelor.")
    args = parser.parse_args()
    if args.mapping:
        print("| Tool | Serviciu | Metodă | Rută |\n| --- | --- | --- | --- |")
        for route in ROUTES:
            print(f"| `{route.name}` | {route.service} | {route.method} | `{route.path}` |")
    else:
        asyncio.run(demo(args.post_id))


if __name__ == "__main__":
    main()
