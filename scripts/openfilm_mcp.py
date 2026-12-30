"""Call a local OpenFilm tool via Codex's configured stdio server when no host tool is exposed."""
import argparse
import asyncio
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from threading import Thread

LOCAL = {
    "open", "skill", "list_files", "read_file", "write_file", "edit_file",
    "bring_in", "cut_add", "film_look", "film_render", "film_export",
    "film_history", "sound_analyze", "sound_mix",
}


def launch(project, tool, arguments):
    project = project.expanduser().resolve(strict=True)
    if not project.is_dir():
        raise ValueError("Expected an OpenFilm project directory")
    if not isinstance(arguments, dict) or "_confirmed" in arguments:
        raise ValueError("Expected local tool arguments as a JSON object")
    if tool == "open":
        if arguments:
            raise ValueError("open uses the specified project directory only")
        arguments = {"project": str(project)}
    elif not ((project / "film.html").is_file() or (project / ".openfilm").is_dir()):
        raise ValueError("No OpenFilm project here. For a new project, run open first.")
    return project, arguments


def allowed(config):
    if not config.get("enabled") or config["transport"]["type"] != "stdio":
        raise ValueError("An enabled OpenFilm stdio server is required")
    enabled = config.get("enabled_tools")
    tools = LOCAL | {"wait"}
    if enabled is not None:
        tools = tools.intersection(enabled)
    return tools.difference(config.get("disabled_tools") or [])


def redact(text):
    return re.sub(r"([?&]key=)[^&\s]+", r"\1[redacted]", text, flags=re.IGNORECASE)


@contextmanager
def filtered_stderr():
    """The SDK passes a file descriptor to its subprocess. Drain it during rendering."""
    read_fd, write_fd = os.pipe()

    def forward():
        with os.fdopen(read_fd, encoding="utf-8", errors="replace") as source:
            for line in source:
                print(redact(line), file=sys.stderr, end="", flush=True)

    thread = Thread(target=forward, daemon=True)
    thread.start()
    try:
        with os.fdopen(write_fd, "w", encoding="utf-8") as sink:
            yield sink
    finally:
        # A detached Studio process may still hold a copy of the descriptor.
        thread.join(timeout=1)


async def invoke(session, tools, name, args):
    while True:
        if name not in tools:
            raise ValueError(f"OpenFilm tool unavailable: {name}")
        result = await session.call_tool(name, args)
        # OpenFilm also returns the preview's local path in the text block.
        text = "\n".join(x.text for x in result.content if x.type == "text")
        print(redact(text), flush=True)
        if result.isError or (name == "wait" and text.startswith("Nothing is still going")):
            raise RuntimeError(f"{name} failed")
        if not text.startswith("Still going:"):
            return
        name, args = "wait", {}


async def run(project, name, args):
    try:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
    except ImportError as exc:
        raise RuntimeError("Use a Python environment with the MCP SDK (mcp 1.x)") from exc
    with filtered_stderr() as log:
        config = json.loads(subprocess.check_output(
            ["codex", "mcp", "get", "openfilm", "--json"], timeout=15, stderr=log
        ))
    tools = allowed(config)
    if name not in tools:
        raise ValueError(f"Disabled OpenFilm tool: {name}")
    t = config["transport"]
    env = {k: os.environ[k] for k in t.get("env_vars") or [] if k in os.environ}
    env.update(t.get("env") or {})
    env["OPENFILM_NO_BROWSER"] = "1"
    server = StdioServerParameters(command=t["command"], args=t.get("args") or [],
                                   env=env, cwd=project)
    with filtered_stderr() as log:
        async with stdio_client(server, errlog=log) as streams, ClientSession(*streams) as s:
            info = (await s.initialize()).serverInfo
            if info.name != "openfilm":
                raise RuntimeError("Unexpected MCP server")
            offered = {tool.name for tool in (await s.list_tools()).tools}
            print(redact(f"OpenFilm MCP {info.version} · {name} · {project}"), file=sys.stderr)
            await invoke(s, tools & offered, name, args)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("tool", choices=sorted(LOCAL))
    parser.add_argument("arguments", nargs="?", default="{}", help="JSON object or - for stdin")
    args = parser.parse_args()
    try:
        data = json.loads(sys.stdin.read() if args.arguments == "-" else args.arguments)
        project, params = launch(args.project, args.tool, data)
        asyncio.run(run(project, args.tool, params))
    except Exception as exc:
        while getattr(exc, "exceptions", None):
            exc = exc.exceptions[0]
        parser.exit(1, f"OpenFilm MCP: {redact(str(exc))}\n")


if __name__ == "__main__":
    main()
