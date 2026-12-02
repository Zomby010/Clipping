"""
generate_youtube_token.py — sign in to Google and save the YouTube token.

Run it only the first time, or when a token is broken or you want to sign in again.

    python youtube_uploader/generate_youtube_token.py                      # the single token, as before
    python youtube_uploader/generate_youtube_token.py --channel "GTA 6"    # one token for that channel
    python youtube_uploader/generate_youtube_token.py --channel "GTA 6" --titles

With --channel, the token is saved as .credentials/youtube_token_<channel>.json and it can
also read your analytics and earnings (read-only). Add --titles only if the Short's title and
cover may be swapped by the app (it adds the youtube.force-ssl permission).

In the browser: pick the Google account that owns THAT channel (and the channel itself, if the
account has several), then press Continue / Allow. The token is never printed. Never commit it.
"""

from __future__ import annotations

import argparse
import os

UPLOAD_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]
ANALYTICS_SCOPES = [
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    "https://www.googleapis.com/auth/yt-analytics-monetary.readonly",
]
TITLE_SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
YOUTUBE_SCOPES = UPLOAD_SCOPES          # the old name, for anything that imports it

CLIENT_SECRET_FILE = ".credentials/client_secret.json"
TOKEN_FILE = ".credentials/youtube_token.json"


def slug(channel: str) -> str:
    return "_".join(channel.strip().lower().split())


def token_path(channel: str | None = None) -> str:
    return f".credentials/youtube_token_{slug(channel)}.json" if channel else TOKEN_FILE


def scopes_for(channel: str | None = None, titles: bool = False) -> list[str]:
    scopes = list(UPLOAD_SCOPES)
    if channel:
        scopes += ANALYTICS_SCOPES
    if titles:
        scopes.append(TITLE_SCOPE)
    return scopes


def main(argv=None):
    p = argparse.ArgumentParser(description="Sign in to Google and save a YouTube token.")
    p.add_argument("--channel", default="", help='one token for this channel, e.g. "GTA 6"')
    p.add_argument("--titles", action="store_true", help="also allow swapping a Short's title and cover")
    a = p.parse_args(argv)

    if not os.path.exists(CLIENT_SECRET_FILE):
        raise FileNotFoundError(
            f"{CLIENT_SECRET_FILE} was not found. Download the OAuth client ID JSON from Google Cloud "
            "(APIs & Services > Credentials > OAuth client ID > Desktop app), rename it "
            "client_secret.json and put it in the .credentials/ folder."
        )
    from google_auth_oauthlib.flow import InstalledAppFlow

    os.makedirs(".credentials", exist_ok=True)
    flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRET_FILE,
                                                     scopes=scopes_for(a.channel or None, a.titles))
    # port=0: any free port. offline + consent: so a refresh token comes back and the token keeps working.
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    target = token_path(a.channel or None)
    with open(target, "w", encoding="utf-8") as f:
        f.write(creds.to_json())
    os.chmod(target, 0o600)
    print(f"Token saved: {target}")


if __name__ == "__main__":
    main()
