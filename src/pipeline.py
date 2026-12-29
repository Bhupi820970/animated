"""End-to-end automated pipeline for daily animated YouTube Shorts."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .audio_mix import build_mixed_audio
from .captions import generate_ass_captions
from .story_generator import generate_story, record_used_topic
from .voiceover import generate_voiceovers

ROOT = Path(__file__).resolve().parent.parent


def _find_rendered_mp4(media_dir: Path) -> Path:
    candidates = sorted(
        (p for p in media_dir.rglob("AnimatedShortScene.mp4") if "partial_movie_files" not in str(p)),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        raise FileNotFoundError(f"Could not find rendered AnimatedShortScene.mp4 under {media_dir}")
    return candidates[0]


def run_pipeline(
    story_file: str | None = None,
    category: str | None = None,
    output_dir: Path | None = None,
    quality: str = "high",
    record_history: bool = True,
) -> dict:
    out_dir = output_dir or (ROOT / "output")
    work_dir = out_dir / "work"
    media_dir = work_dir / "manim_media"

    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    # 1. Story
    story = generate_story(story_file=story_file, preferred_category=category)
    story_json = work_dir / "story.json"
    story_json.write_text(json.dumps(story, indent=2), encoding="utf-8")
    print(f"[pipeline] Story ready: {story['title']} ({len(story['scenes'])} scenes)")

    # 2. Voiceover + exact timings
    print("[pipeline] Generating Edge-TTS voiceovers...")
    timings, total_duration = generate_voiceovers(story, work_dir)
    timings_json = work_dir / "timings.json"
    print(f"[pipeline] Total narration duration: {total_duration:.2f}s")

    # 3. Ambient bed + mixed normalized audio
    print("[pipeline] Mixing voiceover with procedural ambient score...")
    mixed_audio = build_mixed_audio(timings, total_duration, work_dir)

    # 4. Styled ASS captions
    highlight_hex = story.get("theme", {}).get("primary", "#FFB300")
    ass_path = work_dir / "captions.ass"
    generate_ass_captions(timings, ass_path, highlight_hex=highlight_hex)
    print(f"[pipeline] Captions written: {ass_path}")

    # 5. Render Manim animation (9:16 vertical)
    env = os.environ.copy()
    env["STORY_JSON_PATH"] = str(story_json.resolve())
    env["TIMINGS_JSON_PATH"] = str(timings_json.resolve())

    if quality == "low":
        manim_flags = ["-ql", "--resolution", "540,960", "--fps", "24"]
    else:
        manim_flags = ["-qh", "--resolution", "1080,1920", "--fps", "30"]

    print(f"[pipeline] Rendering Manim animation ({quality})...")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "manim",
            "render",
            *manim_flags,
            "--disable_caching",
            "--media_dir",
            str(media_dir.resolve()),
            str((ROOT / "src" / "visual_engine.py").resolve()),
            "AnimatedShortScene",
        ],
        env=env,
        check=True,
    )
    raw_video = _find_rendered_mp4(media_dir)
    print(f"[pipeline] Raw video rendered: {raw_video}")

    # 6. Mux audio + burn styled captions + faststart for YouTube
    final_video = out_dir / "short.mp4"
    escaped_ass = str(ass_path.resolve()).replace("\\", "/").replace(":", "\\:")
    print("[pipeline] Compositing final MP4 with audio & active-word captions...")
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(raw_video),
            "-i",
            str(mixed_audio),
            "-vf",
            f"ass='{escaped_ass}'",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(final_video),
        ],
        check=True,
    )

    metadata = {
        "id": story["id"],
        "title": story["title"],
        "description": story["description"],
        "tags": story["tags"],
        "category": story.get("category", "Science & Technology"),
        "duration_seconds": total_duration,
        "video_path": str(final_video.resolve()),
    }
    meta_path = out_dir / "metadata.json"
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    # Save a human-readable copy named after the slug as well
    named_copy = out_dir / f"{story['id']}.mp4"
    if named_copy != final_video:
        shutil.copy2(final_video, named_copy)

    if record_history:
        record_used_topic(story["id"], story["title"], metadata["category"])

    size_mb = final_video.stat().st_size / (1024 * 1024)
    print(f"[pipeline] DONE! Final video: {final_video} ({size_mb:.2f} MB, {total_duration:.2f}s)")
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a daily animated YouTube Short.")
    parser.add_argument("--story", help="Path to a specific story JSON file.", default=None)
    parser.add_argument("--category", help="Preferred topic category.", default=None)
    parser.add_argument("--quality", choices=["high", "low"], default="high")
    parser.add_argument("--no-record", action="store_true", help="Do not update history/topics.json.")
    args = parser.parse_args()

    run_pipeline(
        story_file=args.story,
        category=args.category,
        quality=args.quality,
        record_history=not args.no_record,
    )


if __name__ == "__main__":
    main()
