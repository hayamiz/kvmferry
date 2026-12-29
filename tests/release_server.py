"""A local stand-in for the GitHub releases API and its downloads."""

import functools
import hashlib
import http.server
import json
import threading
from contextlib import contextmanager
from pathlib import Path


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_args) -> None:
        pass


@contextmanager
def serve_release(folder: Path, version: str, package: Path | None):
    """Serve the package as the latest release. Yield the URL that describes the release."""
    handler = functools.partial(_QuietHandler, directory=folder)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    base = f"http://127.0.0.1:{server.server_port}"
    names = []
    if package:
        digest = hashlib.sha256(package.read_bytes()).hexdigest()
        (folder / "SHA256SUMS").write_text(f"{digest}  {package.name}\n")
        names = [package.name, "SHA256SUMS"]
    assets = [{"name": name, "browser_download_url": f"{base}/{name}"} for name in names]
    release = {"tag_name": f"v{version}", "body": "- Something new", "assets": assets}
    (folder / "latest").write_text(json.dumps(release))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"{base}/latest"
    finally:
        server.shutdown()
        server.server_close()
