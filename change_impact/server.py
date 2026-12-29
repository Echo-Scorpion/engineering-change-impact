"""Small, stateless, local-only review UI. There is deliberately no order or file writer."""

import base64
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path

from prototype.review import require

from .analysis import preview
from .csv_input import InvalidPacket
from .exchange import planning_request, restore
from .history import compare
from .report import render
from .snapshot import (
    MAX_BYTES,
    Snapshot,
    StaleReview,
    decode,
    encode,
    from_capture,
    load_snapshot,
)
from .validation import fields

ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
    "/report.css": ("report.css", "text/css"),
    "/mark.svg": ("mark.svg", "image/svg+xml"),
    "/views.js": ("views.js", "text/javascript"),
    "/forms.js": ("forms.js", "text/javascript"),
}
READ = {"/api/review", "/api/basis"}
ANALYSIS = {"/api/review", "/api/report", "/api/compare", "/api/planning"}
MAX_BODY = MAX_BYTES * 2


def _import(data):
    require(
        isinstance(data, dict) and all(isinstance(v, str) for v in data.values()),
        "Select one JSON file or all four CSV files",
    )
    content = {
        name: base64.b64decode(encoded, validate=True) for name, encoded in data.items()
    }
    require(
        sum(map(len, content.values())) <= MAX_BYTES, "Detached import exceeds 16 MiB"
    )
    return from_capture(content)


def _web_numbers(data):
    # Avoid rounded counts, prices or comparison results in a browser JSON reader.
    if type(data) is int:
        require(
            abs(data) < 2**53,
            "Value too large for exact browser display. Use the Python CLI.",
        )
    elif isinstance(data, (dict, list)):
        for value in data.values() if isinstance(data, dict) else data:
            _web_numbers(value)


def _calculate(path, body, src):
    if path == "/api/compare":
        fields(body, "previous basis", "files", where="comparison")
        src.check(body["basis"])
        previous = body["previous"]
        if isinstance(previous, str):
            previous = _import({"input.json": previous})
        else:
            previous = Snapshot(previous)
        return compare(previous, src)
    if "saved" in body:
        fields(body, "saved", "files", where="saved review")
        saved = body["saved"]
        if isinstance(saved, str):
            saved = decode(base64.b64decode(saved, validate=True))
        result = restore(src, saved)
    else:
        fields(
            body,
            "",
            "files basis actions job part"
            if path == "/api/report"
            else "files basis actions",
            where="review request",
        )
        if "actions" in body:
            require("basis" in body, "Supply the reviewed basis for a preview")
        basis = body.get("basis", src.basis)
        if path == "/api/planning":
            return planning_request(src, basis, body.get("actions", []))
        result = preview(src, basis, body.get("actions", []))
    if path == "/api/report":
        return render(result, body.get("job"), body.get("part")).encode("utf-8")
    return result


class Handler(BaseHTTPRequestHandler):
    server_version = "LocalReview"
    sys_version = ""

    def log_message(self, *args):
        # Do not echo paths, user data or query strings to the console.
        pass

    def send_error(self, code, message=None, explain=None):
        self._send(code, {"error": "Request unavailable"})

    def _send(self, code, value, content_type="application/json"):
        data = value if isinstance(value, bytes) else encode(value)
        self.send_response(code)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
            "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
        )
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _handle(self):
        kind = "source"
        try:
            authority = f"127.0.0.1:{self.server.server_port}"
            if (
                self.headers.get("Host") != authority
                or self.headers.get("Origin", "http://" + authority)
                != "http://" + authority
            ):
                return self.send_error(403)
            path = self.path
            if self.command == "GET" and path in ASSETS:
                asset, content_type = ASSETS[path]
                data = files("change_impact").joinpath("web", asset).read_bytes()
                return self._send(200, data, content_type)
            body = {}
            if self.command == "POST":
                if path not in ANALYSIS:
                    return self.send_error(404)
                if self.headers.get_content_type() != "application/json":
                    return self.send_error(415)
                size = int(self.headers.get("Content-Length", "-1"))
                if not 0 < size <= MAX_BODY:
                    return self.send_error(413)
                self.connection.settimeout(15)
                raw = self.rfile.read(size)
                require(
                    len(raw) == size,
                    "The upload was interrupted. Reselect the complete packet.",
                )
                body = decode(raw)
                require(isinstance(body, dict), "Expected a review request")
            elif path not in READ:
                return self.send_error(404)

            local = "files" not in body
            source = self.server.source
            src = load_snapshot(source) if local else _import(body["files"])
            if path == "/api/basis":
                return self._send(200, {"basis": src.basis})
            kind = "scenario"
            result = _calculate(path, body, src)
            kind = "source"
            if local:
                # Protect requests that raced a change while evaluating or rendering.
                load_snapshot(source).check(src.basis)
            if path == "/api/report":
                return self._send(200, result, "text/html")
            if path == "/api/review":
                result = {
                    "result": result,
                    "snapshot": src.document,
                    "watched": local,
                    "name": source.name if local else "Frozen import",
                }
            _web_numbers(result)
            return self._send(200, result)
        except StaleReview as exc:
            return self._send(409, {"kind": "stale", "error": str(exc)})
        except InvalidPacket as exc:
            return self._send(
                422,
                {
                    "kind": "source",
                    "error": str(exc),
                    "finding": exc.finding,
                    "evidence": exc.evidence,
                },
            )
        except OSError:
            return self._send(
                422,
                {
                    "kind": "source",
                    "error": "Cannot read the local source. "
                    "Finish the export and open it again.",
                },
            )
        except (ValueError, RecursionError, OverflowError) as exc:
            message = str(exc).encode("utf-8", errors="replace").decode("utf-8")
            return self._send(422, {"kind": kind, "error": message[:800]})

    def do_GET(self):
        try:
            self._handle()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    do_POST = do_GET


def create_server(source, port=0):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.source = Path(source).absolute()
    return server


def serve(source, port=0, launch=False):
    with create_server(source, port) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"Change review  {url}   Press Ctrl+C to stop.", flush=True)
        if launch:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0
