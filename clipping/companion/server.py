"""
clipping.companion.server — the phone companion (upgrade phase 12).

A small local web page for your phone on the home Wi-Fi: today's plan, watch each Short, then
Approve, Fix later (with a note) or Post (the same dry run and "Yes" as the laptop). The laptop does
all the work. Plain HTML, a little CSS and JavaScript, no internet calls from the page.

* It listens only on the laptop's Wi-Fi (private) address, never on a public one.
* Every request needs the key from the QR code (a random token kept in clipping.db; **New key** changes it).
"""

from __future__ import annotations

import hashlib
import ipaddress
import os
import secrets
import socket
import threading
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.templating import Jinja2Templates

from clipping.downloader import history as H
from clipping.plan import calendar as CAL
from clipping.plan import slots as SL

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 8765
COOKIE = "clipping_key"
MIGRATION = "companion_v1"
SCHEMA = """
CREATE TABLE IF NOT EXISTS phone_review (
  video_path TEXT PRIMARY KEY, status TEXT NOT NULL, note TEXT, at TEXT
);
"""
STATUSES = ("approved", "fix", "clear")


class CompanionError(Exception):
    pass


# ================================================================ settings and the key
def connect():
    conn = H.connect()
    if not conn.execute("SELECT 1 FROM meta WHERE key=?", (MIGRATION,)).fetchone():
        conn.executescript(SCHEMA)
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (MIGRATION, "1"))
        conn.commit()
    return conn


def get_key() -> str:
    """The key in the QR code, made on first use and kept."""
    conn = connect()
    try:
        row = conn.execute("SELECT value FROM meta WHERE key='companion_key'").fetchone()
        if row:
            return row["value"]
        return _set_key(conn)
    finally:
        conn.close()


def _set_key(conn) -> str:
    key = secrets.token_urlsafe(18)
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('companion_key', ?)", (key,))
    conn.commit()
    return key


def new_key() -> str:
    conn = connect()
    try:
        return _set_key(conn)
    finally:
        conn.close()


# ================================================================ where to listen
def wifi_address() -> str | None:
    """The laptop's address on the home network (no packet is sent), or None when not on a network."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def is_home_address(ip: str | None) -> bool:
    """Only private addresses (192.168.x.x, 10.x.x.x, 172.16-31.x.x): never loopback or a public address."""
    try:
        a = ipaddress.ip_address(ip or "")
    except ValueError:
        return False
    return a.version == 4 and a.is_private and not a.is_loopback and not a.is_link_local and not a.is_unspecified


def phone_url(ip: str, port: int = PORT, key: str | None = None) -> str:
    return f"http://{ip}:{port}/?key={key or get_key()}"


# ================================================================ what the phone sees
def video_id(path: str) -> str:
    return hashlib.sha1(os.path.normpath(path).encode()).hexdigest()[:12]


def reviews() -> dict[str, dict]:
    conn = connect()
    try:
        return {r["video_path"]: dict(r) for r in conn.execute("SELECT * FROM phone_review")}
    finally:
        conn.close()


def set_review(row: dict, status: str, note: str = "") -> dict:
    """Approve, mark for fixing (the note goes into the edit so the Clip Editor shows it) or clear."""
    if status not in STATUSES:
        raise ValueError("status must be approved, fix or clear")
    conn = connect()
    try:
        if status == "clear":
            conn.execute("DELETE FROM phone_review WHERE video_path=?", (row["video_path"],))
        else:
            conn.execute("INSERT OR REPLACE INTO phone_review (video_path, status, note, at) VALUES (?,?,?,?)",
                         (row["video_path"], status, note.strip(), datetime.now().isoformat(timespec="seconds")))
        conn.commit()
    finally:
        conn.close()
    _note_in_edit(row, note.strip() if status == "fix" else "")
    return {"status": status, "note": note.strip() if status == "fix" else ""}


def _note_in_edit(row: dict, note: str) -> None:
    """Put (or take away) the "fix later" note in the edit's project.json."""
    folder = row.get("edit_folder") or ""
    if not folder or not os.path.isfile(os.path.join(folder, "project.json")):
        return
    try:
        from clipping.editor import project as P
        project, _ = P.load(folder)
        project.review = {**(project.review or {}), "phone_note": note}
        P.save(project, folder)
    except Exception:  # noqa: BLE001 - the review itself is kept either way
        pass


