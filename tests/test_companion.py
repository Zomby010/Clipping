"""Upgrade phase 12: the phone companion (FastAPI TestClient, no network)."""

from __future__ import annotations

import json
import os
import tkinter as tk
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from clipping.companion import server
from clipping.editor import batch
from clipping.editor import project as P
from clipping.plan import calendar as CAL
from clipping.plan import slots as SL
from test_editor_phase2_fixes import app  # noqa: F401  (window fixture)

NAIROBI = ZoneInfo("Africa/Nairobi")
VIDEO_BYTES = bytes(range(256)) * 400            # 102,400 bytes


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPPING_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(CAL, "REPO_DIR", str(tmp_path / "repo"))


@pytest.fixture
def world(tmp_path):
    ready = str(tmp_path / "Ready")
    edit = tmp_path / "edit"
    P.save(P.Project(title="Heist"), str(edit))
    video = tmp_path / "heist.mp4"
    video.write_bytes(VIDEO_BYTES)
    (tmp_path / "cover.jpg").write_bytes(b"\xff\xd8\xffcover")
    row = {"status": "success", "video_path": str(video), "thumbnail_path": str(tmp_path / "cover.jpg"),
           "youtube_title_final": "Heist goes wrong", "channel": "GTA 6", "duration": 20, "edit_folder": str(edit),
           "exported_at": "2026-12-01T10:00:00", "edit_id": "e1"}
    batch._save_manifest(ready, [row])
    SL.put_video("2030-01-05", "GTA 6", 0, str(video))
    sent = []
    app = server.create_app(ready=ready, now_fn=lambda: datetime(2030, 1, 5, 8, 0, tzinfo=NAIROBI),
                            schedule_fn=lambda actions, root, test=False: sent.append((actions, test)) or
                            [{"ok": ["YouTube x"], "errors": []} for _ in actions])
    client = TestClient(app)
    return client, row, sent, str(edit)


def K():
    return {"key": server.get_key()}


# ------------------------------------------------------------------ the key
def test_no_key_or_a_wrong_key_is_refused_everywhere(world):
    c, row, _, _ = world
    vid = server.video_id(row["video_path"])
    for path in ("/", "/jobs", f"/watch/{vid}", f"/video/{vid}", f"/cover/{vid}", "/static/app.css"):
        assert c.get(path).status_code == 401, path
        assert c.get(path, params={"key": "wrong"}).status_code == 401
    assert c.post(f"/api/review/{vid}", json={"status": "approved"}).status_code == 401
    assert c.post(f"/api/post/{vid}", json={}).status_code == 401
    assert c.get("/", params=K()).status_code == 200


def test_key_in_the_url_then_a_cookie_or_header_works(world):
    c, row, _, _ = world
    assert c.get("/", params=K()).status_code == 200
    assert c.get("/jobs").status_code == 200                  # the cookie set by the first visit
    assert TestClient(c.app).get("/", headers={"X-Key": server.get_key()}).status_code == 200


def test_new_key_changes_it_and_kills_the_old_one(world):
    c, *_ = world
    old = server.get_key()
    assert server.get_key() == old and len(old) >= 20            # kept between calls
    fresh = server.new_key()
    assert fresh != old and server.get_key() == fresh
    assert TestClient(c.app).get("/", params={"key": old}).status_code == 401
    assert TestClient(c.app).get("/", params={"key": fresh}).status_code == 200


# ------------------------------------------------------------------ the pages
def test_today_shows_the_plan_slots(world):
    c, *_ = world
    page = c.get("/", params={**K(), "day": "2030-01-05"}).text
    assert "Heist goes wrong" in page and "12:30" in page and "GTA 6" in page and "Kids" in page and "19:30" in page
    assert 'name="viewport"' in page and "prefers-color-scheme" in c.get("/static/app.css").text
    assert "Saturday 05 January" in c.get("/", params=K()).text            # today comes from the Nairobi clock
    assert "Works only on the same Wi-Fi" in page


def test_watch_page_cover_and_jobs(world):
    c, row, *_ = world
    vid = server.video_id(row["video_path"])
    page = c.get(f"/watch/{vid}", params=K()).text
    assert f'src="/video/{vid}"' in page and "Approve" in page and "Fix later" in page and "Post" in page
    assert c.get(f"/cover/{vid}", params=K()).content.endswith(b"cover")
    assert c.get("/watch/doesnotexist", params=K()).status_code == 404
    assert "Nothing on the job list" in c.get("/jobs", params=K()).text
    from clipping.jobs import store
    job = store.add("export", "Export Heist", {})
    store.progress(job.id, 0.4, "rendering")
    assert "Export Heist" in c.get("/jobs", params=K()).text


