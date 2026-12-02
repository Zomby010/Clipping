"""Upgrade phase 10: earnings in KSh (saved API answers, no internet)."""

from __future__ import annotations

import json
import os
from datetime import date, datetime

import pytest

from clipping.analytics import money
from clipping.analytics import youtube as YT
from clipping.plan import slots as SL

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "analytics_report.json")


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPPING_DATA_DIR", str(tmp_path / "data"))
    from clipping.plan import calendar as CAL
    monkeypatch.setattr(CAL, "REPO_DIR", str(tmp_path / "repo"))


class Exec:
    def __init__(self, fn):
        self.fn = fn

    def execute(self):
        return self.fn()


class FakeAnalytics:
    """Answers reports().query() with the saved report; revenue can be refused like a channel not in the programme."""
    def __init__(self, monetized=True):
        self.monetized, self.calls = monetized, []

    def reports(self):
        return self

    def query(self, **kw):
        self.calls.append(kw)

        def run():
            if "estimatedRevenue" in kw["metrics"] and not self.monetized:
                err = Exception("forbidden")
                err.resp = type("R", (), {"status": 403})()
                raise err
            data = json.load(open(FIX))
            if "estimatedRevenue" not in kw["metrics"]:
                data = {"columnHeaders": data["columnHeaders"][:-1], "rows": [r[:-1] for r in data["rows"]]}
            return data
        return Exec(run)


def _add(vid, channel="GTA 6", published="2026-12-01", creator="Streamer A"):
    conn = money.connect()
    conn.execute("INSERT INTO analytics_videos (video_id, channel, title, edit_folder, video_path, published, creator)"
                 " VALUES (?,?,?,?,?,?,?)", (vid, channel, f"Short {vid}", "", "", published, creator))
    conn.commit()
    conn.close()


def _rate(fetch=lambda: 130.0):
    return money.rate_for(date.today(), fetch)


# ------------------------------------------------------------------ KSh
def test_rate_is_fetched_once_a_day_and_kept():
    calls = []
    assert money.rate_for(date.today(), lambda: calls.append(1) or 130.5) == (130.5, "today's market rate")
    assert money.rate_for(date.today(), lambda: calls.append(1) or 999) == (130.5, "today's market rate")
    assert len(calls) == 1


def test_manual_rate_when_the_fetch_fails():
    def down():
        raise OSError("no internet")
    money.set_manual_rate(127)
    rate, source = money.rate_for(date.today(), down)
    assert rate == 127 and "Settings" in source
    with pytest.raises(ValueError):
        money.set_manual_rate(0)


def test_not_earning_yet_is_not_zero():
    assert money.format_ksh(None) == "Not earning yet" and money.format_ksh(0.0) == "KSh 0"
    assert money.format_ksh(12345.6) == "KSh 12,346"
    assert money.to_ksh(None) == (None, "")


# ------------------------------------------------------------------ fetching and summaries
def test_fetch_keeps_each_day_and_asks_per_video():
    _add("v1")
    svc = FakeAnalytics()
    out = YT.fetch_channel("GTA 6", svc, date(2026, 12, 4))
    assert out == {"videos": 1, "monetized": True, "error": ""}
    q = svc.calls[0]
    assert q["filters"] == "video==v1" and q["dimensions"] == "day" and q["startDate"] == "2026-12-01"
    conn = money.connect()
    assert conn.execute("SELECT SUM(views), SUM(revenue_usd) FROM analytics_daily").fetchone()[:] == (450, pytest.approx(0.40))
    conn.close()
    assert YT.last_fetch("GTA 6") is not None and not YT.is_due()


def test_channel_without_revenue_says_not_earning_yet():
    _add("v1")
    YT.fetch_channel("GTA 6", FakeAnalytics(monetized=False), date(2026, 12, 4))
    s = YT.summary("GTA 6", date(2026, 12, 4))
    assert s["week"]["views"] == 450 and s["week"]["ksh"] is None
    assert YT.best_ten("ksh", today=date(2026, 12, 4))[0]["ksh"] is None


def test_summary_periods_and_rate(monkeypatch):
    _add("v1")
    YT.fetch_channel("GTA 6", FakeAnalytics(), date(2026, 12, 4))
    conn = money.connect()
    conn.execute("INSERT INTO fx_rates VALUES ('2026-12-03', 100.0, 'saved'), ('2026-12-02', 100.0, 'saved'), "
                 "('2026-12-01', 100.0, 'saved')")
    conn.commit()
    conn.close()
    s = YT.summary("GTA 6", date(2026, 12, 3))
    assert s["today"]["views"] == 50 and s["today"]["ksh"] == pytest.approx(5.0)
    assert s["week"]["ksh"] == pytest.approx(40.0) and s["month"]["views"] == 450
    assert YT.summary("Kids", date(2026, 12, 3))["week"]["views"] == 0


