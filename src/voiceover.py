"""Single-voice TTS generator with automatic fallback for GitHub Actions and local runs.

Guarantees ONE consistent voice across every scene of the video (never mixes Edge-TTS
and gTTS in the same Short). If Edge-TTS fails on any scene after retrying, all scenes
are cleanly synthesized with gTTS so narration stays 100% uniform.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import time
from pathlib import Path
from typing import Any

import edge_tts

DEFAULT_VOICE = "en-US-AndrewNeural"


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


def _try_all_edge(scenes: list[dict[str, Any]], voice: str, audio_dir: Path) -> list[list[dict[str, Any]]] | None:
    """Try synthesizing EVERY scene with the exact same Edge-TTS voice."""
    all_words: list[list[dict[str, Any]]] = []
    for idx, scene in enumerate(scenes):
        mp3_path = audio_dir / f"scene_{idx:02d}.mp3"
        succeeded = False
        last_err: Exception | None = None
        for attempt in range(1, 3):
            try:
                words = asyncio.run(_synthesize_edge(scene["narration"], voice, mp3_path))
                all_words.append(words)
                succeeded = True
                break
            except Exception as exc:
                last_err = exc
                print(f"[tts] Edge-TTS ({voice}) scene {idx} attempt {attempt} failed: {exc}")
                time.sleep(0.9 * attempt)
        if not succeeded:
            print(f"[tts] Edge-TTS failed on scene {idx} ({last_err}). Re-generating ALL scenes with gTTS for one consistent voice.")
            return None
    print(f"[tts] All {len(scenes)} scenes synthesized with single Edge-TTS voice: {voice}")
    return all_words


def generate_voiceovers(
    story: dict[str, Any],
    work_dir: Path,
) -> tuple[list[dict[str, Any]], float]:
    """Generate MP3 + word timings for every scene using ONE consistent voice."""
    voice = story.get("voice", DEFAULT_VOICE)
    scenes = story["scenes"]
    audio_dir = work_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    scene_words = _try_all_edge(scenes, voice, audio_dir)
    if scene_words is None:
        # Clean fallback: synthesize ALL scenes with gTTS so voice never switches mid-video
        scene_words = []
        for idx, scene in enumerate(scenes):
            mp3_path = audio_dir / f"scene_{idx:02d}.mp3"
            scene_words.append(_synthesize_gtts(scene["narration"], mp3_path, speed=1.15))
        print(f"[tts] All {len(scenes)} scenes synthesized with single gTTS voice.")

    timings: list[dict[str, Any]] = []
    cursor = 0.0

    for idx, (scene, words) in enumerate(zip(scenes, scene_words)):
        mp3_path = audio_dir / f"scene_{idx:02d}.mp3"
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
