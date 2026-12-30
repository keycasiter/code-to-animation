"""Offline checks of client behavior. No server, credentials or media needed."""
import contextlib
import io
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import openfilm_mcp as bridge
sys.path.pop(0)


def result(text, error=False):
    return SimpleNamespace(isError=error, content=[SimpleNamespace(type="text", text=text)])


class OpenFilmClient(unittest.IsolatedAsyncioTestCase):
    async def test_wait_does_not_repeat_render(self):
        session = AsyncMock()
        session.call_tool.side_effect = [result("Still going: film_render. Call wait"), result("done")]
        with contextlib.redirect_stdout(io.StringIO()):
            await bridge.invoke(session, {"film_render", "wait"}, "film_render", {"fps": 24})
        self.assertEqual([c.args for c in session.call_tool.await_args_list],
                         [("film_render", {"fps": 24}), ("wait", {})])

    async def test_error_propagates_and_redacts(self):
        session = AsyncMock()
        session.call_tool.return_value = result("failed /open?key=private&to=here", True)
        with contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaises(RuntimeError):
            await bridge.invoke(session, {"open"}, "open", {})
        self.assertNotIn("private", out.getvalue())
        self.assertIn("failed", out.getvalue())

    async def test_missing_tool_does_not_run(self):
        session = AsyncMock()
        with self.assertRaises(ValueError):
            await bridge.invoke(session, set(), "film_render", {})
        session.call_tool.assert_not_awaited()

    def test_disabled_and_http_refused(self):
        for enabled, transport in ((False, "stdio"), (True, "http")):
            with self.assertRaises(ValueError):
                bridge.allowed(dict(enabled=enabled, transport={"type": transport}))

    def test_child_diagnostics_redacted_across_writes(self):
        import subprocess

        with contextlib.redirect_stderr(io.StringIO()) as err:
            with bridge.filtered_stderr() as stream:
                subprocess.run([
                    sys.executable, "-c",
                    "import os; os.write(2, b'warning /open?ke'); "
                    "os.write(2, b'y=secret&to=here\\nlast&KEY=tail')",
                ], stderr=stream, check=True)
        self.assertEqual(err.getvalue(), "warning /open?key=[redacted]&to=here\nlast&KEY=[redacted]")

    def test_error_message_redacted(self):
        from unittest.mock import patch

        with patch.object(sys, "argv", ["bridge", ".", "open"]), \
             patch.object(bridge, "launch", side_effect=ValueError("bad /open?key=secret")), \
             contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
            bridge.main()
        self.assertIn("bad /open?key=[redacted]", err.getvalue())
        self.assertNotIn("secret", err.getvalue())
