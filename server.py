"""A hands-on MCP 2.x server using the SDK's MCPServer API and stdio transport."""

# Allow modern type annotations without evaluating them immediately at runtime.
from __future__ import annotations

# Standard-library modules used by the resource and file tools.
import json
import math
import mimetypes
from pathlib import Path
from typing import Any

# MCPServer is the MCP 2.x server class. ToolError becomes a useful MCP error result.
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError


# Find this file's folder once. Every file request is restricted to this directory.
PROJECT_DIRECTORY = Path(__file__).resolve().parent
# Keep the version in one place so the server resource can report it.
SERVER_VERSION = "1.0.0"

# Step 1: Create the MCP server and describe it to connected MCP clients.
server = MCPServer(
    name="python-math-and-files",
    title="Python Math and File Tools",
    description="A small MCP 2.x server with math tools and safely scoped file tools.",
    instructions="Use the math tools for arithmetic. File tools may only access files in the project directory.",
    version=SERVER_VERSION,
)


def _resolve_project_file(filename: str) -> Path:
    """Return a regular file in this project, rejecting traversal and unsafe paths."""
    # Step 2a: Reject empty and malformed input before touching the file system.
    if not filename or not filename.strip():
        raise ToolError("A non-empty filename is required.")
    if "\x00" in filename:
        raise ToolError("The filename contains a null byte and is not allowed.")

    # Step 2b: Convert the supplied string into a Path object.
    supplied_path = Path(filename)
    # Step 2c: Relative paths start in PROJECT_DIRECTORY. resolve() normalizes
    # '..' components and follows symlinks, making the next security check reliable.
    candidate = (
        supplied_path.resolve(strict=False)
        if supplied_path.is_absolute()
        else (PROJECT_DIRECTORY / supplied_path).resolve(strict=False)
    )

    try:
        # Step 2d: This succeeds only when candidate is inside PROJECT_DIRECTORY.
        candidate.relative_to(PROJECT_DIRECTORY)
    except ValueError as exc:
        # A path such as '../secret.txt' or a symlink outside the project is rejected.
        raise ToolError("Access denied: files must be inside the project directory.") from exc

    # Step 2e: Return only existing regular files, never directories or missing paths.
    if not candidate.exists():
        raise ToolError(f"File not found: {filename}")
    if not candidate.is_file():
        raise ToolError(f"Not a regular file: {filename}")
    return candidate


def _read_project_text_file(filename: str) -> tuple[Path, str]:
    """Read a UTF-8 text file after applying the project's path-safety policy."""
    # Step 3a: Reuse the central safety check so all text reads get identical protection.
    path = _resolve_project_file(filename)
    try:
        # Step 3b: Decode the approved file as UTF-8 text.
        return path, path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        # Step 3c: Convert an expected read error into an MCP-friendly error response.
        raise ToolError(f"File is not valid UTF-8 text: {filename}") from exc
    except OSError as exc:
        raise ToolError(f"Could not read {filename}: {exc.strerror or str(exc)}") from exc


# Step 4: Register this Python function as the MCP tool named 'add_numbers'.
# MCP derives the tool's input schema from the int annotations and validates calls.
@server.tool()
def add_numbers(a: int, b: int) -> int:
    """Add two integers and return their sum."""
    return a + b


# Step 5: Register a second tool. Its return value is serialized into an MCP result.
@server.tool()
def multiply_numbers(a: int, b: int) -> int:
    """Multiply two integers and return their product."""
    return a * b


# Step 6: Register an average tool whose input is a list of floating-point numbers.
@server.tool()
def calculate_average(numbers: list[float]) -> float:
    """Calculate the arithmetic mean of a non-empty list of finite numbers."""
    # Avoid division by zero and explain the problem through the MCP result.
    if not numbers:
        raise ToolError("numbers must contain at least one value.")
    # Reject NaN and infinity because they do not produce a meaningful average.
    if not all(math.isfinite(number) for number in numbers):
        raise ToolError("numbers must contain only finite values.")
    # Sum the validated values and divide by their count.
    return sum(numbers) / len(numbers)


# Step 7: Register a file-reading tool. It can only read safe project files.
@server.tool()
def read_text_file(filename: str) -> str:
    """Read a UTF-8 text file located inside this MCP project directory."""
    # The helper validates the path, reads the file, and returns its text content.
    _, content = _read_project_text_file(filename)
    return content


# Step 8: Register a metadata tool that uses the same path-safety policy.
@server.tool()
def get_file_info(filename: str) -> dict[str, Any]:
    """Return metadata for a regular file located inside this MCP project directory."""
    # First confirm the requested path is an allowed regular file.
    path = _resolve_project_file(filename)
    try:
        # stat() provides the file size and other file-system metadata.
        stat = path.stat()
    except OSError as exc:
        raise ToolError(f"Could not inspect {filename}: {exc.strerror or str(exc)}") from exc

    # Guess a MIME type from the filename extension; use a safe default if unknown.
    mime_type, _ = mimetypes.guess_type(path.name)
    # The dictionary becomes structured data in the MCP tool result.
    return {
        "filename": str(path.relative_to(PROJECT_DIRECTORY)),
        "size_bytes": stat.st_size,
        "mime_type": mime_type or "application/octet-stream",
        "is_file": path.is_file(),
    }


# Step 9: Register a static MCP resource. A client reads it by URI, not by tool call.
@server.resource(
    "info://server",
    name="server_information",
    title="Server information",
    description="Version and capability information for this example MCP server.",
    mime_type="application/json",
)
def server_information() -> str:
    """Return a JSON description of the running MCP server."""
    # JSON text matches the resource's declared application/json MIME type.
    return json.dumps(
        {
            "name": "python-math-and-files",
            "version": SERVER_VERSION,
            "transport": "stdio",
            "tools": [
                "add_numbers",
                "multiply_numbers",
                "calculate_average",
                "read_text_file",
                "get_file_info",
            ],
            "prompts": ["summarize_file"],
            "project_directory": PROJECT_DIRECTORY.name,
        },
        indent=2,
    )


# Step 10: Register an MCP prompt template. A client asks for it by name and filename.
@server.prompt(
    name="summarize_file",
    title="Summarize a project file",
    description="Creates a user prompt asking for a concise summary of a safe project text file.",
)
def summarize_file(filename: str) -> str:
    """Create a prompt containing the selected project's UTF-8 text file."""
    # Reuse the safe reader so prompts cannot expose files outside this project.
    _, content = _read_project_text_file(filename)
    # MCP turns this string into a user message for the requesting client.
    return f"Summarize this file, {filename}, concisely.\n\n---\n{content}\n---"


# Step 11: Start only when this module is executed directly, not when it is imported.
if __name__ == "__main__":
    # Start the MCP 2.x stdio transport. JSON-RPC travels through standard input/output.
    server.run(transport="stdio")
