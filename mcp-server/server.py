"""stdio MCP server for the Lab 3 HTTP services."""

import asyncio
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from jsonschema import Draft202012Validator, FormatChecker
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from routes import ROUTES

PORTS = {"proxy": 8080, "dw": 8081, "discovery": 8761, "sync": 8090}
ROUTES_BY_NAME = {route.name: route for route in ROUTES}
VALIDATORS = {route.name: Draft202012Validator(route.schema, format_checker=FormatChecker()) for route in ROUTES}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


HTTP = build_opener(NoRedirect())


def call_http(route, arguments):
    prefix = f"MCP_{route.service.upper()}"
    base = os.getenv(f"{prefix}_URL", f"http://127.0.0.1:{PORTS[route.service]}").rstrip("/")
    parsed = urlsplit(base)
    if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError(f"Configurează {prefix}_URL ca URL de bază al serviciului.")
    if parsed.scheme not in {"https", "http"}:
        raise ValueError(f"Configurează {prefix}_URL cu schema HTTP sau HTTPS.")

    path_values = {name: quote(arguments[name], safe="/" if name == "path" else "") for name, _ in route.path_params}
    query = urlencode({name: arguments[name] for name, _ in route.query if name in arguments}, doseq=True)
    path = route.path.format_map(path_values) + ("?" + query if query else "")
    body = {name: arguments[name] for name, _ in route.body if name in arguments}
    if route.approved_url:
        approved = {url.strip() for url in os.getenv("MCP_APPROVED_TARGETS", "").split(",")}
        if arguments[route.approved_url] not in approved:
            raise ValueError("Destinația trebuie înscrisă de operator în MCP_APPROVED_TARGETS.")
    headers = {"Accept": "application/xml" if arguments.get("format") == "xml" else "application/json"}
    if route.body:
        headers["Content-Type"] = "application/json"
    if "priority" in arguments:
        headers["X-Priority"] = arguments["priority"]
    token = os.getenv(f"{prefix}_TOKEN")
    if token:
        if parsed.scheme != "https" and parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError(f"Tokenul {prefix}_TOKEN necesită HTTPS sau loopback.")
        headers["Authorization"] = f"Bearer {token}"
    request = Request(base + path, data=json.dumps(body).encode() if route.body else None,
                      headers=headers, method=route.method)
    with HTTP.open(request, timeout=15) as response:
        raw = response.read().decode("utf-8", errors="replace")
        try:
            data = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            data = raw
        return {"status": response.status, "data": data}


def error(message):
    return types.CallToolResult(is_error=True, content=[types.TextContent(type="text", text=message)])


async def list_tools(_ctx, _params):
    return types.ListToolsResult(tools=[
        types.Tool(name=route.name, description=f"{route.service}: {route.method} {route.path}",
                   input_schema=route.schema)
        for route in ROUTES
    ])


async def call_tool(_ctx, params):
    route = ROUTES_BY_NAME.get(params.name)
    if route is None:
        return error("Tool necunoscut.")
    arguments = params.arguments or {}
    invalid = next(VALIDATORS[route.name].iter_errors(arguments), None)
    if invalid:
        field = ".".join(map(str, invalid.path))
        return error(f"Parametri invalizi{f' ({field})' if field else ''}: {invalid.message}")
    try:
        result = await asyncio.to_thread(call_http, route, arguments)
    except HTTPError as exc:
        with exc:
            status = exc.code
            reason = exc.reason
        return error(f"{route.method} {route.path}: HTTP {status} {reason}")
    except (URLError, OSError, TimeoutError):
        return error(f"{route.service}: conexiunea HTTP a eșuat sau a expirat.")
    except ValueError as exc:
        return error(str(exc))
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False))],
        structured_content=result,
    )


async def main():
    server = Server("pad-lab4", version="1.0.0", on_list_tools=list_tools, on_call_tool=call_tool)
    async with stdio_server() as (incoming, outgoing):
        await server.run(incoming, outgoing, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
