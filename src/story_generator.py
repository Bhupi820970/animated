"""Daily story & scene-plan generator using Gemini API (with curated fallback)."""

from __future__ import annotations

import json
import os
import random
import re
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parent.parent
CATEGORIES_PATH = ROOT / "config" / "categories.json"
HISTORY_PATH = ROOT / "history" / "topics.json"
SAMPLE_DIR = ROOT / "sample_stories"

VALID_SCENE_TYPES = {
    "hero_title",
    "flow_diagram",
    "compare_bars",
    "energy_core",
    "wave_field",
    "orbit_system",
    "stat_spotlight",
    "timeline_steps",
    "landmark_tower",
    "fact_cards",
    "split_myth",
    "map_pin",
    "takeaway_card",
}

THEME_PRESETS: dict[str, dict[str, str]] = {
    "cosmos": {
        "bg": "#060913",
        "primary": "#FFB300",
        "secondary": "#00E5FF",
        "accent": "#A855F7",
        "danger": "#FB7185",
        "success": "#10B981",
    },
    "sunset": {
        "bg": "#1A0D18",
        "primary": "#FB923C",
        "secondary": "#FDE047",
        "accent": "#F472B6",
        "danger": "#FB7185",
        "success": "#34D399",
    },
    "sky": {
        "bg": "#081C36",
        "primary": "#38BDF8",
        "secondary": "#FACC15",
        "accent": "#4ADE80",
        "danger": "#FB7185",
        "success": "#22C55E",
    },
    "blueprint": {
        "bg": "#061529",
        "primary": "#22D3EE",
        "secondary": "#FFFFFF",
        "accent": "#60A5FA",
        "danger": "#F87171",
        "success": "#34D399",
    },
    "emerald": {
        "bg": "#061812",
        "primary": "#10B981",
        "secondary": "#FBBF24",
        "accent": "#2DD4BF",
        "danger": "#FB7185",
        "success": "#4ADE80",
    },
    "crimson": {
        "bg": "#18070D",
        "primary": "#FB7185",
        "secondary": "#FBBF24",
        "accent": "#C084FC",
        "danger": "#EF4444",
        "success": "#34D399",
    },
}

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")


def load_categories() -> list[str]:
    if CATEGORIES_PATH.exists():
        data = json.loads(CATEGORIES_PATH.read_text(encoding="utf-8"))
        return data.get("categories", ["Science & Technology"])
    return ["Science & Technology"]


def load_used_topics() -> list[str]:
    if HISTORY_PATH.exists():
        data = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
        return data.get("used_topics", [])
    return []


def record_used_topic(topic_id: str, title: str, category: str) -> None:
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    data = {"used_topics": []}
    if HISTORY_PATH.exists():
        data = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
    used = data.setdefault("used_topics", [])
    if not any(
        (isinstance(item, dict) and item.get("id") == topic_id) or item == topic_id
        for item in used
    ):
        used.append({"id": topic_id, "title": title, "category": category})
    HISTORY_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def _validate_story(story: dict[str, Any]) -> dict[str, Any]:
    required = ("id", "title", "description", "tags", "scenes")
    for key in required:
        if key not in story:
            raise ValueError(f"Generated story missing required key: {key}")
    scenes = story.get("scenes", [])
    if len(scenes) < 5:
        raise ValueError("Story must contain at least 5 scenes for a full Short.")
    for idx, scene in enumerate(scenes):
        if scene.get("type") not in VALID_SCENE_TYPES:
            scene["type"] = "energy_core" if idx % 2 == 0 else "stat_spotlight"
        if not scene.get("narration"):
            raise ValueError(f"Scene {idx} missing narration.")
        scene.setdefault("color", "primary")
        scene.setdefault("pause", 0.16)
    story.setdefault("voice", "en-US-AndrewNeural")
    style_name = str(story.get("style", "cosmos")).lower()
    if "theme" not in story or not isinstance(story.get("theme"), dict):
        story["theme"] = THEME_PRESETS.get(style_name, THEME_PRESETS["cosmos"]).copy()
    return story