def test_only_files_in_the_upload_list_can_be_fetched(world, tmp_path):
    c, *_ = world
    secret = tmp_path / "secret.txt"
    secret.write_text("nope")
    for evil in ("../secret.txt", "..%2Fsecret.txt", str(secret), "abc"):
        assert c.get(f"/video/{evil}", params=K()).status_code == 404
    assert c.get("/static/..%2F..%2Fserver.py", params=K()).status_code == 404


# ------------------------------------------------------------------ streaming
def test_video_streams_in_chunks_with_range_requests(world):
    c, row, *_ = world
    vid = server.video_id(row["video_path"])
    whole = c.get(f"/video/{vid}", params=K())
    assert whole.status_code == 200 and whole.headers["accept-ranges"] == "bytes" and whole.content == VIDEO_BYTES
    part = c.get(f"/video/{vid}", params=K(), headers={"Range": "bytes=1000-1999"})
    assert part.status_code == 206 and part.content == VIDEO_BYTES[1000:2000]
    assert part.headers["content-range"] == f"bytes 1000-1999/{len(VIDEO_BYTES)}" and part.headers["content-length"] == "1000"
    assert c.get(f"/video/{vid}", params=K(), headers={"Range": "bytes=102000-"}).content == VIDEO_BYTES[102000:]
    assert c.get(f"/video/{vid}", params=K(), headers={"Range": "bytes=-100"}).content == VIDEO_BYTES[-100:]
    assert c.get(f"/video/{vid}", params=K(), headers={"Range": "bytes=0-99999999"}).content == VIDEO_BYTES
    assert c.get(f"/video/{vid}", params=K(), headers={"Range": "bytes=999999-"}).status_code == 416
    assert c.get(f"/video/{vid}", params=K(), headers={"Range": "bytes=abc"}).status_code == 416
    assert c.get(f"/video/{vid}", params=K(), headers={"Range": "bytes=50-10"}).status_code == 416


# ------------------------------------------------------------------ approve, fix later, post
def test_approve_changes_the_database_row_the_laptop_reads(world):
    c, row, _, edit = world
    vid = server.video_id(row["video_path"])
    assert CAL.phone_review(row) is None
    assert c.post(f"/api/review/{vid}", params=K(), json={"status": "approved"}).json() == {"status": "approved", "note": ""}
    assert CAL.phone_review(row)["status"] == "approved"
    slot = CAL.describe_slot(SL.get_slot("2030-01-05", "GTA 6", 0), [row])
    assert slot["review"]["status"] == "approved"                       # what the plan screen on the laptop shows
    assert "Approved" in c.get("/", params={**K(), "day": "2030-01-05"}).text
    assert c.post(f"/api/review/{vid}", params=K(), json={"status": "clear"}).status_code == 200
    assert CAL.phone_review(row) is None
    assert c.post(f"/api/review/{vid}", params=K(), json={"status": "bogus"}).status_code == 400


def test_fix_later_note_reaches_the_edit_and_the_editor_shows_it(world, monkeypatch):
    c, row, _, edit = world
    vid = server.video_id(row["video_path"])
    c.post(f"/api/review/{vid}", params=K(), json={"status": "fix", "note": "Captions too low"})
    assert CAL.phone_review(row)["note"] == "Captions too low"
    project, _ = P.load(edit)
    assert project.review["phone_note"] == "Captions too low"
    c.post(f"/api/review/{vid}", params=K(), json={"status": "approved"})
    assert P.load(edit)[0].review["phone_note"] == ""                   # approving clears the note


def test_post_is_a_dry_run_then_a_confirmed_send(world):
    c, row, sent, _ = world
    vid = server.video_id(row["video_path"])
    dry = c.post(f"/api/post/{vid}", params=K(), json={}).json()
    assert dry["done"] is False and "Heist goes wrong" in dry["text"] and sent == []
    assert c.post(f"/api/post/{vid}", params=K(), json={"confirm": True, "token": "made-up"}).status_code == 409
    assert c.post(f"/api/post/{vid}", params=K(), json={"confirm": True}).status_code == 409
    done = c.post(f"/api/post/{vid}", params=K(), json={"confirm": True, "token": dry["token"]}).json()
    assert done["done"] is True and len(sent) == 1 and sent[0][1] is False
    assert c.post(f"/api/post/{vid}", params=K(), json={"confirm": True, "token": dry["token"]}).status_code == 409   # one use


def test_private_test_from_the_phone(world):
    c, row, sent, _ = world
    vid = server.video_id(row["video_path"])
    dry = c.post(f"/api/post/{vid}", params=K(), json={"test": True}).json()
    assert dry["test"] is True
    c.post(f"/api/post/{vid}", params=K(), json={"confirm": True, "token": dry["token"]})
    assert sent[0][1] is True


def test_post_needs_a_slot_first(world, tmp_path):
    c, row, *_ = world
    SL.put_video("2030-01-05", "GTA 6", 0, "")
    vid = server.video_id(row["video_path"])
    assert c.post(f"/api/post/{vid}", params=K(), json={}).status_code == 409


