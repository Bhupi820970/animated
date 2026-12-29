"""Daily publisher job: pull next pending Short from Telegram queue and upload to YouTube.

Never uploads the same video twice (status tracked in history/telegram_queue.json).
On any error, sends an alert to the Telegram Failed topic.
"""

from __future__ import annotations

import argparse
import json
import os
import traceback
from pathlib import Path

from .telegram_bot import (
    download_telegram_file,
    get_next_pending_item,
    mark_queue_item_uploaded,
    send_failure_alert,
    send_status_message,
)
from .upload_youtube import upload_video

ROOT = Path(__file__).resolve().parent.parent


def _run_url() -> str:
    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    if repo and run_id:
        return f"{server}/{repo}/actions/runs/{run_id}"
    return ""


def main() -> None:
    parser = argparse.ArgumentParser(description="Telegram Queue -> YouTube publisher job.")
    parser.add_argument("--dry-run", action="store_true", help="Check queue without uploading.")
    args = parser.parse_args()

    try:
        item = get_next_pending_item()
        if not item:
            print("[yt-job] No pending videos in Telegram queue — skipping cleanly.")
            return

        print(f"[yt-job] Next pending Short: {item['title']} ({item['story_id']})")
        if args.dry_run:
            print("[yt-job] Dry run enabled — exiting before download/upload.")
            return

        yt_dir = ROOT / "output" / "yt_publish"
        video_path = yt_dir / f"{item['story_id']}.mp4"
        download_telegram_file(item["telegram_file_id"], video_path)

        meta_path = yt_dir / "metadata.json"
        meta = {
            "id": item["story_id"],
            "title": item["title"],
            "description": item["description"],
            "tags": item.get("tags", []),
            "category": item.get("category", "Science & Technology"),
            "duration_seconds": item.get("duration_seconds", 0),
            "video_path": str(video_path.resolve()),
        }
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

        video_id = upload_video(meta_path)
        if not video_id:
            print("[yt-job] YouTube credentials not configured — leaving item pending in queue.")
            return

        mark_queue_item_uploaded(item["story_id"], video_id)
        send_status_message(
            f"UPLOADED TO YOUTUBE\nTitle: {item['title']}\nLink: https://youtube.com/shorts/{video_id}",
            topic_env="TELEGRAM_READY_TOPIC_ID",
        )
        print(f"[yt-job] Marked '{item['story_id']}' as uploaded ({video_id}).")

    except Exception as exc:
        err = f"{exc}\n{traceback.format_exc()[-600:]}"
        print(f"[yt-job] ERROR: {err}")
        send_failure_alert("telegram-to-youtube", str(exc), _run_url())
        raise


if __name__ == "__main__":
    main()
