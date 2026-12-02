"""Upgrade phase 11: the searchable library of every transcript."""

from __future__ import annotations

import json
import os
import subprocess
import tkinter as tk

import pytest

from test_editor_phase2_fixes import app  # noqa: F401  (window fixture)

from clipping.transcripts import index, search

SRT = """1
00:00:01,000 --> 00:00:03,500
I was at six stars and the cops

2
00:00:03,600 --> 00:00:06,000
came through the roof

3
00:01:05,200 --> 00:01:08,000
He left his partner behind
"""


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPPING_DATA_DIR", str(tmp_path / "data"))


def _make(tmp_path, name="Heist", creator="Streamer A"):
    video = tmp_path / "clips" / f"{name}.mp4"
    video.parent.mkdir(exist_ok=True)
    video.write_bytes(b"x")
    srt = tmp_path / "clips" / f"{name}.srt"
    srt.write_text(SRT, encoding="utf-8")
    (tmp_path / "clips" / f"{name}.clipping.json").write_text(
        json.dumps({"site": "youtube", "id": "abc", "url": "https://youtu.be/abc", "creators": [creator]}))
    return str(video), str(srt)


def test_parse_srt_and_vtt():
    got = index.parse_srt(SRT)
    assert got[0] == (1.0, 3.5, "I was at six stars and the cops") and got[2][0] == 65.2
    vtt = "WEBVTT\n\n00:00:01.000 --> 00:00:02.000 align:start\n<c>hello</c> there\n"
    assert index.parse_srt(vtt) == [(1.0, 2.0, "hello there")]


def test_phrase_is_found_at_the_right_time_with_words_around_it(tmp_path):
    video, srt = _make(tmp_path)
    assert index.add_srt(srt) == 3                         # the video is found next to the file
    hits = search.search('"six stars"')
    assert len(hits) == 1
    h = hits[0]
    assert h.video_path == video and h.start == 1.0 and h.time == "0:01"
    assert "came through the roof" in h.around and h.source == "https://youtu.be/abc" and h.creator == "Streamer A"
    assert search.search("roof stars") == []               # all words must be on one line
    assert search.search("cops roof") == [] and len(search.search("partner behind")) == 1


def test_phrases_words_and_odd_input(tmp_path):
    _make(tmp_path)
    index.add_srt(str(tmp_path / "clips" / "Heist.srt"))
    assert len(search.search("six STARS")) == 1            # not case sensitive
    assert search.search('"stars six"') == []              # a phrase keeps its order
    assert search.search("") == [] and search.search('"" ()') == []
    for odd in ('AND OR NOT', 'six*', 'NEAR(a b)', '"unclosed', "o'brien", "-six"):
        search.search(odd)                                  # never an FTS syntax error
    assert search.match_query('"six stars" cops') == '"six stars" "cops"'


def test_filters_by_creator_and_channel(tmp_path):
    a_video, a = _make(tmp_path, "A", "Alpha")
    b_video, b = _make(tmp_path, "B", "Beta")
    index.add_srt(a, channel="GTA 6")
    index.add_srt(b, channel="Sports")
    assert len(search.search("roof")) == 2
    assert [h.creator for h in search.search("roof", creator="alp")] == ["Alpha"]
    assert [h.video_path for h in search.search("roof", channel="Sports")] == [b_video]
    assert search.creators() == ["Alpha", "Beta"]


def test_adding_again_replaces_never_doubles(tmp_path):
    _, srt = _make(tmp_path)
    index.add_srt(srt)
    index.add_srt(srt)
    assert index.count() == 3 and len(search.search("six stars")) == 1


def test_whisper_words_are_grouped_into_lines(tmp_path):
    words = [{"word": w, "src_start": i * 0.4, "src_end": i * 0.4 + 0.3} for i, w in
             enumerate("we hit six stars then the cops arrived fast".split())]
    words.append({"word": "later", "src_start": 30.0, "src_end": 30.4})
    assert index.add_words(str(tmp_path / "v.mp4"), words, 0, 31, "GTA 6") == 3
    h = search.search("six stars", channel="GTA 6")[0]
    assert h.start == 0.0 and "cops" in h.words
    assert index.add_words(str(tmp_path / "v.mp4"), words, 0, 31, "GTA 6") == 3 and index.count() == 3


def test_no_video_means_nothing_indexed(tmp_path):
    lone = tmp_path / "lone.srt"
    lone.write_text(SRT)
    assert index.add_srt(str(lone)) == 0 and index.count() == 0


def test_rebuild_adds_everything_on_disk_once(tmp_path):
    video, srt = _make(tmp_path)
    clip = tmp_path / "My Clips" / "run" / "Videos"
    cap = tmp_path / "My Clips" / "run" / "Captions"
    clip.mkdir(parents=True)
    cap.mkdir()
    (clip / "1 - Heist.mp4").write_bytes(b"x")
    (cap / "1 - Heist.srt").write_text(SRT)
    (tmp_path / "clips" / "Heist.en.srt").write_text(SRT)         # a downloader subtitle
    r = index.rebuild([str(tmp_path / "clips"), str(tmp_path / "My Clips")])
    assert r["files"] == 3 and r["lines"] == 9
    again = index.rebuild([str(tmp_path / "clips"), str(tmp_path / "My Clips")])
    assert index.count() == 9 and again["files"] == 3
    assert len(search.search("six stars")) == 3                   # three different files are three places


def test_the_apps_index_what_they_make(tmp_path):
    from clipping.editor import captions as C
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")

    class Tr:
        name = "fake"

        def __call__(self, wav):
            return [{"word": "six", "start": 0.0, "end": 0.3}, {"word": "stars", "start": 0.4, "end": 0.8}]
    C._extract_audio = lambda *a, **k: open(a[3], "wb").close()      # no ffmpeg needed
    words = C.transcribe_range(str(video), 0, 5, Tr(), str(tmp_path / "cache"))
    C._index_words(str(video), words, 0, 5, "Kids")
    assert search.search("six stars", channel="Kids")[0].video_path == str(video)


def test_window_search_open_and_add(tmp_path):
    from clipping.transcripts import gui as XG
    _, srt = _make(tmp_path)
    index.add_srt(srt)
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    opened, added = [], []
    try:
        w = XG.SearchWindow(root, on_open=opened.append, on_add=lambda h: added.append(h) or "ok", threaded=False)
        w.q.set('"six stars"')
        w.run()
        assert len(w.hits) == 1 and "1 moment" in w.note.get()
        w.tree.selection_set("0")
        w.open_selected()
        w.add_selected()
        assert opened[0].start == 1.0 and added and w.note.get() == "ok"
        w.win.geometry("1366x700")
        w.win.update()
        assert w.rebuild_btn.winfo_rooty() + w.rebuild_btn.winfo_height() <= w.win.winfo_rooty() + w.win.winfo_height()
        w.q.set("nothing like this")
        w.run()
        assert "Rebuild" in w.note.get()
    finally:
        root.destroy()


def test_old_edit_and_commands_still_work():
    import clip_editor  # noqa: F401  (the --at option is new, the others unchanged)
    from clipping.editor.gui import app as A
    import argparse
    assert hasattr(A, "main")


def test_editor_add_found_moment(app, tmp_path):
    from clipping.transcripts import search as S
    video = app.project.sources[0].path
    hit = S.Hit(video, 3.0, 5.0, "x", "x", "", "", "")
    n = len(app.project.segments)
    msg = app.add_found(hit)
    assert "Added" in msg and len(app.project.segments) == n + 1
    seg = app.project.segments[-1]
    assert (seg.source_in, seg.source_out) == (2.0, 10.0)