# ------------------------------------------------------------------ the Wi-Fi rule
def test_only_home_addresses_are_allowed():
    for ok in ("192.168.1.20", "10.0.0.7", "172.16.5.4"):
        assert server.is_home_address(ok)
    for bad in ("0.0.0.0", "127.0.0.1", "8.8.8.8", "169.254.1.1", "", None, "not an ip", "::1"):
        assert not server.is_home_address(bad)
    assert server.phone_url("192.168.1.20", 8765, "abc") == "http://192.168.1.20:8765/?key=abc"


def test_it_will_not_start_on_a_public_address():
    with pytest.raises(server.CompanionError, match="Wi-Fi"):
        server.Companion(wifi_fn=lambda: "0.0.0.0").start()
    with pytest.raises(server.CompanionError):
        server.Companion(wifi_fn=lambda: None).start()


def test_starts_and_stops_on_loopback_only_in_tests(monkeypatch, world):
    monkeypatch.setattr(server, "is_home_address", lambda ip: True)          # the test machine may have no Wi-Fi
    comp = server.Companion(wifi_fn=lambda: "127.0.0.1", port=18765, app_factory=lambda: world[0].app)
    import urllib.error
    import urllib.request
    try:
        url = comp.start()
        assert comp.running and url.startswith("http://127.0.0.1:18765/?key=")
        assert urllib.request.urlopen(url, timeout=5).status == 200
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen("http://127.0.0.1:18765/", timeout=5)
        assert e.value.code == 401
    finally:
        comp.stop()
    assert not comp.running


# ------------------------------------------------------------------ the Phone window and the plan
def test_phone_window_qr_and_new_key(world, monkeypatch):
    from clipping.companion import gui as CG
    img = CG.qr_image("http://192.168.1.20:8765/?key=abc")
    assert img.size == (260, 260)
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        real = server.is_home_address
        monkeypatch.setattr(server, "is_home_address", lambda ip: True)
        comp = server.Companion(wifi_fn=lambda: "127.0.0.1", port=18766, app_factory=lambda: world[0].app)
        w = CG.PhoneWindow(root, companion=comp)
        w.win.geometry("520x640")
        w.toggle_server()
        w.win.update()
        assert comp.running and w.url.get() == comp.url and w._qr is not None and "Stop" in w.toggle.cget("text")
        assert w.qr_label.winfo_rooty() + w.qr_label.winfo_height() <= w.win.winfo_rooty() + w.win.winfo_height()
        old = server.get_key()
        w.change_key()
        assert server.get_key() != old and w.url.get().endswith(server.get_key())
        w.toggle_server()
        assert not comp.running
        monkeypatch.setattr(server, "is_home_address", real)
        down = server.Companion(wifi_fn=lambda: "8.8.8.8")
        w2 = CG.PhoneWindow(root, companion=down)
        w2.toggle_server()
        assert "Wi-Fi" in w2.note.get() and "same Wi-Fi" in CG.SAME_WIFI
    finally:
        root.destroy()


def test_plan_screen_follows_the_phone(world):
    from clipping.plan import gui as PG
    c, row, *_ = world
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        w = PG.PlanWindow(root, ready=str(os.path.dirname(row["video_path"])), rows_fn=lambda: [row],
                          now_fn=lambda: datetime(2030, 1, 5), threaded=False)
        before = w._seen
        server.set_review(row, "approved")
        w._poll()
        assert w._seen != before
        labels = [x.cget("text") for x in w._all(w.body) if isinstance(x, tk.Widget) and x.winfo_class() == "TLabel"]
        assert "✔ Approved on the phone" in labels
    finally:
        root.destroy()


def test_editor_shows_the_phone_note(app, monkeypatch, tmp_path):
    from clipping.editor.gui import app as A
    asked = []
    monkeypatch.setattr(A.messagebox, "askyesno", lambda t, m, **k: asked.append(m) or True)
    app.project.review = {"phone_note": "Fix the hook"}
    app._show_phone_note()
    assert "Fix the hook" in asked[0] and app.project.review["phone_note"] == ""
    app._show_phone_note()
    assert len(asked) == 1                                   # nothing to show once it is cleared


def test_home_has_a_phone_button():
    from clipping.gui import home_app
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        app = home_app.HomeApp(root, summary_fn=lambda: {"queue_waiting": 0, "queue_failed": 0, "edits_today": 0,
                                                         "ready_waiting": 0, "recent": []})
        assert app.phone_button.cget("text") == "Phone"
    finally:
        root.destroy()


def test_qrcode_is_in_requirements():
    reqs = open(os.path.join(os.path.dirname(__file__), "..", "requirements.txt")).read().split()
    assert "qrcode" in reqs and "jinja2" in reqs