# ================================================================ the web app
def create_app(key_fn=get_key, ready=None, schedule_fn=None, now_fn=None):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    templates = Jinja2Templates(directory=os.path.join(HERE, "templates"))
    now_fn = now_fn or (lambda: datetime.now(ZoneInfo(SL.TZ)))
    tokens: dict[str, tuple] = {}
    state = {"ready": ready}

    def ready_root() -> str:
        return state["ready"] or CAL.ready_root()

    def rows() -> list[dict]:
        return CAL.load_rows(ready_root())

    def find(vid: str) -> dict:
        row = next((r for r in rows() if video_id(r["video_path"]) == vid), None)
        if row is None:
            raise HTTPException(404, "No such video.")
        return row

    @app.middleware("http")
    async def need_key(request: Request, call_next):
        sent = request.query_params.get("key") or request.headers.get("x-key") or request.cookies.get(COOKIE) or ""
        if not secrets.compare_digest(sent.encode(), key_fn().encode()):
            return PlainTextResponse("Open this page from the QR code on the laptop (Home > Phone).", status_code=401)
        response = await call_next(request)
        if request.query_params.get("key"):
            response.set_cookie(COOKIE, sent, httponly=True, samesite="lax", max_age=60 * 60 * 24 * 30)
        return response

    def slot_view(d: dict) -> dict:
        r = d["row"]
        out = {"channel": d["channel"], "slot": d["slot"], "time": d["time"], "state": d["state"], "empty": r is None,
               "title": d["title"], "length": round(d["length"]), "check": d["check"], "reason": d["reason"],
               "id": video_id(r["video_path"]) if r else "", "review": reviews().get(r["video_path"]) if r else None,
               "targets": d["targets"]}
        return out

    @app.get("/", response_class=HTMLResponse)
    def today(request: Request, day: str | None = None):
        d = date.fromisoformat(day) if day else now_fn().date()
        data = SL.get_day(d)
        rs = rows()
        columns = [{"channel": ch, "slots": [slot_view(CAL.describe_slot(s, rs)) for s in slots]} for ch, slots in data.items()]
        return templates.TemplateResponse(request, "today.html", {
            "day": d.isoformat(), "pretty": d.strftime("%A %d %B"), "columns": columns,
            "prev": (d - timedelta(days=1)).isoformat(), "next": (d + timedelta(days=1)).isoformat()})

    @app.get("/watch/{vid}", response_class=HTMLResponse)
    def watch(request: Request, vid: str):
        row = find(vid)
        return templates.TemplateResponse(request, "watch.html", {
            "id": vid, "title": CAL.title_of(row), "review": reviews().get(row["video_path"]),
            "check": CAL.check_for(row)})

    @app.get("/cover/{vid}")
    def cover(vid: str):
        row = find(vid)
        path = row.get("thumbnail_path") or ""
        if not path or not os.path.isfile(path):
            raise HTTPException(404, "No cover.")
        return FileResponse(path)

    @app.get("/video/{vid}")
    def video(request: Request, vid: str):
        """The exported Short, in chunks (HTTP range requests) so it starts fast."""
        path = find(vid)["video_path"]
        size = os.path.getsize(path)
        header = request.headers.get("range")
        start, end, status = 0, size - 1, 200
        if header:
            try:
                unit, _, span = header.partition("=")
                a, _, b = span.split(",")[0].strip().partition("-")
                if unit.strip() != "bytes":
                    raise ValueError
                if a == "":                      # "-500": the last 500 bytes
                    start, end = max(0, size - int(b)), size - 1
                else:
                    start, end = int(a), int(b) if b else size - 1
                end = min(end, size - 1)
                if start > end or start >= size:
                    raise ValueError
                status = 206
            except ValueError:
                return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
        length = end - start + 1

        def chunks():
            with open(path, "rb") as f:
                f.seek(start)
                left = length
                while left > 0:
                    data = f.read(min(256 * 1024, left))
                    if not data:
                        break
                    left -= len(data)
                    yield data
        headers = {"Accept-Ranges": "bytes", "Content-Length": str(length)}
        if status == 206:
            headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        return StreamingResponse(chunks(), status_code=status, media_type="video/mp4", headers=headers)

    @app.post("/api/review/{vid}")
    def review(vid: str, body: dict = Body(...)):
        row = find(vid)
        try:
            return set_review(row, str(body.get("status", "")), str(body.get("note", "")))
        except ValueError as e:
            raise HTTPException(400, str(e)) from e

    def slot_of(row: dict):
        conn = SL.connect()
        try:
            r = conn.execute("SELECT day, channel, slot FROM plan_slots WHERE video_path=?", (row["video_path"],)).fetchone()
        finally:
            conn.close()
        return dict(r) if r else None

    @app.post("/api/post/{vid}")
    def post(vid: str, body: dict = Body(default={})):
        """Post = schedule it in its slot. First a dry run (what goes where, and when); then the same Yes as on the laptop."""
        row = find(vid)
        place = slot_of(row)
        if not place:
            raise HTTPException(409, "Put this Short in a slot in Today's plan on the laptop first.")
        test = bool(body.get("test"))
        token = str(body.get("token") or "")
        if body.get("confirm"):
            held = tokens.pop(token, None)
            if not held or held[0] != vid or held[2] < time.time():
                raise HTTPException(409, "Look at the dry run again first, then press Yes.")
            action = CAL.build_actions([place["day"]], rows(), test=held[1])
            mine = [a for a in action if a["video_path"] == row["video_path"]]
            res = (schedule_fn or CAL.schedule)(mine, ready_root(), test=held[1])
            return {"done": True, "results": [{"ok": r["ok"], "errors": r["errors"]} for r in res]}
        actions = [a for a in CAL.build_actions([place["day"]], rows(), test=test) if a["video_path"] == row["video_path"]]
        token = secrets.token_urlsafe(12)
        tokens[token] = (vid, test, time.time() + 600)
        return {"done": False, "token": token, "test": test, "text": CAL.describe_actions(actions),
                "can_send": any(a["send"] for a in actions)}

    @app.get("/jobs", response_class=HTMLResponse)
    def jobs(request: Request):
        from clipping.jobs import store
        items = [{"title": j.title, "kind": j.kind, "text": j.describe(), "percent": int(j.progress * 100),
                  "open": j.is_open, "status": j.status} for j in store.all_jobs(40)]
        return templates.TemplateResponse(request, "jobs.html", {"jobs": items})

    @app.get("/static/{name}")
    def static(name: str):
        path = os.path.join(HERE, "static", os.path.basename(name))
        if not os.path.isfile(path):
            raise HTTPException(404)
        return FileResponse(path)

    return app


