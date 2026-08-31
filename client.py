"""MCP 2.x stdio client for the companion server.py example."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


PROJECT_DIRECTORY = Path(__file__).resolve().parent
SERVER_PATH = PROJECT_DIRECTORY / "server.py"


def _read_integer(prompt: str) -> int:
    """Prompt until the user provides a valid integer."""
    while True:
        raw_value = input(prompt).strip()
        try:
            return int(raw_value)
        except ValueError:
            print("Please enter a whole number.")


def _read_number_list() -> list[float]:
    """Prompt until the user provides a non-empty comma-separated numeric list."""
    while True:
        raw_values = input("Numbers for the average (comma-separated): ").strip()
        try:
            numbers = [float(value.strip()) for value in raw_values.split(",")]
        except ValueError:
            print("Please enter numbers separated by commas, for example: 10, 20, 30")
            continue

        if numbers and all(value.strip() for value in raw_values.split(",")):
            return numbers
        print("Please enter at least one number.")


def _tool_result_value(result: Any) -> Any:
    """Return a tool's structured value, or its text content, raising for MCP errors."""
    if getattr(result, "is_error", False):
        message = "\n".join(
            block.text for block in result.content if getattr(block, "type", None) == "text"
        )
        raise RuntimeError(message or "The MCP server reported a tool error.")

    structured_value = getattr(result, "structured_content", None)
    if structured_value is not None:
        # MCP 2.1.1 represents scalar structured outputs as {"result": value}.
        if isinstance(structured_value, dict) and set(structured_value) == {"result"}:
            return structured_value["result"]
        return structured_value

    text_parts = [block.text for block in result.content if getattr(block, "type", None) == "text"]
    return "\n".join(text_parts)


async def main() -> None:
    """Start server.py as a child process and make MCP requests over stdio."""
    first_number = _read_integer("First number: ")
    second_number = _read_integer("Second number: ")
    average_numbers = _read_number_list()

    server_parameters = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_PATH)],
        cwd=PROJECT_DIRECTORY,
    )

    async with stdio_client(server_parameters) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()

            tools = await session.list_tools()
            print("Available tools: " + ", ".join(tool.name for tool in tools.tools))

            add_result = await session.call_tool(
                "add_numbers", {"a": first_number, "b": second_number}
            )
            print(f"Add result: {_tool_result_value(add_result)}")

            multiply_result = await session.call_tool(
                "multiply_numbers", {"a": first_number, "b": second_number}
            )
            print(f"Multiply result: {_tool_result_value(multiply_result)}")

            average_result = await session.call_tool(
                "calculate_average", {"numbers": average_numbers}
            )
            print(f"Average result: {_tool_result_value(average_result)}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:
        print(f"Client failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
