"""Upgrade phase 9a: the daily plan (slots, filling, dry run, scheduling, window)."""

from __future__ import annotations

import json
import os
import tkinter as tk
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from clipping.editor import batch
from clipping.plan import calendar as CAL
from clipping.plan import slots as SL

NAIROBI = ZoneInfo("Africa/Nairobi")


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPPING_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(CAL, "REPO_DIR", str(tmp_path / "repo"))
    CAL._check_cache.clear()


def _row(tmp_path, name, channel="GTA 6", exported="2026-11-29T10:00:00", kids=False, edit=None):
    v = tmp_path / f"{name}.mp4"
    v.write_bytes(b"x")
    return {"rank": 1, "status": "success", "video_path": str(v), "youtube_title_final": name,
            "channel": channel, "made_for_kids": kids, "duration": 20.0, "exported_at": exported,
            "edit_folder": edit or str(tmp_path / f"edit-{name}"), "edit_id": name}


class FakeYT:
    pass


class FakePostiz:
    def __init__(self):
        self.posts, self.uploads = [], []

    def channels(self):
        return [{"id": "t1", "name": "GTA 6 Clips", "identifier": "tiktok"},
                {"id": "i1", "name": "GTA 6 Clips", "identifier": "instagram"},
                {"id": "y1", "name": "GTA 6", "identifier": "youtube"}]

    def upload(self, path):
        self.uploads.append(path)
        return {"id": "m1", "path": "http://x/m1"}

    def create_post(self, body):
        self.posts.append(body)
        return [{"integration": p["integration"]["id"], "postId": "p-" + p["integration"]["id"]} for p in body["posts"]]


# ------------------------------------------------------------------ slots
def test_default_times_and_other_zones():
    day = SL.get_day("2026-12-03")
    assert list(day) == ["Kids", "Sports", "GTA 6"]
    assert [s["time"] for s in day["Kids"]] == ["12:30", "19:30"]
    assert SL.other_times("2026-12-03", "12:30") == "Lagos 10:30 · Johannesburg 11:30"


def test_times_other_channel_and_bad_times():
    SL.set_time("2026-12-03", "Kids", 0, "25:99")           # not a time: ignored
    assert SL.get_day("2026-12-03")["Kids"][0]["time"] == "12:30"
    SL.set_time("2026-12-03", "Kids", 0, "08:15")
    assert SL.get_day("2026-12-03")["Kids"][0]["time"] == "08:15"
    assert SL.get_day("2026-12-04")["Kids"][0]["time"] == "12:30"
    SL.save_settings(other=True, times={"Other": ["09:00", "21:00"]})
    assert SL.channels()[-1] == "Other" and SL.get_day("2026-12-03")["Other"][1]["time"] == "21:00"


def test_migration_runs_once_and_move_swaps():
    SL.connect().close()
    SL.connect().close()
    SL.put_video("2026-12-03", "Kids", 0, "/a.mp4")
    SL.put_video("2026-12-03", "Sports", 1, "/b.mp4")
    assert SL.move("2026-12-03", "Kids", 0, "2026-12-03", "Sports", 1)
    d = SL.get_day("2026-12-03")
    assert d["Kids"][0]["video_path"] == "/b.mp4" and d["Sports"][1]["video_path"] == "/a.mp4"
    assert not SL.move("2026-12-03", "Kids", 1, "2026-12-03", "Kids", 0)      # empty source
    SL.put_video("2026-12-04", "Kids", 0, "/a.mp4")                            # one slot per Short
    assert "/a.mp4" not in [s["video_path"] for ch in SL.get_day("2026-12-03").values() for s in ch]


# ------------------------------------------------------------------ filling
def test_fill_takes_right_channel_oldest_first_and_skips_posted(tmp_path):
    rows = [_row(tmp_path, "g-new", exported="2026-11-30"), _row(tmp_path, "g-old", exported="2026-11-28"),
            _row(tmp_path, "k1", channel="Kids"), _row(tmp_path, "g-sent"), _row(tmp_path, "g3", exported="2026-12-01")]
    rows[3]["youtube_video_id"] = "abc"
    assert CAL.fill_day("2026-12-03", rows) == 3
    d = SL.get_day("2026-12-03")
    assert [os.path.basename(s["video_path"]) for s in d["GTA 6"]] == ["g-old.mp4", "g-new.mp4"]
    assert os.path.basename(d["Kids"][0]["video_path"]) == "k1.mp4" and not d["Kids"][1]["video_path"]
    assert CAL.fill_day("2026-12-04", rows) == 1            # g3 is the only one left
    assert "g-sent.mp4" not in [os.path.basename(p) for p in SL.planned_videos()]