# ================================================================ start and stop
class Companion:
    """Runs the page in the background of the Home screen. Only ever on a private (home) address."""

    def __init__(self, wifi_fn=None, port: int = PORT, app_factory=None):
        self.wifi_fn = wifi_fn or wifi_address
        self.port = port
        self.app_factory = app_factory or create_app
        self.server = None
        self.thread: threading.Thread | None = None
        self.ip = ""

    @property
    def running(self) -> bool:
        return bool(self.thread and self.thread.is_alive())

    @property
    def url(self) -> str:
        return phone_url(self.ip, self.port) if self.running else ""

    def start(self) -> str:
        if self.running:
            return self.url
        ip = self.wifi_fn()
        if not is_home_address(ip):
            raise CompanionError("The laptop isn't on a home Wi-Fi network. Connect to your Wi-Fi first. "
                                 "The phone page only works on the same Wi-Fi.")
        import uvicorn
        config = uvicorn.Config(self.app_factory(), host=ip, port=self.port, log_level="warning")
        self.server = uvicorn.Server(config)
        self.ip = ip
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        for _ in range(50):
            if self.server.started or not self.thread.is_alive():
                break
            time.sleep(0.1)
        if not self.server.started:
            self.stop()
            raise CompanionError(f"Could not start the phone page on port {self.port}. Is something else using it?")
        return self.url

    def stop(self) -> None:
        if self.server:
            self.server.should_exit = True
        if self.thread:
            self.thread.join(timeout=5)
        self.server = self.thread = None
