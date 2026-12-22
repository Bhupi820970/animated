"""YouTube Data API v3 uploader driven strictly by environment variables / GitHub Secrets.

Required env vars for upload:
  YT_CLIENT_ID
  YT_CLIENT_SECRET
  YT_REFRESH_TOKEN
Optional env vars:
  YT_PRIVACY_STATUS (default: "public" — note unaudited API projects may force "private")
  YT_CATEGORY_ID    (default: "27" Education, or "28" Science & Technology)
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

ROOT = Path(__file__).resolve().parent.parent
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def upload_video(metadata_path: Path | None = None) -> str | None:
    client_id = os.environ.get("YT_CLIENT_ID", "").strip()
    client_secret = os.environ.get("YT_CLIENT_SECRET", "").strip()
    refresh_token = os.environ.get("YT_REFRESH_TOKEN", "").strip()

    if not (client_id and client_secret and refresh_token):
        print(
            "[youtube] Skipping upload: YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN not set."
        )
        return None

    meta_file = metadata_path or (ROOT / "output" / "metadata.json")
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    video_path = Path(meta["video_path"])
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=SCOPES,
    )
    creds.refresh(Request())

    youtube = build("youtube", "v3", credentials=creds)

    privacy = os.environ.get("YT_PRIVACY_STATUS", "public").strip().lower()
    if privacy not in {"public", "unlisted", "private"}:
        privacy = "private"

    category_id = os.environ.get("YT_CATEGORY_ID", "28").strip()

    body = {
        "snippet": {
            "title": meta["title"][:100],
            "description": meta["description"][:4900],
            "tags": meta.get("tags", [])[:15],
            "categoryId": category_id,
            "defaultLanguage": "en",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(str(video_path), chunksize=1024 * 1024 * 4, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    print(f"[youtube] Uploading {video_path.name} ({privacy})...")
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"[youtube] Progress: {int(status.progress() * 100)}%")

    video_id = response.get("id")
    print(f"[youtube] Uploaded successfully! https://youtube.com/shorts/{video_id}")
    return video_id


if __name__ == "__main__":
    arg = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    upload_video(arg)
