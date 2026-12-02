"""Upgrade phase 9b: series tracker, part numbers and pinned comments."""

from __future__ import annotations

import json
import os

import pytest

from clipping.editor import project as P
from clipping.editor import publish
from clipping.plan import calendar as CAL
from clipping.plan import series as SR
from clipping.plan import slots as SL
from test_editor_phase2_fixes import app  # noqa: F401  (window fixture)


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPPING_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(CAL, "REPO_DIR", str(tmp_path / "repo"))


def _project(title="Heist", channel="GTA 6"):
    return P.Project(title=title, channel=channel)


# ------------------------------------------------------------------ numbering
def test_part_number_is_last_plus_one_per_channel(tmp_path):
    a, b, c = _project(), _project(), _project(channel="Sports")
    assert SR.set_series(a, str(tmp_path / "a"), "Bank job")["part"] == 1
    assert SR.set_series(b, str(tmp_path / "b"), "Bank job")["part"] == 2
    assert SR.set_series(c, str(tmp_path / "c"), "Bank job")["part"] == 1     # another channel
    assert SR.next_part("Bank job", "GTA 6") == 3
    assert SR.next_part("Bank job", "GTA 6", str(tmp_path / "b")) == 2        # an edit doesn't count itself
    assert SR.names("GTA 6") == ["Bank job"]


