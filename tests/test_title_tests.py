"""Upgrade phase 10: title and cover tests (saved API answers)."""

from __future__ import annotations

import json
from datetime import datetime

import pytest

from clipping.analytics import money, titles


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPPING_DATA_DIR", str(tmp_path / "data"))


class Exec:
    def __init__(self, fn):
        self.fn = fn

    def execute(self):
        return self.fn()


class FakeYT:
    def __init__(self, refuse_cover=False):
        self.updates, self.thumbs, self.refuse = [], [], refuse_cover

    def videos(self):
        return self

    def thumbnails(self):
        return self

    def list(self, part, id):
        return Exec(lambda: {"items": [{"id": id, "snippet": {"title": "old", "categoryId": "20"}}]})

    def update(self, part, body):
        self.updates.append(body)
        return Exec(lambda: {})

    def set(self, videoId, media_body):
        def run():
            if self.refuse:
                raise Exception("Shorts can't have custom thumbnails")
            self.thumbs.append(videoId)
        return Exec(run)


def _views(vid, channel, published, views, day=None):
    conn = money.connect()
    conn.execute("INSERT OR IGNORE INTO analytics_videos (video_id, channel, title, published) VALUES (?,?,?,?)",
                 (vid, channel, vid, published))
    conn.execute("INSERT INTO analytics_daily VALUES (?,?,?,0,0,0,NULL)", (vid, day or published, views))
    conn.commit()
    conn.close()


def _usual(channel="GTA 6", views=1000, n=5):
    for i in range(n):
        _views(f"old{i}", channel, f"2026-11-{10 + i:02d}", views)


def _start(tmp_path, titles_=("A title", "Is this a question?", "Third"), covers=True):
    cov = []
    if covers:
        for i in range(3):
            p = tmp_path / f"c{i}.jpg"
            p.write_bytes(b"\xff\xd8\xff")
            cov.append(str(p))
    assert titles.start("vid", "GTA 6", list(titles_), cov, "2026-12-01T12:30:00")


# ------------------------------------------------------------------ at export
def test_three_titles_first_is_the_edit_title_and_fallback_is_one():
    from clipping.editor import project as P
    pr = P.Project(title="Heist goes wrong", channel="GTA 6")
    got = titles.options_for(pr, asker=lambda *a, **k: {"titles": ["Heist goes wrong", "Why did he leave them?", "He did it for 5 stars"]})
    assert got == ["Heist goes wrong", "Why did he leave them?", "He did it for 5 stars"]
    down = titles.options_for(pr, asker=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no")))
    assert down == ["Heist goes wrong"]


def test_cover_options_never_raise():
    assert titles.cover_options("/no/such.mp4", "/tmp") == []


def test_one_title_is_not_a_test(tmp_path):
    assert not titles.start("v", "GTA 6", ["only"], [], "2026-12-01T12:30:00")


# ------------------------------------------------------------------ the checks
def test_nothing_happens_before_24_hours(tmp_path):
    _start(tmp_path)
    assert titles.check_due(datetime(2026, 12, 2, 8, 0))[0]["action"] == "too_early"


def test_good_views_keep_the_title(tmp_path):
    _usual()
    _start(tmp_path)
    _views("vid", "GTA 6", "2026-12-01", 5000)
    res = titles.check_due(datetime(2026, 12, 2, 13, 0), service_factory=lambda c: FakeYT())
    assert res[0]["action"] == "kept"


def test_first_swap_asks_then_swaps_title_and_cover(tmp_path):
    _usual()
    _start(tmp_path)
    _views("vid", "GTA 6", "2026-12-01", 100)
    yt = FakeYT()
    res = titles.check_due(datetime(2026, 12, 2, 13, 0), service_factory=lambda c: yt)
    assert res[0]["action"] == "needs_ok" and "Is this a question?" in res[0]["text"] and yt.updates == []
    again = titles.decide("vid", True, service_factory=lambda c: yt)
    assert again[0]["action"] == "swapped" and titles.approved("GTA 6")
    assert yt.updates[0]["snippet"]["title"] == "Is this a question?" and yt.updates[0]["snippet"]["categoryId"] == "20"
    assert yt.thumbs == ["vid"]


def test_auto_swap_tick_carries_on_alone(tmp_path):
    _usual()
    _start(tmp_path)
    _views("vid", "GTA 6", "2026-12-01", 100)
    titles.set_auto_swap(True)
    yt = FakeYT()
    assert titles.check_due(datetime(2026, 12, 2, 13, 0), service_factory=lambda c: yt)[0]["action"] == "swapped"


def test_refused_cover_still_swaps_the_title(tmp_path):
    _usual()
    _start(tmp_path)
    _views("vid", "GTA 6", "2026-12-01", 100)
    titles.approve("GTA 6")
    yt = FakeYT(refuse_cover=True)
    res = titles.check_due(datetime(2026, 12, 2, 13, 0), service_factory=lambda c: yt)
    assert res[0]["action"] == "swapped" and "did not take the cover" in res[0]["text"] and yt.updates


def test_second_check_at_48_hours_finishes_and_records_the_winner(tmp_path):
    _usual()
    _start(tmp_path)
    titles.approve("GTA 6")
    _views("vid", "GTA 6", "2026-12-01", 100)
    _views("vid", "GTA 6", "2026-12-01", 100, day="2026-12-02")
    yt = FakeYT()
    assert titles.check_due(datetime(2026, 12, 2, 13, 0), service_factory=lambda c: yt)[0]["action"] == "swapped"
    # 48 h: two days of views now 100 + 100 = 200 against a usual 2000 (two days each) is still below, so title 3
    for i in range(5):
        _views(f"old{i}", "GTA 6", f"2026-11-{10 + i:02d}", 1000, day=f"2026-11-{11 + i:02d}")
    res = titles.check_due(datetime(2026, 12, 3, 13, 0), service_factory=lambda c: yt)
    assert res[0]["action"] == "swapped" and yt.updates[-1]["snippet"]["title"] == "Third"
    conn = money.connect()
    row = conn.execute("SELECT status, winner FROM title_tests").fetchone()
    assert row["status"] == "done" and row["winner"] == "Third"
    assert titles.check_due(datetime(2026, 12, 4, 13, 0)) == []         # finished tests are left alone


def test_summary_line(tmp_path):
    assert titles.summary_text() == "No title test has finished yet."
    conn = money.connect()
    for i, w in enumerate(["Why?", "Why again?", "Statement"]):
        conn.execute("INSERT INTO title_tests (video_id, channel, titles, current, status, winner) VALUES (?,?,?,?,?,?)",
                     (f"v{i}", "Sports", json.dumps([w]), 0, "done", w))
    conn.commit()
    conn.close()
    assert titles.summary_text() == "questions beat statements on Sports, 3 tests"


def test_scheduling_starts_a_test_and_export_keeps_options(tmp_path, monkeypatch):
    from clipping.editor import batch
    from clipping.editor import project as P
    pr = P.Project(title="T")
    row = batch.manifest_row(pr, {"folder": str(tmp_path), "path": str(tmp_path / "v.mp4"), "length": 5,
                                  "at": "2026-12-01T10:00:00", "title_options": ["T", "T2"], "cover_options": ["/c.jpg"]}, 1)
    assert row["title_options"] == ["T", "T2"] and row["cover_options"] == ["/c.jpg"]
    plain = batch.manifest_row(pr, {"folder": str(tmp_path), "path": "p", "length": 5}, 1)
    assert "title_options" not in plain