def generate_with_gemini(category: str, used_topics: list[Any], api_key: str) -> dict[str, Any]:
    used_titles = [
        item.get("title", "") if isinstance(item, dict) else str(item)
        for item in used_topics[-60:]
    ]
    used_block = "\n".join(f"- {t}" for t in used_titles if t) or "- (none yet)"

    prompt = f"""You are a viral educational YouTube Shorts writer (like Veritasium, 3Blue1Brown, Kurzgesagt, and Zack D. Films combined).

Create ONE completely original, mind-blowing English YouTube Short story from the world category:
"{category}"

DO NOT repeat or closely overlap with any of these previously covered topics:
{used_block}

Requirements:
- Target duration: 55 to 70 seconds when spoken aloud (~145 to 175 total words across all scenes).
- Start with an irresistible curiosity hook in Scene 1 (first 3 seconds must stop the scroll).
- Clear, punchy, factually accurate storytelling — zero fluff, zero emojis in narration.
- Build tension, reveal the surprising mechanism, show a concrete real-world number/scale, and end with a memorable closing line + subtle like/subscribe CTA.
- Use 7 or 8 scenes mixing different visual types from this exact list:
  - "hero_title": keys -> badge, headline (short 2-3 lines with \\n), subline, narration, color
  - "flow_diagram": keys -> title, nodes (3 short labels), node_labels (3 short sublabels), flow_mode ("forward" or "bounce"), narration, color
  - "compare_bars": keys -> title, bars (2 items with label, value 1-100, display, color), callout, narration, color
  - "energy_core": keys -> title, core_label (short with \\n), rings (3-5), narration, color
  - "wave_field": keys -> title, left_label, barrier_label, right_label, narration, color
  - "orbit_system": keys -> title, center_label (1-4 chars), caption, narration, color
  - "stat_spotlight": keys -> title, number (integer), unit, subtitle, narration, color
  - "timeline_steps": keys -> title, steps (3 items with step, label), narration, color
- Allowed color tokens: "primary", "secondary", "accent", "danger", "success".
- Scene 1 should be "hero_title". End naturally on a strong visual scene (such as "stat_spotlight", "energy_core", or "orbit_system") — DO NOT use a "takeaway_card" / "LIKE & SUBSCRIBE" box card.
- Include SEO-friendly title (ending with #shorts), rich description with hashtags, and 8-12 tags.

Return ONLY valid JSON with keys:
id (slug), title, description, tags (array), category, voice ("en-US-AndrewNeural"), theme (object with bg/primary/secondary/accent/danger/success hex colors), scenes (array).
"""

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    resp = requests.post(
        url,
        params={"key": api_key},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.9,
                "responseMimeType": "application/json",
            },
        },
        timeout=90,
    )
    resp.raise_for_status()
    payload = resp.json()
    text = payload["candidates"][0]["content"]["parts"][0]["text"]
    story = _extract_json(text)
    story.setdefault("category", category)
    return _validate_story(story)


def generate_story(story_file: str | None = None, preferred_category: str | None = None) -> dict[str, Any]:
    if story_file:
        path = Path(story_file)
        if not path.is_absolute():
            path = ROOT / path
        story = json.loads(path.read_text(encoding="utf-8"))
        return _validate_story(story)

    categories = load_categories()
    used_topics = load_used_topics()
    category = preferred_category or random.choice(categories)

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if api_key:
        print(f"[story] Generating fresh story via Gemini ({GEMINI_MODEL}) in category: {category}")
        return generate_with_gemini(category, used_topics, api_key)

    print("[story] GEMINI_API_KEY not set — using built-in curated sample story.")
    samples = sorted(SAMPLE_DIR.glob("*.json"))
    if not samples:
        raise FileNotFoundError("No sample stories found and GEMINI_API_KEY is not set.")
    story = json.loads(samples[0].read_text(encoding="utf-8"))
    return _validate_story(story)
