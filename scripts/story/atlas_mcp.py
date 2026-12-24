"""Serve the verified local Atlas snapshot to a trusted MCP client over stdio."""

import asyncio
import logging
import sys
from collections.abc import Callable
from importlib import import_module

from pipeline import atlas_dataset


def main() -> int:
    try:
        # Keep the CLI and type checks independent of the optional SDK.
        server_module = import_module("mcp.server")
        stdio = import_module("mcp.server.stdio")
        types = import_module("mcp.types")
    except ImportError:
        print("Atlas MCP requires the optional Python MCP SDK v1; see the README.", file=sys.stderr)
        return 1

    try:
        atlas = atlas_dataset.load()
    except ValueError as error:
        print(f"Atlas MCP: {error}", file=sys.stderr)
        return 1

    server = server_module.Server(
        "local-tsunami-atlas",
        instructions=(
            "Internal descriptive historical data, not a warning system. "
            "Use only a trusted local client; clients may forward responses. "
            "Public release and arrival comparison are not allowed."
        ),
    )
    annotations = types.ToolAnnotations(readOnlyHint=True, openWorldHint=False)
    event = {"event_id": {"type": "string", "description": "Event ID returned by events."}}
    page: dict[str, object] = {
        **event,
        "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 20},
        "offset": {"type": "integer", "minimum": 0, "default": 0},
    }
    methods: dict[str, Callable[..., atlas_dataset.Row]] = {}
    tools: list[object] = []

    def register(
        name: str,
        method: Callable[..., atlas_dataset.Row],
        description: str,
        properties: dict[str, object],
        *required: str,
    ) -> None:
        methods[name] = method
        tools.append(
            types.Tool(
                name=name,
                description=description,
                inputSchema={
                    "type": "object",
                    "properties": properties,
                    "required": list(required),
                    "additionalProperties": False,
                },
                annotations=annotations,
            )
        )

    register("describe", atlas.describe, "Describe the snapshot, restrictions and row counts.", {})
    register(
        "events",
        atlas.events,
        "List events or search their labels and IDs.",
        {"query": {"type": ["string", "null"], "maxLength": 128, "default": None}},
    )
    register(
        "reports",
        atlas.reports,
        "Page an event's source reports, retaining native clocks and source flags. "
        "Published estimates are not observations.",
        {**page, "source": {"enum": ["ntwc", "ncei", None], "default": None}},
        "event_id",
    )
    register("places", atlas.places, "Page an event's places.", page, "event_id")
    register("stations", atlas.stations, "Page an event's stations.", page, "event_id")
    register(
        "coverage",
        atlas.coverage,
        "Get one complete native coverage record; it may be large.",
        {**event, "station_id": {"type": "string", "description": "ID returned by stations."}},
        "event_id",
        "station_id",
    )

    async def list_tools() -> list[object]:
        return tools

    async def call_tool(name: str, arguments: dict[str, object]) -> object:
        method = methods.get(name)
        if method is None:
            error = "Unknown Atlas tool."
        else:
            try:
                return method(**arguments)
            except ValueError as invalid:
                error = str(invalid)  # The reader reports only static validation messages.
            except TypeError:
                error = "Invalid arguments; check the tool's input schema."
        return types.CallToolResult(
            isError=True, content=[types.TextContent(type="text", text=error)]
        )

    server.list_tools()(list_tools)
    # The reader checks raw value types; SDK schema errors can echo caller input.
    server.call_tool(validate_input=False)(call_tool)

    async def serve() -> None:
        async with stdio.stdio_server() as (read, write):
            await server.run(read, write, server.create_initialization_options())

    # SDK diagnostics may echo malformed requests. Leave startup errors above on stderr.
    logging.getLogger("mcp").setLevel(logging.CRITICAL)
    asyncio.run(serve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
