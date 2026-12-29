"""Packet parsing tests work even in a sandbox without socket permissions."""

from pathlib import Path
import tempfile
import unittest
import blind
import review_server
from run import dump


class LocalReview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "left.mp4").write_bytes(b"left")
        (root / "right.mp4").write_bytes(b"right")
        dump(
            root / "list.json",
            [
                dict(
                    run="case",
                    brief="正文 </script>",
                    base="left.mp4",
                    candidate="right.mp4",
                )
            ],
        )
        blind.pack(root / "list.json", root / "pack")
        self.folder = root / "pack" / "review-1"

    def test_only_named_files(self):
        (self.folder / "secret.json").write_text("test")
        (self.folder / "foreign.mp4").write_bytes(b"hidden")
        token, ids, assets = review_server.load_packet(self.folder)
        self.assertEqual(len(assets), 3)
        self.assertIn(token.encode(), assets[""])
        self.assertNotIn("正文 </script>".encode(), assets[""])
        self.assertEqual(
            {value for key, value in assets.items() if key}, {b"left", b"right"}
        )

    def test_packet_html_not_served(self):
        path = self.folder / "index.html"
        path.write_text("<script>unsafe()</script>" + path.read_text())
        self.assertNotIn(b"unsafe()", review_server.load_packet(self.folder)[2][""])

    def test_no_symlinks(self):
        path = next(self.folder.glob("*.mp4"))
        path.rename(path.with_suffix(".bak"))
        path.symlink_to(path.with_suffix(".bak"))
        with self.assertRaises(ValueError):
            review_server.load_packet(self.folder)

    def test_cancelled_media_request(self):
        from unittest.mock import patch

        with patch.object(review_server, "ThreadingHTTPServer") as server:
            review_server.service(self.folder, self.folder.parent / "receipt.json")
            handler = server.call_args.args[1]
        with patch.object(review_server.BaseHTTPRequestHandler, "handle") as handle:
            for error in (BrokenPipeError, ConnectionResetError):
                handle.side_effect = error
                handler.handle(handler.__new__(handler))
            handle.side_effect = RuntimeError
            with self.assertRaises(RuntimeError):
                handler.handle(handler.__new__(handler))
