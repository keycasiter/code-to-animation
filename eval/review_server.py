"""Loopback review of one anonymous packet. No directory serving or uploads."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
from threading import Lock

from run import dump, nonempty, require, unique


def load_packet(folder):
    # Do not serve user-supplied HTML. Rebuild from the installed template and data.
    text = (folder / "index.html").read_text(encoding="utf8")
    raw = text.split("const data=", 1)[1].split(";\nconst sections=", 1)[0]
    data = json.loads(raw, object_pairs_hook=unique)
    token = data["packet"]
    require(re.fullmatch("[0-9a-f]{24}", token), "bad packet token")
    items = {}
    assets = {}
    for row in data["items"]:
        key = row["id"]
        require(
            re.fullmatch("[0-9a-f]{16}", key)
            and key not in items
            and nonempty(row["brief"]),
            "invalid question",
        )
        items[key] = dict(id=key, brief=row["brief"])
        for side in "AB":
            name = f"{key}-{side}.mp4"
            path = folder / name
            require(path.is_file() and not path.is_symlink(), "missing media")
            assets[name] = path.read_bytes()
    require(items, "empty packet")
    payload = json.dumps(
        dict(packet=token, items=list(items.values())), ensure_ascii=False
    ).replace("<", "\\u003c")
    template = Path(__file__).with_name("ballot.html").read_text(encoding="utf8")
    assets[""] = template.replace("__PACKET__", payload).encode()
    return token, set(items), assets


def service(folder, receipt):
    token, ids, assets = load_packet(folder)
    prefix = "/" + secrets.token_urlsafe(24) + "/"
    lock = Lock()
    require(not receipt.exists(), "provide a new receipt path")

    class Review(BaseHTTPRequestHandler):
        def handle(self):
            # Seeking or closing a tab can cancel a pending MP4 range request.
            try:
                super().handle()
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True

        def log_message(self, *args):
            pass

        def reply(self, status, body=b"", kind="text/plain", headers=None):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Length", str(len(body)))
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def local(self):
            return self.headers.get("Host") == authority and self.path.startswith(
                prefix
            )

        def do_GET(self):
            name = self.path[len(prefix) :]
            if not self.local() or name not in assets:
                return self.reply(404)
            data = assets[name]
            if not name:
                return self.reply(200, data, "text/html; charset=utf-8")
            headers = {"Accept-Ranges": "bytes"}
            value = self.headers.get("Range")
            if not value:
                return self.reply(200, data, "video/mp4", headers)
            m = re.fullmatch(r"bytes=(\d{1,18})-(\d{0,18})", value)
            n = len(data)
            if m:
                start = int(m[1])
                end = min(n - 1, int(m[2])) if m[2] else n - 1
                if start <= end:
                    headers["Content-Range"] = f"bytes {start}-{end}/{n}"
                    return self.reply(206, data[start : end + 1], "video/mp4", headers)
            self.reply(416, headers={"Content-Range": f"bytes */{n}"})

        do_HEAD = do_GET

        def do_POST(self):
            if not (
                self.local()
                and self.path == prefix + "submit"
                and self.headers.get("Origin") == "http://" + authority
                and self.headers.get_content_type() == "application/json"
            ):
                return self.reply(403)
            try:
                size = int(self.headers["Content-Length"])
                require(0 < size <= 512 * 1024, "bad size")
                record = json.loads(self.rfile.read(size), object_pairs_hook=unique)
                require(
                    set(record) == {"packet", "judge", "answers"}
                    and record["packet"] == token
                    and nonempty(record["judge"]),
                    "bad identity",
                )
                rows = record["answers"]
                require(isinstance(rows, dict) and set(rows) == ids, "incomplete")
                for row in rows.values():
                    require(
                        isinstance(row, list)
                        and len(row) == 3
                        and all(map(nonempty, row))
                        and row[0] in ("A", "B", "tie"),
                        "bad observation",
                    )
                with lock:
                    dump(receipt, record)
            except FileExistsError:
                return self.reply(409)
            except (KeyError, TypeError, ValueError):
                return self.reply(400)
            except OSError:
                return self.reply(500)
            self.reply(201, b"saved")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Review)
    authority = f"127.0.0.1:{server.server_port}"
    return server, "http://" + authority + prefix


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("packet", type=Path)
    cli.add_argument("receipt", type=Path)
    args = cli.parse_args()
    server, url = service(args.packet, args.receipt)
    with server:
        print(url, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
