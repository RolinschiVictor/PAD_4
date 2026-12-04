#!/usr/bin/env bash
set -euo pipefail

if (( $# < 1 || $# > 2 )); then
  echo "Utilizare: bash scripts/mcp-call.sh NUME_TOOL '[parametri JSON]'" >&2
  exit 2
fi

cd "$(dirname "${BASH_SOURCE[0]}")/.."
docker run --rm -i --network host \
  -v "$PWD/mcp-server:/mcp:ro" \
  -e MCP_PROXY_URL="${MCP_PROXY_URL:-http://127.0.0.1:8088}" \
  python:3.12-slim sh -ec '
    pip install -q --disable-pip-version-check --root-user-action=ignore -r /mcp/requirements.txt
    exec python - "$@"
  ' sh "$@" <<'PY'
import asyncio
import json
import os
import sys

from mcp import Client, StdioServerParameters


async def main():
    try:
        arguments = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
        if not isinstance(arguments, dict):
            raise ValueError("Parametrii trebuie scriși ca obiect JSON.")
    except ValueError as exc:
        sys.exit(f"Parametri invalizi: {exc}")

    server = StdioServerParameters(
        command=sys.executable,
        args=["/mcp/server.py"],
        env={"MCP_PROXY_URL": os.environ["MCP_PROXY_URL"]},
    )
    async with Client(server, read_timeout_seconds=20) as client:
        result = await client.call_tool(sys.argv[1], arguments)
        if result.is_error:
            for item in result.content:
                if item.type == "text":
                    print(item.text, file=sys.stderr)
            return 1
        print(json.dumps(result.structured_content, ensure_ascii=False, indent=2))
        return 0


sys.exit(asyncio.run(main()))
PY
