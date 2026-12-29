"""A stand-in for a BMC's HTML5 virtual console, to try KVM Ferry without a server.

Run it, open the printed address in a browser, and use that browser window as the target:

    python tools/fake_console.py

GET /typed returns what the page has received so far.
"""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGE = Path(__file__).with_name("fake_console.html")


class FakeConsole(ThreadingHTTPServer):
    """Serves the page on localhost. Port 0 picks a free port."""

    def __init__(self, port: int = 0):
        super().__init__(("127.0.0.1", port), _Handler)
        self.typed = {"byCode": "", "byKey": ""}

    def url(self, layout: str) -> str:
        return f"http://127.0.0.1:{self.server_port}/?layout={layout}"


class _Handler(BaseHTTPRequestHandler):
    server: FakeConsole

    def do_GET(self) -> None:
        if self.path == "/typed":
            self._reply("application/json", json.dumps(self.server.typed).encode())
        else:
            self._reply("text/html; charset=utf-8", PAGE.read_bytes())

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        # Requests may overtake each other; the text only ever grows, except on reload.
        if len(body["byCode"]) >= len(self.server.typed["byCode"]) or not body["byCode"]:
            self.server.typed = body
        self._reply("text/plain", b"")

    def _reply(self, content_type: str, body: bytes) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args) -> None:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8765)
    server = FakeConsole(parser.parse_args().port)
    for layout in ("US", "JP"):
        print(f"Remote server with a {layout} keyboard: {server.url(layout)}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
