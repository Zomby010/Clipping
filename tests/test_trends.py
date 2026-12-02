"""Upgrade phase 11: the morning trend finder (saved API answers, no internet)."""

from __future__ import annotations

import json
import os
import tkinter as tk
from datetime import datetime, timezone

import pytest

from clipping.downloader import history, lists
from clipping.trends import build, pick, sources_watch, store, youtube_popular as YP

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "youtube_popular_KE.json")
NOW = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPPING_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)


class Resp:
    def __init__(self, code=200, payload=None, text=""):
        self.status_code, self._p, self.text = code, payload, text or json.dumps(payload or {})

    def json(self):
        return self._p


def fake_get(calls=None, fail=None):
    def get(url, params=None, timeout=0):
        if calls is not None:
            calls.append(params)
        if fail and fail(params):
            return fail(params)
        if params["regionCode"] == "KE" and params.get("videoCategoryId") != "17":
            return Resp(200, json.load(open(FIX)))
        if params["regionCode"] == "NG" and params.get("videoCategoryId") == "20":
            data = json.load(open(FIX))
            data["items"] = data["items"][:1]
            return Resp(200, data)
        return Resp(200, {"items": []})
    return get


# ------------------------------------------------------------------ popular
def test_nine_calls_one_unit_each_and_merged_by_video():
    calls = []
    videos, problems = YP.fetch("KEY", fake_get(calls), NOW)
    assert len(calls) == 9 and problems == []
    assert {(c["regionCode"], c.get("videoCategoryId")) for c in calls} == {
        (r, c) for r in ("KE", "NG", "ZA") for c in (None, "20", "17")}
    assert all(c["chart"] == "mostPopular" and c["key"] == "KEY" for c in calls)
    a = next(v for v in videos if v["id"] == "vidA")
    assert a["regions"] == ["KE", "NG"] and "gaming" in a["categories"] and a["views"] == 1_200_000
    assert a["per_hour"] == pytest.approx(1_200_000 / 6) and a["url"].endswith("vidA")
    assert len(videos) == 2


def test_missing_key_wrong_key_and_quota_are_said_plainly(tmp_path):
    with pytest.raises(YP.TrendError, match="YOUTUBE_API_KEY"):
        YP.fetch("", fake_get())
    with pytest.raises(YP.TrendError, match="did not accept"):
        YP.fetch("bad", fake_get(fail=lambda p: Resp(400, text="API key not valid")))
    with pytest.raises(YP.TrendError, match="quota"):
        YP.fetch("k", fake_get(fail=lambda p: Resp(403, text="quotaExceeded")))
    videos, problems = YP.fetch("k", fake_get(fail=lambda p: Resp(404, text="no chart") if p["regionCode"] == "ZA" else None), NOW)
    assert videos and len(problems) == 3


def test_key_comes_from_env_file(tmp_path):
    env = tmp_path / ".env"
    env.write_text("YOUTUBE_API_KEY=abc123\n")
    assert YP.api_key(str(env)) == "abc123"
    env.write_text("YOUTUBE_API_KEY=your-key-here\n")
    assert YP.api_key(str(env)) == ""


def test_key_is_in_the_studio_keys_tab():
    from clipping.gui.settings import API_KEYS
    assert any(k[0] == "YOUTUBE_API_KEY" and k[2].startswith("https://") for k in API_KEYS)


# ------------------------------------------------------------------ sources
def _info(n=3):
    return {"extractor_key": "Youtube", "webpage_url": "https://www.youtube.com/@x/videos", "entries": [
        {"id": f"s{i}", "title": f"New {i}", "url": f"https://www.youtube.com/watch?v=s{i}", "view_count": 1000 * (i + 1),
         "upload_date": "20261201"} for i in range(n)]}


def test_new_uploads_use_the_source_filter_and_skip_downloaded():
    s = lists.save_source("Streamer", "https://www.youtube.com/@x", lists.ListFilter(min_views=2000), channel="GTA 6")
    history.record("youtube", "s2", title="old")
    videos, problems = sources_watch.new_uploads([s], extract=lambda url: _info(), today=None)
    assert [v["id"] for v in videos] == ["s1"] and videos[0]["creator"] == "Streamer" and videos[0]["channel_hint"] == "GTA 6"
    assert problems == [] and lists.list_sources()[0].last_checked


def test_a_broken_source_is_named_not_fatal():
    s = lists.save_source("Gone", "https://www.youtube.com/@gone", lists.ListFilter())
    boom = lambda url: (_ for _ in ()).throw(RuntimeError("404"))  # noqa: E731
    assert sources_watch.new_uploads([s], extract=boom) == ([], ["Gone: 404"])


# ------------------------------------------------------------------ Claude and fallback
def test_claude_picks_keep_only_real_ids_and_channels():
    videos = [{"id": "vidA", "title": "t", "creator": "c", "views": 5, "regions": ["KE"], "categories": ["gaming"], "per_hour": 1},
              {"id": "vidB", "title": "u", "creator": "d", "views": 9, "regions": [], "categories": [], "per_hour": 9}]
    ask = lambda cfg, prompt, schema=None, label="": {"picks": [  # noqa: E731
        {"id": "vidA", "channel": "GTA 6", "why": "trailer", "moment": "the reveal"},
        {"id": "ghost", "channel": "Kids", "why": "x", "moment": "y"},
        {"id": "vidB", "channel": "Cooking", "why": "z", "moment": "w"}]}
    picks, note = pick.top10(videos, asker=ask)
    assert [p["id"] for p in picks] == ["vidA", "vidB"] and picks[1]["channel"] == "" and note == ""


