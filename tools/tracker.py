"""Local application tracker (default http://localhost:8765).

Usage: python tools/tracker.py [--port N] [--no-browser]

Serves tools/tracker.html and a tiny JSON API over <jobs dir>/applications.csv.
Title, statuses, summary cards, linked files, host and port all come from config.yaml → tracker.
Binds to 127.0.0.1 by default, so the data never leaves this machine.
Job folders that exist on disk but are missing from the CSV are added automatically
(company/role read from the folder's jd.md header, else from the folder name).
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

sys.path.insert(0, str(Path(__file__).parent))
import re  # noqa: E402

from common import jobs_dir, setting  # noqa: E402
import tracker_db  # noqa: E402

HTML = Path(__file__).with_name("tracker.html")
EDITABLE = {"applied", "status", "notes", "url", "location"}
LOCK = threading.Lock()


def linked_files() -> list[dict]:
    return list(setting("tracker.linked_files", [{"label": "Resume", "file": "resume.pdf"}]))


def ui_config() -> dict:
    """The parts of config the page needs (so the HTML has nothing hard-coded)."""
    return {
        "title": setting("tracker.title", "Application Tracker"),
        "statuses": tracker_db.statuses(),
        "stat_cards": setting("tracker.stat_cards", []),
        "gate": setting("gate.threshold", 90),
    }


def _identity_from_folder(d: Path) -> dict:
    """Company/role from jd.md's '# Role — Company' header, else from '<date>_<company>_<role>'."""
    jd = d / "jd.md"
    if jd.exists():
        first = jd.read_text(encoding="utf-8", errors="ignore").splitlines()[:1]
        m = re.match(r"#\s*(.+?)\s+[—-]\s+(.+)", first[0]) if first else None
        if m:
            return {"role": m.group(1).strip(), "company": m.group(2).strip()}
    parts = d.name.split("_", 2)
    if len(parts) == 3:
        return {"company": parts[1].replace("-", " ").title(), "role": parts[2].replace("-", " ").title()}
    return {"company": d.name, "role": ""}


def sync_folders() -> None:
    """Register job folders that are on disk but not in the CSV."""
    base = jobs_dir()
    if not base.exists():
        return
    known = {r["id"] for r in tracker_db.read_rows()}
    for d in sorted(p for p in base.iterdir() if p.is_dir() and p.name not in known):
        created = d.name[:10] if re.match(r"\d{4}-\d{2}-\d{2}", d.name) else None
        tracker_db.upsert(d.name, **_identity_from_folder(d), **({"created": created} if created else {}))


def rows_with_files() -> list[dict]:
    base = jobs_dir()
    files = linked_files()
    out = []
    for r in tracker_db.read_rows():
        folder = base / r["id"]
        r = dict(r)
        r["files"] = [{"label": f["label"], "name": f["file"]} for f in files if (folder / f["file"]).exists()]
        out.append(r)
    return out


LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}
PAGE_CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
FILE_CSP = "sandbox; default-src 'none'; frame-ancestors 'none'"   # job files never run scripts
ACTIVE_TYPES = {".html", ".htm", ".svg", ".xml", ".xhtml", ".js", ".mjs"}  # served as plain text
MAX_BODY = 64 * 1024
MAX_NOTE = 4000


class Handler(BaseHTTPRequestHandler):
    """Security: only answers requests addressed to localhost (blocks DNS rebinding), only accepts JSON POSTs
    from its own origin (blocks CSRF from other websites), and never lets job files run scripts."""

    def log_message(self, *args):  # quiet
        pass

    def _send(self, code: int, body: bytes, ctype: str, csp: str = PAGE_CSP):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", csp)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, data):
        self._send(code, json.dumps(data).encode(), "application/json")

    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        name = host.rsplit(":", 1)[0] if not host.startswith("[") else host.split("]")[0] + "]"
        if name in LOOPBACK_HOSTS or getattr(self.server, "allow_remote", False):
            return True
        self._send(403, b"forbidden host", "text/plain")
        return False

    def _origin_ok(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin or getattr(self.server, "allow_remote", False):
            return True
        o = urlparse(origin)
        return o.scheme == "http" and (o.hostname or "") in LOOPBACK_HOSTS

    def do_GET(self):  # noqa: N802
        if not self._host_ok():
            return
        path = unquote(urlparse(self.path).path)
        if path in ("/", "/index.html"):
            return self._send(200, HTML.read_bytes(), "text/html; charset=utf-8")
        if path == "/api/applications":
            with LOCK:
                sync_folders()
                rows = rows_with_files()
            return self._json(200, {"rows": rows, **ui_config()})
        if path.startswith("/files/"):
            base = jobs_dir().resolve()
            target = (base / path[len("/files/"):]).resolve()
            if base not in target.parents or not target.is_file():
                return self._send(404, b"not found", "text/plain")
            suffix = target.suffix.lower()
            if suffix == ".md" or suffix in ACTIVE_TYPES:
                ctype = "text/plain; charset=utf-8"
            else:
                ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            return self._send(200, target.read_bytes(), ctype, csp=FILE_CSP)
        self._send(404, b"not found", "text/plain")

    def do_POST(self):  # noqa: N802
        if not self._host_ok():
            return
        path = unquote(urlparse(self.path).path)
        if not path.startswith("/api/applications/"):
            return self._send(404, b"not found", "text/plain")
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            return self._json(413, {"error": "request too large"})
        raw = self.rfile.read(length)   # always drain the body, so a rejection doesn't reset the connection
        # CSRF: a JSON content type forces a CORS preflight that this server never approves,
        # and a foreign Origin is rejected outright.
        if not (self.headers.get("Content-Type") or "").lower().startswith("application/json") or not self._origin_ok():
            return self._json(403, {"error": "cross-site or non-JSON request refused"})
        row_id = path.rsplit("/", 1)[-1]
        try:
            body = json.loads(raw or b"{}")
            if not isinstance(body, dict):
                raise ValueError("expected a JSON object")
            fields = {k: str(v)[:MAX_NOTE] if isinstance(v, str) else v for k, v in body.items() if k in EDITABLE}
            if "applied" in fields:
                fields["applied"] = "yes" if fields["applied"] in (True, "yes", "true") else ""
                if not fields["applied"] and "status" not in fields:
                    fields["status"] = setting("tracker.ready_status", "Ready")
            with LOCK:
                if row_id not in {r["id"] for r in tracker_db.read_rows()}:
                    return self._json(404, {"error": "unknown application"})
                row = tracker_db.upsert(row_id, **fields)
            self._json(200, row)
        except (ValueError, json.JSONDecodeError) as e:
            self._json(400, {"error": str(e)})


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int, default=int(setting("tracker.port", 8765)))
    ap.add_argument("--host", default=setting("tracker.host", "127.0.0.1"))
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--allow-remote", action="store_true",
                    help="allow a non-loopback --host. The tracker has no login: anyone on that network can read "
                         "and edit your applications. Avoid unless behind your own authentication.")
    a = ap.parse_args()
    if a.host not in LOOPBACK_HOSTS and not a.allow_remote:
        raise SystemExit(f"Refusing to listen on {a.host}: the tracker has no login and holds personal data. "
                         "Use 127.0.0.1, or pass --allow-remote if you really mean it.")
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    srv.allow_remote = a.allow_remote
    url = f"http://localhost:{a.port}"
    print(f"Tracker running at {url}  (Ctrl+C to stop)")
    if not a.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
