"""Procedural copyright-free cinematic ambient music + subtle transition SFX mixer."""

from __future__ import annotations

import subprocess
import wave
from pathlib import Path
from typing import Any

import numpy as np

SAMPLE_RATE = 44100


def _write_wav(path: Path, stereo: np.ndarray) -> None:
    clipped = np.clip(stereo, -0.98, 0.98)
    pcm = (clipped * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())


def generate_ambient_bed(
    duration: float,
    scene_starts: list[float],
    out_wav: Path,
) -> Path:
    """Create a warm, evolving sci-fi ambient pad with soft scene-transition chimes."""
    n = int(np.ceil(duration * SAMPLE_RATE)) + SAMPLE_RATE // 4
    t = np.linspace(0, n / SAMPLE_RATE, n, endpoint=False)

    # Evolving minor-9th / cinematic chord progression (frequencies in Hz)
    chords = [
        (55.00, 110.00, 164.81, 246.94, 329.63),  # A minor 9
        (43.65, 87.31, 130.81, 196.00, 261.63),   # F maj 7/9
        (49.00, 98.00, 146.83, 220.00, 293.66),   # G6sus
        (36.71, 73.42, 110.00, 164.81, 220.00),   # D minor 9
    ]
    seg_len = max(duration / len(chords), 4.0)

    left = np.zeros(n, dtype=np.float64)
    right = np.zeros(n, dtype=np.float64)

    for ci, freqs in enumerate(chords):
        start_t = ci * seg_len
        end_t = min((ci + 1) * seg_len, duration + 0.5)
        if start_t >= duration + 0.5:
            break
        env = np.zeros(n, dtype=np.float64)
        mask = (t >= max(0.0, start_t - 1.5)) & (t <= end_t + 1.5)
        mt = t[mask]
        # Smooth raised-cosine crossfade
        fade_in = np.clip((mt - (start_t - 1.5)) / 2.2, 0.0, 1.0)
        fade_out = np.clip(((end_t + 1.5) - mt) / 2.2, 0.0, 1.0)
        env[mask] = np.sin(fade_in * np.pi / 2.0) * np.sin(fade_out * np.pi / 2.0)

        for fi, freq in enumerate(freqs):
            detune = 0.28 * (fi - 2)
            lfo = 0.72 + 0.28 * np.sin(2 * np.pi * (0.11 + fi * 0.03) * t[mask] + fi)
            amp = 0.11 / (fi * 0.55 + 1.0)
            left[mask] += amp * env[mask] * lfo * np.sin(2 * np.pi * (freq - detune * 0.25) * t[mask])
            right[mask] += amp * env[mask] * lfo * np.sin(2 * np.pi * (freq + detune * 0.25) * t[mask] + 0.4)

    # Gentle sub heartbeat pulse for forward momentum
    pulse_env = (np.sin(2 * np.pi * 1.15 * t) * 0.5 + 0.5) ** 4
    sub = 0.08 * pulse_env * np.sin(2 * np.pi * 55.0 * t)
    left += sub
    right += sub

    # Subtle airy transition chimes at each scene cut
    rng = np.random.default_rng(42)
    for si, st in enumerate(scene_starts):
        if si == 0:
            continue
        i0 = int(st * SAMPLE_RATE)
        whoosh_len = int(0.45 * SAMPLE_RATE)
        if i0 + whoosh_len >= n:
            continue
        wt = np.linspace(0, 0.45, whoosh_len)
        chime_freq = 440.0 if si % 2 == 0 else 587.33
        chime_env = np.exp(-wt * 7.5) * np.sin(np.clip(wt / 0.03, 0, 1) * np.pi / 2)
        chime = 0.06 * chime_env * np.sin(2 * np.pi * chime_freq * wt)
        noise = rng.normal(0, 1, whoosh_len)
        # Simple low-pass smoothing
        noise = np.convolve(noise, np.ones(18) / 18, mode="same")
        w_env = np.sin(np.linspace(0, np.pi, whoosh_len)) ** 2
        whoosh = 0.03 * w_env * noise
        left[i0 : i0 + whoosh_len] += chime * 0.9 + whoosh
        right[i0 : i0 + whoosh_len] += chime * 1.1 + whoosh

    # Master fade in/out
    fade_in_n = min(int(0.8 * SAMPLE_RATE), n)
    fade_out_n = min(int(1.6 * SAMPLE_RATE), n)
    left[:fade_in_n] *= np.linspace(0, 1, fade_in_n)
    right[:fade_in_n] *= np.linspace(0, 1, fade_in_n)
    left[-fade_out_n:] *= np.linspace(1, 0, fade_out_n)
    right[-fade_out_n:] *= np.linspace(1, 0, fade_out_n)

    stereo = np.stack([left, right], axis=1)
    _write_wav(out_wav, stereo)
    return out_wav


def build_mixed_audio(
    timings: list[dict[str, Any]],
    total_duration: float,
    work_dir: Path,
) -> Path:
    """Concatenate per-scene voiceovers with exact pauses and mix with ambient bed."""
    audio_dir = work_dir / "audio"
    padded_paths: list[Path] = []

    for t in timings:
        src_mp3 = Path(t["mp3"])
        dst_wav = audio_dir / f"scene_{t['index']:02d}_pad.wav"
        dur = float(t["duration"])
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(src_mp3),
                "-af",
                f"apad=whole_dur={dur:.4f}",
                "-ar",
                str(SAMPLE_RATE),
                "-ac",
                "2",
                str(dst_wav),
            ],
            check=True,
        )
        padded_paths.append(dst_wav)

    concat_list = audio_dir / "concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{p.resolve()}'" for p in padded_paths),
        encoding="utf-8",
    )

    voice_wav = audio_dir / "voice_full.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c",
            "copy",
            str(voice_wav),
        ],
        check=True,
    )

    bed_wav = audio_dir / "ambient_bed.wav"
    generate_ambient_bed(
        duration=total_duration,
        scene_starts=[float(t["start"]) for t in timings],
        out_wav=bed_wav,
    )

    mixed_mp3 = audio_dir / "final_audio.mp3"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(voice_wav),
            "-i",
            str(bed_wav),
            "-filter_complex",
            (
                "[0:a]volume=1.35,acompressor=threshold=-18dB:ratio=3:attack=5:release=60[v];"
                "[1:a]volume=0.22[m];"
                "[v][m]amix=inputs=2:duration=first:dropout_transition=2,"
                "loudnorm=I=-14:TP=-1.5:LRA=11[out]"
            ),
            "-map",
            "[out]",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "192k",
            str(mixed_mp3),
        ],
        check=True,
    )
    return mixed_mp3
