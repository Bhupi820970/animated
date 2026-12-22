"""Google Drive queue reader using a free Service Account (no Gemini API key needed).

Required env vars:
  GDRIVE_FOLDER_ID            ID of the Google Drive folder containing scheduled story .json files
  GDRIVE_SERVICE_ACCOUNT_JSON Raw JSON string of the Service Account credentials
"""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
from typing import Any

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

ROOT = Path(__file__).resolve().parent.parent
PROCESSED_PATH = ROOT / "history" / "processed_drive.json"
SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]


def load_processed_ids() -> set[str]:
    if not PROCESSED_PATH.exists():
        return set()
    data = json.loads(PROCESSED_PATH.read_text(encoding="utf-8"))
    return set(data.get("processed_file_ids", []))


def mark_file_processed(file_id: str, file_name: str, story_id: str) -> None:
    PROCESSED_PATH.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, Any] = {"processed_file_ids": [], "records": []}
    if PROCESSED_PATH.exists():
        data = json.loads(PROCESSED_PATH.read_text(encoding="utf-8"))
    ids = data.setdefault("processed_file_ids", [])
    if file_id not in ids:
        ids.append(file_id)
    records = data.setdefault("records", [])
    records.append({"file_id": file_id, "file_name": file_name, "story_id": story_id})
    PROCESSED_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _build_drive_service():
    sa_raw = os.environ.get("GDRIVE_SERVICE_ACCOUNT_JSON", "").strip()
    if not sa_raw:
        return None
    sa_info = json.loads(sa_raw)
    creds = service_account.Credentials.from_service_account_info(sa_info, scopes=SCOPES)
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def list_pending_story_files(max_files: int = 3) -> list[dict[str, str]]:
    """Return up to max_files unprocessed JSON story files from the configured Drive folder."""
    folder_id = os.environ.get("GDRIVE_FOLDER_ID", "").strip()
    if not folder_id:
        print("[drive] GDRIVE_FOLDER_ID not set — skipping Drive check.")
        return []

    service = _build_drive_service()
    if service is None:
        print("[drive] GDRIVE_SERVICE_ACCOUNT_JSON not set — skipping Drive check.")
        return []

    processed = load_processed_ids()
    query = (
        f"'{folder_id}' in parents and trashed = false "
        "and (mimeType = 'application/json' or name contains '.json')"
    )
    resp = (
        service.files()
        .list(
            q=query,
            fields="files(id, name, mimeType, createdTime)",
            orderBy="createdTime asc",
            pageSize=50,
        )
        .execute()
    )
    files = resp.get("files", [])
    pending: list[dict[str, str]] = []
    for f in files:
        if f["id"] not in processed and f["name"].lower().endswith(".json"):
            pending.append({"id": f["id"], "name": f["name"]})
            if len(pending) >= max_files:
                break
    print(f"[drive] Found {len(files)} JSON file(s) in folder, {len(pending)} new pending file(s).")
    return pending


def download_story_file(file_id: str, out_path: Path) -> Path:
    service = _build_drive_service()
    if service is None:
        raise RuntimeError("GDRIVE_SERVICE_ACCOUNT_JSON is required to download Drive files.")
    request = service.files().get_media(fileId=file_id)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("wb") as fh:
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()
    return out_path
