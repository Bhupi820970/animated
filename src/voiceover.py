"""Edge-TTS voiceover generator with exact per-scene audio and word timestamps."""

from __future__ import annotations

import asyncio
import json
import subprocess
from pathlib import Path
from typing import Any

import edge_tts


def get_audio_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out)


async def _synthesize_scene(
    text: str,
    voice: str,
    out_mp3: Path,
    rate: str = "+4%",
    pitch: str = "-1Hz",
) -> list[dict[str, Any]]:
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    words: list[dict[str, Any]] = []
    with out_mp3.open("wb") as f:
        async for chunk in communicate.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                f.write(chunk["data"])
            elif ctype == "WordBoundary":
                start = chunk["offset"] / 10_000_000.0
                dur = chunk["duration"] / 10_000_000.0
                words.append(
                    {
                        "word": chunk["text"],
                        "start": round(start, 4),
                        "end": round(start + dur, 4),
                    }
                )
    return words


def generate_voiceovers(
    story: dict[str, Any],
    work_dir: Path,
) -> tuple[list[dict[str, Any]], float]:
    """Generate MP3 + word timings for every scene. Returns enriched scene timings and total duration."""
    voice = story.get("voice", "en-US-AndrewNeural")
    audio_dir = work_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    timings: list[dict[str, Any]] = []
    cursor = 0.0

    for idx, scene in enumerate(story["scenes"]):
        mp3_path = audio_dir / f"scene_{idx:02d}.mp3"
        words = asyncio.run(_synthesize_scene(scene["narration"], voice, mp3_path))
        speech_dur = get_audio_duration(mp3_path)
        pause = float(scene.get("pause", 0.16))
        scene_dur = round(speech_dur + pause, 3)

        shifted_words = []
        if words:
            for w in words:
                shifted_words.append(
                    {
                        "word": w["word"],
                        "start": round(cursor + w["start"], 4),
                        "end": round(cursor + w["end"], 4),
                    }
                )
        else:
            # Fallback even distribution if a voice doesn't emit WordBoundary events
            tokens = scene["narration"].split()
            step = speech_dur / max(len(tokens), 1)
            for ti, tok in enumerate(tokens):
                shifted_words.append(
                    {
                        "word": tok,
                        "start": round(cursor + ti * step, 4),
                        "end": round(cursor + (ti + 1) * step, 4),
                    }
                )

        timings.append(
            {
                "index": idx,
                "mp3": str(mp3_path),
                "start": round(cursor, 4),
                "speech_duration": round(speech_dur, 4),
                "duration": scene_dur,
                "end": round(cursor + scene_dur, 4),
                "pause": pause,
                "words": shifted_words,
            }
        )
        cursor += scene_dur

    timings_path = work_dir / "timings.json"
    timings_path.write_text(json.dumps(timings, indent=2), encoding="utf-8")
    return timings, round(cursor, 3)