def test_part_feeds_title_bar_title_and_ending():
    pr = _project("Heist goes wrong")
    SR.set_series(pr, None, "Bank job", 3)
    assert pr.frame["part"] == 3
    from clipping.editor import layouts
    pr.frame["title"] = "part"
    assert layouts.title_text(pr) == "Part 3"
    SR.write_teaser(pr, asker=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no claude")))
    assert pr.series["teaser"] == "Part 4 tomorrow."                         # plain fallback
    item = publish.upload_item(pr)
    assert item["youtube_title_final"] == "Heist goes wrong (Part 3)"
    assert item["youtube_description_final"].endswith("Part 4 tomorrow.")
    assert item["series"] == "Bank job" and item["series_part"] == 3


def test_title_part_is_not_added_twice_and_always_fits():
    assert SR.with_part("Heist (Part 3)", 3) == "Heist (Part 3)"
    long = SR.with_part("x" * 150, 12, 100)
    assert len(long) == 100 and long.endswith("(Part 12)")


def test_not_in_a_series_changes_nothing():
    pr = _project("Plain")
    item = publish.upload_item(pr)
    assert item["youtube_title_final"] == "Plain" and "series" not in item


def test_teaser_and_pinned_use_claude_and_fall_back():
    pr = _project()
    SR.set_series(pr, None, "Bank job", 1)
    seen = []

    def asker(cfg, prompt, schema=None, images=(), label=""):
        seen.append(prompt)
        return {"teaser": "Part 2 drops tomorrow. It gets worse."} if "teaser" in schema["properties"] else \
               {"comment": "Would you have left your partner?"}
    assert SR.write_teaser(pr, asker=asker) == "Part 2 drops tomorrow. It gets worse."
    assert SR.write_pinned(pr, asker=asker) == "Would you have left your partner?"
    assert pr.series["pinned"] and "part 2" in seen[0].lower()
    broke = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down"))        # noqa: E731
    assert "Part 2" in SR.write_pinned(pr, asker=broke)
    lone = _project()
    assert SR.write_pinned(lone, asker=broke) and SR.pinned_for(lone)
    with pytest.raises(ValueError):
        SR.write_teaser(lone, asker=asker)


def test_old_edit_without_a_series_opens(tmp_path):
    pr = _project()
    d = pr.to_dict()
    d.pop("series")
    assert P.Project.from_dict(d).series == {}


# ------------------------------------------------------------------ the plan keeps order
def _row(tmp_path, name, part=None, exported="2026-11-29T10:00:00", series="Bank job"):
    v = tmp_path / f"{name}.mp4"
    v.write_bytes(b"x")
    row = {"status": "success", "video_path": str(v), "youtube_title_final": name, "channel": "GTA 6",
           "exported_at": exported, "edit_folder": str(tmp_path / f"e-{name}"), "edit_id": name}
    if part:
        row.update(series=series, series_part=part)
    return row


def test_fill_keeps_parts_in_order_on_following_days(tmp_path):
    rows = [_row(tmp_path, "p3", 3, "2026-11-28"), _row(tmp_path, "p1", 1, "2026-11-30"),
            _row(tmp_path, "p2", 2, "2026-11-29")]
    assert CAL.fill_day("2026-12-03", rows) == 1                        # only part 1 may go first
    assert os.path.basename(SL.get_day("2026-12-03")["GTA 6"][0]["video_path"]) == "p1.mp4"
    CAL.fill_day("2026-12-03", rows)
    assert not SL.get_day("2026-12-03")["GTA 6"][1]["video_path"]       # part 2 waits for tomorrow
    CAL.fill_day("2026-12-04", rows)
    assert os.path.basename(SL.get_day("2026-12-04")["GTA 6"][0]["video_path"]) == "p2.mp4"
    CAL.fill_day("2026-12-05", rows)
    assert os.path.basename(SL.get_day("2026-12-05")["GTA 6"][0]["video_path"]) == "p3.mp4"


def test_warning_when_a_part_would_post_first(tmp_path):
    rows = [_row(tmp_path, "p1", 1), _row(tmp_path, "p2", 2), _row(tmp_path, "solo")]
    SL.put_video("2026-12-03", "GTA 6", 0, rows[1]["video_path"])
    assert "isn't posted or planned" in CAL.series_warnings(rows)[0]
    SL.put_video("2026-12-04", "GTA 6", 0, rows[0]["video_path"])
    assert "before part 1" in CAL.series_warnings(rows)[0]
    SL.put_video("2026-12-02", "GTA 6", 1, rows[0]["video_path"])
    assert CAL.series_warnings(rows) == []
    text = CAL.describe_actions([], ["x"])
    assert "Nothing to schedule" in text


def test_series_found_from_the_kept_edit_for_old_rows(tmp_path):
    pr = _project()
    folder = str(tmp_path / "e-old")
    SR.set_series(pr, folder, "Bank job", 2)
    row = _row(tmp_path, "old")
    row["edit_folder"] = folder
    assert SR.series_of(row) == ("Bank job", 2)


def test_pinned_draft_and_studio_link(tmp_path):
    pr = _project()
    folder = str(tmp_path / "edit")
    SR.set_series(pr, folder, "Bank job", 1)
    pr.series["pinned"] = "Which brother was right?"
    P.save(pr, folder)
    row = _row(tmp_path, "v", 1)
    row["edit_folder"] = folder
    assert CAL.pinned_draft(row) == "Which brother was right?"
    assert CAL.studio_link_for(row) == ""
    SL.record_post(row["video_path"], "GTA 6", "2030-01-01", 0, "youtube", "x", "abc123", "private+publishAt")
    assert CAL.studio_link_for(row) == "https://studio.youtube.com/video/abc123/comments"
    SL.record_post(row["video_path"], "GTA 6", "2030-01-01", 0, "youtube", "x", "testid", "test")
    assert CAL.studio_link_for(row).endswith("abc123/comments")           # a test upload isn't the real one


# ------------------------------------------------------------------ the editor window
def test_upload_tab_series_section(app):
    pr = app.project
    app.series_name.set("Bank job")
    app._series_name_picked()
    assert app.series_part.get() == "1"
    app.series_use()
    assert pr.series["part"] == 1 and pr.frame["part"] == 1
    assert "(Part 1)" in app.series_note.get()
    app.series_teaser.set("Part 2 tomorrow.")
    app.series_teaser_changed()
    assert pr.series["teaser"] == "Part 2 tomorrow."
    app.pinned_text.insert("1.0", "Who was right?")
    app.pinned_changed()
    assert pr.series["pinned"] == "Who was right?"
    app.copy_pinned()
    assert app.root.clipboard_get() == "Who was right?"
    app.history.undo() if hasattr(app.history, "undo") else None
    app.series_leave()
    assert not pr.series and app.series_note.get() == "Not in a series."


def test_comment_window(tmp_path):
    import tkinter as tk
    from datetime import datetime
    from clipping.plan import gui as PG
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        row = _row(tmp_path, "c", 1)
        w = PG.PlanWindow(root, ready=str(tmp_path), rows_fn=lambda: [row], now_fn=lambda: datetime(2030, 1, 5), threaded=False)
        SL.put_video("2030-01-05", "GTA 6", 0, row["video_path"])
        w.refresh()
        d = CAL.describe_slot(SL.get_slot("2030-01-05", "GTA 6", 0), [row])
        win = w.comment(d)
        assert "Tell me below" in w.comment_box.get("1.0", "end") and w.comment_link == ""
        win.destroy()
    finally:
        root.destroy()
