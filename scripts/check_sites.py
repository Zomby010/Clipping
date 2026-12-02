#!/usr/bin/env python3
"""Check which sites the Downloader can read on this computer.

Put one public video link per line in a text file (a YouTube video, a TikTok,
an Instagram Reel, ...), then run:

    python scripts/check_sites.py my_links.txt            # read each page only
    python scripts/check_sites.py my_links.txt --download # also download each at 480p
    python scripts/check_sites.py my_links.txt --browser firefox   # with your sign-in

It prints a table: site, whether it worked, title, size at 720p, and the
reason when it failed. Downloads go to a temporary folder and are deleted.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from clipping.downloader import download as DL  # noqa: E402
from clipping.downloader import formats as F  # noqa: E402
from clipping.downloader import probe as PR  # noqa: E402
from clipping.downloader import sites  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("links_file", help="a text file with one link per line (# starts a comment)")
    ap.add_argument("--download", action="store_true", help="also download each video at 480p")
    ap.add_argument("--browser", default="", help="read sign-in cookies from this browser (e.g. firefox)")
    args = ap.parse_args(argv)

    with open(args.links_file, encoding="utf-8") as f:
        links = [ln.strip() for ln in f if ln.strip() and not ln.strip().startswith("#")]
    tmp = tempfile.mkdtemp(prefix="clipping-site-check-")
    os.environ.setdefault("CLIPPING_DATA_DIR", tmp)   # keep test downloads out of your history
    rows = []
    try:
        for url in links:
            site = sites.site_for_url(url)
            t0 = time.time()
            try:
                p = PR.probe(url, args.browser)
                size = F.human_size((p.sizes.get("720") or {}).get("bytes")) if not p.is_list else f"{len(p.entries)} videos"
                status, detail = "OK", p.title[:50]
                if args.download and not p.is_list:
                    res = DL.download(DL.Request(url=url, quality="480", root=tmp, cookies_browser=args.browser,
                                                 info=p.info))
                    detail += f"  (downloaded {F.human_size(os.path.getsize(res.path))})"
            except (PR.ProbeError, DL.DownloadError) as e:
                status, detail, size = "FAILED", str(e), ""
            rows.append((site.label, status, f"{time.time() - t0:.0f} s", size, detail))
            print(f"{site.label:14} {status:7} {rows[-1][2]:>5}  {size:>10}  {detail}", flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok = sum(1 for r in rows if r[1] == "OK")
    print(f"\n{ok} of {len(rows)} links worked.")
    return 0 if ok == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