def test_same_source_moment_is_not_used_twice_in_a_day(tmp_path, monkeypatch):
    rows = [_row(tmp_path, "a"), _row(tmp_path, "b"), _row(tmp_path, "c")]
    mom = {rows[0]["video_path"]: [("yt:1", 0, 10)], rows[1]["video_path"]: [("yt:1", 5, 15)],
           rows[2]["video_path"]: [("yt:2", 0, 10)]}
    monkeypatch.setattr(CAL, "moments", lambda r: mom[r["video_path"]])
    assert CAL.fill_day("2026-12-03", rows) == 2
    names = sorted(os.path.basename(s["video_path"]) for s in SL.get_day("2026-12-03")["GTA 6"])
    assert names == ["a.mp4", "c.mp4"]


def test_results_files_stop_a_second_youtube_send(tmp_path):
    row = _row(tmp_path, "done")
    assert not CAL.sent_to_youtube(row)
    out = tmp_path / "repo" / "outputs"
    out.mkdir(parents=True)
    (out / "youtube_upload_results.json").write_text(json.dumps(
        [{"rank": 1, "status": "uploaded", "video_id": "zz", "uploaded_title": "done"}]))
    assert CAL.sent_to_youtube(row) and CAL.is_posted(row)
    fb = _row(tmp_path, "fbdone")
    (out / "fb_upload_results.json").write_text(json.dumps(
        [{"status": "uploaded", "fb_video_id": "9", "uploaded_title": "fbdone"}]))
    assert CAL.sent_to_facebook(fb) and not CAL.sent_to_facebook(row)


def test_check_without_edit_is_none(tmp_path):
    assert CAL.check_for(_row(tmp_path, "x"))[0] == CAL.NONE


# ------------------------------------------------------------------ dry run and scheduling
def _plan_one(tmp_path, kids=False, channel="GTA 6"):
    ready = str(tmp_path / "Ready")
    row = _row(tmp_path, "heist", channel=channel, kids=kids)
    batch._save_manifest(ready, [row])
    SL.put_video("2030-01-05", channel, 0, row["video_path"])
    token = tmp_path / "repo" / ".credentials"
    token.mkdir(parents=True)
    (token / "youtube_token.json").write_text("{}")
    return ready, row


def test_dry_run_sends_nothing_and_says_where(tmp_path):
    ready, row = _plan_one(tmp_path, kids=True, channel="Kids")
    pz = FakePostiz()
    acts = CAL.build_actions(["2030-01-05"], CAL.load_rows(ready), postiz_client=pz, repo=str(tmp_path / "repo"))
    text = CAL.describe_actions(acts)
    assert "12:30" in text and "made for kids" in text and "TikTok" in text and "Reels" in text
    assert pz.posts == [] and pz.uploads == []
    assert acts[0]["when"].tzinfo is not None


def test_slot_in_the_past_is_skipped(tmp_path):
    ready, _ = _plan_one(tmp_path)
    SL.put_video("2020-01-05", "GTA 6", 0, CAL.load_rows(ready)[0]["video_path"])
    acts = CAL.build_actions(["2020-01-05"], CAL.load_rows(ready), postiz_client=FakePostiz(), repo=str(tmp_path / "repo"))
    assert "passed" in acts[0]["skip"]


def test_schedule_sends_once_and_records(tmp_path, monkeypatch):
    from youtube_uploader import uploader as YU
    ready, row = _plan_one(tmp_path, kids=True, channel="Kids")
    calls = []

    def fake_upload(yt, item, when, privacy_status="private", **kw):
        calls.append((item["made_for_kids"], when, privacy_status))
        return {"video_id": "vid1", "youtube_url": "https://youtu.be/vid1", "scheduled_publish_utc": "2030-01-05T09:30:00Z"}
    monkeypatch.setattr(YU, "upload_video_to_youtube", fake_upload)
    pz, repo = FakePostiz(), str(tmp_path / "repo")
    acts = CAL.build_actions(["2030-01-05"], CAL.load_rows(ready), postiz_client=pz, repo=repo)
    res = CAL.schedule(acts, ready, youtube_factory=lambda c: FakeYT(), postiz_client=pz, log=lambda *_: None)
    assert res[0]["errors"] == [] and len(res[0]["ok"]) == 2
    assert calls[0][0] is True and calls[0][1] == datetime(2030, 1, 5, 12, 30, tzinfo=NAIROBI)
    saved = batch.load_manifest(ready)[0]
    assert saved["youtube_video_id"] == "vid1" and saved["postiz"]
    assert SL.get_day("2030-01-05")["Kids"][0]["state"] == "scheduled"
    assert {p["target"] for p in SL.posts_for(row["video_path"])} == {"youtube", "tiktok", "instagram"}
    # a second run sends nothing, to YouTube or Postiz
    again = CAL.build_actions(["2030-01-05"], CAL.load_rows(ready), postiz_client=pz, repo=repo)
    assert again == [] or not again[0]["send"]
    assert len(calls) == 1 and len(pz.posts) == 1