def test_best_ten_and_creators():
    for vid, creator in (("a", "Alpha"), ("b", "Alpha"), ("c", "Beta")):
        _add(vid, creator=creator)
    conn = money.connect()
    conn.execute("INSERT INTO analytics_fetch VALUES ('GTA 6', '2026-12-04T10:00:00', 1, '')")
    for vid, views, usd in (("a", 1000, 1.0), ("b", 10, 0.0), ("c", 500, 3.0)):
        conn.execute("INSERT INTO analytics_daily VALUES (?, '2026-12-03', ?, 1, 1, 0, ?)", (vid, views, usd))
    conn.execute("INSERT INTO fx_rates VALUES ('2026-12-04', 100.0, 'saved')")
    conn.commit()
    conn.close()
    today = date(2026, 12, 4)
    assert [r["video_id"] for r in YT.best_ten("ksh", today=today)][:2] == ["c", "a"]
    assert [r["video_id"] for r in YT.best_ten("views", today=today)][:2] == ["a", "c"]
    c = YT.creators(today)
    assert c[0]["creator"] == "Beta" and c[0]["per_short"] == pytest.approx(300.0)
    assert c[1]["creator"] == "Alpha" and c[1]["per_short"] == pytest.approx(50.0) and c[1]["shorts"] == 2


def test_fetch_all_lists_channels_without_a_sign_in(tmp_path):
    _add("v1")
    out = YT.fetch_all(str(tmp_path / "Ready"), today=date(2026, 12, 4))
    assert out["GTA 6"]["needs_signin"] and "generate_youtube_token.py" in out["GTA 6"]["error"]


def test_register_videos_from_the_plan_record(tmp_path):
    from clipping.editor import batch
    ready = str(tmp_path / "Ready")
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")
    batch._save_manifest(ready, [{"status": "success", "video_path": str(video), "youtube_title_final": "T", "channel": "Kids",
                                  "edit_folder": ""}])
    SL.record_post(str(video), "Kids", "2026-12-03", 0, "youtube", "2026-12-03T12:30:00+03:00", "yt1", "private+publishAt")
    SL.record_post(str(video), "Kids", "2026-12-03", 0, "youtube", "x", "testvid", "test")
    assert YT.register_videos(ready) == 1 and YT.register_videos(ready) == 0
    conn = money.connect()
    row = conn.execute("SELECT * FROM analytics_videos").fetchone()
    assert row["video_id"] == "yt1" and row["published"] == "2026-12-03" and row["title"] == "T"


# ------------------------------------------------------------------ best times
def test_best_time_needs_four_weeks_then_suggests_never_applies():
    n, daily = 0, []
    for week_ in range(5):
        for hh, views in (("12:30", 100), ("19:30", 400)):
            n += 1
            vid, day = f"v{n}", date(2026, 11, 1 + week_ * 7).isoformat()
            SL.record_post(f"/v{n}.mp4", "GTA 6", day, 0, "youtube", f"{day}T{hh}:00+03:00", vid, "private+publishAt")
            daily.append((vid, day, views))
    conn = money.connect()
    conn.executemany("INSERT INTO analytics_daily VALUES (?,?,?,0,0,0,NULL)", daily)
    conn.commit()
    conn.close()
    assert YT.suggest_slot_move("GTA 6", datetime(2026, 11, 20)) is None            # under 4 weeks
    s = YT.suggest_slot_move("GTA 6", datetime(2026, 12, 20))
    assert s["from"] == "12:30" and s["to"] == "13:30" and s["gain_pct"] == 300
    assert SL.settings()["times"]["GTA 6"][0] == "12:30"                          # not moved by itself
    YT.apply_suggestion(s)
    assert SL.settings()["times"]["GTA 6"] == ["13:30", "19:30"]


def test_token_script_scopes_and_paths():
    from youtube_uploader import generate_youtube_token as G
    assert G.token_path() == ".credentials/youtube_token.json"
    assert G.token_path("GTA 6") == ".credentials/youtube_token_gta_6.json"
    assert G.scopes_for() == G.UPLOAD_SCOPES                       # the old single token is unchanged
    s = G.scopes_for("GTA 6")
    assert any(x.endswith("yt-analytics.readonly") for x in s) and any(x.endswith("yt-analytics-monetary.readonly") for x in s)
    assert G.TITLE_SCOPE not in s and G.TITLE_SCOPE in G.scopes_for("GTA 6", titles=True)


# ------------------------------------------------------------------ the screen
def test_earnings_window_fits_and_fetches():
    import tkinter as tk
    from clipping.analytics import gui as AG
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        _add("v1")
        YT.fetch_channel("GTA 6", FakeAnalytics(), date.today())
        w = AG.EarningsWindow(root, fetch_fn=lambda: {"Kids": {"needs_signin": True, "error": "x"}},
                              check_fn=lambda: [], threaded=False)
        for size in ("1366x768", "1366x700"):
            w.win.geometry(size)
            w.win.update()
            assert w.tests.get().startswith("Title tests")
            for widget in (w.table, w.best, w.creators):
                assert widget.winfo_rooty() + widget.winfo_height() <= w.win.winfo_rooty() + w.win.winfo_height()
        w.fetch()
        assert "Sign in first" in w.note.get()
        w.rate.set("131")
        w.save_rate()
        assert money.manual_rate() == 131
    finally:
        root.destroy()
