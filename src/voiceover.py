"""Bulletproof TTS voiceover generator for GitHub Actions and local runs.

Tries Edge-TTS (with retries + alternate voices) first for ultra-natural narration,
and automatically falls back to gTTS (Google TTS) if Microsoft blocks/rate-limits
the runner IP with WebSocket close code 1006.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import time
from pathlib import Path
from typing import Any

import edge_tts

FALLBACK_VOICES = [
    "en-US-AndrewNeural",
    "en-US-GuyNeural",
    "en-US-ChristopherNeural",
    "en-US-EricNeural",
]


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


async def _synthesize_edge(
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
    if not out_mp3.exists() or out_mp3.stat().st_size < 512:
        raise RuntimeError(f"Edge-TTS produced empty audio for voice {voice}")
    return words


def _synthesize_gtts(text: str, out_mp3: Path, speed: float = 1.15) -> list[dict[str, Any]]:
    from gtts import gTTS

    raw_mp3 = out_mp3.with_suffix(".gtts_raw.mp3")
    gTTS(text=text, lang="en", tld="com", slow=False).save(str(raw_mp3))
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(raw_mp3),
            "-af",
            f"atempo={speed:.2f}",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "192k",
            str(out_mp3),
        ],
        check=True,
    )
    raw_mp3.unlink(missing_ok=True)
    return []


_EDGE_BLOCKED = False


def _synthesize_with_fallback(text: str, primary_voice: str, out_mp3: Path) -> list[dict[str, Any]]:
    global _EDGE_BLOCKED
    if not _EDGE_BLOCKED:
        voices = [primary_voice] + [v for v in FALLBACK_VOICES if v != primary_voice]
        last_err: Exception | None = None
        for attempt, voice in enumerate(voices[:2], start=1):
            try:
                return asyncio.run(_synthesize_edge(text, voice, out_mp3))
            except Exception as exc:
                last_err = exc
                print(f"[tts] Edge-TTS attempt {attempt} ({voice}) failed: {exc}")
                time.sleep(0.8 * attempt)
        _EDGE_BLOCKED = True
        print(f"[tts] Edge-TTS unavailable on this runner ({last_err}). Switching to gTTS for all remaining scenes.")

    return _synthesize_gtts(text, out_mp3, speed=1.15)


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
        words = _synthesize_with_fallback(scene["narration"], voice, mp3_path)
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
            # Proportional duration weighting by word length for smooth captions when using gTTS
            tokens = scene["narration"].split()
            weights = [max(2, len(tok.strip(".,!?;:"))) for tok in tokens]
            total_w = float(sum(weights) or 1)
            local_t = 0.0
            for tok, wt in zip(tokens, weights):
                w_dur = speech_dur * (wt / total_w)
                shifted_words.append(
                    {
                        "word": tok,
                        "start": round(cursor + local_t, 4),
                        "end": round(cursor + local_t + w_dur, 4),
                    }
                )
                local_t += w_dur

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