def test_private_test_leaves_the_short_unsent(tmp_path, monkeypatch):
    from youtube_uploader import uploader as YU
    ready, row = _plan_one(tmp_path)
    seen = []
    monkeypatch.setattr(YU, "upload_video_to_youtube", lambda yt, item, when, privacy_status="private", **k: (
        seen.append(when) or {"video_id": "t", "youtube_url": "u", "scheduled_publish_utc": None}))
    pz, repo = FakePostiz(), str(tmp_path / "repo")
    acts = CAL.build_actions(["2030-01-05"], CAL.load_rows(ready), test=True, postiz_client=pz, repo=repo)
    assert [st["target"] for st in acts[0]["steps"]] == ["youtube", "postiz"]
    CAL.schedule(acts, ready, test=True, youtube_factory=lambda c: FakeYT(), postiz_client=pz, log=lambda *_: None)
    assert seen == [None]
    assert pz.posts[0]["type"] == "now" and pz.posts[0]["posts"][0]["settings"]["privacy_level"] == "SELF_ONLY"
    assert len(pz.posts[0]["posts"]) == 1                                   # no Reels in a test
    row2 = batch.load_manifest(ready)[0]
    assert not row2.get("youtube_video_id") and not row2.get("postiz")
    assert not CAL.sent_to_youtube(row2)


def test_one_failure_does_not_stop_the_rest(tmp_path, monkeypatch):
    from youtube_uploader import uploader as YU
    ready, _ = _plan_one(tmp_path)

    def boom(*a, **k):
        raise RuntimeError("quota")
    monkeypatch.setattr(YU, "upload_video_to_youtube", boom)
    pz = FakePostiz()
    acts = CAL.build_actions(["2030-01-05"], CAL.load_rows(ready), postiz_client=pz, repo=str(tmp_path / "repo"))
    res = CAL.schedule(acts, ready, youtube_factory=lambda c: FakeYT(), postiz_client=pz, log=lambda *_: None)
    assert "quota" in res[0]["errors"][0] and res[0]["ok"]
    assert SL.get_day("2030-01-05")["GTA 6"][0]["state"] == "planned"


# ------------------------------------------------------------------ uploader
def test_uploader_defaults_to_nairobi_and_english():
    yt = pytest.importorskip("youtube_uploader.uploader")
    assert yt.DEFAULT_TZ == "Africa/Nairobi"
    src = open(yt.__file__, encoding="utf-8").read()
    assert "Makassar" not in src and "tidak" not in src
    import run_upload
    assert run_upload._build_parser().parse_args([]).tz_name == "Africa/Nairobi"


# ------------------------------------------------------------------ window
@pytest.fixture
def window(tmp_path):
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    from clipping.plan import gui as PG
    rows = [_row(tmp_path, f"s{i}", channel=("Kids", "Sports", "GTA 6")[i % 3]) for i in range(6)]
    w = PG.PlanWindow(root, ready=str(tmp_path), rows_fn=lambda: rows,
                      now_fn=lambda: datetime(2030, 1, 5, 8, 0), threaded=False)
    yield w, rows, root
    root.destroy()


@pytest.mark.parametrize("size", ["1366x768", "1366x700"])
def test_window_fits_the_screen(window, size):
    w, rows, root = window
    w.win.geometry(size)
    w.fill()
    w.win.update()
    w.toggle_view()
    w.win.update()
    for widget in (w.body, w.send_btn):
        assert widget.winfo_rooty() + widget.winfo_height() <= w.win.winfo_rooty() + w.win.winfo_height() + 2
    w.toggle_view()
    w.win.update()
    for card in w.slot_cards.values():
        assert card.winfo_rooty() + card.winfo_height() <= w.win.winfo_rooty() + w.win.winfo_height()
        assert card.winfo_rootx() + card.winfo_width() <= w.win.winfo_rootx() + w.win.winfo_width()


def test_window_fill_drag_and_dry_run(window):
    w, rows, root = window
    assert w.fill() == 6
    assert w.drop(("Kids", 0), ("Sports", 0)) is True
    dry = w.show_dry_run()
    assert "Nothing has been sent yet" in [c.cget("text") for c in dry.winfo_children() if hasattr(c, "cget")
                                          and c.winfo_class() == "TLabel"][0]
    assert w.last_dry
    dry.destroy()


def test_home_has_a_plan_card():
    from clipping.gui import home_app
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        app = home_app.HomeApp(root, summary_fn=lambda: {"queue_waiting": 0, "queue_failed": 0, "edits_today": 0,
                                                         "ready_waiting": 0, "recent": []})
        assert app.plan_button.cget("text") == "Open the plan"
    finally:
        root.destroy()
