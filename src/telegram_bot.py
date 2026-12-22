"""Telegram Bot backup, queue registry, and failure alert helper.

Env vars:
  TELEGRAM_BOT_TOKEN        Bot token from @BotFather
  TELEGRAM_CHAT_ID          Supergroup / channel chat ID (e.g. -1001234567890)
  TELEGRAM_READY_TOPIC_ID   Optional forum topic ID for final rendered edits
  TELEGRAM_FAILED_TOPIC_ID  Optional forum topic ID for error / failure alerts
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parent.parent
QUEUE_PATH = ROOT / "history" / "telegram_queue.json"
API_BASE = "https://api.telegram.org"


def _token_and_chat() -> tuple[str, str]:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    return token, chat_id


def _topic_id(env_name: str) -> int | None:
    raw = os.environ.get(env_name, "").strip()
    if raw.isdigit():
        return int(raw)
    return None


def load_queue() -> dict[str, Any]:
    if not QUEUE_PATH.exists():
        return {"items": []}
    return json.loads(QUEUE_PATH.read_text(encoding="utf-8"))


def save_queue(data: dict[str, Any]) -> None:
    QUEUE_PATH.parent.mkdir(parents=True, exist_ok=True)
    QUEUE_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def enqueue_telegram_video(
    story_id: str,
    title: str,
    description: str,
    tags: list[str],
    category: str,
    file_id: str,
    message_id: int,
    duration_seconds: float,
) -> None:
    data = load_queue()
    items = data.setdefault("items", [])
    if any(i.get("story_id") == story_id for i in items):
        print(f"[telegram] Story '{story_id}' already exists in queue — skipping duplicate entry.")
        return
    items.append(
        {
            "story_id": story_id,
            "title": title,
            "description": description,
            "tags": tags,
            "category": category,
            "telegram_file_id": file_id,
            "telegram_message_id": message_id,
            "duration_seconds": duration_seconds,
            "status": "pending",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "youtube_id": None,
            "uploaded_at": None,
        }
    )
    save_queue(data)


def get_next_pending_item() -> dict[str, Any] | None:
    data = load_queue()
    for item in data.get("items", []):
        if item.get("status") == "pending" and item.get("telegram_file_id"):
            return item
    return None


def mark_queue_item_uploaded(story_id: str, youtube_id: str) -> None:
    data = load_queue()
    for item in data.get("items", []):
        if item.get("story_id") == story_id:
            item["status"] = "uploaded"
            item["youtube_id"] = youtube_id
            item["uploaded_at"] = datetime.now(timezone.utc).isoformat()
            break
    save_queue(data)


def send_ready_video(video_path: Path, metadata: dict[str, Any]) -> dict[str, Any] | None:
    token, chat_id = _token_and_chat()
    if not (token and chat_id):
        print("[telegram] TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set — skipping Telegram upload.")
        return None

    size_mb = video_path.stat().st_size / (1024 * 1024)
    if size_mb > 49.0:
        raise RuntimeError(f"Video {video_path.name} is {size_mb:.1f} MB (over Telegram 50 MB Bot API limit).")

    caption = (
        f"READY SHORT: {metadata['title']}\n"
        f"Category: {metadata.get('category', 'General')}\n"
        f"Duration: {metadata.get('duration_seconds', 0):.1f}s\n"
        f"ID: {metadata['id']}"
    )[:1000]

    form: dict[str, Any] = {
        "chat_id": chat_id,
        "caption": caption,
        "supports_streaming": "true",
    }
    thread_id = _topic_id("TELEGRAM_READY_TOPIC_ID")
    if thread_id is not None:
        form["message_thread_id"] = thread_id

    url = f"{API_BASE}/bot{token}/sendVideo"
    with video_path.open("rb") as vf:
        resp = requests.post(
            url,
            data=form,
            files={"video": (video_path.name, vf, "video/mp4")},
            timeout=180,
        )
    resp.raise_for_status()
    payload = resp.json()
    if not payload.get("ok"):
        raise RuntimeError(f"Telegram sendVideo failed: {payload}")

    msg = payload["result"]
    video_obj = msg.get("video") or msg.get("document") or {}
    file_id = video_obj.get("file_id", "")
    message_id = int(msg.get("message_id", 0))

    enqueue_telegram_video(
        story_id=metadata["id"],
        title=metadata["title"],
        description=metadata["description"],
        tags=metadata.get("tags", []),
        category=metadata.get("category", "General"),
        file_id=file_id,
        message_id=message_id,
        duration_seconds=float(metadata.get("duration_seconds", 0)),
    )
    print(f"[telegram] Uploaded backup video to Telegram (msg_id={message_id}).")
    return {"message_id": message_id, "file_id": file_id}


def send_failure_alert(step_name: str, error_text: str, run_url: str = "") -> None:
    token, chat_id = _token_and_chat()
    if not (token and chat_id):
        print(f"[telegram] Alert skipped (secrets missing): {step_name} -> {error_text}")
        return

    body = (
        f"FAILED: animated\n"
        f"Step: {step_name}\n"
        f"Error: {str(error_text)[:1200]}"
    )
    if run_url:
        body += f"\nRun: {run_url}"

    payload: dict[str, Any] = {"chat_id": chat_id, "text": body}
    thread_id = _topic_id("TELEGRAM_FAILED_TOPIC_ID")
    if thread_id is not None:
        payload["message_thread_id"] = thread_id

    try:
        requests.post(f"{API_BASE}/bot{token}/sendMessage", json=payload, timeout=30)
    except Exception as exc:
        print(f"[telegram] Failed to send alert message: {exc}")


def send_status_message(text: str, topic_env: str = "TELEGRAM_READY_TOPIC_ID") -> None:
    token, chat_id = _token_and_chat()
    if not (token and chat_id):
        return
    payload: dict[str, Any] = {"chat_id": chat_id, "text": text[:3900]}
    thread_id = _topic_id(topic_env)
    if thread_id is not None:
        payload["message_thread_id"] = thread_id
    try:
        requests.post(f"{API_BASE}/bot{token}/sendMessage", json=payload, timeout=30)
    except Exception:
        pass


def download_telegram_file(file_id: str, out_path: Path) -> Path:
    token, _ = _token_and_chat()
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is required to download queued videos.")

    info_resp = requests.get(
        f"{API_BASE}/bot{token}/getFile",
        params={"file_id": file_id},
        timeout=30,
    )
    info_resp.raise_for_status()
    info = info_resp.json()
    if not info.get("ok"):
        raise RuntimeError(f"Telegram getFile failed: {info}")

    file_path = info["result"]["file_path"]
    dl_url = f"{API_BASE}/file/bot{token}/{file_path}"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(dl_url, stream=True, timeout=180) as r:
        r.raise_for_status()
        with out_path.open("wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 256):
                if chunk:
                    f.write(chunk)
    return out_path