def test_fallback_is_views_per_hour_and_says_so():
    videos = [{"id": "slow", "per_hour": 1, "views": 100, "categories": []},
              {"id": "fast", "per_hour": 50, "views": 10, "categories": ["sports"]}]
    picks, note = pick.top10(videos, asker=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")))
    assert [p["id"] for p in picks] == ["fast", "slow"] and picks[0]["channel"] == "Sports" and "views per hour" in note


# ------------------------------------------------------------------ the morning list
def test_build_makes_keeps_and_survives_problems():
    data = build.build("KEY", fake_get(), extract=lambda u: _info(), sources=[
        lists.save_source("S", "https://www.youtube.com/@x", lists.ListFilter())], rising=lambda: (_ for _ in ()).throw(ImportError()),
        asker=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no")), now=NOW)
    ids = {v["id"] for v in data["videos"]}
    assert {"vidA", "vidB", "s0"} <= ids
    assert data["rising"] == [] and data["rising_note"] == "Rising searches not available today."
    assert store.latest()["videos"] and store.latest()["day"] == "2026-12-02"
    empty = build.build("", fake_get(), extract=lambda u: _info(), sources=[], now=NOW)
    assert any("YOUTUBE_API_KEY" in p for p in empty["problems"]) and empty["videos"] == []


def test_rising_searches_work_with_a_fetcher():
    assert build.rising_searches(lambda: ["a", "b"]) == (["a", "b"], "")


def test_due_after_6_nairobi_once_a_day():
    early = datetime(2026, 12, 2, 2, 0, tzinfo=timezone.utc)      # 05:00 Nairobi
    later = datetime(2026, 12, 2, 4, 0, tzinfo=timezone.utc)      # 07:00 Nairobi
    assert not store.is_due(early) and store.is_due(later)
    store.save({"videos": []}, later)
    assert not store.is_due(later)
    assert store.is_due(datetime(2026, 12, 3, 4, 0, tzinfo=timezone.utc))


# ------------------------------------------------------------------ the screen
def _data_for_window():
    videos = [{"id": "vidA", "title": "GTA 6 trailer", "creator": "Gamer", "views": 1_200_000, "published": "2026-12-02T06:00:00Z",
               "thumb": "http://x/a.jpg", "url": "https://www.youtube.com/watch?v=vidA", "regions": ["KE", "NG"], "categories": ["gaming"],
               "per_hour": 9, "source": "popular"},
              {"id": "vidB", "title": "Goal", "creator": "FD", "views": 9000, "published": "2026-11-30T06:00:00Z", "thumb": "",
               "url": "https://www.youtube.com/watch?v=vidB", "regions": ["ZA"], "categories": ["sports"], "per_hour": 2, "source": "popular"}]
    return {"videos": videos, "picks": [{"id": "vidA", "channel": "GTA 6", "why": "Everyone is talking about it", "moment": "the reveal"}],
            "rising": [], "rising_note": "Rising searches not available today.", "problems": [], "pick_note": "", "day": "2026-12-02"}


def test_window_rows_buttons_and_fit():
    from clipping.trends import gui as TG
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        added = []
        w = TG.TrendsWindow(root, data=_data_for_window(), thumb_fn=lambda u: b"", used_fn=lambda vid: vid == "vidB",
                            download_fn=lambda v: added.append(v["id"]) or True, threaded=False)
        for size in ("1366x768", "1366x700"):
            w.win.geometry(size)
            w.win.update()
            assert w.refresh_btn.winfo_rooty() + w.refresh_btn.winfo_height() <= w.win.winfo_rooty() + w.win.winfo_height()
        assert str(w.rows["vidB"]["download"].cget("text")) == "Already used" and str(w.rows["vidB"]["download"].cget("state")) == "disabled"
        assert str(w.rows["vidA"]["download"].cget("text")) == "Download"
        w.download({"id": "vidA", "title": "GTA 6 trailer", "url": "u"})
        assert added == ["vidA"] and "Downloader's queue" in w.note.get()
        w.skip({"id": "vidA"})
        assert "vidA" not in w.rows and "vidA" in store.skipped()
        w.fill()
        assert "vidA" not in w.rows                                  # a skipped video stays gone
    finally:
        root.destroy()


def test_download_goes_into_the_downloader_queue_once():
    from clipping.trends import gui as TG
    v = {"id": "vidA", "title": "T", "url": "https://www.youtube.com/watch?v=vidA"}
    assert TG.queue_download(v, {"quality": "best"}) is True and TG.queue_download(v, {"quality": "best"}) is False
    from clipping.downloader import download_queue as DQ
    assert DQ.DownloadQueue({}).has_url(v["url"])


def test_age_and_views_words():
    from clipping.trends import gui as TG
    assert TG.views_text(1_200_000) == "1.2M views" and TG.views_text(45_000) == "45K views" and TG.views_text(900) == "900 views"
    assert TG.age_text("2026-12-02T06:00:00Z", NOW) == "6 h ago" and TG.age_text("2026-11-28", NOW) == "4 days ago"


def test_home_has_trends_and_find_and_nothing_runs_by_itself():
    from clipping.gui import home_app
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        app = home_app.HomeApp(root, summary_fn=lambda: {"queue_waiting": 0, "queue_failed": 0, "edits_today": 0,
                                                         "ready_waiting": 0, "recent": []})
        assert app.trends_button.cget("text") == "Trends" and app.find_entry.winfo_exists()
        app._morning_trends()
        assert not getattr(app, "_trending", False)                 # tests never start the morning list
        app.find_var.set("six stars")
        w = app.open_find()
        assert w.q.get() == "six stars"
    finally:
        root.destroy()
