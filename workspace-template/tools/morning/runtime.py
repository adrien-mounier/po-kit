"""Explicitly started loopback morning view; no collection, polling of sources or register writes."""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import socketserver
import subprocess
import sys
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlsplit
from urllib.request import Request, build_opener, ProxyHandler

import model

META = "state/morning-runtime.json"
SERVICE = "morning-brief"
LOCAL = build_opener(ProxyHandler({}))


def probe(meta):
    if not re.fullmatch(r"http://127\.0\.0\.1:[1-9]\d{0,4}/morning\.html", meta.get("url", "")) or not 0 < urlsplit(meta["url"]).port <= 65535:
        raise ValueError("The morning runner metadata must identify a loopback view.")
    request = Request(meta["url"].replace("/morning.html", "/health"))
    with LOCAL.open(request, timeout=2) as response:
        result = json.load(response)
    if result.get("service") != SERVICE or result.get("instance") != meta.get("instance"):
        raise ValueError("The existing local view's identity does not match its metadata. Preserve it and inspect the runner.")
    return result


class MorningServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, workspace, instance, port=0):
        self.workspace = workspace.resolve()
        self.instance = instance
        self.stop_token = secrets.token_hex(32)
        super().__init__(("127.0.0.1", port), Handler)

    def server_bind(self):
        # HTTPServer's, without its lookup of the address's name: a Mac can take half a minute over it.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class Handler(BaseHTTPRequestHandler):
    server_version = "MorningView/1"

    def log_message(self, *_):
        pass

    def permitted(self):
        host = self.headers.get("Host", "")
        expected = f"127.0.0.1:{self.server.server_port}"
        if host != expected or self.client_address[0] != "127.0.0.1":
            return False
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin == f"http://127.0.0.1:{self.server.server_port}"

    def send(self, code, data=b"", content_type="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self.permitted():
            self.send(403, b'{"error":"Local view origin required"}')
            return
        path = unquote(urlsplit(self.path).path)
        if path == "/health":
            self.send(200, json.dumps({"service": SERVICE, "version": 1,
                                       "instance": self.server.instance}).encode())
            return
        if path == "/status.json":
            try:
                self.send(200, json.dumps(model.current_status(self.server.workspace)).encode())
            except (ValueError, OSError, KeyError):
                self.send(503, b'{"error":"Saved-view receipt cannot be verified"}')
            return
        if path == "/favicon.ico":
            self.send(204, b"", "image/x-icon")
            return
        if path in {"/", "/morning.html"}:
            relative = "morning.html"
        elif re.fullmatch(r"/(?:weekly|steering)/20\d\d-\d\d-\d\d[A-Za-z0-9_./-]*\.(?:html|md)", path):
            relative = path[1:]
        else:
            self.send(404, b'{"error":"View not found"}')
            return
        views = (self.server.workspace / "views").resolve()
        target = (views / relative).resolve()
        if not target.is_relative_to(views) or any(part in {".", ".."} for part in Path(relative).parts):
            self.send(403, b'{"error":"View path rejected"}')
            return
        # Reject directory symlinks as well as files redirected outside the view directory.
        cursor = views
        for part in Path(relative).parts:
            cursor /= part
            if cursor.is_symlink():
                self.send(403, b'{"error":"View path rejected"}')
                return
        try:
            data = target.read_bytes()
        except (OSError, ValueError):
            self.send(404, b'{"error":"View not found"}')
            return
        content_type = "text/markdown" if target.suffix == ".md" else "text/html"
        self.send(200, data, content_type + "; charset=utf-8")

    def do_POST(self):
        if (not self.permitted() or self.path != "/stop" or
                not secrets.compare_digest(self.headers.get("X-Morning-Stop", ""), self.server.stop_token)):
            self.send(403, b'{"error":"Operation unavailable"}')
            return
        self.send(200, b'{"stopping":true}')
        threading.Thread(target=self.server.shutdown, daemon=True).start()


def metadata(server):
    return {"version": 1, "instance": server.instance, "pid": os.getpid(),
            "url": f"http://127.0.0.1:{server.server_port}/morning.html", "stop_token": server.stop_token}


def serve(workspace, instance):
    with MorningServer(workspace, instance) as server:
        model.write(workspace / META, metadata(server))
        try:
            server.serve_forever(poll_interval=.2)
        finally:
            current = model.read(workspace / META, {})
            if current.get("instance") == instance:
                (workspace / META).unlink(missing_ok=True)


def start(workspace):
    if not (workspace / "views/morning.html").is_file():
        raise ValueError("Generate the morning report before opening its local view.")
    old = model.read(workspace / META)
    if old:
        try:
            probe(old)
            return {"url": old["url"], "started": False}
        except URLError as error:
            if not isinstance(error.reason, ConnectionRefusedError) and getattr(error.reason, "winerror", None) != 10061:
                raise ValueError("The existing morning runner cannot be verified. Preserve its metadata and retry its status.") from None
    instance = secrets.token_hex(16)
    log_path = workspace / "state/morning-runtime.log"
    with log_path.open("ab") as log:
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--workspace", str(workspace),
                          "serve", "--instance", instance], cwd=workspace, stdin=subprocess.DEVNULL,
                         stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        current = model.read(workspace / META, {})
        if current.get("instance") == instance:
            try:
                probe(current)
                return {"url": current["url"], "started": True}
            except URLError:
                pass
        time.sleep(.1)
    raise ValueError("The local morning view did not start. Inspect its local runtime log; the saved report is preserved.")


def stop(workspace):
    meta = model.read(workspace / META)
    if not meta:
        return {"running": False}
    probe(meta)
    request = Request(meta["url"].replace("/morning.html", "/stop"), data=b"", method="POST",
                      headers={"X-Morning-Stop": meta["stop_token"]})
    with LOCAL.open(request, timeout=2) as response:
        result = json.load(response)
    return result


def status(workspace):
    meta = model.read(workspace / META)
    if not meta:
        return {"running": False}
    probe(meta)
    return {"running": True, "url": meta["url"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("start", "stop", "status"):
        sub.add_parser(name)
    sub.add_parser("serve").add_argument("--instance", required=True)
    args = parser.parse_args()
    workspace = args.workspace.resolve()
    if not (workspace / "settings.json").is_file() or not (workspace / "views").is_dir():
        raise ValueError("Use the resolved PO workspace.")
    if args.command == "serve":
        serve(workspace, args.instance)
    else:
        print(json.dumps(globals()[args.command](workspace), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, HTTPError, URLError) as error:
        # Neither the internal stop token nor raw data is printed.
        sys.exit(str(error))
