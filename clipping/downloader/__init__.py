"""
clipping.downloader — download videos you keep.

Unlike Clipping Studio's working download (``outputs/video_asli.mp4``), files
downloaded here are saved in your own folder (default
``~/Videos/Clipping Downloads/<site>/<creator>/``) and remembered in a history,
so the same video is never downloaded twice.

  sites.py     which site a link is from, and whether it needs you signed in
  probe.py     the preview card: title, length, sizes for each quality
  formats.py   quality choices and the yt-dlp format for each
  paths.py     where a file is saved
  history.py   what was downloaded before (SQLite)
  download.py  the download itself
  settings.py  your Downloader choices (folder, quality, data price)
"""
