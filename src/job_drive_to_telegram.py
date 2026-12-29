"""Daily job: check Google Drive for new JSON stories, render Shorts, and push to Telegram.

Never repeats a Drive file ID (tracked in history/processed_drive.json).
If no new files are waiting in Drive, cleanly skips with exit code 0.
On any error, sends an alert to the Telegram Failed topic.
"""

from __future__ import annotations

import argparse
import os
import traceback
from pathlib import Path

from .drive_queue import download_story_file, list_pending_story_files, mark_file_processed
from .pipeline import run_pipeline
from .telegram_bot import send_failure_alert, send_ready_video

ROOT = Path(__file__).resolve().parent.parent


def _run_url() -> str:
    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    if repo and run_id:
        return f"{server}/{repo}/actions/runs/{run_id}"
    return ""


def main() -> None:
    parser = argparse.ArgumentParser(description="Drive -> Render -> Telegram job.")
    parser.add_argument("--story", default=None, help="Explicit repo story JSON path (bypasses Drive).")
    parser.add_argument("--max-videos", type=int, default=3, help="Max new Drive files to render per run.")
    parser.add_argument("--quality", choices=["high", "low"], default="high")
    args = parser.parse_args()

    out_dir = ROOT / "output"
    work_dl = out_dir / "drive_inbox"

    try:
        if args.story:
            print(f"[job] Manual story mode: {args.story}")
            meta = run_pipeline(story_file=args.story, output_dir=out_dir, quality=args.quality)
            send_ready_video(Path(meta["video_path"]), meta)
            return

        pending = list_pending_story_files(max_files=args.max_videos)
        if not pending:
            print("[job] No new story JSON files found in Google Drive — skipping cleanly.")
            return

        for item in pending:
            fid, fname = item["id"], item["name"]
            print(f"[job] Processing Drive file: {fname} ({fid})")
            local_json = work_dl / fname
            download_story_file(fid, local_json)
            meta = run_pipeline(story_file=str(local_json), output_dir=out_dir, quality=args.quality)
            send_ready_video(Path(meta["video_path"]), meta)
            mark_file_processed(fid, fname, meta["id"])
            print(f"[job] Completed & marked processed: {fname} -> {meta['id']}")

    except Exception as exc:
        err = f"{exc}\n{traceback.format_exc()[-600:]}"
        print(f"[job] ERROR: {err}")
        send_failure_alert("drive-to-telegram", str(exc), _run_url())
        raise


if __name__ == "__main__":
    main()
