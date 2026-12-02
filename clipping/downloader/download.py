"""Download one video into your folder, with its cover, subtitles and notes."""

from __future__ import annotations

import glob
import json
import os
import threading
from dataclasses import dataclass

from clipping.downloader import formats, history, paths, sites
from clipping.downloader.probe import base_options, describe_error

VIDEO_EXTS = (".mp4", ".mkv", ".webm", ".mov", ".m4v")
AUDIO_EXTS = (".mp3", ".m4a", ".opus", ".ogg", ".aac", ".wav")


class DownloadError(Exception):
    pass


class Cancelled(Exception):
    pass


@dataclass
class Request:
    url: str
    quality: str = formats.DEFAULT
    root: str = paths.DEFAULT_ROOT
    subtitles: bool = False
    sub_langs: str = "en"
    auto_subs: bool = True
    no_watermark: bool = True
    cookies_browser: str = ""
    speed_limit: str = ""
    info: dict | None = None        # from the preview card, so the name is known before downloading


@dataclass
class Result:
    path: str
    cover: str | None
    subtitles: list[str]
    notes: str
    entry: history.Entry


def notes_path(media_path: str) -> str:
    return os.path.splitext(media_path)[0] + ".clipping.json"


def read_notes(media_path: str) -> dict:
    try:
        with open(notes_path(media_path), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _langs(text: str) -> list[str]:
    return [x.strip() for x in str(text or "").replace(";", ",").split(",") if x.strip()] or ["en"]


def build_options(req: Request, stem: str, progress_hook=None) -> dict:
    c = formats.choice(req.quality)
    opts = base_options(req.cookies_browser, req.speed_limit)
    opts.update({
        "format": formats.selector(c.key, req.no_watermark),
        "outtmpl": {"default": stem + ".%(ext)s", "thumbnail": stem + ".%(ext)s", "subtitle": stem + ".%(ext)s"},
        "noplaylist": True,
        "writethumbnail": True,
        "postprocessors": [{"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"}],
    })
    if c.audio:
        opts["postprocessors"].append({"key": "FFmpegExtractAudio", "preferredcodec": c.audio,
                                       "preferredquality": "192"})
    else:
        opts["merge_output_format"] = "mp4"
    if req.subtitles and not c.audio:
        opts.update({"writesubtitles": True, "writeautomaticsub": bool(req.auto_subs),
                     "subtitleslangs": _langs(req.sub_langs)})
        opts["postprocessors"].append({"key": "FFmpegSubtitlesConvertor", "format": "srt", "when": "before_dl"})
    if progress_hook:
        opts["progress_hooks"] = [progress_hook]
    return opts


def _final_path(info: dict, stem: str, audio: bool) -> str | None:
    for d in info.get("requested_downloads") or []:
        p = d.get("filepath") or d.get("_filename")
        if p and os.path.exists(p):
            return p
    exts = AUDIO_EXTS if audio else VIDEO_EXTS
    for p in sorted(glob.glob(glob.escape(stem) + ".*")):
        if p.lower().endswith(exts):
            return p
    return None


def download(req: Request, progress=None, cancel: threading.Event | None = None, ydl_class=None) -> Result:
    """
    Download ``req.url``. ``progress(dict)`` gets {"done", "total", "speed", "eta", "stage"}.
    Setting ``cancel`` stops it (the .part file stays, so it can carry on later).
    """
    if ydl_class is None:
        from yt_dlp import YoutubeDL as ydl_class
    site = sites.site_for_url(req.url)
    info = req.info
    if info is None:
        from clipping.downloader.probe import probe
        info = probe(req.url, req.cookies_browser, ydl_class=ydl_class).info
    site = sites.site_for_extractor(info.get("extractor_key"), req.url)
    stem = paths.target_stem(req.root, site.label, info)
    os.makedirs(os.path.dirname(stem), exist_ok=True)

    def hook(d):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        if progress:
            progress({
                "stage": d.get("status"),
                "done": d.get("downloaded_bytes") or 0,
                "total": d.get("total_bytes") or d.get("total_bytes_estimate") or 0,
                "speed": d.get("speed") or 0,
                "eta": d.get("eta"),
            })

    c = formats.choice(req.quality)
    opts = build_options(req, stem, hook)
    try:
        with ydl_class(opts) as ydl:
            got = ydl.extract_info(req.url, download=True)
    except Cancelled:
        raise
    except Exception as e:
        if isinstance(getattr(e, "exc_info", (None, None))[1], Cancelled) or "Cancelled" in type(e).__name__:
            raise Cancelled() from e
        if cancel is not None and cancel.is_set():
            raise Cancelled() from e
        raise DownloadError(describe_error(e, site)) from e

    got = got or {}
    path = _final_path(got, stem, bool(c.audio))
    if not path:
        raise DownloadError("The download finished but the file was not found. Try again, or pick another quality.")
    cover = stem + ".jpg" if os.path.exists(stem + ".jpg") else None
    subs = sorted(glob.glob(glob.escape(stem) + ".*.srt"))
    size = os.path.getsize(path)
    note = {
        "url": req.url,
        "site": site.key,
        "id": info.get("id"),
        "title": info.get("title") or "",
        "creators": sorted({str(info.get(k)).strip() for k in ("channel", "uploader", "creator") if info.get(k)}),
        "upload_date": paths.date_of(info),
        "duration": info.get("duration"),
        "view_count": info.get("view_count"),
        "quality": c.key,
        "height": got.get("height"),
        "downloaded_at": history._now(),
    }
    notes = notes_path(path)
    with open(notes, "w", encoding="utf-8") as f:
        json.dump(note, f, ensure_ascii=False, indent=2)
    entry = history.record(site.key, str(info.get("id") or req.url), url=req.url, title=note["title"],
                           creator=paths.creator_of(info), path=path, quality=c.key, size=size)
    try:                                       # upgrade phase 11: the subtitles are searchable
        from clipping.transcripts import index
        for sub in subs:
            index.quietly(index.add_srt, sub, path)
    except Exception:  # noqa: BLE001
        pass
    return Result(path=path, cover=cover, subtitles=subs, notes=notes, entry=entry)
